"""Pure task model. No curses, no I/O. Everything here is unit-testable."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Task:
    """A single todo item."""

    text: str
    done: bool = False


def add_task(tasks: list[Task], text: str) -> bool:
    """Append a task. Returns False (and changes nothing) if text is blank."""
    cleaned = text.strip()
    if not cleaned:
        return False
    tasks.append(Task(text=cleaned, done=False))
    return True


def remove_task(tasks: list[Task], index: int) -> bool:
    """Remove task at index. Returns False if index is out of range."""
    if 0 <= index < len(tasks):
        del tasks[index]
        return True
    return False


def toggle_task(tasks: list[Task], index: int) -> bool:
    """Flip done/undone on task at index. Returns False if out of range."""
    if 0 <= index < len(tasks):
        tasks[index].done = not tasks[index].done
        return True
    return False


def clamp_index(index: int, n: int) -> int:
    """Keep a selection inside [0, n-1]; empty list -> 0."""
    if n <= 0:
        return 0
    return max(0, min(index, n - 1))


def remaining(tasks: list[Task]) -> int:
    return sum(1 for t in tasks if not t.done)


def completed(tasks: list[Task]) -> int:
    return sum(1 for t in tasks if t.done)
