"""Persistence: a small JSON file, written atomically.

Location (XDG): $XDG_DATA_HOME/karya/tasks.json
(default ~/.local/share/karya/tasks.json).

Guarantees:
- missing file -> empty list, no error;
- unreadable file -> empty list + warning;
- corrupt JSON -> empty list + warning, the file is NOT overwritten;
  `backup()` preserves it before any rewrite;
- `save()` writes a temp file then os.replace() (atomic on POSIX);
- no network, no third-party anything.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .model import Task

APP_NAME = "karya"
STORAGE_VERSION = 1
DEFAULT_FILENAME = "tasks.json"


@dataclass
class LoadResult:
    tasks: list[Task]
    warning: str | None = None
    corrupt: bool = False


def data_dir(env: dict | None = None) -> Path:
    env = os.environ if env is None else env
    xdg = env.get("XDG_DATA_HOME")
    if xdg:
        base = Path(xdg)
    else:
        home = env.get("HOME") or str(Path.home())
        base = Path(home) / ".local" / "share"
    return base / APP_NAME


def default_path(env: dict | None = None) -> Path:
    return data_dir(env) / DEFAULT_FILENAME


def load(path: str | os.PathLike) -> LoadResult:
    path = Path(path)
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return LoadResult(tasks=[])
    except OSError as e:
        return LoadResult(tasks=[], warning=f"could not read {path}: {e}")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        return LoadResult(
            tasks=[],
            warning=f"could not parse {path}: {e}; starting empty, file left untouched",
            corrupt=True,
        )

    return LoadResult(tasks=_tasks_from_data(data))


def _tasks_from_data(data) -> list[Task]:
    """Be liberal in what we accept; never raise on weird shapes."""
    if isinstance(data, dict):
        items = data.get("tasks", [])
    else:
        items = data
    if not isinstance(items, list):
        return []
    tasks: list[Task] = []
    for it in items:
        if isinstance(it, dict) and isinstance(it.get("text"), str):
            tasks.append(Task(text=it["text"], done=bool(it.get("done", False))))
        elif isinstance(it, str):  # plain-text-style entries
            tasks.append(Task(text=it))
    return tasks


def serialize(tasks: list[Task]) -> str:
    payload = {
        "version": STORAGE_VERSION,
        "tasks": [{"text": t.text, "done": t.done} for t in tasks],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def save(path: str | os.PathLike, tasks: list[Task]) -> None:
    """Atomically replace `path` with the serialized tasks."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = serialize(tasks)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def backup(path: str | os.PathLike, suffix: str = ".bak") -> Path | None:
    """Copy `path` to `path + suffix` (best effort). Returns backup path."""
    path = Path(path)
    if not path.exists():
        return None
    dest = Path(str(path) + suffix)
    try:
        shutil.copy2(path, dest)
    except OSError:
        return None
    return dest
