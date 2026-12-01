"""Curses rendering. All drawing goes through `safe_add`, which clips and
swallows `curses.error`, so a small/resized terminal can't crash us.

Pure formatting helpers (human_bytes, sparkline, bar, ...) are at module level
and unit-tested. `render(stdscr, app)` draws the whole frame; `app` is duck
typed (no import of app.py) to keep this module standalone.
"""

from __future__ import annotations

import curses
from typing import Sequence

# ---- sparkline / bar glyphs ------------------------------------------------
SPARKS_UNICODE = "▁▂▃▄▅▆▇█"
SPARKS_ASCII = " .:-=+*#"
BAR_FULL = "█"
BAR_EMPTY = "░"
BAR_FULL_ASCII = "#"
BAR_EMPTY_ASCII = "."

TABS = (
    ("processes", "Processes"),
    ("cpu", "CPU"),
    ("memory", "Memory"),
    ("disk", "Disk"),
    ("network", "Network"),
    ("system", "System"),
)


# ---- safe drawing ----------------------------------------------------------

def safe_add(win, y: int, x: int, s: str, attr: int = 0, maxlen: int | None = None) -> None:
    try:
        h, w = win.getmaxyx()
        if y < 0 or y >= h or x < 0 or x >= w:
            return
        if maxlen is not None:
            s = s[:maxlen]
        avail = w - x - 1  # never touch bottom-right cell
        if avail <= 0:
            return
        if len(s) > avail:
            s = s[:avail]
        win.addnstr(y, x, s, len(s), attr)
    except curses.error:
        pass
    except Exception:
        pass


def clear_line(win, y: int, x: int = 0, attr: int = 0) -> None:
    try:
        h, w = win.getmaxyx()
        if 0 <= y < h:
            win.addnstr(y, x, " " * max(0, w - x - 1), max(0, w - x - 1), attr)
    except curses.error:
        pass


def draw_box(win, y: int, x: int, h: int, w: int, attr: int = 0, unicode: bool = True, title: str = "") -> None:
    if h < 2 or w < 2:
        return
    if unicode:
        tl, tr, bl, br, hz, vt = "┌", "┐", "└", "┘", "─", "│"
    else:
        tl = tr = bl = br = "+"
        hz = "-"; vt = "|"
    safe_add(win, y, x, tl + hz * (w - 2) + tr, attr)
    safe_add(win, y + h - 1, x, bl + hz * (w - 2) + br, attr)
    for i in range(1, h - 1):
        safe_add(win, y + i, x, vt, attr)
        safe_add(win, y + i, x + w - 1, vt, attr)
    if title:
        safe_add(win, y, x + 2, f" {title} ", attr)


# ---- pure formatting -------------------------------------------------------

def human_bytes(n: float) -> str:
    n = float(n)
    sign = "-" if n < 0 else ""
    n = abs(n)
    units = ["B", "K", "M", "G", "T", "P", "E"]
    i = 0
    while n >= 1024 and i < len(units) - 1:
        n /= 1024.0
        i += 1
    if i == 0:
        return f"{sign}{int(n)}{units[i]}"
    if n >= 100:
        return f"{sign}{n:.0f}{units[i]}"
    if n >= 10:
        return f"{sign}{n:.1f}{units[i]}"
    return f"{sign}{n:.2f}{units[i]}"


def human_rate(n: float) -> str:
    return human_bytes(n) + "/s"


def human_kib(kib: int) -> str:
    return human_bytes(kib * 1024)


def pct_str(v: float, width: int = 5) -> str:
    return f"{v:{width}.1f}"


def truncate(s: str, width: int) -> str:
    if width <= 0:
        return ""
    if len(s) <= width:
        return s
    if width <= 1:
        return s[:width]
    return s[:width - 1] + "…" if width > 1 else s[:width]


def truncate_ascii(s: str, width: int) -> str:
    if width <= 0:
        return ""
    if len(s) <= width:
        return s
    if width <= 1:
        return s[:width]
    return s[:width - 1] + "~"


