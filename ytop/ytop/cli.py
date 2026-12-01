"""CLI entry point. `ytop` with no args runs the curses TUI in your terminal.

`--once` prints a single snapshot (no curses) -> perfect for debugging data
collection, scripting, and `timeout 1 ytop --once`. `--once-json` for machines.
"""

from __future__ import annotations

import argparse
import json
import locale
import os
import sys

from . import __app_name__, __version__
from .config import TABS, Config, default_config_path, load_config
from .model import format_duration
from .render import human_bytes, human_rate
from .sampler import Sampler
from .theme import theme_names

EPILOG = """\
KEYS (in TUI):
  1-6/h/l/arrows/tab   switch tabs      up/down/j     g/G home/end   pgup/pgdn
  s/S sort   i invert   c CPU m MEM p PID n name      / or f filter   t tree
  x SIGTERM  K SIGKILL  k custom signal   R renice     enter/d detail
  P popup overlay   r refresh   space pause   ? help   q quit

CONFIG: ~/.config/ytop/config.toml   (see examples/config.toml)
THEMES: @THEMES@

EXAMPLES:
  ytop                       # run TUI
  ytop --refresh 500         # 0.5s refresh
  ytop --tab cpu --theme nord
  ytop --once                # one snapshot, no TUI
  ytop --once-json           # machine-readable snapshot
  ytop --list-themes
"""


def _epilog() -> str:
    themes = ", ".join(theme_names())
    # argparse applies %-formatting to help/epilog; escape literal '%'.
    return EPILOG.replace("@THEMES@", themes).replace("%", "%%")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=__app_name__,
        description="ytop — btop-inspired terminal task manager with tabs + popup. Runs in any terminal.",
        epilog=_epilog(),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--refresh", type=int, metavar="MS", help="refresh interval in ms (default 1000)")
    p.add_argument("--tab", choices=TABS, help="initial tab / focused portion")
    p.add_argument("--layout", choices=["dashboard", "focused"], default="dashboard",
                   help="single-frame dashboard (default) vs full-screen focused tab")
    p.add_argument("--sort", dest="sort_key", help="initial sort key (cpu,mem,pid,name,...)")
    p.add_argument("--filter", dest="filter", help="initial process filter")
    p.add_argument("--theme", choices=theme_names(), help="color theme")
    p.add_argument("--config", metavar="PATH", help=f"config file (default {default_config_path()})")
    p.add_argument("--no-mouse", action="store_true", help="disable mouse support")
    p.add_argument("--no-color", action="store_true", help="disable color")
    p.add_argument("--no-unicode", action="store_true", help="ASCII-only glyphs")
    p.add_argument("--no-kernel-threads", action="store_true", help="hide kernel threads")
    p.add_argument("--tree", action="store_true", help="start in process-tree view")
    p.add_argument("--list-themes", action="store_true", help="list themes and exit")
    p.add_argument("--once", action="store_true", help="print one snapshot (no TUI) and exit")
    p.add_argument("--once-json", action="store_true", help="print one snapshot as JSON and exit")
    p.add_argument("--settle", type=float, default=0.2, metavar="SEC",
                   help="delay before --once sample so CPU%%/rates are real (default 0.2)")
    return p


def main(argv: list[str] | None = None) -> int:
    # UTF-8 locale so ncursesw renders wide glyphs; harmless if it fails.
    try:
        locale.setlocale(locale.LC_ALL, "")
    except locale.Error:
        pass

    args = build_parser().parse_args(argv)

    if args.list_themes:
        print("\n".join(theme_names()))
        return 0

    cfg = load_config(args.config)
    _apply_cli(cfg, args)

    if args.once or args.once_json:
        return _run_once(cfg, args, json_out=args.once_json)

    # --- curses TUI ---
    if not sys.stdout.isatty() and not os.environ.get("YTOP_FORCE"):
        print("ytop: not a terminal. Use `ytop --once` for a non-interactive snapshot, "
              "or set YTOP_FORCE=1 to try anyway.", file=sys.stderr)
        return 1

    try:
        import curses
    except Exception as e:  # pragma: no cover
        print(f"ytop: curses unavailable: {e}", file=sys.stderr)
        return 1

    from .app import App
    app = App(cfg, version=__version__, color=cfg.color and not args.no_color)
    app.unicode = cfg.unicode and not args.no_unicode
    app.mouse = cfg.mouse and not args.no_mouse
    app.layout = args.layout

    def _curses_main(stdscr):
        app.run(stdscr)

    try:
        curses.wrapper(_curses_main)
    except KeyboardInterrupt:
        pass
    except curses.error as e:
        # e.g. terminal too small / not a real tty
        print(f"ytop: terminal error: {e}", file=sys.stderr)
        print("hint: run inside a terminal, or use `ytop --once`.", file=sys.stderr)
        return 1
    return 0


def _apply_cli(cfg: Config, args) -> None:
    if args.refresh is not None:
        cfg.refresh_ms = args.refresh
    if args.tab:
        cfg.tab = args.tab
    if args.sort_key:
        cfg.sort_key = args.sort_key
    if args.filter is not None:
        cfg.filter = args.filter
    if args.theme:
        cfg.theme = args.theme
    if args.no_mouse:
        cfg.mouse = False
    if args.no_color:
        cfg.color = False
    if args.no_unicode:
        cfg.unicode = False
    if args.no_kernel_threads:
        cfg.show_kernel_threads = False
    if args.tree:
        cfg.tree = True


