# ytop

**ytop — btop-inspired terminal task manager with tabs + popup mode.**
Runs in any terminal. Pure Python **standard library + ncursesw**. **Zero pip
installs.** Reads Linux `/proc` directly (no root needed to read). Single
small package, easy to debug.

```sh
python3 -m ytop          # run the TUI (from this repo root)
./bin/ytop               # no-install shim
pip install .            # then: ytop
```

- **Tabs:** Processes · CPU · Memory · Disk · Network · System
- **Process table:** PID, user, state, **CPU%**, **MEM%**, RSS, command — sort,
  filter/search, **tree** view, live refresh
- **Kill/signal:** `SIGTERM` / `SIGKILL` / **custom signal** (name or number),
  confirmation, `EPERM` reporting, **renice**, refuses to kill PID≤1 or itself
- **CPU:** total + per-core bars + sparkline history + load average
- **Memory:** RAM + swap + breakdown
- **Disk:** per-device read/write rate + IOPS + filesystem usage
- **Network:** per-interface down/up rate + totals + errors
- **Popup overlay** mode; **detail popup** per process
- **Theming** (default / mono / gruvbox / nord + overrides), **mouse**, **XDG
  config**, `NO_COLOR`, ASCII fallback, `?` help, **man page**

## Requirements

Linux, Python **≥ 3.11** (3.14 tested), a terminal with ncurses. No packages.

## Usage

```
ytop [--refresh MS] [--tab NAME] [--sort KEY] [--filter STR] [--theme NAME]
     [--config PATH] [--no-mouse] [--no-color] [--no-unicode]
     [--no-kernel-threads] [--tree] [--list-themes]
     [--once] [--once-json] [--settle SEC]
     [--version] [--help]
```

- `ytop --once` — one plain-text snapshot, **no TUI** (great for debugging /
  scripting / `timeout 1 ytop --once`).
- `ytop --once-json` — machine-readable JSON snapshot.

## Keys

```
1-6 / h l / ← → / tab shift-tab   tabs          j ↓ / ↑ / g G / pgup pgdn  move
s sort  S reverse-sort  i invert   c CPU  m MEM  p PID  n name
/ or f filter   t tree             x SIGTERM  K SIGKILL  k custom signal
R renice        enter/d detail     P popup   r refresh   space pause   ? help   q quit
```

Mouse: click tab, click row, scroll wheel, double-click detail.

## Config

`~/.config/ytop/config.toml` (respects `$XDG_CONFIG_HOME`). See
[`examples/config.toml`](examples/config.toml). Missing/broken config never
crashes. `NO_COLOR` honored.

## Layout (easy to debug)

```
ytop/
  cli.py       arg parsing, --once/--once-json, curses.wrapper
  app.py       App state, event loop, keys, mouse, modals, popup, tree
  sampler.py   raw /proc -> snapshots; delta CPU%/rates; pure math
  procfs.py    defensive /proc readers + pure parsers (fixture-testable)
  model.py     dataclasses
  render.py    curses rendering + pure formatting (sparkline/bar/human_*)
  actions.py   kill/signal/renice (Unix permissions, confirm in app)
  config.py    XDG + TOML (tomllib)
  keys.py      keymap
  theme.py     themes
tests/         stdlib unittest; `python3 -m unittest discover -s tests`
```

Data collection never raises on vanished PIDs / EPERM; rendering clips and
never writes the bottom-right cell. `python3 -m ytop --once` exercises the
whole data path with no curses.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

## License

MIT. See [LICENSE](LICENSE).

Part of the **YANTRA** December 2026 project — see
[`../plans/DecemberPlans.md`](../plans/DecemberPlans.md).
