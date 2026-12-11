# YANTRA

<div align="center">

**Cool, fast, honest open-source tools for your Linux terminal.**

A student-led co-operative building small, dependency-light CLI and TUI
projects that solve everyday command-line frustrations — one tool at a time.

![Linux](https://img.shields.io/badge/platform-Linux-1793D1?style=flat-square&logo=linux&logoColor=white)
![Python](https://img.shields.io/badge/Python-%E2%89%A5%203.11-3776AB?style=flat-square&logo=python&logoColor=white)
![Rust](https://img.shields.io/badge/Rust-2024-dea584?style=flat-square&logo=rust&logoColor=black)
![License MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)

</div>

---

## Contents

- [Projects](#projects)
- [Which Tool Do I Need?](#which-tool-do-i-need)
- [Quick Start](#quick-start)
- [Repository Layout](#repository-layout)
- [Principles](#principles)
- [Development & Tests](#development--tests)
- [Plans & Roadmap](#plans--roadmap)
- [Contributing](#contributing)
- [License](#license)

## Projects

YANTRA is a monorepo. Each project lives in its own folder, has its own
README, version, and tests, and can be used independently.

| Project | What it is | Stack | Version | Details |
|---|---|---|---|---|
| [**ytop**](#ytop--terminal-task-manager) | btop-inspired terminal task manager with tabs and pop-up detail views | Python ≥ 3.11 · stdlib + ncursesw | `0.1.0` | [`ytop/README.md`](ytop/README.md) |
| [**karya**](#karya--terminal-todo-checklist) | Minimal terminal-only todo checklist with persistent storage | Python ≥ 3.11 · stdlib + ncursesw | `0.1.0` | [`karya/README.md`](karya/README.md) |
| [**neye**](#neye--network-security-toolkit) | Network security toolkit built from scratch — discovery, scanning, fingerprinting | Rust 2024 · Tokio · ratatui | `0.1.0` | [`neye/README.md`](neye/README.md) |
| [**Cogs & Coal**](#cogs--coal--brass-birimgham) | Original industrial engine-building board game inspired by *Brass: Birmingham* | Python · CLI (stdlib) / Pygame 3D | — | [`brass-birimgham/README.md`](brass-birimgham/README.md) |

> **Note on spelling:** the folder for the game is `brass-birimgham/` (kept
> as-is in this repo). The project itself is called **Cogs & Coal**.

---

### ytop — terminal task manager

A btop-inspired task manager that reads Linux `/proc` directly — no root
needed to read, no pip installs. Pure Python standard library + `ncursesw`.

- **Tabs:** Processes · CPU · Memory · Disk · Network · System
- **Process table:** PID, user, state, CPU%, MEM%, RSS, command — sort,
  filter/search, tree view, live refresh
- **Actions:** `SIGTERM` / `SIGKILL` / custom signal with confirmation,
  renice; refuses to kill PID ≤ 1 or itself
- **Progressive disclosure:** clean resting dashboard, press `enter`/`d`, `D`,
  `P`, or click a tab for boxed full-info pop-ups
- **Theming, mouse, `?` help, man page**, XDG config
  (`~/.config/ytop/config.toml`), `NO_COLOR` + ASCII fallback
- Scriptable one-shots: `ytop --once` and `ytop --once-json`

```sh
cd ytop
python3 -m ytop        # TUI
./bin/ytop             # no-install shim
pip install .          # then: ytop
```

### karya — terminal todo checklist

`karya` (कार्य — "task/work") is a clean checkbox checklist for the terminal:
arrow keys to move, `enter` to mark done, `a` to add, `d` to remove. Pure
Python standard library + `ncursesw`, zero pip installs, no network.

- `[x]` / `[ ]` list with scrolling and small-terminal safety
- Persistent tasks at `$XDG_DATA_HOME/karya/tasks.json`
  (default `~/.local/share/karya/tasks.json`); override with `karya --data FILE`
- **Atomic writes**; a corrupt data file is never silently destroyed —
  it's left untouched and backed up to `.bak` before any rewrite

```sh
cd karya
python3 -m karya       # TUI
./bin/karya            # no-install shim
pip install .          # then: karya
```

### neye — network security toolkit

A network security toolkit written from scratch in Rust — no nmap or
Metasploit under the hood. Targets are expanded, probes are sent, and
responses are fingerprinted by `neye` itself.

- **Target parsing:** IPv4/IPv6, CIDR, ranges (`10.0.0.1-50`), hostnames,
  deduplicated and capped by `--max-hosts`
- **Host discovery** (unprivileged TCP ping) and concurrent, rate-limited
  **TCP connect scanning**
- **Service fingerprinting:** banner grabbing plus HTTP/SSH/FTP/SMTP/POP3/
  IMAP/Redis/MySQL signatures with product/version extraction
- Human-readable table or **JSON** output, and a live ratatui **TUI** (`--tui`)
- **Authorization gate:** refuses to run without `--authorized`; optional
  engagement scope pinning in `~/.config/neye/scope.txt`

```sh
cd neye
cargo build --release              # or: make release
./target/release/neye scan 192.168.1.10 --authorized
./target/release/neye scan 192.168.1.0/24 -p 22,80,443 --authorized --json
./target/release/neye discover 192.168.1.0/24 --authorized
```

> ⚠️ **Only scan systems you own or have explicit permission to test.**

### Cogs & Coal — `brass-birimgham/`

An original industrial engine-building game set in the fictional Ashen
Valley, inspired by *Brass: Birmingham* — canals and rails, coal/iron/beer
supply chains, merchant sales, loans, and era income. No original game
assets, map, or rules text are used; the setting and simplified rules are new.

- **CLI version** runs on the Python standard library alone
- **Optional Pygame version**: a first-person, Doom-style raycast 3D view
  over the same engine (needs `pygame`)
- Modes: Single Era, Two Eras, Endless Tycoon · heuristic AI opponents
  (easy / normal / hard) · save/load · AI-vs-AI demo simulation

```sh
cd brass-birimgham
python3 main.py                              # menu
python3 main.py --mode era2 --ai 1           # 2 eras vs 1 AI
python3 main.py --mode endless               # endless tycoon
python3 main.py --demo --seed 42             # AI-vs-AI simulation
python3 main.py --pygame --mode era2 --ai 1  # 3D view (needs pygame)
```

---

## Which Tool Do I Need?

| I want to… | Use |
|---|---|
| See / sort / kill what's running on my machine | [`ytop/`](ytop/README.md) |
| Check CPU, memory, disk, or network usage in the terminal | [`ytop/`](ytop/README.md) |
| Keep a quick todo list without leaving the terminal | [`karya/`](karya/README.md) |
| Discover hosts / scan ports on a network I'm authorized to test | [`neye/`](neye/README.md) |
| Play an industrial strategy board game in the terminal (or in 3D) | [`brass-birimgham/`](brass-birimgham/README.md) |

## Quick Start

```sh
git clone https://github.com/devspacer20/YANTRA.git
cd YANTRA
```

Then pick a project from the table above. In short:

| Project | Run it | Install it |
|---|---|---|
| `ytop` | `cd ytop && python3 -m ytop` | `cd ytop && pip install .` → `ytop` |
| `karya` | `cd karya && python3 -m karya` | `cd karya && pip install .` → `karya` |
| `neye` | `cd neye && cargo run -- --help` | `cd neye && cargo build --release && sudo make install` |
| `Cogs & Coal` | `cd brass-birimgham && python3 main.py` | — (run from the folder; `pip install pygame` only for the 3D view) |

**Requirements:** Linux with a terminal. Python projects need Python ≥ 3.11
and `ncursesw` (part of the standard library on Linux) — no runtime pip
packages. `neye` needs a Rust toolchain ([rustup](https://rustup.rs) recommended).

## Repository Layout

```text
YANTRA/
├── README.md                     # you are here
├── plans/
│   └── DecemberPlans.md          # mission, milestones & long-term roadmap
├── ytop/                         # terminal task manager (Python)
│   ├── ytop/                     #   cli · app · sampler · procfs · render · config …
│   ├── tests/                    #   stdlib unittest suite
│   ├── bin/ytop                  #   no-install launcher
│   ├── docs/ytop.1               #   man page
│   ├── examples/config.toml
│   ├── Makefile · pyproject.toml · README.md · LICENSE
├── karya/                        # terminal todo checklist (Python)
│   ├── karya/                    #   cli · app · model · render · keys · store
│   ├── tests/                    #   stdlib unittest suite
│   ├── bin/karya                 #   no-install launcher
│   ├── Makefile · pyproject.toml · README.md · LICENSE
├── neye/                         # network security toolkit (Rust)
│   ├── src/                      #   cli · target · authz · scheduler · scan · services · tui
│   ├── Cargo.toml · Makefile · README.md · LICENSE
└── brass-birimgham/              # Cogs & Coal — board game (Python)
    ├── main.py                   #   entry point
    ├── src/                      #   content · engine · ai · cli · pygame_app · raycast
    ├── tests/                    #   stdlib unittest suites
    └── README.md
```

## Principles

These are the rules every YANTRA project aims to follow (see
[`plans/DecemberPlans.md`](plans/DecemberPlans.md) for the full vision):

1. **Linux-first, terminal-native.** If it doesn't belong in a terminal, it
   doesn't belong here. Works over SSH, in any terminal emulator, on
   Wayland and X11 alike.
2. **Zero fuss to run.** The Python tools need nothing beyond Python ≥ 3.11
   and the standard library — clone, run, done. No accounts, no telemetry,
   no network calls unless the tool's whole job is networking.
3. **Small, debuggable, honest code.** Pure logic (parsers, models, rules
   engines) is separated from I/O and rendering, so it's testable with
   plain `unittest` / `cargo test` and easy to read.
4. **Respect the platform conventions.** XDG paths
   (`~/.config/<tool>/`, `~/.local/share/<tool>/`), `--help`, `--version`,
   consistent exit codes, `NO_COLOR` support.
5. **Safe by default.** Data files are written atomically and never silently
   clobbered; dangerous actions (kill a process, scan a network) are gated
   behind explicit confirmation/authorization.
6. **Tests ship with the code.** Every project has a test suite; `ytop` also
   runs in CI on Python 3.11–3.14 (see
   [`.github/workflows/ytop-test.yml`](.github/workflows/ytop-test.yml)).

## Development & Tests

```sh
# ytop — terminal task manager
cd ytop && make test            # python3 -m unittest discover -s tests
cd ytop && make once            # one plain-text snapshot, no TUI
cd ytop && make once-json       # one JSON snapshot

# karya — terminal todo
cd karya && make test           # python3 -m unittest discover -s tests

# neye — network security toolkit
cd neye && make test            # cargo test
cd neye && make fmt clippy      # rustfmt + clippy (-D warnings)

# Cogs & Coal
cd brass-birimgham && python3 -m unittest discover -s tests -v
cd brass-birimgham && python3 main.py --demo --seed 42   # full-game smoke test
```

Each project also has convenience targets via `make help` (Python projects)
or its `Makefile` (Rust). Per-project READMEs document layout, keybindings,
flags, and configuration in detail — start there before changing code.

General workflow:

```sh
git clone https://github.com/devspacer20/YANTRA.git
cd YANTRA/<project>             # ytop | karya | neye | brass-birimgham
# read <project>/README.md, hack, run the tests above
```

## Plans & Roadmap

YANTRA began on **2026-12-02** with a December 2026 plan (in
[`plans/DecemberPlans.md`](plans/DecemberPlans.md)): ship a first release of
each core tool, then grow into a co-op that consistently ships quality Linux
tools. Current state:

- ✅ `ytop` — launched (multiple versions through December)
- ✅ `karya` — beta launched
- ✅ `neye` — first release added (Rust)
- ✅ `Cogs & Coal` — CLI + optional Pygame 3D version
- 📋 **Planned** (not yet in this repo): `YANTRA-terminal`, a unified
  `yantra` meta-CLI, packaging (deb / rpm / AUR / Nix), shell completions,
  man pages for every tool, and many more small CLI utilities — see the
  plan document for the full (long) list.

## Contributing

Contributions are welcome — YANTRA is a co-operative, and every tool here
started as one student's side project.

1. Pick a project (or a roadmap item in
   [`plans/DecemberPlans.md`](plans/DecemberPlans.md)) and open an issue
   describing what you want to build or fix.
2. Fork, branch, and follow the existing style of that project — pure logic
   separate from I/O, stdlib-first for Python, docs in the project README.
3. Run the project's tests (see [Development & Tests](#development--tests))
   and make sure they pass before opening a pull request.
4. Keep PRs focused on one project/change where possible, and update the
   relevant README if you change behaviour, flags, or keybindings.

No `CONTRIBUTING.md` / code-of-conduct file exists yet — be kind, be
constructive, and write commit messages that explain *why*.

## License

Per-project licenses apply:

- [`ytop/LICENSE`](ytop/LICENSE), [`karya/LICENSE`](karya/LICENSE),
  [`neye/LICENSE`](neye/LICENSE) — **MIT License** (Copyright © 2026 YANTRA).

  > ⚠️ `brass-birimgham/` has no `LICENSE` file yet — see its
  > [`README.md`](brass-birimgham/README.md) for details, and treat that
  > project as all-rights-reserved until a license is added.

---

<div align="center">

**YANTRA** — *make a change to the CLI.*

Built by a college student, for Linux users everywhere. 🛠️

</div>
