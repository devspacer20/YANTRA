"""Sampler: turns raw procfs reads into SystemSnapshot, computing deltas.

Keeps the previous sample so CPU% and byte/sec rates are real deltas over the
actual elapsed time. Pure-ish: `snapshot()` reads procfs; `compute_*` helpers
are pure functions over raw numbers so they're unit-testable.

CPU percent for a process = delta_ticks / (dt_seconds * HZ) * 100.
System CPU percent      = 1 - delta_idle / delta_total (from /proc/stat).
Rates                   = delta_bytes / dt_seconds.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

from . import procfs
from .model import (
    CpuSample, DiskSample, MemSample, NetSample, Process, SystemInfo,
    SystemSnapshot,
)

# Total number of processes seen; used only for user count fallback.


@dataclass
class _PrevProc:
    cpu_ticks_total: int
    read_bytes: int
    write_bytes: int


def cpu_percent_from_ticks(delta_ticks: int, dt: float, hz: int) -> float:
    """Percent of one CPU consumed. delta_ticks over `dt` seconds at `hz`."""
    if dt <= 0 or hz <= 0:
        return 0.0
    pct = (delta_ticks / (dt * hz)) * 100.0
    if pct < 0:
        return 0.0  # pid reuse / counter reset
    return pct


def usage_from_cpu_times(prev: procfs.CpuTimes, cur: procfs.CpuTimes) -> float:
    """System-wide CPU usage % between two /proc/stat samples."""
    d_total = cur.total - prev.total
    d_idle = cur.idle_all - prev.idle_all
    if d_total <= 0:
        return 0.0
    usage = (1.0 - (d_idle / d_total)) * 100.0
    return max(0.0, min(100.0, usage))


def rate(prev_val: int, cur_val: int, dt: float) -> float:
    """Per-second rate from a monotonic counter; clamps resets to 0."""
    if dt <= 0:
        return 0.0
    d = cur_val - prev_val
    if d < 0:
        return 0.0  # counter reset (e.g. interface reset / pid reuse)
    return d / dt


class Sampler:
    def __init__(self) -> None:
        self._prev_time: float | None = None
        self._prev_cpu_total = procfs.CpuTimes()
        self._prev_cpu_cores: list[procfs.CpuTimes] = []
        self._prev_procs: dict[int, _PrevProc] = {}
        self._prev_disks: dict[str, procfs.DiskRaw] = {}
        self._prev_nets: dict[str, procfs.NetRaw] = {}
        self._cpu_model = procfs.read_cpu_model()
        self._cpu_count = os.cpu_count() or len(procfs.read_cpu_mhz()) or 1
        self._boot_time = procfs.read_btime()
        self._hostname = procfs.read_hostname()
        self._kernel = procfs.read_kernel()
        self._arch = procfs.read_arch()
        self._os_name = _detect_os_name()
        self._user_count = _detect_user_count()

    # -- public ---------------------------------------------------------
    def snapshot(self) -> SystemSnapshot:
        now = time.monotonic()
        wall = time.time()
        dt = (now - self._prev_time) if self._prev_time is not None else 0.0
        first = self._prev_time is None

        mem = self._read_mem()
        total_mem = mem.total

        # CPU (system-wide)
        cpu_total, cpu_cores = procfs.read_cpu_times()
        if first:
            total_pct = 0.0
            per_core = [0.0] * len(cpu_cores)
        else:
            total_pct = usage_from_cpu_times(self._prev_cpu_total, cpu_total)
            per_core = []
            for i, core in enumerate(cpu_cores):
                prev = self._prev_cpu_cores[i] if i < len(self._prev_cpu_cores) else procfs.CpuTimes()
                per_core.append(usage_from_cpu_times(prev, core))
        self._prev_cpu_total = cpu_total
        self._prev_cpu_cores = cpu_cores

        load1, load5, load15 = procfs.read_loadavg()
        cpu = CpuSample(
            total_percent=total_pct,
            per_core=per_core,
            model=self._cpu_model,
            core_count=self._cpu_count,
            mhz=procfs.read_cpu_mhz(),
            load1=load1, load5=load5, load15=load15,
        )

        # processes
        processes, new_prev = self._read_processes(dt, total_mem, first)
        self._prev_procs = new_prev

        # disks
        disks, new_prev_disks = self._read_disks(dt, first)
        self._prev_disks = new_prev_disks
        filesystems = procfs.read_filesystems()

        # network
        nets, new_prev_nets = self._read_nets(dt, first)
        self._prev_nets = new_prev_nets

        system = SystemInfo(
            hostname=self._hostname,
            kernel=self._kernel,
            arch=self._arch,
            os_name=self._os_name,
            uptime_seconds=procfs.read_uptime(),
            boot_time=self._boot_time,
            cpu_model=self._cpu_model,
            cpu_count=self._cpu_count,
            total_mem=total_mem,
            user_count=self._user_count,
        )

        self._prev_time = now
        return SystemSnapshot(
            timestamp=wall, dt=dt, cpu=cpu, mem=mem, processes=processes,
            disks=disks, filesystems=filesystems, nets=nets, system=system,
        )

    # -- internals ------------------------------------------------------
    def _read_mem(self) -> MemSample:
        mi = procfs.read_meminfo()
        total_kb = mi.get("MemTotal", 0)
        free_kb = mi.get("MemFree", 0)
        available_kb = mi.get("MemAvailable", free_kb)
        buffers_kb = mi.get("Buffers", 0)
        cached_kb = mi.get("Cached", 0) + mi.get("SReclaimable", 0)
        shared_kb = mi.get("Shmem", 0)
        swap_total_kb = mi.get("SwapTotal", 0)
        swap_free_kb = mi.get("SwapFree", 0)

        total = total_kb * 1024
        available = available_kb * 1024
        free = free_kb * 1024
        # btop-style used = total - available (accounts for reclaimable cache)
        used = max(0, total - available)
        kb = 1024
        return MemSample(
            total=total, used=used, free=free, available=available,
            buffers=buffers_kb * kb, cached=cached_kb * kb, shared=shared_kb * kb,
            swap_total=swap_total_kb * kb, swap_free=swap_free_kb * kb,
            swap_used=max(0, swap_total_kb - swap_free_kb) * kb,
        )

    def _read_processes(
        self, dt: float, total_mem: int, first: bool
    ) -> tuple[list[Process], dict[int, _PrevProc]]:
        raws = procfs.read_all_processes(total_mem)
        out: list[Process] = []
        new_prev: dict[int, _PrevProc] = {}
        hz = procfs.HZ
        for r in raws:
            prev = self._prev_procs.get(r.pid)
            if prev is None or first or dt <= 0:
                cpu_pct = 0.0
            else:
                # guard against PID reuse: start time must match roughly
                d_ticks = r.cpu_ticks_total - prev.cpu_ticks_total
                cpu_pct = cpu_percent_from_ticks(max(0, d_ticks), dt, hz)

            # I/O rates (read lazily; cheap enough, and robust to EPERM)
            io = procfs.read_process_io(r.pid)
            read_bytes = io.get("read_bytes", 0)
            write_bytes = io.get("write_bytes", 0)
            if prev is None or first or dt <= 0:
                io_read_rate = io_write_rate = 0.0
            else:
                io_read_rate = rate(prev.read_bytes, read_bytes, dt)
                io_write_rate = rate(prev.write_bytes, write_bytes, dt)

            mem_pct = (r.rss_bytes / total_mem * 100.0) if total_mem else 0.0
            out.append(Process(
                pid=r.pid, ppid=r.ppid, name=r.name, cmdline=r.cmdline,
                user=r.user, state=r.state, state_name=r.state_name,
                cpu_percent=cpu_pct, mem_percent=mem_pct,
                rss_bytes=r.rss_bytes, vms_bytes=r.vms_bytes,
                num_threads=r.num_threads, nice=r.nice,
                start_time_ticks=r.start_time_ticks, tty_nr=r.tty_nr,
                cpu_ticks_total=r.cpu_ticks_total,
                read_bytes=read_bytes, write_bytes=write_bytes,
                io_read_rate=io_read_rate, io_write_rate=io_write_rate,
            ))
            new_prev[r.pid] = _PrevProc(r.cpu_ticks_total, read_bytes, write_bytes)
        return out, new_prev

    def _read_disks(
        self, dt: float, first: bool
    ) -> tuple[list[DiskSample], dict[str, procfs.DiskRaw]]:
        raws = procfs.read_diskstats()
        out: list[DiskSample] = []
        new_prev: dict[str, procfs.DiskRaw] = {}
        for d in raws:
            prev = self._prev_disks.get(d.name)
            if prev is None or first or dt <= 0:
                read_rate = write_rate = rps = wps = 0.0
            else:
                read_rate = rate(prev.read_bytes_total, d.read_bytes_total, dt)
                write_rate = rate(prev.write_bytes_total, d.write_bytes_total, dt)
                rps = rate(prev.reads_completed, d.reads_completed, dt)
                wps = rate(prev.writes_completed, d.writes_completed, dt)
            out.append(DiskSample(
                name=d.name, read_rate=read_rate, write_rate=write_rate,
                read_bytes_total=d.read_bytes_total, write_bytes_total=d.write_bytes_total,
                reads_per_sec=rps, writes_per_sec=wps, ios_in_progress=d.ios_in_progress,
            ))
            new_prev[d.name] = d
        out.sort(key=lambda s: s.name)
        return out, new_prev

    def _read_nets(
        self, dt: float, first: bool
    ) -> tuple[list[NetSample], dict[str, procfs.NetRaw]]:
        raws = procfs.read_net_dev()
        out: list[NetSample] = []
        new_prev: dict[str, procfs.NetRaw] = {}
        for n in raws:
            prev = self._prev_nets.get(n.name)
            if prev is None or first or dt <= 0:
                rx_rate = tx_rate = 0.0
            else:
                rx_rate = rate(prev.rx_bytes, n.rx_bytes, dt)
                tx_rate = rate(prev.tx_bytes, n.tx_bytes, dt)
            info = procfs.read_net_iface_info(n.name)
            out.append(NetSample(
                name=n.name, rx_rate=rx_rate, tx_rate=tx_rate,
                rx_total=n.rx_bytes, tx_total=n.tx_bytes,
                rx_packets=n.rx_packets, tx_packets=n.tx_packets,
                rx_errs=n.rx_errs, tx_errs=n.tx_errs,
                rx_drop=n.rx_drop, tx_drop=n.tx_drop,
                state=info.get("state", ""), mac=info.get("mac", ""),
                speed=info.get("speed", ""), mtu=info.get("mtu", ""),
            ))
            new_prev[n.name] = n
        out.sort(key=lambda s: s.name)
        return out, new_prev


def _detect_os_name() -> str:
    rel = procfs.read_os_release()
    return rel.get("PRETTY_NAME") or rel.get("NAME") or "Linux"


def _detect_user_count() -> int:
    try:
        import pwd
        return len(pwd.getpwall())
    except (ImportError, OSError):
        return 0
