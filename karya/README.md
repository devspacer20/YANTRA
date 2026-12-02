# karya

**karya — a terminal-only todo checklist.**
A clean text-UI checklist: **checkboxes**, **arrow keys** to move, **enter** to
mark done, **add/remove** tasks. Pure Python **standard library + ncursesw**.
**Zero pip installs.** No network. Part of **YANTRA**.

```sh
python3 -m karya      # run the TUI (from this folder)
./bin/karya           # no-install shim
pip install .         # then: karya
```

## Keys

```
↑ / ↓        move            (also k / j,  g / G,  pgup / pgdn)
enter        mark done       (press again to undo)
a / n / +    add task        (type, enter to save, esc to cancel)
d / x / del  remove task
? / f1       help
q / esc      quit            (Ctrl-C also quits)
```

## Features

- `[x]` / `[ ]` checkbox list; selected row highlighted
- scrolling for long lists; clipping; safe on small terminals
- **persistent**: tasks saved to `$XDG_DATA_HOME/karya/tasks.json`
  (default `~/.local/share/karya/tasks.json`); `karya --data FILE` overrides
- **atomic writes** (temp file + `os.replace`); **corrupt file is never
  silently destroyed** — it's left untouched and backed up to `.bak` before
  any rewrite; missing/broken file never crashes
- `karya --version`, `karya --help`

## Requirements

Linux, Python **≥ 3.11** (3.14 tested), a terminal with ncurses. No packages.

## Layout

```
karya/
  cli.py      arg parsing, curses.wrapper
  app.py      state, event loop, key handling, persistence trigger
  model.py    Task dataclass + pure list ops (add/remove/toggle/clamp)
  render.py   curses drawing + pure formatting helpers
  keys.py     keymap + matching (pure)
  store.py    JSON persistence, XDG path, atomic save, backup
  __main__.py python3 -m karya
tests/        stdlib unittest
bin/karya     no-install launcher
```

## Tests

```sh
python3 -m unittest discover -s tests
# or: make test
```

## License

MIT. See [LICENSE](LICENSE).
