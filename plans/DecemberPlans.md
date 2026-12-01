# 🗓️ YANTRA — December 2026 Plans

> A markdown conversion of [`DecemberPlans.txt`](DecemberPlans.txt) — original text preserved below, plus a full checklist with **much more**: milestones, extra tasks, and acceptance criteria.

---

## 📄 Original Text (verbatim)

```text
So this is YANTRA , a simple company based repo that is here to serve the command line frsutrations in the day to day life of a linux user. We are here to make a change to the CLI, here we mean that this company is going to make a tons of resources built especially for Linux users.

We are here to solve a huge problems in the CLI.
So the day 2026-12-02 marks as a day where the plan of this cmopany had been made by a college student. Now wthout wasting any time lets make some plans for December.

Todos:
1. make a simple task manager ensipred by btop but with the tabs option so that the user will be able to switch the tabs and see the things that are running in pop-up way.
2. a simple terminal named as YANTRA-terminal.
3. a simple todo for the linux command line interface.
```

*(Note: the plain-text original also contains minor typos such as "frsutrations", "cmopany", "ensipred", "wthout", "huge problems" — the verbatim block above preserves the original text; typo-corrected versions appear in the structured sections below.)*

---

## 🎯 What Is YANTRA?

**YANTRA** is a private co-operative company based on providing the best and cool open-source projects for your Linux environment — a company-based repo here to serve the command-line frstrations of day-to-day Linux users.

- [ ] Company-based open-source repo for Linux users 🐧
- [ ] Mission: make a change to the CLI
- [ ] Build tons ofu resources built especially for Linux users
- [ ] Solve huge problems in the CLI
- [ ] Grow YANTRA into a co-op that ships quality tools consistently

---

## 📅 Timeline

- [x] **2026-12-02** — Day the plan of this company was made by a college student
- [ ] Without wasting any time, make December plans (this document)
- [ ] Kick off December goals
- [ ] Review progress at end of December

---

## ✅ Todos (checklist)

### 1️⃣ Task manager — btop-inspired, with tabs
A simple task manager inspired by **btop**, but with a **tabs option** so users can switch tabs and see running things in a **pop-up way**.

- [ ] Name the project
- [ ] Choose implementation language (Rust / Go / C / C++)
- [ ] Core: list processes (PID, name, CPU%, MEM%, user, state, command)
- [ ] Sort processes (CPU, memory, name, PID)
- [ ] Filter / search processes
- [ ] Kill / signal a process (`SIGTERM`, `SIGKILL`, custom signal)
- [ ] **Tabs** support (e.g. Processes / CPU / Memory / Disk / Network / System)
- [ ] **Switch between tabs** with keyboard (←/→, Tab, number keys)
- [ ] **Pop-up window** mode — see running things in an overlay/popup
- [ ] Live refresh / auto-update interval (configurable)
- [ ] CPU usage graph (per-core + total)
- [ ] Memory usage graph (RAM + swap)
- [ ] Disk I/O stats
- [ ] Network I/O stats (per-interface up/down)
- [ ] System info panel (hostname, kernel, uptime, load average)
- [ ] Theming support
- [ ] Mouse support
- [ ] Config file (e.g. `~/.config/<name>/config.toml`)
- [ ] Man page + `--help`
- [ ] Package for common distros (deb / rpm / AUR / nix)

### 2️⃣ YANTRA-terminal
A simple terminal named **YANTRA-terminal**.

- [ ] Name confirmed: **YANTRA-terminal**
- [ ] Choose implementation approach (VTE-based / own renderer / GPU-accelerated)
- [ ] Choose toolkit (GTK / Qt / winit / SDL / TUI fallback)
- [ ] Basic shell spawning (`$SHELL`, login shell option)
- [ ] PTY handling
- [ ] UTF-8 / Unicode rendering
- [ ] Font selection + size
- [ ] Colors / 24-bit truecolor support
- [ ] Theming (color schemes, background, opacity)
- [ ] Tabs in terminal
- [ ] Splits (horizontal / vertical panes)
- [ ] Copy / paste (CLIPBOARD + PRIMARY selection)
- [ ] Scrollback buffer
- [ ] Search in scrollback
- [ ] Keybindings config
- [ ] Window title updates
- [ ] Bracketed paste
- [ ] Clickable URLs
- [ ] Notifications on long-running commands
- [ ] Config file (`~/.config/YANTRA-terminal/...`)
- [ ] Package for common distros

### 3️⃣ Simple CLI todo
A simple todo for the Linux command line interface.

- [ ] Name the project
- [ ] `todo add <task>` — add a task
- [ ] `todo list` — list tasks
- [ ] `todo done <id>` — mark complete
- [ ] `todo undo <id>` — mark incomplete
- [ ] `todo remove <id>` — delete task
- [ ] `todo edit <id>` — edit task
- [ ] Priorities (low / medium / high)
- [ ] Tags / labels
- [ ] Due dates + reminders
- [ ] Projects / lists
- [ ] Recurring tasks
- [ ] Search + filter
- [ ] Sort options
- [ ] Persistent storage (`~/.local/share/...` or plain-text file)
- [ ] Multiple output formats (plain, JSON)
- [ ] Shell completions (bash / zsh / fish)
- [ ] Integration with `YANTRA-terminal`
- [ ] Sync (optional)

---

## 🚀 Many More — Extra Ideas & Plans

Beyond the three core todos, here is **much more** to make YANTRA shine:

