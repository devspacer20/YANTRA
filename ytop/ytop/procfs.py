"""Thin, defensive readers for Linux procfs (/proc).

Every function returns plain data (or None/empty) and never raises on a
transient procfs read: processes can vanish between calls, entries can be
permission-denied, files can contain garbage. All parsing is pure and
unit-testable -- the string-parsing helpers (`parse_*`) take raw file
contents so they can be tested against fixtures without touching /proc.

No root is required to *read* /proc. Sending signals is a separate concern
(see `actions.py`) and follows normal Unix permissions.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Optional

PROC = os.environ.get("YTOP_PROC", "/proc")

# Scheduler clock ticks per second (e.g. 100 on most Linux). Fall back to 100.
try:
    HZ = os.sysconf("SC_CLK_TCK") or 100
except (ValueError, OSError, AttributeError):
    HZ = 100

# Page size in bytes for converting RSS pages -> bytes. Fall back to 4096.
try:
    PAGE_SIZE = os.sysconf("SC_PAGESIZE") or 4096
except (ValueError, OSError, AttributeError):
    PAGE_SIZE = 4096

SECTOR_BYTES = 512  # /proc/diskstats reports in 512-byte sectors.

# Process states from proc(5).
STATE_NAMES = {
    "R": "running",
    "S": "sleeping",
    "D": "disk-sleep",
    "Z": "zombie",
    "T": "stopped",
    "t": "traced",
    "I": "idle",
    "X": "dead",
    "x": "dead",
    "K": "wakekill",
    "W": "waking",
    "P": "parked",
}

# Filesystems that aren't real storage for the Disk tab.
PSEUDO_FS = {
    "proc", "sysfs", "devtmpfs", "devpts", "tmpfs", "ramfs", "cgroup",
    "cgroup2", "overlay", "squashfs", "autofs", "mqueue", "hugetlbfs",
    "debugfs", "tracefs", "securityfs", "pstore", "bpf", "configfs",
    "fusectl", "rpc_pipefs", "binfmt_misc", "nsfs", "efivarfs", "selinuxfs",
    "fuse.portal", "fuse.gvfsd-fuse", "efivarfs",
}

# Block-device name prefixes to hide on the Disk tab (virtual / non-disk).
DISK_SKIP_PREFIXES = ("loop", "ram", "zram", "sr", "fd", "dm-", "md", "nbd")


# --------------------------------------------------------------------------
# low-level
# --------------------------------------------------------------------------

def _read(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except (OSError, ValueError):
        return None


def _read_bytes(path: str) -> Optional[bytes]:
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except (OSError, ValueError):
        return None


def _to_int(value: object, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (ValueError, TypeError):
        return default


# --------------------------------------------------------------------------
# processes
# --------------------------------------------------------------------------

@dataclass
class RawProcess:
    """Raw per-process data read from /proc/[pid]."""
    pid: int
    ppid: int
    name: str
    cmdline: str
    user: str
    uid: int
    state: str
    utime_ticks: int          # user CPU ticks
    stime_ticks: int          # system CPU ticks
    cpu_ticks_total: int      # utime + stime
    num_threads: int
    nice: int
    start_time_ticks: int
    rss_bytes: int
    vms_bytes: int
    tty_nr: int

    @property
    def state_name(self) -> str:
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def cmdline_display(self) -> str:
        return self.cmdline if self.cmdline else f"[{self.name}]"


def parse_stat(data: str) -> Optional[dict]:
    """Parse the contents of /proc/[pid]/stat.

    `comm` (field 2) is wrapped in parentheses and may itself contain spaces
    and ')'. We split on the LAST ')' so comm can't break field offsets.
    Field N (1-based, per proc(5)) maps to token N-3 after comm.
    """
    if not data:
        return None
    lparen = data.find("(")
    rparen = data.rfind(")")
    if lparen < 0 or rparen < 0 or rparen < lparen:
        return None
    pid = _to_int(data[:lparen].strip(), -1)
    comm = data[lparen + 1:rparen]
    rest = data[rparen + 1:].split()

    def tok(field: int, default: int = 0) -> int:
        i = field - 3
        if 0 <= i < len(rest):
            return _to_int(rest[i], default)
        return default

    def tok_s(field: int, default: str = "") -> str:
        i = field - 3
        return rest[i] if 0 <= i < len(rest) else default

    utime = tok(14)
    stime = tok(15)
    rss_pages = tok(24)
    return {
        "pid": pid,
        "comm": comm,
        "state": tok_s(3, "?"),
        "ppid": tok(4),
        "tty_nr": tok(7),
        "nice": tok(19),
        "num_threads": tok(20, 1),
        "start_time_ticks": tok(22),
        "utime_ticks": utime,
        "stime_ticks": stime,
        "cpu_ticks_total": utime + stime,
        "vms_bytes": tok(23),
        "rss_bytes": max(0, rss_pages) * PAGE_SIZE,
    }


def _parse_cmdline(raw: Optional[bytes]) -> str:
    if not raw:
        return ""
    parts = raw.split(b"\x00")
    out = [p.decode("utf-8", errors="replace") for p in parts if p]
    return " ".join(out)


def _username(uid: int) -> str:
    try:
        import pwd
        return pwd.getpwuid(uid).pw_name
    except (KeyError, ImportError, OSError):
        return str(uid)


def list_pids() -> list[int]:
    try:
        names = os.listdir(PROC)
    except OSError:
        return []
    pids = [int(n) for n in names if n.isdigit()]
    pids.sort()
    return pids


def read_process(pid: int, total_mem: int = 0) -> Optional[RawProcess]:
    """Read one process. Returns None if it vanished or can't be read."""
    base = os.path.join(PROC, str(pid))
    stat_raw = _read(os.path.join(base, "stat"))
    if stat_raw is None:
        return None
    info = parse_stat(stat_raw)
    if info is None:
        return None

    # uid from the directory owner is cheaper than parsing status.
    uid = 0
    try:
        uid = os.stat(base).st_uid
    except OSError:
        # fall back to /proc/[pid]/status Uid line
        status = _read(os.path.join(base, "status")) or ""
        for line in status.splitlines():
            if line.startswith("Uid:"):
                uid = _to_int(line.split()[1], 0)
                break

    cmdline = _parse_cmdline(_read_bytes(os.path.join(base, "cmdline")))
    name = info["comm"] or "?"

    return RawProcess(
        pid=pid,
        ppid=info["ppid"],
        name=name,
        cmdline=cmdline,
        user=_username(uid),
        uid=uid,
        state=info["state"],
        utime_ticks=info["utime_ticks"],
        stime_ticks=info["stime_ticks"],
        cpu_ticks_total=info["cpu_ticks_total"],
        num_threads=info["num_threads"],
        nice=info["nice"],
        start_time_ticks=info["start_time_ticks"],
        rss_bytes=info["rss_bytes"],
        vms_bytes=info["vms_bytes"],
        tty_nr=info["tty_nr"],
    )


