"""Clean, minimal, colored curses renderer with progressive disclosure.

Resting tab views show only what's *necessary*; interacting opens a boxed
popup with full necessary info. Everything is clipped; nothing raises; colors
come from `Theme` (never monotone). Pure formatting helpers are tested.
"""

from __future__ import annotations

import curses
from typing import Sequence

from .widgets import (
    bar, block_graph, braille_graph, clear_line, draw_box, fill_rect, meter,
    safe_add, scrollbar, sparkline,
)

__all__ = [
    "render", "safe_add", "clear_line", "draw_box", "bar", "sparkline",
    "block_graph", "braille_graph", "meter", "scrollbar",
    "human_bytes", "human_rate", "human_kib", "pct_str", "truncate",
    "truncate_ascii", "level_attr", "TABS", "HELP_TEXT",
    # back-compat re-exports
    "SPARKS_UNICODE", "SPARKS_ASCII", "BAR_FULL", "BAR_EMPTY",
]

# re-export glyph constants used by tests / callers
from .widgets import (  # noqa: E402
    BAR_EMPTY, BAR_EMPTY_ASCII, BAR_FULL, BAR_FULL_ASCII,
    SPARKS_ASCII, SPARKS_UNICODE,
)

TABS = (
    ("processes", "Processes"),
    ("cpu", "CPU"),
    ("memory", "Memory"),
    ("disk", "Disk"),
    ("network", "Network"),
    ("system", "System"),
)


# ---- pure formatting -------------------------------------------------------

def human_bytes(n: float) -> str:
    n = float(n); sign = "-" if n < 0 else ""; n = abs(n)
    units = ["B", "K", "M", "G", "T", "P", "E"]; i = 0
    while n >= 1024 and i < len(units) - 1:
        n /= 1024.0; i += 1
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
    return s[:width - 1] + "…"


def truncate_ascii(s: str, width: int) -> str:
    if width <= 0:
        return ""
    if len(s) <= width:
        return s
    if width <= 1:
        return s[:width]
    return s[:width - 1] + "~"


def level_attr(theme, curses_mod, pct: float, base_role: str = "cpu") -> int:
    if pct >= 85:
        return theme.attr(curses_mod, "crit", curses_mod.A_BOLD)
    if pct >= 60:
        return theme.attr(curses_mod, "warn")
    return theme.attr(curses_mod, base_role)


# ---- frame -----------------------------------------------------------------

def render(stdscr, app) -> None:
    try:
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        if h < 5 or w < 24:
            safe_add(stdscr, 0, 0, "terminal too small", 0)
            stdscr.refresh(); return
        theme = app.theme; cm = curses

        _draw_header(stdscr, app, w, theme, cm)
        _draw_tabs(stdscr, app, w, theme, cm)

        top = 2
        bottom = h - app.footer_height
        content_h = max(2, bottom - top)

        if getattr(app, "layout", "dashboard") == "dashboard":
            _render_dashboard(stdscr, app, top, content_h, w, theme, cm)
        else:
            _render_focused(stdscr, app, top, content_h, w, theme, cm)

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
    except Exception as exc:  # never let a render bug kill the app; record it
        try:
            app.render_error = repr(exc)
            stdscr.refresh()
        except Exception:
            pass


def _render_focused(stdscr, app, top, content_h, w, theme, cm) -> None:
    # single full-screen portion (layout=focused)
    title = _tab_title(app)
    draw_box(stdscr, top, 0, content_h, w, theme.attr(cm, "border"),
             app.unicode, title=title, title_attr=theme.attr(cm, "title", cm.A_BOLD))
    inner_top = top + 1
    inner_h = max(1, content_h - 2)
    inner_w = max(8, w - 2)
    inner_x = 1
    if app.tab == "processes":
        _draw_processes(stdscr, app, inner_top, inner_h, inner_w, inner_x, theme, cm)
    elif app.tab == "cpu":
        _draw_cpu(stdscr, app, inner_top, inner_h, inner_w, inner_x, theme, cm)
    elif app.tab == "memory":
        _draw_memory(stdscr, app, inner_top, inner_h, inner_w, inner_x, theme, cm)
    elif app.tab == "disk":
        _draw_disk(stdscr, app, inner_top, inner_h, inner_w, inner_x, theme, cm)
    elif app.tab == "network":
        _draw_network(stdscr, app, inner_top, inner_h, inner_w, inner_x, theme, cm)
    elif app.tab == "system":
        _draw_system(stdscr, app, inner_top, inner_h, inner_w, inner_x, theme, cm)