### 🧰 Product & Engineering
- [ ] Create a shared design system / branding for YANTRA tools (logo, colors, icons)
- [ ] Set up CI (build, test, lint) with GitHub Actions
- [ ] Enforce formatting + linting (rustfmt / clang-format / etc.)
- [ ] Write unit + integration tests for every project
- [ ] Write documentation site (mdbook / docusaurus)
- [ ] Write man pages for every CLI tool
- [ ] Provide shell completions for bash, zsh, fish
- [ ] Provide a unified `yantra` meta-CLI to launch/manage all YANTRA tools
- [ ] Create `yantra` config directory conventions (`~/.config/yantra/`)
- [ ] Publish releases with changelogs (semantic versioning)
- [ ] Package everything: `.deb`, `.rpm`, AUR, Nix, Flatpak
- [ ] Sign releases / provide checksums
- [ ] Create a `yantra doctor` health-check command
- [ ] Add `--version`, `--help`, and consistent exit codes everywhere

### 👥 Community & Co-operative
- [ ] Write a `CONTRIBUTING.md`
- [ ] Add a Code of Conduct
- [ ] Choose a license (MIT / Apache-2.0 / GPL-3.0 / AGPL-3.0)
- [ ] Open issues for each roadmap item
- [ ] Label issues (good first issue, help wanted, ...)
- [ ] Set up discussions / forum
- [ ] Recruit contributors (the "college student" starts, community continues)
- [ ] Monthly roadmap reviews
- [ ] Keep a public changelog

### 📚 Learning & Growth (college-student-friendly)
- [ ] Write blog posts / devlogs for each milestone
- [ ] Document "why" behind design decisions (ADRs)
- [ ] Pair-programming sessions
- [ ] Track progress in this `plans/` folder

### 🐧 Linux Ecosystem Fit
- [ ] Respect XDG Base Directory spec
- [ ] Support Wayland **and** X11
- [ ] Respect `$XDG_CONFIG_HOME`, `$XDG_DATA_HOME`, `$XDG_CACHE_HOME`
- [ ] Theme integration (read terminal colors / system dark mode)
- [ ] Work on all major distros (Arch, Debian/Ubuntu, Fedora, openSUSE, NixOS)
- [ ] systemd integration where sensible
- [ ] Accessibility (screen readers, keyboard-only use)

### 🧩 More Project Ideas (expand the "tons of resources")
- [ ] `yantra-clip` — clipboard manager CLI
- [ ] `yantra-find` — friendly `find`/`fd` wrapper with previews
- [ ] `yantra-grep` — friendly search with highlighting
- [ ] `yantra-disk` — disk usage analyzer (ncdu-style)
- [ ] `yantra-net` — network monitor / port scanner
- [ ] `yantra-notes` — terminal notes & snippets
- [ ] `yantra-kanban` — kanban board in terminal
- [ ] `yantra-timer` — pomodoro / stopwatch / timer
- [ ] `yantra-cal` — calendar + events in terminal
- [ ] `yantra-logs` — journalctl/log viewer with filtering
- [ ] `yantra-backup` — simple backup tool
- [ ] `yantra-dotfiles` — dotfile manager
- [ ] `yantra-env` — environment variable manager
- [ ] `yantra-ssh` — SSH config helper + connection manager
- [ ] `yantra-pkg` — cross-distro package wrapper
- [ ] `yantra-service` — systemd service helper
- [ ] `yantra-prompt` — shell prompt generator
- [ ] `yantra-theme` — theme switcher for terminal apps
- [ ] `yantra-wall` — wallpaper manager
- [ ] `yantra-notify` — notification sender
- [ ] `yantra-password` — pass-style password store frontend
- [ ] `yantra-wifi` — NetworkManager helper
- [ ] `yantra-blue` — Bluetooth helper
- [ ] `yantra-mount` — mount helper
- [ ] `yantra-trash` — safe trash CLI
- [ ] `yantra-screenshot` — screenshot helper
- [ ] `yantra-color` — color picker + palette tool
- [ ] `yantra-font` — font manager
- [ ] `yantra-battery` — battery status
- [ ] `yantra-weather` — terminal weather
- [ ] `yantra-news` — RSS reader
- [ ] `yantra-mail` — minimal mail client (or helper)
- [ ] `yantra-chat` — terminal chat client helper
- [ ] `yantra-ai` — local LLM CLI helper (optional, offline-first)

---

## 🏁 December 2026 Milestones

- [ ] **Week 1 (Dec 1–7):** Finalize plans, repo scaffolding, pick languages, names
- [ ] **Week 2 (Dec 8–14):** Core MVP of CLI todo + first tab in task manager
- [ ] **Week 3 (Dec 15–21):** YANTRA-terminal MVP spawning a shell
- [ ] **Week 4 (Dec 22–28):** Polish, packaging, docs, release v0.1.0 of each
- [ ] **Dec 29–31:** Retrospective + plan January

---

## ✅ Definition of Done (per project)

- [ ] Feature works on Linux (at least one major distro)
- [ ] `--help` output is clear
- [ ] README with install + usage
- [ ] Screenshots/demo
- [ ] Tests pass in CI
- [ ] Versioned release artifact

---

## 🔗 Related

- [`DecemberPlans.txt`](DecemberPlans.txt) — original plain-text source
- [`../README.md`](../README.md) — repo overview

---

*Converted to Markdown on 2026-12-02 — generated from `plans/DecemberPlans.txt`, original file left untouched. Check boxes as you go!*
