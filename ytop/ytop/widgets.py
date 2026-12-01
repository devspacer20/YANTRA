"""Reusable curses widgets. Pure drawing; never raises; clips to bounds.

Used by render.py. Self-contained (no imports from render) to avoid cycles.
"""

from __future__ import annotations

import curses
from typing import Sequence

SPARKS_UNICODE = "▁▂▃▄▅▆▇█"
SPARKS_ASCII = " .:-=+*#"
BAR_FULL = "█"
BAR_EMPTY = "░"
BAR_FULL_ASCII = "#"
BAR_EMPTY_ASCII = "."
# braille dots (2 cols x 4 rows) for smooth graphs
_BRAILLE = {
    (0, 0): 0x1, (0, 1): 0x2, (0, 2): 0x4, (0, 3): 0x40,
    (1, 0): 0x8, (1, 1): 0x10, (1, 2): 0x20, (1, 3): 0x80,
}


def safe_add(win, y: int, x: int, s: str, attr: int = 0, maxlen: int | None = None) -> None:
    try:
        h, w = win.getmaxyx()
        if y < 0 or y >= h or x < 0 or x >= w:
            return
        if maxlen is not None:
            s = s[:maxlen]
        avail = w - x - 1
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
            n = max(0, w - x - 1)
            win.addnstr(y, x, " " * n, n, attr)
    except curses.error:
        pass


def fill_rect(win, y: int, x: int, h: int, w: int, attr: int = 0) -> None:
    for i in range(h):
        clear_line(win, y + i, x, attr)
        safe_add(win, y + i, x, " " * max(0, w - 1), attr)


def draw_box(win, y: int, x: int, h: int, w: int, attr: int = 0,
             unicode: bool = True, title: str = "", title_attr: int | None = None) -> None:
    if h < 2 or w < 2:
        return
    if unicode:
        tl, tr, bl, br, hz, vt = "┌", "┐", "└", "┘", "─", "│"
    else:
        tl = tr = bl = br = "+"; hz = "-"; vt = "|"
    safe_add(win, y, x, tl + hz * (w - 2) + tr, attr)
    safe_add(win, y + h - 1, x, bl + hz * (w - 2) + br, attr)
    for i in range(1, h - 1):
        safe_add(win, y + i, x, vt, attr)
        safe_add(win, y + i, x + w - 1, vt, attr)
    if title:
        safe_add(win, y, x + 2, f" {title} ",
                 attr if title_attr is None else title_attr)


def scrollbar(win, y: int, x: int, h: int, total: int, visible: int, offset: int,
              attr: int = 0, unicode: bool = True) -> None:
    if total <= visible or h <= 0:
        return
    thumb = max(1, int(h * visible / total))
    if total > visible:
        pos = int((h - thumb) * offset / max(1, total - visible))
    else:
        pos = 0
    full = "█" if unicode else "#"
    empty = "│" if unicode else "|"
    for i in range(h):
        ch = full if pos <= i < pos + thumb else empty
        safe_add(win, y + i, x, ch, attr)


# ---- graphs ---------------------------------------------------------------

def sparkline(values: Sequence[float], width: int, unicode: bool = True,
              vmin: float | None = None, vmax: float | None = None) -> str:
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
    out = []
    for v in data:
        frac = max(0.0, min(1.0, (v - lo) / (hi - lo)))
        out.append(sparks[int(round(frac * n))])
    s = "".join(out)
    if len(s) < width:
        s = " " * (width - len(s)) + s
    return s


def block_graph(win, y: int, x: int, h: int, w: int, values: Sequence[float],
                attr: int = 0, unicode: bool = True,
                vmin: float | None = None, vmax: float | None = None,
                title: str = "") -> None:
    """Multi-row area graph using vertical eighth-blocks."""
    if h <= 0 or w <= 0:
        return
    data = list(values)[-w:]
    if not data:
        data = [0.0] * w
    lo = vmin if vmin is not None else min(data)
    hi = vmax if vmax is not None else max(data)
    if hi <= lo:
        hi = lo + 1.0
    padded = [0.0] * (w - len(data)) + data
    # vertical resolution h*8
    blocks = " ▁▂▃▄▅▆▇█" if unicode else " .:-=+*#"
    n = len(blocks) - 1
    for col, v in enumerate(padded):
        frac = max(0.0, min(1.0, (v - lo) / (hi - lo)))
        level = frac * h * n
        full_rows = int(level // n)
        rem = int(level % n)
        for row in range(h):
            yy = y + (h - 1 - row)
            # which eighth of this row
            if row < full_rows:
                ch = blocks[n]
            elif row == full_rows:
                ch = blocks[rem]
            else:
                ch = blocks[0]
            if ch != blocks[0]:
                safe_add(win, yy, x + col, ch, attr)
    if title:
        safe_add(win, y - 1 if y > 0 else y, x, title, attr)


def braille_graph(win, y: int, x: int, h: int, w: int, values: Sequence[float],
                  attr: int = 0, vmin: float | None = None, vmax: float | None = None) -> None:
    """Smooth graph; each cell = 2x4 dots. Falls back gracefully."""
    if h <= 0 or w <= 0:
        return
    cols = w
    dots_w = cols * 2
    dots_h = h * 4
    data = list(values)[-dots_w:]
    if not data:
        data = [0.0] * dots_w
    lo = vmin if vmin is not None else min(data)
    hi = vmax if vmax is not None else max(data)
    if hi <= lo:
        hi = lo + 1.0
    padded = [lo] * (dots_w - len(data)) + data
    # build dot grid
    grid = [[False] * dots_w for _ in range(dots_h)]
    for i, v in enumerate(padded):
        frac = max(0.0, min(1.0, (v - lo) / (hi - lo)))
        col_height = int(frac * (dots_h - 1))
        for dy in range(col_height + 1):
            grid[dots_h - 1 - dy][i] = True
    for cy in range(h):
        for cx in range(cols):
            bits = 0
            for (dx, dy), bit in _BRAILLE.items():
                px = cx * 2 + dx
                py = cy * 4 + dy
                if px < dots_w and py < dots_h and grid[py][px]:
                    bits |= bit
            if bits:
                safe_add(win, y + cy, x + cx, chr(0x2800 + bits), attr)


def meter(win, y: int, x: int, w: int, frac: float, attr: int = 0,
          unicode: bool = True, label: str = "") -> None:
    if w <= 0:
        return
    frac = max(0.0, min(1.0, frac))
    full = BAR_FULL if unicode else BAR_FULL_ASCII
    empty = BAR_EMPTY if unicode else BAR_EMPTY_ASCII
    n_full = int(round(frac * w))
    safe_add(win, y, x, full * n_full + empty * (w - n_full), attr)
    if label:
        safe_add(win, y, x, label, attr)


def bar(frac: float, width: int, unicode: bool = True) -> str:
    if width <= 0:
        return ""
    frac = max(0.0, min(1.0, frac))
    full = BAR_FULL if unicode else BAR_FULL_ASCII
    empty = BAR_EMPTY if unicode else BAR_EMPTY_ASCII
    n_full = int(round(frac * width))
    return full * n_full + empty * (width - n_full)