def read_all_processes(total_mem: int = 0) -> list[RawProcess]:
    procs: list[RawProcess] = []
    for pid in list_pids():
        p = read_process(pid, total_mem)
        if p is not None:
            procs.append(p)
    return procs


def read_process_io(pid: int) -> dict:
    """/proc/[pid]/io -> read/write bytes. Empty dict if unreadable."""
    raw = _read(os.path.join(PROC, str(pid), "io"))
    out: dict[str, int] = {}
    if not raw:
        return out
    for line in raw.splitlines():
        if ":" in line:
            key, _, val = line.partition(":")
            out[key.strip()] = _to_int(val)
    return out


def read_process_fd_count(pid: int) -> int:
    try:
        return len(os.listdir(os.path.join(PROC, str(pid), "fd")))
    except OSError:
        return -1


def read_process_cgroup(pid: int) -> str:
    raw = _read(os.path.join(PROC, str(pid), "cgroup")) or ""
    lines = [ln for ln in raw.splitlines() if ln.strip()]
    return lines[-1].split(":", 2)[-1] if lines else ""


# --------------------------------------------------------------------------
# CPU (system-wide)
# --------------------------------------------------------------------------

@dataclass
class CpuTimes:
    user: int = 0
    nice: int = 0
    system: int = 0
    idle: int = 0
    iowait: int = 0
    irq: int = 0
    softirq: int = 0
    steal: int = 0
    guest: int = 0
    guest_nice: int = 0

    @property
    def idle_all(self) -> int:
        return self.idle + self.iowait

    @property
    def total(self) -> int:
        # guest time is already included in user/nice; don't double count.
        return (
            self.user + self.nice + self.system + self.idle + self.iowait
            + self.irq + self.softirq + self.steal
        )

    @property
    def busy(self) -> int:
        return self.total - self.idle_all


def parse_cpu_times(line: str) -> CpuTimes:
    """Parse one `cpu...` line from /proc/stat."""
    fields = line.split()
    nums = [_to_int(x) for x in fields[1:]]

    def at(i: int) -> int:
        return nums[i] if i < len(nums) else 0

    return CpuTimes(
        user=at(0), nice=at(1), system=at(2), idle=at(3), iowait=at(4),
        irq=at(5), softirq=at(6), steal=at(7), guest=at(8), guest_nice=at(9),
    )


