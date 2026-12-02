"""Command-line entry point. `karya` with no args runs the TUI."""

from __future__ import annotations

import argparse
import curses
import sys

from . import __app_name__, __version__, app, store

USAGE_EXAMPLES = """\
karya — a terminal-only todo checklist

run:
  karya                 launch the interactive checkbox TUI
  karya --data FILE     use a specific tasks file
  karya --version       print version

keys inside the TUI:
  ↑ / ↓   move          (also k / j, g / G, pgup / pgdn)
  enter   mark done     (press again to undo)
  a / n   add task      (type, enter to save, esc to cancel)
  d / x   remove task   (also del)
  ?       help          q / esc quit

tasks are saved to $XDG_DATA_HOME/karya/tasks.json
(default ~/.local/share/karya/tasks.json).
"""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=__app_name__,
        description="karya — a terminal-only todo checklist (arrow keys + enter).",
        epilog=USAGE_EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--version", action="store_true", help="print version and exit")
    p.add_argument("--data", metavar="FILE", default=None,
                   help="path to the tasks file (overrides XDG default)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.version:
        print(f"{__app_name__} {__version__}")
        return 0

    store_path = args.data if args.data else store.default_path()

    try:
        result = store.load(store_path)
    except Exception as e:  # never let a bad store crash startup
        result = store.LoadResult(tasks=[], warning=f"could not load {store_path}: {e}")

    try:
        curses.wrapper(
            app.run,
            result.tasks,
            store_path,
            __app_name__,
            result.warning or "",
            result.corrupt,
        )
    except KeyboardInterrupt:
        pass
    except curses.error as e:
        # e.g. terminal too small / no TTY; leave a clean message
        print(f"karya: terminal error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
