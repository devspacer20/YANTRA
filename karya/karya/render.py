"""Rendering. Pure helpers are unit-testable; `render()` draws with curses."""

from __future__ import annotations

import curses

from .model import Task, completed, remaining

CHECKBOX_DONE = "[x]"
CHECKBOX_TODO = "[ ]"


# ---------------- pure helpers (no curses) ----------------

def checkbox(task: Task) -> str:
    return CHECKBOX_DONE if task.done else CHECKBOX_TODO


def task_line(task: Task) -> str:
    return f"{checkbox(task)} {task.text}"


def truncate(text: str, width: int) -> str:
    """Clip to `width`, marking truncation with a trailing '…' when possible."""
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    if width == 1:
        return "…"
    return text[: width - 1] + "…"


def header_line(app_name: str, tasks: list[Task], width: int) -> str:
    left = len(tasks)
    done = completed(tasks)
    leftn = remaining(tasks)
    title = app_name
    stats = f"{leftn} left · {done} done · {left} total"
    pad = max(1, width - len(title) - len(stats))
    return truncate(title + " " * pad + stats, width)


def footer_line(mode: str, width: int) -> str:
    if mode == "add":
        hint = "enter add · esc cancel"
    else:
        hint = "↑/↓ move · enter done · a add · d remove · ? help · q quit"
    return truncate(hint, width)


def window(total: int, height: int, selected: int, top: int) -> tuple[int, int]:
    """Scrolling window. Returns (visible_count, new_top)."""
    if height <= 0:
        return 0, 0
    top = max(0, min(top, max(0, total - height)))
    if selected < top:
        top = selected
    elif selected >= top + height:
        top = selected - height + 1
    top = max(0, top)
    count = max(0, min(height, total - top))
    return count, top


# ---------------- curses drawing ----------------

def _addstr(win, y: int, x: int, text: str, attr: int = 0) -> None:
    """addstr that never writes the bottom-right cell and never raises."""
    try:
        maxy, maxx = win.getmaxyx()
        if y < 0 or y >= maxy or x < 0 or x >= maxx:
            return
        avail = maxx - x
        if avail <= 0:
            return
        win.addstr(y, x, text[:avail], attr)
    except curses.error:
        pass


def render(stdscr, tasks: list[Task], selected: int, top: int,
           mode: str, input_buffer: str, prompt: str,
           status: str, app_name: str) -> int:
    """Draw the whole screen. Returns the updated scroll `top`."""
    stdscr.erase()
    maxy, maxx = stdscr.getmaxyx()
    if maxy < 1 or maxx < 1:
        return top

    # header
    _addstr(stdscr, 0, 0, header_line(app_name, tasks, maxx), curses.A_BOLD)

    # list area
    list_top = 1
    footer_rows = 2 if mode == "add" else 1
    list_height = max(0, maxy - list_top - footer_rows)
    count, top = window(len(tasks), list_height, selected, top)

    if not tasks and list_height >= 1:
        _addstr(stdscr, list_top, 0,
                truncate("no tasks yet — press a to add one", maxx),
                curses.A_DIM)
    else:
        for row in range(count):
            idx = top + row
            t = tasks[idx]
            y = list_top + row
            line = truncate(task_line(t), maxx)
            attr = 0
            if idx == selected:
                attr |= curses.A_REVERSE
            if t.done:
                attr |= curses.A_DIM
            _addstr(stdscr, y, 0, line.ljust(maxx)[:maxx] if attr & curses.A_REVERSE else line, attr)

    # input line (add mode)
    if mode == "add":
        input_y = maxy - 2
        shown = prompt + input_buffer
        _addstr(stdscr, input_y, 0, truncate(shown, maxx))
        # place hardware cursor at end of input
        try:
            curses.curs_set(1)
            stdscr.move(input_y, min(maxx - 1, len(shown)))
        except curses.error:
            pass
    else:
        try:
            curses.curs_set(0)
        except curses.error:
            pass

    # status + footer on the last line: a fresh status wins over the hint
    bottom_y = maxy - 1
    bottom = status if status else footer_line(mode, maxx)
    _addstr(stdscr, bottom_y, 0, truncate(bottom, maxx), curses.A_DIM if not status else 0)

    stdscr.refresh()
    return top