def read_cpu_times() -> tuple[CpuTimes, list[CpuTimes]]:
    """Return (aggregate, per-core) CpuTimes from /proc/stat."""
    raw = _read(os.path.join(PROC, "stat")) or ""
    total = CpuTimes()
    cores: list[CpuTimes] = []
    for line in raw.splitlines():
        if line.startswith("cpu "):
            total = parse_cpu_times(line)
        elif line.startswith("cpu") and len(line) > 3 and line[3].isdigit():
            cores.append(parse_cpu_times(line))
    cores.sort(key=lambda c: 0)  # keep file order (cpu0, cpu1, ...)
    return total, cores


def read_cpu_model() -> str:
    raw = _read(os.path.join(PROC, "cpuinfo")) or ""
    for line in raw.splitlines():
        if line.lower().startswith("model name"):
            return line.split(":", 1)[1].strip()
        if line.lower().startswith("hardware"):
            return line.split(":", 1)[1].strip()
    return "unknown"


def read_cpu_mhz() -> list[float]:
    raw = _read(os.path.join(PROC, "cpuinfo")) or ""
    out: list[float] = []
    for line in raw.splitlines():
        if line.lower().startswith("cpu mhz"):
            try:
                out.append(float(line.split(":", 1)[1].strip()))
            except (ValueError, IndexError):
                pass
    return out


def read_btime() -> int:
    raw = _read(os.path.join(PROC, "stat")) or ""
    for line in raw.splitlines():
        if line.startswith("btime"):
            return _to_int(line.split()[1])
    return 0


def read_uptime() -> float:
    raw = _read(os.path.join(PROC, "uptime")) or ""
    parts = raw.split()
    try:
        return float(parts[0])
    except (ValueError, IndexError):
        return 0.0


def read_loadavg() -> tuple[float, float, float]:
    raw = _read(os.path.join(PROC, "loadavg")) or ""
    parts = raw.split()
    try:
        return float(parts[0]), float(parts[1]), float(parts[2])
    except (ValueError, IndexError):
        return 0.0, 0.0, 0.0


# --------------------------------------------------------------------------
# memory
# --------------------------------------------------------------------------

def parse_meminfo(data: str) -> dict[str, int]:
    """Parse /proc/meminfo -> {key: kibibytes}."""
    out: dict[str, int] = {}
    for line in data.splitlines():
        if ":" not in line:
            continue
        key, _, rest = line.partition(":")
        num = rest.strip().split()
        out[key.strip()] = _to_int(num[0]) if num else 0
    return out


def read_meminfo() -> dict[str, int]:
    return parse_meminfo(_read(os.path.join(PROC, "meminfo")) or "")


# --------------------------------------------------------------------------
# disk
# --------------------------------------------------------------------------

@dataclass
class DiskRaw:
    name: str
    reads_completed: int = 0
    sectors_read: int = 0
    writes_completed: int = 0
    sectors_written: int = 0
    io_ms: int = 0
    ios_in_progress: int = 0
    read_bytes_total: int = 0
    write_bytes_total: int = 0


def parse_diskstats(data: str) -> list[DiskRaw]:
    out: list[DiskRaw] = []
    for line in data.splitlines():
        f = line.split()
        if len(f) < 14:
            continue
        name = f[2]
        if _skip_disk(name):
            continue
        reads_completed = _to_int(f[3])
        sectors_read = _to_int(f[5])
        writes_completed = _to_int(f[7])
        sectors_written = _to_int(f[9])
        io_ms = _to_int(f[12])
        ios_in_progress = _to_int(f[11])
        out.append(DiskRaw(
            name=name,
            reads_completed=reads_completed,
            sectors_read=sectors_read,
            writes_completed=writes_completed,
            sectors_written=sectors_written,
            io_ms=io_ms,
            ios_in_progress=ios_in_progress,
            read_bytes_total=sectors_read * SECTOR_BYTES,
            write_bytes_total=sectors_written * SECTOR_BYTES,
        ))
    return out


def _skip_disk(name: str) -> bool:
    if any(name.startswith(p) for p in DISK_SKIP_PREFIXES):
        return True
    return _is_partition(name)


def _is_partition(name: str) -> bool:
    """Heuristic: hide partitions so whole-disk I/O isn't double-counted."""
    # sd/vd/hd/xvd scsi-style partitions: sda1, vdb2, hdc3
    if re.match(r"^(sd|vd|hd|xvd|cciss)[a-z]+\d+$", name):
        return True
    # nvme0n1p1, nvme0n1p2
    if re.match(r"^nvme\d+n\d+p\d+$", name):
        return True
    # mmcblk0p1
    if re.match(r"^mmcblk\d+p\d+$", name):
        return True
    return False


def read_diskstats() -> list[DiskRaw]:
    return parse_diskstats(_read(os.path.join(PROC, "diskstats")) or "")