def _run_once(cfg: Config, args, json_out: bool) -> int:
    sampler = Sampler()
    sampler.snapshot()                 # prime prev-sample
    if args.settle and args.settle > 0:
        import time
        time.sleep(args.settle)        # let deltas accumulate -> real CPU%/rates
    snap = sampler.snapshot()
    if json_out:
        print(json.dumps(_snapshot_to_dict(snap, cfg), indent=2))
    else:
        print(_snapshot_text(snap, cfg))
    return 0


def _snapshot_text(snap, cfg: Config) -> str:
    lines = []
    s = snap.system
    lines.append(f"ytop snapshot  {s.hostname}  {s.os_name}  kernel {s.kernel} {s.arch}")
    lines.append(f"uptime {format_duration(s.uptime_seconds)}   load {snap.cpu.load1:.2f} "
                 f"{snap.cpu.load5:.2f} {snap.cpu.load15:.2f}   CPUs {snap.cpu.core_count}")
    lines.append(f"CPU total {snap.cpu.total_percent:.1f}%   per-core "
                 + " ".join(f"{c:.0f}" for c in snap.cpu.per_core))
    m = snap.mem
    lines.append(f"MEM {human_bytes(m.used)}/{human_bytes(m.total)} ({m.used_percent:.1f}%)  "
                 f"avail {human_bytes(m.available)}  swap {human_bytes(m.swap_used)}/{human_bytes(m.swap_total)}")
    lines.append(f"processes {snap.process_count}  threads {snap.thread_count}")
    lines.append("")
    lines.append("DISKS:")
    for d in snap.disks:
        lines.append(f"  {d.name:<12} read {human_rate(d.read_rate):>10}  write {human_rate(d.write_rate):>10}  "
                     f"totR {human_bytes(d.read_bytes_total):>9} totW {human_bytes(d.write_bytes_total):>9}")
    lines.append("NET:")
    for n in snap.nets:
        lines.append(f"  {n.name:<12} down {human_rate(n.rx_rate):>11}  up {human_rate(n.tx_rate):>11}  "
                     f"totD {human_bytes(n.rx_total):>9} totU {human_bytes(n.tx_total):>9}")
    lines.append("")
    sort_key = cfg.sort_key
    procs = sorted(snap.processes, key=lambda p: _sort_val(p, sort_key), reverse=cfg.sort_reverse)
    lines.append(f"TOP PROCESSES (sort={sort_key}):")
    lines.append(f"  {'PID':>7} {'USER':<10} {'S':1} {'CPU%':>6} {'MEM%':>6} {'RSS':>9}  CMD")
    for p in procs[:20]:
        lines.append(f"  {p.pid:>7} {p.user[:10]:<10} {p.state:1} {min(p.cpu_percent,999.9):>6.1f} "
                     f"{p.mem_percent:>6.1f} {human_bytes(p.rss_bytes):>9}  {p.cmdline_display[:60]}")
    return "\n".join(lines)


def _sort_val(p, key):
    return {
        "cpu": p.cpu_percent, "mem": p.mem_percent, "pid": p.pid,
        "name": p.name.lower(), "user": p.user.lower(), "state": p.state,
        "ppid": p.ppid, "threads": p.num_threads, "command": p.cmdline_display.lower(),
        "io": p.io_read_rate + p.io_write_rate,
    }.get(key, p.cpu_percent)


def _snapshot_to_dict(snap, cfg: Config) -> dict:
    s = snap.system
    return {
        "timestamp": snap.timestamp,
        "system": {
            "hostname": s.hostname, "os": s.os_name, "kernel": s.kernel,
            "arch": s.arch, "uptime_seconds": s.uptime_seconds,
            "uptime_human": s.uptime_human, "boot_time": s.boot_time,
            "cpu_model": s.cpu_model, "cpu_count": s.cpu_count,
            "total_mem": s.total_mem, "user_count": s.user_count,
        },
        "cpu": {
            "total_percent": snap.cpu.total_percent, "per_core": snap.cpu.per_core,
            "model": snap.cpu.model, "core_count": snap.cpu.core_count, "mhz": snap.cpu.mhz,
            "load1": snap.cpu.load1, "load5": snap.cpu.load5, "load15": snap.cpu.load15,
        },
        "mem": {
            "total": snap.mem.total, "used": snap.mem.used, "free": snap.mem.free,
            "available": snap.mem.available, "buffers": snap.mem.buffers,
            "cached": snap.mem.cached, "shared": snap.mem.shared,
            "swap_total": snap.mem.swap_total, "swap_used": snap.mem.swap_used,
            "swap_free": snap.mem.swap_free, "used_percent": snap.mem.used_percent,
        },
        "process_count": snap.process_count,
        "thread_count": snap.thread_count,
        "processes": [_proc_to_dict(p) for p in snap.processes],
        "disks": [vars(d) for d in snap.disks],
        "nets": [vars(n) for n in snap.nets],
        "filesystems": [vars(f) for f in snap.filesystems],
    }


def _proc_to_dict(p) -> dict:
    return {
        "pid": p.pid, "ppid": p.ppid, "name": p.name, "cmdline": p.cmdline,
        "user": p.user, "state": p.state, "state_name": p.state_name,
        "cpu_percent": p.cpu_percent, "mem_percent": p.mem_percent,
        "rss_bytes": p.rss_bytes, "vms_bytes": p.vms_bytes,
        "num_threads": p.num_threads, "nice": p.nice,
        "read_bytes": p.read_bytes, "write_bytes": p.write_bytes,
        "io_read_rate": p.io_read_rate, "io_write_rate": p.io_write_rate,
    }


if __name__ == "__main__":
    raise SystemExit(main())
