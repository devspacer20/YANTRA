# ytop

**ytop — btop-inspired terminal task manager with tabs + popup mode.**
Clean, **colored**, minimalistic terminal UI with **progressive disclosure**:
a clean resting view, then **interact to pop up full info**. Runs in any
terminal. Pure Python **standard library + ncursesw**. **Zero pip installs.**
Reads Linux `/proc` directly (no root needed to read). Single small package,
easy to debug.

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
- **Single-frame dashboard** at launch: btop-style **grid of framed, colored portions** (cpu/mem/disk/net/proc/sys) in corners + center, basic info; `--layout focused` for one full portion.
- **Progressive disclosure** (like a browser): minimal resting; **interact**
  (`enter`/`d`, `D`, or click the active tab) → **boxed popup with full info**;
  `P` global popup; `esc`/`q` back. Per-tab + per-process full detail.
- **Colored** (not monotone): per-metric colors, level colors (ok/warn/crit),
  accent, selected, titles; **boxed panels**, **history graphs** (block/area +
  sparkline + braille widgets), meters, scrollbar. `NO_COLOR` + ASCII fallback.
- **Theming** (default / mono / gruvbox / nord + overrides), **mouse**, **XDG
  config**, `?` help, **man page**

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
R renice        enter/d full-info  D tab-popup  P popup  r refresh  space pause  ? help  q quit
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