def _render_dashboard(stdscr, app, top, content_h, w, theme, cm) -> None:
    from .layout import dashboard_layout
    rects = dashboard_layout(w, content_h, app.tab)
    uni = app.unicode
    # draw smallest panels first so borders don't overwrite content; focused last
    order = [n for n in rects if n != app.tab] + ([app.tab] if app.tab in rects else [])
    for name in order:
        r = rects[name]
        focused = (name == app.tab)
        battr = theme.attr(cm, "border", cm.A_BOLD) if focused else theme.attr(cm, "border")
        tattr = theme.attr(cm, "title", cm.A_BOLD) if focused else theme.attr(cm, "dim", cm.A_DIM)
        title = _PORTION_TITLES.get(name, name)
        if focused:
            title += " *"
        draw_box(stdscr, top + r.y, r.x, r.h, r.w, battr, uni, title=title, title_attr=tattr)
        ix = r.x + 1; iy = top + r.y + 1
        iw = max(1, r.w - 2); ih = max(1, r.h - 2)
        if name == "processes":
            _draw_processes(stdscr, app, iy, ih, iw, ix, theme, cm)
        elif name == "cpu":
            _draw_cpu(stdscr, app, iy, ih, iw, ix, theme, cm)
        elif name == "memory":
            _draw_memory(stdscr, app, iy, ih, iw, ix, theme, cm)
        elif name == "disk":
            _draw_disk(stdscr, app, iy, ih, iw, ix, theme, cm)
        elif name == "network":
            _draw_network(stdscr, app, iy, ih, iw, ix, theme, cm)
        elif name == "system":
            _draw_system(stdscr, app, iy, ih, iw, ix, theme, cm)


_PORTION_TITLES = {
    "processes": "proc", "cpu": "cpu", "memory": "mem",
    "disk": "disk", "network": "net", "system": "sys",
}