@dataclass
class MountInfo:
    device: str
    mountpoint: str
    fstype: str


def parse_mounts(data: str) -> list[MountInfo]:
    out: list[MountInfo] = []
    for line in data.splitlines():
        f = line.split()
        if len(f) < 3:
            continue
        device, mountpoint, fstype = f[0], _unescape_mount(f[1]), f[2]
        out.append(MountInfo(device=device, mountpoint=mountpoint, fstype=fstype))
    return out


def _unescape_mount(s: str) -> str:
    # procfs escapes space/tab/newline/backslash as octal.
    return (s.replace("\\040", " ").replace("\\011", "\t")
             .replace("\\012", "\n").replace("\\134", "\\"))


def read_mounts() -> list[MountInfo]:
    return parse_mounts(_read(os.path.join(PROC, "mounts")) or "")


@dataclass
class FsUsage:
    device: str
    mountpoint: str
    fstype: str
    total: int
    used: int
    free: int
    percent: float


def read_filesystems() -> list[FsUsage]:
    """Mounted, non-pseudo filesystems with usage. Deduplicates by device."""
    import shutil
    seen_dev: set[str] = set()
    seen_mnt: set[str] = set()
    out: list[FsUsage] = []
    for m in read_mounts():
        if m.fstype in PSEUDO_FS:
            continue
        if m.device in ("none", "") and m.fstype not in ("tmpfs",):
            continue
        if m.mountpoint.startswith(("/proc", "/sys", "/dev", "/run")):
            continue
        if m.device in seen_dev or m.mountpoint in seen_mnt:
            continue
        try:
            usage = shutil.disk_usage(m.mountpoint)
        except OSError:
            continue
        total = usage.total
        used = usage.used
        free = usage.free
        pct = (used / total * 100.0) if total > 0 else 0.0
        seen_dev.add(m.device)
        seen_mnt.add(m.mountpoint)
        out.append(FsUsage(m.device, m.mountpoint, m.fstype, total, used, free, pct))
    out.sort(key=lambda f: f.mountpoint)
    return out


# --------------------------------------------------------------------------
# network
# --------------------------------------------------------------------------

@dataclass
class NetRaw:
    name: str
    rx_bytes: int = 0
    rx_packets: int = 0
    rx_errs: int = 0
    rx_drop: int = 0
    tx_bytes: int = 0
    tx_packets: int = 0
    tx_errs: int = 0
    tx_drop: int = 0


def parse_net_dev(data: str) -> list[NetRaw]:
    out: list[NetRaw] = []
    for line in data.splitlines():
        if ":" not in line:
            continue
        name, _, rest = line.partition(":")
        name = name.strip()
        f = rest.split()
        if len(f) < 16:
            continue
        out.append(NetRaw(
            name=name,
            rx_bytes=_to_int(f[0]), rx_packets=_to_int(f[1]),
            rx_errs=_to_int(f[2]), rx_drop=_to_int(f[3]),
            tx_bytes=_to_int(f[8]), tx_packets=_to_int(f[9]),
            tx_errs=_to_int(f[10]), tx_drop=_to_int(f[11]),
        ))
    return out


def read_net_dev() -> list[NetRaw]:
    return parse_net_dev(_read(os.path.join(PROC, "net", "dev")) or "")


def read_net_iface_info(name: str) -> dict:
    """Best-effort interface info from sysfs."""
    base = f"/sys/class/net/{name}"
    info: dict[str, str] = {}
    for key, fname in (("state", "operstate"), ("mac", "address"),
                       ("speed", "speed"), ("mtu", "mtu"), ("duplex", "duplex")):
        val = _read(os.path.join(base, fname))
        if val is not None:
            info[key] = val.strip()
    return info


# --------------------------------------------------------------------------
# system info
# --------------------------------------------------------------------------

def read_os_release() -> dict[str, str]:
    out: dict[str, str] = {}
    raw = _read("/etc/os-release") or _read(os.path.join(PROC, "..", "etc", "os-release")) or ""
    for line in raw.splitlines():
        if "=" in line and not line.startswith("#"):
            k, _, v = line.partition("=")
            out[k.strip()] = v.strip().strip('"')
    return out


def read_hostname() -> str:
    raw = _read(os.path.join(PROC, "sys", "kernel", "hostname"))
    if raw and raw.strip():
        return raw.strip()
    try:
        return os.uname().nodename
    except OSError:
        return "unknown"


def read_kernel() -> str:
    try:
        return os.uname().release
    except OSError:
        raw = _read(os.path.join(PROC, "sys", "kernel", "osrelease")) or ""
        return raw.strip() or "unknown"


def read_arch() -> str:
    try:
        return os.uname().machine
    except OSError:
        return "unknown"