def sparkline(values: Sequence[float], width: int, unicode: bool = True,
              vmin: float | None = None, vmax: float | None = None) -> str:
    """Render last `width` values as a block sparkline."""
    if width <= 0:
        return ""
    data = list(values)[-width:]
    if not data:
        return " " * width
    sparks = SPARKS_UNICODE if unicode else SPARKS_ASCII
    lo = vmin if vmin is not None else min(data)
    hi = vmax if vmax is not None else max(data)
    if hi <= lo:
        hi = lo + 1.0
    n = len(sparks) - 1
    chars = []
    for v in data:
        frac = (v - lo) / (hi - lo)
        frac = max(0.0, min(1.0, frac))
        chars.append(sparks[int(round(frac * n))])
    s = "".join(chars)
    # right-align: pad on the left so newest is at the right edge
    if len(s) < width:
        s = " " * (width - len(s)) + s
    return s


def bar(frac: float, width: int, unicode: bool = True) -> str:
    """Horizontal bar of `width`. frac clamped 0..1."""
    if width <= 0:
        return ""
    frac = max(0.0, min(1.0, frac))
    full = BAR_FULL if unicode else BAR_FULL_ASCII
    empty = BAR_EMPTY if unicode else BAR_EMPTY_ASCII
    n_full = int(round(frac * width))
    return full * n_full + empty * (width - n_full)


def level_attr(theme, curses_mod, pct: float, base_role: str = "cpu") -> int:
    """Color by load level: ok < warn < crit."""
    if pct >= 85:
        return theme.attr(curses_mod, "crit")
    if pct >= 60:
        return theme.attr(curses_mod, "warn")
    return theme.attr(curses_mod, base_role)


# ---- frame -----------------------------------------------------------------

def render(stdscr, app) -> None:
    try:
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        if h < 4 or w < 20:
            safe_add(stdscr, 0, 0, "terminal too small", 0)
            stdscr.refresh()
            return
        theme = app.theme
        cm = curses

        _draw_header(stdscr, app, w, theme, cm)
        _draw_tabs(stdscr, app, w, theme, cm)

        top = 2
        bottom = h - app.footer_height
        content_h = max(1, bottom - top)

        if app.tab == "processes":
            _draw_processes(stdscr, app, top, content_h, w, theme, cm)
        elif app.tab == "cpu":
            _draw_cpu(stdscr, app, top, content_h, w, theme, cm)
        elif app.tab == "memory":
            _draw_memory(stdscr, app, top, content_h, w, theme, cm)
        elif app.tab == "disk":
            _draw_disk(stdscr, app, top, content_h, w, theme, cm)
        elif app.tab == "network":
            _draw_network(stdscr, app, top, content_h, w, theme, cm)
        elif app.tab == "system":
            _draw_system(stdscr, app, top, content_h, w, theme, cm)

        _draw_footer(stdscr, app, h, w, theme, cm)

        if app.popup is not None:
            _draw_popup(stdscr, app, h, w, theme, cm)
        if app.mode != "none":
            _draw_modal(stdscr, app, h, w, theme, cm)
        if app.show_help:
            _draw_help(stdscr, app, h, w, theme, cm)

        stdscr.refresh()
    except curses.error:
        pass