def _tab_title(app) -> str:
    label = dict(TABS).get(app.tab, app.tab)
    return label.lower()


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
    safe_add(stdscr, 0, 0, left, attr, w - 1)
    safe_add(stdscr, 0, max(len(left) + 1, (w - len(mid)) // 2), mid,
             level_attr(theme, cm, cpu, "header") | cm.A_BOLD)
    state = "PAUSED" if app.paused else f"{app.refresh_ms}ms"
    safe_add(stdscr, 0, max(0, w - len(right) - len(state) - 2), f"[{state}] ", attr)
    safe_add(stdscr, 0, max(0, w - len(right) - 1), right, attr)


def _draw_tabs(stdscr, app, w, theme, cm) -> None:
    clear_line(stdscr, 1, 0, theme.attr(cm, "tab"))
    x = 1
    for i, (key, label) in enumerate(TABS, start=1):
        active = app.tab == key
        a = theme.attr(cm, "tab_active" if active else "tab", cm.A_BOLD if active else 0)
        txt = f" {i} {label} "
        safe_add(stdscr, 1, x, txt, a)
        x += len(txt) + 1
    hint = "enter=open popup" 
    safe_add(stdscr, 1, max(0, w - len(hint) - 1), hint, theme.attr(cm, "dim", cm.A_DIM))
    if app.popup is not None:
        safe_add(stdscr, 1, max(0, w - 12), " [POPUP] ", theme.attr(cm, "accent", cm.A_BOLD))


def _draw_footer(stdscr, app, h, w, theme, cm) -> None:
    attr = theme.attr(cm, "footer"); y = h - 1
    clear_line(stdscr, y, 0, attr)
    msg = app.status or _default_hints(app)
    safe_add(stdscr, y, 0, " " + msg, attr, w - 1)


def _default_hints(app) -> str:
    base = "q quit  ? help  h/l tabs  enter open  P popup  / filter  r refresh  space pause"
    if app.tab == "processes":
        base = "q quit  ? help  h/l tabs  enter detail  s sort  i invert  / filter  x term  K kill  k sig  t tree  P popup"
    return base


# ---- processes -------------------------------------------------------------

def _draw_processes(stdscr, app, top, height, w, x0, theme, cm) -> None:
    procs = app.visible_processes(); total = len(procs)
    uni = app.unicode

    # sort indicator
    sort_key = app.sort_key
    arrow = ("▼" if app.sort_reverse else "▲") if uni else ("v" if app.sort_reverse else "^")
    # minimal columns
    fixed = 7 + 1 + 8 + 1 + 1 + 1 + 6 + 1 + 6 + 1 + 9 + 1
    cmd_w = max(6, w - fixed - 1)
    sort_col = {"cpu": "CPU%", "mem": "MEM%", "pid": "PID", "name": "NAME",
                "user": "USER", "state": "S", "ppid": "PPID", "threads": "TH",
                "command": "CMD", "io": "IO"}.get(sort_key, "CPU%")
    header = (f"{'PID':>7} {'USER':<8.8} {'S'} {'CPU%':>6} {'MEM%':>6} "
              f"{'RSS':>9} CMD")
    safe_add(stdscr, top, x0, header, theme.attr(cm, "header", cm.A_BOLD), w - 1)
    # sort tag + counts + filter, appended after the header
    tag = f"  {sort_col}{arrow}"
    safe_add(stdscr, top, x0 + len(header), tag, theme.attr(cm, "accent", cm.A_BOLD))
    counts = f"  {total}"
    if app.filter:
        counts += f" filter='{app.filter}'"
    safe_add(stdscr, top, x0 + len(header) + len(tag), counts,
             theme.attr(cm, "dim", cm.A_DIM))

    list_top = top + 1
    list_h = max(1, height - 1)
    app.list_height = list_h

    if app.selected < app.scroll:
        app.scroll = app.selected
    if app.selected >= app.scroll + list_h:
        app.scroll = app.selected - list_h + 1
    app.scroll = max(0, min(app.scroll, max(0, total - list_h)))

    if total == 0:
        safe_add(stdscr, list_top, x0, "(no matching processes)", theme.attr(cm, "dim", cm.A_DIM))
        return

    indents = app.tree_indent_map() if app.tree else {}
    visible = procs[app.scroll:app.scroll + list_h]
    for row, p in enumerate(visible):
        idx = app.scroll + row; y = list_top + row
        selected = idx == app.selected
        sel = theme.attr(cm, "selected", cm.A_BOLD) if selected else 0
        base = sel if selected else theme.attr(cm, "text")
        cpu_attr = sel if selected else level_attr(theme, cm, min(p.cpu_percent, 100), "cpu")
        mem_attr = sel if selected else level_attr(theme, cm, min(p.mem_percent, 100), "mem")

        cmd = p.cmdline_display
        if app.tree:
            cmd = indents.get(p.pid, "") + p.name + (" " + _args_only(p) if _args_only(p) else "")
        cmd = truncate_ascii(cmd, cmd_w) if not uni else truncate(cmd, cmd_w)

        clear_line(stdscr, y, x0, sel if selected else 0)
        safe_add(stdscr, y, x0 + 0, f"{p.pid:>7}", base)
        safe_add(stdscr, y, x0 + 8, f"{truncate_ascii(p.user, 8):<8.8}", base)
        safe_add(stdscr, y, x0 + 17, p.state or "?", _state_attr(theme, cm, p.state, selected, sel))
        safe_add(stdscr, y, x0 + 19, f"{min(p.cpu_percent, 999.9):>6.1f}", cpu_attr)
        safe_add(stdscr, y, x0 + 26, f"{p.mem_percent:>6.1f}", mem_attr)
        safe_add(stdscr, y, x0 + 33, f"{human_bytes(p.rss_bytes):>9}", base)
        safe_add(stdscr, y, x0 + 43, cmd, base, cmd_w)

    if total > list_h:
        scrollbar(stdscr, list_top, x0 + w - 1, list_h, total, list_h, app.scroll,
                  theme.attr(cm, "dim"), uni)


def _args_only(p) -> str:
    if not p.cmdline:
        return ""
    parts = p.cmdline.split(" ", 1)
    return parts[1] if len(parts) > 1 else ""


def _state_attr(theme, cm, state, selected, sel):
    if selected:
        return sel
    if state == "R":
        return theme.attr(cm, "ok", cm.A_BOLD)
    if state == "Z":
        return theme.attr(cm, "crit", cm.A_BOLD)
    if state == "D":
        return theme.attr(cm, "warn")
    if state in ("T", "t"):
        return theme.attr(cm, "warn")
    return theme.attr(cm, "dim", cm.A_DIM)


# ---- CPU -------------------------------------------------------------------

def _draw_cpu(stdscr, app, top, height, w, x0, theme, cm) -> None:
    snap = app.snapshot
    if not snap:
        return
    cpu = snap.cpu; uni = app.unicode; y = top
    total_w = max(10, w - 22)
    safe_add(stdscr, y, x0, "Total ", theme.attr(cm, "title", cm.A_BOLD))
    meter(stdscr, y, x0 + 6, total_w, cpu.total_percent / 100.0,
          level_attr(theme, cm, cpu.total_percent, "cpu"), uni)
    safe_add(stdscr, y, x0 + 6 + total_w + 1, f"{cpu.total_percent:5.1f}%", theme.attr(cm, "text"))
    y += 1
    hist = app.history.get("cpu_total", [])
    # graph row(s)
    graph_h = 3 if height > 10 else 1
    block_graph(stdscr, y, x0 + 6, graph_h, total_w, hist, level_attr(theme, cm, cpu.total_percent, "cpu"),
                uni, vmin=0, vmax=100)
    y += graph_h + 1

    n = len(cpu.per_core)
    if n and y < top + height:
        safe_add(stdscr, y, x0, f"Cores ({n})", theme.attr(cm, "title", cm.A_BOLD)); y += 1
        cols = _cols_for(n, w); col_w = max(8, w // cols)
        bar_w = max(3, col_w - 12)
        for i, usage in enumerate(cpu.per_core):
            col = i % cols; row = i // cols
            cx = x0 + col * col_w; cy = y + row
            if cy >= top + height:
                break
            mhz = cpu.mhz[i] if i < len(cpu.mhz) else None
            safe_add(stdscr, cy, cx, f"c{i:<2}", theme.attr(cm, "dim", cm.A_DIM))
            meter(stdscr, cy, cx + 3, bar_w, usage / 100.0, level_attr(theme, cm, usage, "cpu"), uni)
            safe_add(stdscr, cy, cx + 3 + bar_w + 1, f"{usage:3.0f}", theme.attr(cm, "text"))
            if mhz and cx + 3 + bar_w + 5 + 6 < cx + col_w:
                safe_add(stdscr, cy, cx + 3 + bar_w + 5, f"{mhz:4.0f}", theme.attr(cm, "dim", cm.A_DIM))
        y += (n + cols - 1) // cols + 1

    if y < top + height:
        safe_add(stdscr, y, x0,
                 f"Load {cpu.load1:.2f} {cpu.load5:.2f} {cpu.load15:.2f}   "
                 f"CPUs {cpu.core_count}   procs {snap.process_count}   threads {snap.thread_count}",
                 theme.attr(cm, "text"))
        safe_add(stdscr, y, x0, "Load", theme.attr(cm, "accent", cm.A_BOLD))
    # model on last line if room
    if y + 1 < top + height and cpu.model and cpu.model != "unknown":
        safe_add(stdscr, y + 1, x0, truncate_ascii(cpu.model, w), theme.attr(cm, "dim", cm.A_DIM))


def _cols_for(n: int, w: int) -> int:
    cols = 4 if w >= 150 else 3 if w >= 100 else 2 if w >= 55 else 1
    return max(1, min(cols, n))


# ---- memory ----------------------------------------------------------------

def _draw_memory(stdscr, app, top, height, w, x0, theme, cm) -> None:
    snap = app.snapshot
    if not snap:
        return
    m = snap.mem; uni = app.unicode; y = top; bw = max(10, w - 30)

    def line(label, frac, pct, used, total, role):
        nonlocal y
        safe_add(stdscr, y, x0, f"{label:<6}", theme.attr(cm, "title", cm.A_BOLD))
        meter(stdscr, y, x0 + 6, bw, frac, theme.attr(cm, role), uni)
        safe_add(stdscr, y, x0 + 6 + bw + 1, f"{pct:5.1f}%", theme.attr(cm, "text"))
        safe_add(stdscr, y, x0 + 6 + bw + 8, f"{human_bytes(used)} / {human_bytes(total)}",
                 theme.attr(cm, "dim", cm.A_DIM))
        y += 1

    line("RAM", m.used_percent / 100.0, m.used_percent, m.used, m.total, "mem")
    hist = app.history.get("mem", [])
    block_graph(stdscr, y, x0 + 6, 2, bw, hist, theme.attr(cm, "mem"), uni, vmin=0, vmax=100)
    y += 2
    if m.swap_total > 0:
        line("Swap", m.swap_percent / 100.0, m.swap_percent, m.swap_used, m.swap_total, "disk")
    else:
        safe_add(stdscr, y, x0, "Swap   (none)", theme.attr(cm, "dim", cm.A_DIM)); y += 1
    y += 1
    safe_add(stdscr, y, x0, "Breakdown", theme.attr(cm, "title", cm.A_BOLD)); y += 1
    for k, v in [("Used", human_bytes(m.used)), ("Available", human_bytes(m.available)),
                 ("Free", human_bytes(m.free)), ("Buffers", human_bytes(m.buffers)),
                 ("Cached", human_bytes(m.cached)), ("Shared", human_bytes(m.shared)),
                 ("Total", human_bytes(m.total))]:
        if y >= top + height:
            break
        safe_add(stdscr, y, x0 + 2, f"{k:<12} {v}", theme.attr(cm, "text")); y += 1


# ---- disk ------------------------------------------------------------------

def _draw_disk(stdscr, app, top, height, w, x0, theme, cm) -> None:
    snap = app.snapshot
    if not snap:
        return
    uni = app.unicode; y = top
    hdr = f"{'DEV':<11} {'READ/s':>9} {'WRITE/s':>9} {'R/s':>7} {'W/s':>7} {'TOT-R':>9} {'TOT-W':>9}"
    safe_add(stdscr, y, x0, hdr.ljust(w - 1), theme.attr(cm, "header", cm.A_BOLD), w - 1); y += 1
    for d in snap.disks:
        if y >= top + height - 4:
            break
        safe_add(stdscr, y, x0, f"{d.name:<11.11}", theme.attr(cm, "text"))
        safe_add(stdscr, y, x0 + 12, f"{human_rate(d.read_rate):>9}", theme.attr(cm, "disk"))
        safe_add(stdscr, y, x0 + 22, f"{human_rate(d.write_rate):>9}", theme.attr(cm, "disk"))
        safe_add(stdscr, y, x0 + 32, f"{d.reads_per_sec:>7.1f}", theme.attr(cm, "dim", cm.A_DIM))
        safe_add(stdscr, y, x0 + 40, f"{d.writes_per_sec:>7.1f}", theme.attr(cm, "dim", cm.A_DIM))
        safe_add(stdscr, y, x0 + 48, f"{human_bytes(d.read_bytes_total):>9}", theme.attr(cm, "dim", cm.A_DIM))
        safe_add(stdscr, y, x0 + 58, f"{human_bytes(d.write_bytes_total):>9}", theme.attr(cm, "dim", cm.A_DIM))
        y += 1
    hist = app.history.get("disk", [])
    if hist:
        safe_add(stdscr, y, x0, "io ", theme.attr(cm, "dim", cm.A_DIM))
        block_graph(stdscr, y, x0 + 3, 1, max(4, w - 4), hist, theme.attr(cm, "disk"), uni, vmin=0)
        y += 1
    y += 1
    safe_add(stdscr, y, x0, "Filesystems", theme.attr(cm, "title", cm.A_BOLD)); y += 1
    bw = max(4, w - 58)
    for fs in snap.filesystems:
        if y >= top + height:
            break
        safe_add(stdscr, y, x0, f"{truncate_ascii(fs.mountpoint, 16):<16}", theme.attr(cm, "text"))
        safe_add(stdscr, y, x0 + 17, f"{human_bytes(fs.used)}/{human_bytes(fs.total)}",
                 theme.attr(cm, "dim", cm.A_DIM))
        safe_add(stdscr, y, x0 + 36, f"{fs.percent:5.1f}%", level_attr(theme, cm, fs.percent, "disk"))
        meter(stdscr, y, x0 + 43, bw, fs.percent / 100.0, level_attr(theme, cm, fs.percent, "disk"), uni)
        y += 1


# ---- network ---------------------------------------------------------------

def _draw_network(stdscr, app, top, height, w, x0, theme, cm) -> None:
    snap = app.snapshot
    if not snap:
        return
    uni = app.unicode; y = top
    hdr = f"{'IFACE':<11} {'DOWN/s':>10} {'UP/s':>10} {'TOT-DN':>9} {'TOT-UP':>9} {'STATE':<8}"
    safe_add(stdscr, y, x0, hdr.ljust(w - 1), theme.attr(cm, "header", cm.A_BOLD), w - 1); y += 1
    for n in snap.nets:
        if y >= top + height - 3:
            break
        safe_add(stdscr, y, x0, f"{n.name:<11.11}", theme.attr(cm, "text"))
        safe_add(stdscr, y, x0 + 12, f"{human_rate(n.rx_rate):>10}", theme.attr(cm, "net"))
        safe_add(stdscr, y, x0 + 23, f"{human_rate(n.tx_rate):>10}", theme.attr(cm, "accent"))
        safe_add(stdscr, y, x0 + 34, f"{human_bytes(n.rx_total):>9}", theme.attr(cm, "dim", cm.A_DIM))
        safe_add(stdscr, y, x0 + 44, f"{human_bytes(n.tx_total):>9}", theme.attr(cm, "dim", cm.A_DIM))
        safe_add(stdscr, y, x0 + 54, f"{n.state:<8.8}", theme.attr(cm, "dim", cm.A_DIM))
        y += 1
    hist = app.history.get("net", [])
    if hist:
        safe_add(stdscr, y, x0, "rx ", theme.attr(cm, "dim", cm.A_DIM))
        block_graph(stdscr, y, x0 + 3, 1, max(4, w - 4), hist, theme.attr(cm, "net"), uni, vmin=0)
        y += 1
    # totals
    tot_rx = sum(n.rx_rate for n in snap.nets); tot_tx = sum(n.tx_rate for n in snap.nets)
    safe_add(stdscr, y, x0, f"Total down {human_rate(tot_rx)}   up {human_rate(tot_tx)}",
             theme.attr(cm, "text"))
    safe_add(stdscr, y, x0, "Total", theme.attr(cm, "accent", cm.A_BOLD))


# ---- system ----------------------------------------------------------------

def _draw_system(stdscr, app, top, height, w, x0, theme, cm) -> None:
    snap = app.snapshot
    if not snap:
        return
    s = snap.system; m = snap.mem; y = top + 1
    safe_add(stdscr, top, x0, "System Information", theme.attr(cm, "title", cm.A_BOLD))
    rows = [
        ("Hostname", s.hostname, "accent"), ("OS", s.os_name, "text"),
        ("Kernel", s.kernel, "text"), ("Arch", s.arch, "text"),
        ("Uptime", s.uptime_human, "ok"), ("Load", f"{snap.cpu.load1:.2f} {snap.cpu.load5:.2f} {snap.cpu.load15:.2f}", "warn"),
        ("CPU", s.cpu_model, "text"), ("CPUs", str(s.cpu_count), "text"),
        ("RAM", f"{human_bytes(m.used)}/{human_bytes(m.total)} ({m.used_percent:.1f}%)", "mem"),
        ("Swap", f"{human_bytes(m.swap_used)}/{human_bytes(m.swap_total)}", "disk"),
        ("Processes", str(snap.process_count), "text"), ("Threads", str(snap.thread_count), "text"),
        ("Users", str(s.user_count), "text"),
    ]
    for k, v, role in rows:
        if y >= top + height:
            break
        safe_add(stdscr, y, x0 + 1, f"{k:<10}", theme.attr(cm, "accent", cm.A_BOLD))
        safe_add(stdscr, y, x0 + 12, truncate_ascii(str(v), w - 13), theme.attr(cm, role))
        y += 1


# ---- popup / modal / help --------------------------------------------------

def _draw_popup(stdscr, app, h, w, theme, cm) -> None:
    pop = app.popup
    ph = max(6, min(h - 4, int(h * 0.78)))
    pw = max(24, min(w - 4, int(w * 0.82)))
    py = (h - ph) // 2; px = (w - pw) // 2
    battr = theme.attr(cm, "border", cm.A_BOLD)
    pattr = theme.attr(cm, "popup")
    fill_rect(stdscr, py, px, ph, pw, pattr)
    draw_box(stdscr, py, px, ph, pw, battr, app.unicode,
             title=pop.get("title", "info"), title_attr=theme.attr(cm, "title", cm.A_BOLD))
    lines = pop.get("lines", [])
    body_h = ph - 3
    scroll = pop.get("scroll", 0)
    scroll = max(0, min(scroll, max(0, len(lines) - body_h)))
    pop["scroll"] = scroll
    for i, ln in enumerate(lines[scroll:scroll + body_h]):
        # lines may carry (text, role) tuples for color
        if isinstance(ln, tuple):
            text = ln[0]; role = ln[1] if len(ln) > 1 else None
            safe_add(stdscr, py + 1 + i, px + 1, truncate_ascii(text, pw - 3),
                     theme.attr(cm, role) if role else pattr, pw - 3)
        else:
            safe_add(stdscr, py + 1 + i, px + 1, truncate_ascii(ln, pw - 3), pattr, pw - 3)
    if len(lines) > body_h:
        scrollbar(stdscr, py + 1, px + pw - 1, body_h, len(lines), body_h, scroll, pattr, app.unicode)
    footer = " esc/q close   j/k scroll   enter act "
    safe_add(stdscr, py + ph - 1, px + 2, footer, pattr)


def _draw_modal(stdscr, app, h, w, theme, cm) -> None:
    y = h - 1; attr = theme.attr(cm, "footer", cm.A_BOLD)
    clear_line(stdscr, y, 0, attr)
    prompt = app.modal_prompt + app.input_buffer
    safe_add(stdscr, y, 0, " " + prompt, attr, w - 1)


def _draw_help(stdscr, app, h, w, theme, cm) -> None:
    lines = HELP_TEXT.splitlines()
    ph = min(h - 2, len(lines) + 2); pw = min(w - 2, max(len(ln) for ln in lines) + 4)
    py = (h - ph) // 2; px = (w - pw) // 2; attr = theme.attr(cm, "popup")
    fill_rect(stdscr, py, px, ph, pw, attr)
    draw_box(stdscr, py, px, ph, pw, theme.attr(cm, "border", cm.A_BOLD), app.unicode,
             title="help", title_attr=theme.attr(cm, "title", cm.A_BOLD))
    for i, ln in enumerate(lines[:ph - 2]):
        safe_add(stdscr, py + 1 + i, px + 1, truncate_ascii(ln, pw - 2), attr, pw - 2)


HELP_TEXT = """\
ytop — terminal task manager   (clean · colored · progressive disclosure)

Tabs            1-6 / h l / left right / tab shift-tab
Progressive     resting view = essentials;  ENTER / d or click active tab
                opens a POPUP with FULL info;  esc/q close;  j/k scroll
Popup           P  global running-process popup

Processes       j down  up  g/G home/end  pgup/pgdn   (mouse wheel)
  sort          s cycle  S reverse  i invert  c CPU  m MEM  p PID  n name
  filter        / or f   (type, enter apply, esc clear)   C-u clear
  tree          t
  kill          x SIGTERM   K SIGKILL   k custom signal   (confirms)
  renice        R   (lower = higher priority; root for negative)
  detail        enter / d   full per-process popup

Other           r refresh   space pause   ? help   q quit   C-c quit

Colors          per-metric (CPU/MEM/DISK/NET), level colors (ok/warn/crit),
                selected, accent; NO_COLOR + ASCII fallbacks

Config          ~/.config/ytop/config.toml   theme = default|mono|gruvbox|nord
"""
