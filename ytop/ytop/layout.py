"""Single-frame dashboard layout. Pure rect math -> unit-testable.

`dashboard_layout(w, h)` -> {portion: Rect}. btop-style grid; responsive;
falls back to a single column on narrow terminals.
"""

from __future__ import annotations

from dataclasses import dataclass

PORTIONS = ("processes", "cpu", "memory", "disk", "network", "system")


@dataclass
class Rect:
    x: int
    y: int
    w: int
    h: int


def dashboard_layout(w: int, h: int, focus: str | None = None) -> dict[str, Rect]:
    w = max(8, w); h = max(6, h)

    if w >= 100 and h >= 18:
        # 3 cols x 2 rows; processes spans the full-height middle column.
        cw = w // 3
        x1 = cw; x2 = 2 * cw; x3 = w
        rh = h // 2
        y1 = rh; y2 = h
        return {
            "cpu": Rect(0, 0, cw, rh),
            "memory": Rect(x1, 0, x2 - x1, rh),
            "disk": Rect(x2, 0, x3 - x2, rh),
            "network": Rect(0, y1, cw, y2 - y1),
            "processes": Rect(x1, y1, x2 - x1, y2 - y1),
            "system": Rect(x2, y1, x3 - x2, y2 - y1),
        }

    if w >= 56 and h >= 14:
        # 2 cols x 3 rows; processes spans bottom row; responsive.
        cw = w // 2
        rh = h // 3
        xs = [0, cw, w]; ys = [0, rh, 2 * rh, h]
        return {
            "cpu": Rect(xs[0], ys[0], xs[1] - xs[0], ys[1] - ys[0]),
            "memory": Rect(xs[1], ys[0], xs[2] - xs[1], ys[1] - ys[0]),
            "disk": Rect(xs[0], ys[1], xs[1] - xs[0], ys[2] - ys[1]),
            "network": Rect(xs[1], ys[1], xs[2] - xs[1], ys[2] - ys[1]),
            "system": Rect(xs[0], ys[2], xs[1] - xs[0], ys[3] - ys[2]),
            "processes": Rect(xs[1], ys[2], xs[2] - xs[1], ys[3] - ys[2]),
        }

    # narrow: single column
    order = ["cpu", "memory", "disk", "network", "system", "processes"]
    rh = max(3, h // len(order))
    out: dict[str, Rect] = {}
    y = 0
    for i, name in enumerate(order):
        hh = rh if i < len(order) - 1 else max(3, h - y)
        out[name] = Rect(0, y, w, hh)
        y += hh
    return out