def _draw_header(stdscr, app, w, theme, cm) -> None:
    snap = app.snapshot
    cpu = snap.cpu.total_percent if snap else 0.0
    mem = snap.mem.used_percent if snap else 0.0
    nproc = snap.process_count if snap else 0
    uptime = snap.system.uptime_human if snap else "0:00"
    host = snap.system.hostname if snap else "?"
    attr = theme.attr(cm, "header", cm.A_BOLD)
    clear_line(stdscr, 0, 0, attr)
    left = f" ytop {app.version}  {host}"
    mid = f"CPU {cpu:4.1f}%  MEM {mem:4.1f}%"
    right = f"procs {nproc}  up {uptime} "
    # layout: left ... mid ... right
    safe_add(stdscr, 0, 0, left, attr, w - 1)
    safe_add(stdscr, 0, max(len(left) + 1, (w - len(mid)) // 2), mid, attr)
    safe_add(stdscr, 0, max(0, w - len(right) - 1), right, attr)
    # refresh indicator
    state = "PAUSED" if app.paused else f"{app.refresh_ms}ms"
    safe_add(stdscr, 0, max(0, w - len(right) - len(state) - 2), f"[{state}] ", theme.attr(cm, "header"))


def _draw_tabs(stdscr, app, w, theme, cm) -> None:
    clear_line(stdscr, 1, 0, theme.attr(cm, "tab"))
    x = 1
    for i, (key, label) in enumerate(TABS, start=1):
        active = app.tab == key
        a = theme.attr(cm, "tab_active" if active else "tab", cm.A_BOLD if active else 0)
        txt = f" {i} {label} "
        safe_add(stdscr, 1, x, txt, a)
        x += len(txt) + 1
    if app.popup is not None:
        safe_add(stdscr, 1, max(0, w - 12), " [POPUP] ", theme.attr(cm, "accent", cm.A_BOLD))


def _draw_footer(stdscr, app, h, w, theme, cm) -> None:
    attr = theme.attr(cm, "footer")
    y = h - 1
    clear_line(stdscr, y, 0, attr)
    msg = app.status or _default_hints(app)
    safe_add(stdscr, y, 0, " " + msg, attr, w - 1)
    if app.footer_height >= 2:
        clear_line(stdscr, h - 2, 0, attr)
        safe_add(stdscr, h - 2, 0, " " + _default_hints(app), attr, w - 1)


def _default_hints(app) -> str:
    base = "q quit  ? help  h/l tabs  move up/down j  / filter  s sort  i invert"
    if app.tab == "processes":
        base += "  x term  K kill  k signal  t tree  enter detail"
    base += "  P popup  r refresh  space pause"
    return base


# ---- processes -------------------------------------------------------------

def _draw_processes(stdscr, app, top, height, w, theme, cm) -> None:
    procs = app.visible_processes()
    total = len(procs)
    # columns
    uni = app.unicode
    # build column layout
    # PID USER STATE CPU% MEM% RSS NAME/CMD
    fixed = 7 + 1 + 10 + 1 + 1 + 1 + 6 + 1 + 6 + 1 + 9 + 1  # pid user state cpu mem rss +spaces
    cmd_w = max(8, w - fixed - 1)
    header = (
        f"{'PID':>7} {'USER':<10.10} {'S'} {'CPU%':>6} {'MEM%':>6} "
        f"{'RSS':>9} CMD"
    )
    safe_add(stdscr, top, 0, header.ljust(w - 1), theme.attr(cm, "header", cm.A_BOLD), w - 1)

    list_top = top + 1
    list_h = max(1, height - 1)
    app.list_height = list_h

    # keep selection in view
    if app.selected < app.scroll:
        app.scroll = app.selected
    if app.selected >= app.scroll + list_h:
        app.scroll = app.selected - list_h + 1
    app.scroll = max(0, min(app.scroll, max(0, total - list_h)))

    if total == 0:
        safe_add(stdscr, list_top, 0, "  (no matching processes)", theme.attr(cm, "dim"))
        return

    # tree indentation
    indents = app.tree_indent_map() if app.tree else {}

    visible = procs[app.scroll:app.scroll + list_h]
    for row, p in enumerate(visible):
        idx = app.scroll + row
        y = list_top + row
        selected = idx == app.selected
        sel_attr = theme.attr(cm, "selected", cm.A_BOLD) if selected else 0

        cpu_attr = level_attr(theme, cm, min(p.cpu_percent, 100), "cpu") if not selected else sel_attr
        mem_attr = level_attr(theme, cm, min(p.mem_percent, 100), "mem") if not selected else sel_attr

        # build command with tree prefix
        cmd = p.cmdline_display
        if app.tree:
            prefix = indents.get(p.pid, "")
            cmd = prefix + p.name + (" " + _args_only(p) if _args_only(p) else "")
        cmd = truncate_ascii(cmd, cmd_w) if not uni else truncate(cmd, cmd_w)

        base = sel_attr if selected else theme.attr(cm, "text")
        # clear row
        clear_line(stdscr, y, 0, sel_attr if selected else 0)

        safe_add(stdscr, y, 0, f"{p.pid:>7}", base)
        safe_add(stdscr, y, 8, f"{truncate_ascii(p.user, 10):<10.10}", base)
        safe_add(stdscr, y, 19, _state_char(p.state), _state_attr(theme, cm, p.state, selected, sel_attr))
        safe_add(stdscr, y, 21, f"{min(p.cpu_percent, 999.9):>6.1f}", cpu_attr if not selected else sel_attr)
        safe_add(stdscr, y, 28, f"{p.mem_percent:>6.1f}", mem_attr if not selected else sel_attr)
        safe_add(stdscr, y, 35, f"{human_bytes(p.rss_bytes):>9}", base)
        safe_add(stdscr, y, 45, cmd, base, cmd_w)

    # scrollbar hint
    if total > list_h:
        safe_add(stdscr, list_top, w - 1, " ", 0)


def _args_only(p) -> str:
    if not p.cmdline:
        return ""
    parts = p.cmdline.split(" ", 1)
    return parts[1] if len(parts) > 1 else ""


def _state_char(state: str) -> str:
    return state or "?"


def _state_attr(theme, cm, state, selected, sel_attr):
    if selected:
        return sel_attr
    if state == "R":
        return theme.attr(cm, "ok", cm.A_BOLD)
    if state == "Z":
        return theme.attr(cm, "crit", cm.A_BOLD)
    if state == "D":
        return theme.attr(cm, "warn")
    if state in ("T", "t"):
        return theme.attr(cm, "warn")
    return theme.attr(cm, "dim")


# ---- CPU -------------------------------------------------------------------

def _draw_cpu(stdscr, app, top, height, w, theme, cm) -> None:
    snap = app.snapshot
    y = top
    uni = app.unicode
    if not snap:
        return
    cpu = snap.cpu
    # total
    total_bar_w = max(10, w - 24)
    safe_add(stdscr, y, 0, "Total ", theme.attr(cm, "title", cm.A_BOLD))
    safe_add(stdscr, y, 6, bar(cpu.total_percent / 100.0, total_bar_w, uni), level_attr(theme, cm, cpu.total_percent, "cpu"))
    safe_add(stdscr, y, 6 + total_bar_w + 1, f"{cpu.total_percent:5.1f}%", theme.attr(cm, "text"))
    y += 1
    hist = app.history.get("cpu_total", [])
    safe_add(stdscr, y, 0, "hist ", theme.attr(cm, "dim"))
    safe_add(stdscr, y, 6, sparkline(hist, total_bar_w, uni, vmin=0, vmax=100), level_attr(theme, cm, cpu.total_percent, "cpu"))
    y += 2

    # per-core grid
    n = len(cpu.per_core)
    if n:
        safe_add(stdscr, y, 0, f"Cores ({n})  {cpu.model}", theme.attr(cm, "title", cm.A_BOLD))
        y += 1
        label_w = 6
        bar_w = max(4, (w // max(1, _cols_for(n, w))) - label_w - 7)
        cols = _cols_for(n, w)
        col_w = w // cols
        for i, usage in enumerate(cpu.per_core):
            col = i % cols
            row = i // cols
            cx = col * col_w
            cy = y + row
            mhz = cpu.mhz[i] if i < len(cpu.mhz) else None
            mhz_s = f"{mhz:.0f}MHz" if mhz else ""
            safe_add(stdscr, cy, cx, f"cpu{i:<2}", theme.attr(cm, "dim"))
            safe_add(stdscr, cy, cx + label_w, bar(usage / 100.0, bar_w, uni), level_attr(theme, cm, usage, "cpu"))
            safe_add(stdscr, cy, cx + label_w + bar_w + 1, f"{usage:4.0f}%", theme.attr(cm, "text"))
            if cx + label_w + bar_w + 6 + len(mhz_s) < cx + col_w:
                safe_add(stdscr, cy, cx + label_w + bar_w + 6, mhz_s, theme.attr(cm, "dim"))
        y += (n + cols - 1) // cols + 1

    # load average
    safe_add(stdscr, y, 0,
             f"Load avg: {cpu.load1:.2f} {cpu.load5:.2f} {cpu.load15:.2f}   "
             f"CPUs: {cpu.core_count}   procs: {snap.process_count}  threads: {snap.thread_count}",
             theme.attr(cm, "text"))


def _cols_for(n: int, w: int) -> int:
    if w >= 160:
        cols = 4
    elif w >= 100:
        cols = 3
    elif w >= 60:
        cols = 2
    else:
        cols = 1
    return max(1, min(cols, n))


# ---- memory ----------------------------------------------------------------

def _draw_memory(stdscr, app, top, height, w, theme, cm) -> None:
    snap = app.snapshot
    if not snap:
        return
    m = snap.mem
    uni = app.unicode
    y = top
    bw = max(10, w - 24)

    def line(label, frac, pct, used, total, role, hist_key=None):
        nonlocal y
        safe_add(stdscr, y, 0, f"{label:<6}", theme.attr(cm, "title", cm.A_BOLD))
        safe_add(stdscr, y, 6, bar(frac, bw, uni), theme.attr(cm, role))
        safe_add(stdscr, y, 6 + bw + 1, f"{pct:5.1f}%", theme.attr(cm, "text"))
        safe_add(stdscr, y, 6 + bw + 8, f"{human_bytes(used)} / {human_bytes(total)}", theme.attr(cm, "dim"))
        y += 1

    line("RAM", m.used_percent / 100.0, m.used_percent, m.used, m.total, "mem")
    hist = app.history.get("mem", [])
    safe_add(stdscr, y, 6, sparkline(hist, bw, uni, vmin=0, vmax=100), theme.attr(cm, "mem"))
    y += 1
    if m.swap_total > 0:
        line("Swap", m.swap_percent / 100.0, m.swap_percent, m.swap_used, m.swap_total, "disk")
    else:
        safe_add(stdscr, y, 0, "Swap   (none)", theme.attr(cm, "dim"))
        y += 1
    y += 1
    # breakdown
    safe_add(stdscr, y, 0, "Breakdown:", theme.attr(cm, "title", cm.A_BOLD)); y += 1
    rows = [
        ("Used", human_bytes(m.used)),
        ("Available", human_bytes(m.available)),
        ("Free", human_bytes(m.free)),
        ("Buffers", human_bytes(m.buffers)),
        ("Cached", human_bytes(m.cached)),
        ("Shared", human_bytes(m.shared)),
        ("Total", human_bytes(m.total)),
    ]
    for k, v in rows:
        safe_add(stdscr, y, 2, f"{k:<12} {v}", theme.attr(cm, "text")); y += 1


# ---- disk ------------------------------------------------------------------

def _draw_disk(stdscr, app, top, height, w, theme, cm) -> None:
    snap = app.snapshot
    if not snap:
        return
    uni = app.unicode
    y = top
    # I/O table
    hdr = f"{'DEV':<12} {'READ/s':>10} {'WRITE/s':>10} {'R-IOPS':>8} {'W-IOPS':>8} {'TOT-R':>10} {'TOT-W':>10} {'Q':>4}"
    safe_add(stdscr, y, 0, hdr.ljust(w - 1), theme.attr(cm, "header", cm.A_BOLD), w - 1); y += 1
    for d in snap.disks:
        safe_add(stdscr, y, 0, f"{d.name:<12.12}", theme.attr(cm, "text"))
        safe_add(stdscr, y, 13, f"{human_rate(d.read_rate):>10}", theme.attr(cm, "disk"))
        safe_add(stdscr, y, 24, f"{human_rate(d.write_rate):>10}", theme.attr(cm, "disk"))
        safe_add(stdscr, y, 35, f"{d.reads_per_sec:>8.1f}", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 44, f"{d.writes_per_sec:>8.1f}", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 53, f"{human_bytes(d.read_bytes_total):>10}", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 64, f"{human_bytes(d.write_bytes_total):>10}", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 75, f"{d.ios_in_progress:>4}", theme.attr(cm, "dim"))
        y += 1
        if y >= top + height - 2:
            break
    # history sparkline for first disk
    hist = app.history.get("disk", [])
    if hist:
        safe_add(stdscr, y, 0, "io hist ", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 8, sparkline(hist, max(4, w - 10), uni), theme.attr(cm, "disk"))
        y += 1
    y += 1
    # filesystems
    safe_add(stdscr, y, 0, "Filesystems:", theme.attr(cm, "title", cm.A_BOLD)); y += 1
    fshdr = f"{'MOUNT':<20} {'TYPE':<8} {'SIZE':>10} {'USED':>10} {'AVAIL':>10} {'USE%':>6}  USAGE"
    safe_add(stdscr, y, 0, fshdr.ljust(w - 1), theme.attr(cm, "header"), w - 1); y += 1
    for fs in snap.filesystems:
        if y >= top + height:
            break
        bw = max(4, w - 66)
        safe_add(stdscr, y, 0, f"{truncate_ascii(fs.mountpoint, 20):<20}", theme.attr(cm, "text"))
        safe_add(stdscr, y, 21, f"{fs.fstype:<8.8}", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 30, f"{human_bytes(fs.total):>10}", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 41, f"{human_bytes(fs.used):>10}", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 52, f"{human_bytes(fs.free):>10}", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 63, f"{fs.percent:5.1f}%", level_attr(theme, cm, fs.percent, "disk"))
        safe_add(stdscr, y, 70, bar(fs.percent / 100.0, bw, uni), level_attr(theme, cm, fs.percent, "disk"))
        y += 1


# ---- network ---------------------------------------------------------------

def _draw_network(stdscr, app, top, height, w, theme, cm) -> None:
    snap = app.snapshot
    if not snap:
        return
    uni = app.unicode
    y = top
    hdr = f"{'IFACE':<12} {'DOWN/s':>11} {'UP/s':>11} {'TOT-DOWN':>11} {'TOT-UP':>11} {'RX-ERR':>7} {'TX-ERR':>7} {'STATE':<8}"
    safe_add(stdscr, y, 0, hdr.ljust(w - 1), theme.attr(cm, "header", cm.A_BOLD), w - 1); y += 1
    for n in snap.nets:
        safe_add(stdscr, y, 0, f"{n.name:<12.12}", theme.attr(cm, "text"))
        safe_add(stdscr, y, 13, f"{human_rate(n.rx_rate):>11}", theme.attr(cm, "net"))
        safe_add(stdscr, y, 25, f"{human_rate(n.tx_rate):>11}", theme.attr(cm, "net"))
        safe_add(stdscr, y, 37, f"{human_bytes(n.rx_total):>11}", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 49, f"{human_bytes(n.tx_total):>11}", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 61, f"{n.rx_errs:>7}", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 69, f"{n.tx_errs:>7}", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 77, f"{n.state:<8.8}", theme.attr(cm, "dim"))
        y += 1
        if y >= top + height - 2:
            break
    hist = app.history.get("net", [])
    if hist:
        safe_add(stdscr, y, 0, "rx hist ", theme.attr(cm, "dim"))
        safe_add(stdscr, y, 8, sparkline(hist, max(4, w - 10), uni), theme.attr(cm, "net"))


# ---- system ----------------------------------------------------------------

def _draw_system(stdscr, app, top, height, w, theme, cm) -> None:
    snap = app.snapshot
    if not snap:
        return
    s = snap.system
    m = snap.mem
    rows = [
        ("Hostname", s.hostname),
        ("OS", s.os_name),
        ("Kernel", s.kernel),
        ("Arch", s.arch),
        ("Uptime", s.uptime_human),
        ("Boot time", str(s.boot_time)),
        ("Load avg", f"{snap.cpu.load1:.2f} {snap.cpu.load5:.2f} {snap.cpu.load15:.2f}"),
        ("CPU model", s.cpu_model),
        ("CPU count", str(s.cpu_count)),
        ("Total RAM", human_bytes(m.total)),
        ("Used RAM", f"{human_bytes(m.used)} ({m.used_percent:.1f}%)"),
        ("Available", human_bytes(m.available)),
        ("Swap", f"{human_bytes(m.swap_used)} / {human_bytes(m.swap_total)}"),
        ("Processes", str(snap.process_count)),
        ("Threads", str(snap.thread_count)),
        ("Users", str(s.user_count)),
        ("ytop PID", str(_self_pid())),
        ("Refresh", f"{app.refresh_ms} ms"),
        ("Theme", app.theme.name),
    ]
    y = top
    safe_add(stdscr, y, 0, "System Information", theme.attr(cm, "title", cm.A_BOLD)); y += 2
    for k, v in rows:
        if y >= top + height:
            break
        safe_add(stdscr, y, 2, f"{k:<12}", theme.attr(cm, "accent", cm.A_BOLD))
        safe_add(stdscr, y, 15, str(v), theme.attr(cm, "text"))
        y += 1


def _self_pid() -> int:
    import os
    return os.getpid()


# ---- popup / modal / help --------------------------------------------------

def _draw_popup(stdscr, app, h, w, theme, cm) -> None:
    pop = app.popup
    ph = max(6, min(h - 4, int(h * 0.7)))
    pw = max(20, min(w - 4, int(w * 0.8)))
    py = (h - ph) // 2
    px = (w - pw) // 2
    attr = theme.attr(cm, "popup")
    # clear region
    for i in range(ph):
        clear_line(stdscr, py + i, px, attr)
        safe_add(stdscr, py + i, px, " " * (pw - 1), attr)
    draw_box(stdscr, py, px, ph, pw, theme.attr(cm, "border", cm.A_BOLD), app.unicode, title=pop.get("title", "popup"))
    lines = pop.get("lines", [])
    body_h = ph - 2
    scroll = pop.get("scroll", 0)
    for i, ln in enumerate(lines[scroll:scroll + body_h]):
        safe_add(stdscr, py + 1 + i, px + 1, truncate_ascii(ln, pw - 2), attr, pw - 2)
    safe_add(stdscr, py + ph - 1, px + 2, " esc/q close  j/k scroll ", attr)


def _draw_modal(stdscr, app, h, w, theme, cm) -> None:
    y = h - 1
    attr = theme.attr(cm, "footer", cm.A_BOLD)
    clear_line(stdscr, y, 0, attr)
    prompt = app.modal_prompt + app.input_buffer
    safe_add(stdscr, y, 0, " " + prompt, attr, w - 1)
    safe_add(stdscr, y, min(len(prompt) + 1, w - 2), " ", attr)


def _draw_help(stdscr, app, h, w, theme, cm) -> None:
    lines = HELP_TEXT.splitlines()
    ph = min(h - 2, len(lines) + 2)
    pw = min(w - 2, max(len(ln) for ln in lines) + 4)
    py = (h - ph) // 2
    px = (w - pw) // 2
    attr = theme.attr(cm, "popup")
    for i in range(ph):
        clear_line(stdscr, py + i, px, attr)
        safe_add(stdscr, py + i, px, " " * (pw - 1), attr)
    draw_box(stdscr, py, px, ph, pw, theme.attr(cm, "border", cm.A_BOLD), app.unicode, title="help")
    for i, ln in enumerate(lines[:ph - 2]):
        safe_add(stdscr, py + 1 + i, px + 1, truncate_ascii(ln, pw - 2), attr, pw - 2)


HELP_TEXT = """\
ytop — terminal task manager

Tabs            1-6 / h l / left right / tab shift-tab
  1 Processes   live process table
  2 CPU         per-core + total graphs, load
  3 Memory      RAM + swap + breakdown
  4 Disk        per-device I/O + filesystems
  5 Network     per-interface up/down
  6 System      host, kernel, uptime, load

Move            up/down j   g/G home/end   pgup/pgdn   (mouse wheel)
Sort            s cycle  S reverse-cycle  i invert  c CPU  m MEM  p PID  n name
Filter          / or f   (type to filter, enter apply, esc clear)   C-u clear
Tree            t   process tree view
Kill            x SIGTERM   K SIGKILL   k custom signal   (asks to confirm)
Renice          R   set niceness (lower = higher priority; root for negative)
Detail          enter / d   per-process popup
Popup           P   overlay running processes   esc/q close
Other           r refresh   space pause   ? help   q quit   C-c quit

Config          ~/.config/ytop/config.toml   (see examples/config.toml)
Theme           config theme = "default|mono|gruvbox|nord"
"""
