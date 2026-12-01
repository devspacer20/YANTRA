"""Plain data model. No procfs, no curses -- just dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Process:
    """A process with sampling-derived metrics already computed."""
    pid: int
    ppid: int
    name: str
    cmdline: str
    user: str
    state: str
    state_name: str
    cpu_percent: float = 0.0      # % of one CPU; can exceed 100 on multicore
    mem_percent: float = 0.0      # rss / total_mem * 100
    rss_bytes: int = 0
    vms_bytes: int = 0
    num_threads: int = 1
    nice: int = 0
    start_time_ticks: int = 0
    tty_nr: int = 0
    # raw ticks kept for delta math / debugging
    cpu_ticks_total: int = 0
    # I/O (bytes), filled lazily for the detail popup
    read_bytes: int = 0
    write_bytes: int = 0
    io_read_rate: float = 0.0
    io_write_rate: float = 0.0

    @property
    def cmdline_display(self) -> str:
        return self.cmdline if self.cmdline else f"[{self.name}]"

    @property
    def is_kernel_thread(self) -> bool:
        return not self.cmdline and self.ppid in (0, 2)


@dataclass
class CpuCore:
    usage_percent: float = 0.0
    mhz: Optional[float] = None


@dataclass
class CpuSample:
    total_percent: float = 0.0
    per_core: list[float] = field(default_factory=list)
    model: str = "unknown"
    core_count: int = 0
    mhz: list[float] = field(default_factory=list)
    load1: float = 0.0
    load5: float = 0.0
    load15: float = 0.0


@dataclass
class MemSample:
    total: int = 0
    used: int = 0
    free: int = 0
    available: int = 0
    buffers: int = 0
    cached: int = 0
    shared: int = 0
    swap_total: int = 0
    swap_used: int = 0
    swap_free: int = 0

    @property
    def used_percent(self) -> float:
        return (self.used / self.total * 100.0) if self.total else 0.0

    @property
    def swap_percent(self) -> float:
        return (self.swap_used / self.swap_total * 100.0) if self.swap_total else 0.0


@dataclass
class DiskSample:
    name: str
    read_rate: float = 0.0       # bytes/sec
    write_rate: float = 0.0      # bytes/sec
    read_bytes_total: int = 0
    write_bytes_total: int = 0
    reads_per_sec: float = 0.0
    writes_per_sec: float = 0.0
    ios_in_progress: int = 0


@dataclass
class NetSample:
    name: str
    rx_rate: float = 0.0         # bytes/sec
    tx_rate: float = 0.0         # bytes/sec
    rx_total: int = 0
    tx_total: int = 0
    rx_packets: int = 0
    tx_packets: int = 0
    rx_errs: int = 0
    tx_errs: int = 0
    rx_drop: int = 0
    tx_drop: int = 0
    state: str = ""
    mac: str = ""
    speed: str = ""
    mtu: str = ""


@dataclass
class SystemInfo:
    hostname: str = "unknown"
    kernel: str = "unknown"
    arch: str = "unknown"
    os_name: str = "unknown"
    uptime_seconds: float = 0.0
    boot_time: int = 0
    cpu_model: str = "unknown"
    cpu_count: int = 0
    total_mem: int = 0
    user_count: int = 0

    @property
    def uptime_human(self) -> str:
        return format_duration(self.uptime_seconds)


@dataclass
class SystemSnapshot:
    timestamp: float = 0.0
    dt: float = 0.0
    cpu: CpuSample = field(default_factory=CpuSample)
    mem: MemSample = field(default_factory=MemSample)
    processes: list[Process] = field(default_factory=list)
    disks: list[DiskSample] = field(default_factory=list)
    filesystems: list = field(default_factory=list)   # list[procfs.FsUsage]
    nets: list[NetSample] = field(default_factory=list)
    system: SystemInfo = field(default_factory=SystemInfo)

    @property
    def process_count(self) -> int:
        return len(self.processes)

    @property
    def thread_count(self) -> int:
        return sum(p.num_threads for p in self.processes)


def format_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days:
        return f"{days}d {hours:02d}:{minutes:02d}:{secs:02d}"
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"
