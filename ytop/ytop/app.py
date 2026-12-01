"""Application state + curses event loop + key/mouse handling.

Single-threaded for easy debugging: sample procfs on a timer, render, read
one key, repeat. All process mutations go through actions.py (confirmed).
"""

from __future__ import annotations

import curses
import os
import time

from . import actions, procfs
from .config import TABS, Config
from .keys import SORT_CYCLE, build_keymap
from .model import SystemSnapshot
from .render import render
from .sampler import Sampler
from .theme import Theme

HISTORY_MAX = 240

# key specs
_SPECIAL = {
    curses.KEY_UP: "up", curses.KEY_DOWN: "down",
    curses.KEY_LEFT: "left", curses.KEY_RIGHT: "right",
    curses.KEY_HOME: "home", curses.KEY_END: "end",
    curses.KEY_PPAGE: "pgup", curses.KEY_NPAGE: "pgdn",
    curses.KEY_BTAB: "backtab", curses.KEY_DC: "del",
    curses.KEY_BACKSPACE: "backspace",
    curses.KEY_ENTER: "enter",
    10: "enter", 13: "enter", 9: "tab", 27: "esc",
    127: "backspace", 8: "backspace", 32: "space",
}


def key_spec(ch: int) -> str | None:
    if ch < 0:
        return None
    if ch in _SPECIAL:
        return _SPECIAL[ch]
    if curses.KEY_F1 <= ch <= curses.KEY_F63:
        return f"f{ch - curses.KEY_F0}"
    if 1 <= ch <= 26:  # Ctrl+letter
        return "C-" + chr(ch + ord("a") - 1)
    if 32 <= ch < 127:
        return chr(ch)
    return None


class App:
    def __init__(self, cfg: Config, version: str = "0.1.0", color: bool = True):
        self.cfg = cfg
        self.version = version
        self.theme = Theme(cfg.theme, dict(cfg.theme_overrides), color_enabled=color and cfg.color)
        self.keymap = build_keymap(cfg.keymap)
        self.refresh_ms = cfg.clamp_refresh()
        self.sampler = Sampler()

        self.snapshot: SystemSnapshot | None = None
        self.tab = cfg.tab if cfg.tab in TABS else "processes"
        self.layout = "dashboard"          # single-frame dashboard | focused
        self.paused = False
        self.running = True

        # processes view state
        self.sort_key = cfg.sort_key
        self.sort_reverse = cfg.sort_reverse
        self.filter = cfg.filter
        self.tree = cfg.tree
        self.show_kernel_threads = cfg.show_kernel_threads
        self.selected = 0
        self.scroll = 0
        self.list_height = 1

        # modal state
        self.mode = "none"           # none|filter|kill_signal|renice|confirm_kill
        self.input_buffer = ""
        self.modal_prompt = ""
        self.pending_kill: tuple[int, int, str] | None = None

        # popup overlay
        self.popup: dict | None = None
        self.show_help = False
        self.popup_enabled = cfg.popup

        # status line
        self.status = ""
        self._status_until = 0.0

        # history for graphs
        self.history: dict[str, list[float]] = {"cpu_total": [], "mem": [], "disk": [], "net": []}

        self._force_refresh = True
        self._last_sample = 0.0
        self.mouse = cfg.mouse
        self.unicode = cfg.unicode
        self.footer_height = 1
        self.self_pid = os.getpid()

    # ------------------------------------------------------------------
    # sampling
    # ------------------------------------------------------------------
    def maybe_sample(self, now: float) -> None:
        if not self._force_refresh and self.paused:
            return
        if self._force_refresh or (now - self._last_sample) * 1000.0 >= self.refresh_ms:
            self.snapshot = self.sampler.snapshot()
            self._last_sample = now
            self._force_refresh = False
            self._update_history(self.snapshot)
            self._clamp_selection()

    def _update_history(self, snap: SystemSnapshot) -> None:
        def push(key: str, val: float) -> None:
            h = self.history.setdefault(key, [])
            h.append(val)
            if len(h) > HISTORY_MAX:
                del h[0:len(h) - HISTORY_MAX]
        push("cpu_total", snap.cpu.total_percent)
        push("mem", snap.mem.used_percent)
        total_io = sum(d.read_rate + d.write_rate for d in snap.disks)
        push("disk", total_io)
        total_net = sum(n.rx_rate for n in snap.nets)
        push("net", total_net)

    def _clamp_selection(self) -> None:
        n = len(self.visible_processes())
        self.selected = max(0, min(self.selected, max(0, n - 1)))

    # ------------------------------------------------------------------
    # process view
    # ------------------------------------------------------------------
    def visible_processes(self):
        if not self.snapshot:
            return []
        procs = list(self.snapshot.processes)
        if not self.show_kernel_threads:
            procs = [p for p in procs if not p.is_kernel_thread]
        f = self.filter.strip().lower()
        if f:
            procs = [p for p in procs if _matches(p, f)]
        procs.sort(key=_sort_key_fn(self.sort_key), reverse=self.sort_reverse)
        if self.tree:
            procs = _ordered_tree(procs)
        return procs

    def tree_indent_map(self) -> dict[int, str]:
        procs = self.visible_processes()
        shown = {p.pid for p in procs}
        children: dict[int, list] = {}
        for p in procs:
            children.setdefault(p.ppid, []).append(p)
        out: dict[int, str] = {}

        def walk(pid_parent: int, depth: int) -> None:
            kids = children.get(pid_parent, [])
            for k in kids:
                if k.pid in out:
                    continue
                out[k.pid] = ("  " * depth) + ("└─" if self.unicode else "+-")
                walk(k.pid, depth + 1)

        roots = [p for p in procs if p.ppid not in shown or p.ppid == p.pid]
        for r in roots:
            out[r.pid] = ""
            walk(r.pid, 1)
        # any not reached
        for p in procs:
            out.setdefault(p.pid, "")
        return out

    def selected_process(self):
        procs = self.visible_processes()
        if not procs:
            return None
        self.selected = max(0, min(self.selected, len(procs) - 1))
        return procs[self.selected]

    # ------------------------------------------------------------------
    # status
    # ------------------------------------------------------------------
    def set_status(self, msg: str, seconds: float = 3.0) -> None:
        self.status = msg
        self._status_until = time.monotonic() + seconds

    def clear_status_if_expired(self, now: float) -> None:
        if self.status and now >= self._status_until:
            self.status = ""

    # ------------------------------------------------------------------
    # key handling
    # ------------------------------------------------------------------
    def handle_key(self, ch: int) -> None:
        now = time.monotonic()
        self.clear_status_if_expired(now)

        if ch == curses.KEY_RESIZE:
            self._force_refresh = True
            return
        if ch == curses.KEY_MOUSE:
            self._handle_mouse()
            return

        # popup has its own minimal key handling
        if self.popup is not None and self.mode == "none":
            if self._handle_popup_key(ch):
                return

        if self.mode != "none":
            self._handle_modal_key(ch)
            return

        spec = key_spec(ch)
        if spec is None:
            return

        # help overlay
        if self.show_help:
            if spec in ("esc", "q", "?", "f1"):
                self.show_help = False
            return

        action = self._match_action(spec)
        if action:
            self._dispatch(action)

    def _match_action(self, spec: str) -> str | None:
        for action, keys in self.keymap.items():
            if spec in keys:
                return action
        return None

    def _dispatch(self, action: str) -> None:
        # quit
        if action == "quit":
            self.running = False; return
        if action == "help":
            self.show_help = not self.show_help; return
        if action == "refresh":
            self._force_refresh = True; return
        if action == "pause":
            self.paused = not self.paused
            self.set_status("paused" if self.paused else "resumed"); return

        # tabs
        if action == "tab_next":
            self._switch_tab(1); return
        if action == "tab_prev":
            self._switch_tab(-1); return
        for i in range(1, 7):
            if action == f"tab_{i}":
                self._goto_tab(i - 1); return

        # navigation
        if action == "move_up":
            self.selected = max(0, self.selected - 1); return
        if action == "move_down":
            n = len(self.visible_processes()); self.selected = min(max(0, n - 1), self.selected + 1); return
        if action == "page_up":
            self.selected = max(0, self.selected - max(1, self.list_height)); return
        if action == "page_down":
            n = len(self.visible_processes()); self.selected = min(max(0, n - 1), self.selected + max(1, self.list_height)); return
        if action == "home":
            self.selected = 0; return
        if action == "end":
            self.selected = max(0, len(self.visible_processes()) - 1); return

        # popup toggle
        if action == "popup_toggle":
            self._toggle_popup(); return

        # progressive disclosure: interacting with a tab opens full-info popup
        if action == "tab_detail":
            self._open_tab_popup(); return
        if action == "detail":
            self._open_interactive(); return

        if self.tab != "processes":
            return

        # --- processes-only actions ---
        if action == "sort_next":
            self._cycle_sort(1); return
        if action == "sort_prev":
            self._cycle_sort(-1); return
        if action == "sort_reverse":
            self.sort_reverse = not self.sort_reverse; return
        if action == "sort_cpu": self._set_sort("cpu"); return
        if action == "sort_mem": self._set_sort("mem"); return
        if action == "sort_pid": self._set_sort("pid"); return
        if action == "sort_name": self._set_sort("name"); return
        if action == "tree":
            self.tree = not self.tree; return
        if action == "filter":
            self._enter_mode("filter", "filter: ", self.filter); return
        if action == "filter_clear":
            self.filter = ""; self.selected = 0; return
        if action == "kill_term":
            self._begin_kill(actions_signal("SIGTERM")); return
        if action == "kill_kill":
            self._begin_kill(actions_signal("SIGKILL")); return
        if action == "kill_signal":
            self._enter_mode("kill_signal", "signal (name/number, e.g. TERM/9): ", ""); return
        if action == "renice":
            p = self.selected_process()
            if p:
                self._enter_mode("renice", f"renice pid {p.pid} to [-20..19]: ", str(p.nice))
            return
        # (detail handled above as progressive-disclosure popup)

    # -- tabs --
    def _switch_tab(self, delta: int) -> None:
        i = TABS.index(self.tab) if self.tab in TABS else 0
        self.tab = TABS[(i + delta) % len(TABS)]

    def _goto_tab(self, i: int) -> None:
        if 0 <= i < len(TABS):
            self.tab = TABS[i]

    # -- sorting --
    def _set_sort(self, key: str) -> None:
        self.sort_key = key; self.selected = 0

    def _cycle_sort(self, delta: int) -> None:
        try:
            i = SORT_CYCLE.index(self.sort_key)
        except ValueError:
            i = 0
        self.sort_key = SORT_CYCLE[(i + delta) % len(SORT_CYCLE)]
        self.selected = 0

    # -- kill --
    def _begin_kill(self, sig: int | None) -> None:
        p = self.selected_process()
        if p is None:
            self.set_status("no process selected"); return
        if p.pid == self.self_pid:
            self.set_status("refusing to kill ytop itself"); return
        if sig is None:
            return
        self.pending_kill = (p.pid, sig, p.name)
        signame = _sig_name(sig)
        if self.cfg.confirm_kill:
            self._enter_mode("confirm_kill", f"Send {signame} to {p.pid} ({p.name})? [y/N] ", "")
        else:
            self._do_kill()

    def _do_kill(self) -> None:
        if not self.pending_kill:
            return
        pid, sig, name = self.pending_kill
        err = actions.send_signal(pid, sig)
        if err:
            self.set_status(f"kill {pid} failed: {err}", 5.0)
        else:
            self.set_status(f"sent {_sig_name(sig)} to {pid} ({name})", 3.0)
            self._force_refresh = True
        self.pending_kill = None

    # -- modal input --
    def _enter_mode(self, mode: str, prompt: str, initial: str) -> None:
        self.mode = mode
        self.modal_prompt = prompt
        self.input_buffer = initial

    def _handle_modal_key(self, ch: int) -> None:
        spec = key_spec(ch)

        if self.mode == "confirm_kill":
            if spec in ("y", "Y", "enter"):
                self.mode = "none"; self._do_kill()
            elif spec in ("n", "N", "esc", "q", "space"):
                self.mode = "none"; self.pending_kill = None; self.set_status("cancelled")
            return

        # text-input modes
        if spec == "esc":
            mode = self.mode
            self.mode = "none"; self.input_buffer = ""
            if mode == "filter":
                self.filter = ""; self.selected = 0
            return
        if spec == "enter":
            self._submit_modal(); return
        if spec == "backspace":
            self.input_buffer = self.input_buffer[:-1]
            if self.mode == "filter":
                self.filter = self.input_buffer; self.selected = 0
            return
        if spec == "C-u":
            self.input_buffer = ""
            if self.mode == "filter":
                self.filter = ""; self.selected = 0
            return
        # printable
        if ch >= 32 and ch < 127:
            self.input_buffer += chr(ch)
            if self.mode == "filter":
                self.filter = self.input_buffer; self.selected = 0
        elif ch == curses.KEY_BACKSPACE or ch == 127 or ch == 8:
            self.input_buffer = self.input_buffer[:-1]
            if self.mode == "filter":
                self.filter = self.input_buffer; self.selected = 0

    def _submit_modal(self) -> None:
        mode = self.mode
        buf = self.input_buffer.strip()
        self.mode = "none"
        if mode == "filter":
            self.filter = buf; self.selected = 0; return
        if mode == "kill_signal":
            p = self.selected_process()
            if p is None:
                return
            sig, err = actions.resolve_signal(buf or "TERM")
            if err:
                self.set_status(err, 4.0); return
            self.pending_kill = (p.pid, sig, p.name)
            if self.cfg.confirm_kill:
                self._enter_mode("confirm_kill",
                                 f"Send {_sig_name(sig)} to {p.pid} ({p.name})? [y/N] ", "")
            else:
                self._do_kill()
            return
        if mode == "renice":
            p = self.selected_process()
            if p is None:
                return
            try:
                val = int(buf)
            except ValueError:
                self.set_status("nice must be an integer -20..19"); return
            err = actions.renice(p.pid, val)
            if err:
                self.set_status(f"renice failed: {err}", 4.0)
            else:
                self.set_status(f"reniced {p.pid} to {val}", 3.0); self._force_refresh = True
            return

    # -- popup --
    def _handle_popup_key(self, ch: int) -> bool:
        spec = key_spec(ch)
        assert self.popup is not None
        if spec in ("esc", "q", "P", "popup_close"):
            self.popup = None; return True
        if spec in ("down", "j"):
            self.popup["scroll"] = min(self.popup.get("scroll", 0) + 1,
                                       max(0, len(self.popup.get("lines", [])) - 1)); return True
        if spec in ("up", "k"):
            self.popup["scroll"] = max(0, self.popup.get("scroll", 0) - 1); return True
        if spec in ("pgdn",):
            self.popup["scroll"] += 10; return True
        if spec in ("pgup",):
            self.popup["scroll"] = max(0, self.popup.get("scroll", 0) - 10); return True
        return True  # swallow keys while popup open

    def _toggle_popup(self) -> None:
        if self.popup is not None:
            self.popup = None; return
        lines = []
        if self.snapshot:
            for p in sorted(self.snapshot.processes, key=lambda p: p.cpu_percent, reverse=True):
                lines.append(f"{p.pid:>7} {p.user:<10.10} {p.cpu_percent:5.1f}% "
                             f"{p.mem_percent:5.1f}% {p.name}")
        self.popup = {"title": f"running processes ({len(lines)})", "lines": lines, "scroll": 0}

    def _open_interactive(self) -> None:
        """Progressive disclosure: interacting opens full-info popup."""
        if self.tab == "processes":
            self._open_detail()
        else:
            self._open_tab_popup()

    def _open_tab_popup(self) -> None:
        snap = self.snapshot
        if snap is None:
            return
        if self.tab == "processes":
            self._open_detail(); return
        lines: list = []
        title = ""
        if self.tab == "cpu":
            title = "CPU — full"
            c = snap.cpu
            lines += [
                (f"Total CPU  {c.total_percent:.1f}%", "cpu"),
                (f"Load avg   {c.load1:.2f} {c.load5:.2f} {c.load15:.2f}", "warn"),
                (f"Model      {c.model}", "text"),
                (f"Core count {c.core_count}", "text"),
                (f"Processes  {snap.process_count}", "text"),
                (f"Threads    {snap.thread_count}", "text"),
                ("", None), ("— per-core % —", "accent"),
            ]
            for i, u in enumerate(c.per_core):
                mhz = c.mhz[i] if i < len(c.mhz) else None
                lines.append((f"cpu{i:<3} {u:5.1f}%   {mhz:.0f} MHz" if mhz else f"cpu{i:<3} {u:5.1f}%",
                              "ok" if u < 60 else "warn" if u < 85 else "crit"))
            hist = self.history.get("cpu_total", [])
            if hist:
                lines += [("", None), (f"recent total: min {min(hist):.0f} max {max(hist):.0f} "
                                        f"avg {sum(hist)/len(hist):.0f}", "dim")]
        elif self.tab == "memory":
            title = "Memory — full"
            m = snap.mem
            for k, v, role in [
                ("Total", _hb(m.total), "text"), ("Used", f"{_hb(m.used)} ({m.used_percent:.1f}%)", "mem"),
                ("Available", _hb(m.available), "ok"), ("Free", _hb(m.free), "text"),
                ("Buffers", _hb(m.buffers), "dim"), ("Cached", _hb(m.cached), "dim"),
                ("Shared", _hb(m.shared), "dim"),
                ("Swap total", _hb(m.swap_total), "text"),
                ("Swap used", f"{_hb(m.swap_used)} ({m.swap_percent:.1f}%)", "disk"),
                ("Swap free", _hb(m.swap_free), "text"),
            ]:
                lines.append((f"{k:<12} {v}", role))
            top = sorted(snap.processes, key=lambda p: p.rss_bytes, reverse=True)[:10]
            lines += [("", None), ("— top by RSS —", "accent")]
            for p in top:
                lines.append((f"{p.pid:>7} {p.user:<10.10} {_hb(p.rss_bytes):>9}  {p.name}", "mem"))
        elif self.tab == "disk":
            title = "Disk — full"
            lines.append(("— devices —", "accent"))
            for d in snap.disks:
                lines += [
                    (f"{d.name}", "title"),
                    (f"  read {_hbr(d.read_rate)}  write {_hbr(d.write_rate)}", "disk"),
                    (f"  r-iops {d.reads_per_sec:.1f}  w-iops {d.writes_per_sec:.1f}  queued {d.ios_in_progress}", "dim"),
                    (f"  total read {_hb(d.read_bytes_total)}  total write {_hb(d.write_bytes_total)}", "dim"),
                ]
            lines += [("", None), ("— filesystems —", "accent")]
            for fs in snap.filesystems:
                lines.append((f"{fs.mountpoint}  {fs.fstype}  "
                              f"{_hb(fs.used)}/{_hb(fs.total)}  {fs.percent:.1f}%  avail {_hb(fs.free)}",
                              "ok" if fs.percent < 60 else "warn" if fs.percent < 85 else "crit"))
        elif self.tab == "network":
            title = "Network — full"
            for n in snap.nets:
                lines += [
                    (n.name + (f" [{n.state}]" if n.state else ""), "title"),
                    (f"  down {_hbr(n.rx_rate)}  up {_hbr(n.tx_rate)}", "net"),
                    (f"  total down {_hb(n.rx_total)}  up {_hb(n.tx_total)}", "dim"),
                    (f"  packets rx {n.rx_packets} tx {n.tx_packets}  errs rx {n.rx_errs} tx {n.tx_errs}  "
                     f"drop rx {n.rx_drop} tx {n.tx_drop}", "dim"),
                ]
                if n.mac or n.mtu or n.speed:
                    lines.append((f"  mac {n.mac or '-'}  mtu {n.mtu or '-'}  speed {n.speed or '-'}", "dim"))
        elif self.tab == "system":
            title = "System — full"
            s = snap.system; c = snap.cpu; m = snap.mem
            for k, v in [
                ("Hostname", s.hostname), ("OS", s.os_name), ("Kernel", s.kernel), ("Arch", s.arch),
                ("Uptime", s.uptime_human), ("Boot time", str(s.boot_time)),
                ("Load", f"{c.load1:.2f} {c.load5:.2f} {c.load15:.2f}"),
                ("CPU model", s.cpu_model), ("CPUs", str(s.cpu_count)),
                ("Total RAM", _hb(m.total)), ("Used RAM", _hb(m.used)), ("Available", _hb(m.available)),
                ("Swap", f"{_hb(m.swap_used)}/{_hb(m.swap_total)}"),
                ("Processes", str(snap.process_count)), ("Threads", str(snap.thread_count)),
                ("Users", str(s.user_count)), ("ytop PID", str(self.self_pid)),
                ("Refresh", f"{self.refresh_ms} ms"), ("Theme", self.theme.name),
            ]:
                lines.append((f"{k:<12} {v}", "text"))
        else:
            title = self.tab
            lines = [("(no detail)", "dim")]

        self.popup = {"title": title, "lines": lines, "scroll": 0}

    def _open_detail(self) -> None:
        p = self.selected_process()
        if p is None:
            return
        io = procfs.read_process_io(p.pid)
        fd = procfs.read_process_fd_count(p.pid)
        cgroup = procfs.read_process_cgroup(p.pid)
        started = procfs.read_btime() + int(p.start_time_ticks / procfs.HZ)
        lines = [
            f"PID            {p.pid}",
            f"PPID           {p.ppid}",
            f"Name           {p.name}",
            f"User           {p.user}",
            f"State          {p.state} ({p.state_name})",
            f"Command        {p.cmdline_display}",
            f"CPU%           {p.cpu_percent:.1f}",
            f"MEM%           {p.mem_percent:.2f}",
            f"RSS            {p.rss_bytes} bytes",
            f"VMS            {p.vms_bytes} bytes",
            f"Threads        {p.num_threads}",
            f"Nice           {p.nice}",
            f"TTY            {p.tty_nr}",
            f"Open FDs       {fd}",
            f"Start time     {started}",
            f"IO read        {io.get('read_bytes', p.read_bytes)} bytes",
            f"IO write       {io.get('write_bytes', p.write_bytes)} bytes",
            f"IO read rate   {p.io_read_rate:.1f} B/s",
            f"IO write rate  {p.io_write_rate:.1f} B/s",
            f"rchar          {io.get('rchar', 0)}",
            f"wchar          {io.get('wchar', 0)}",
            f"CGroup         {cgroup or '-'}",
            f"Kernel thread  {p.is_kernel_thread}",
        ]
        self.popup = {"title": f"process {p.pid} ({p.name})", "lines": lines, "scroll": 0}

    # -- mouse --
    def _handle_mouse(self) -> None:
        try:
            _id, mx, my, _mz, bstate = curses.getmouse()
        except curses.error:
            return
        # scroll wheel
        if bstate & curses.BUTTON4_PRESSED:
            self.selected = max(0, self.selected - 3); return
        if bstate & getattr(curses, "BUTTON5_PRESSED", 0):
            n = len(self.visible_processes()); self.selected = min(max(0, n - 1), self.selected + 3); return
        # click
        clicked = bstate & (curses.BUTTON1_CLICKED | curses.BUTTON1_PRESSED | curses.BUTTON1_DOUBLE_CLICKED)
        if not clicked:
            return
        if my == 1:  # tab bar
            # find tab under x
            x = 1
            for i, (key, label) in enumerate(_TABS_ORDER, start=1):
                txt = f" {i} {label} "
                if x <= mx < x + len(txt):
                    if self.tab == key:
                        self._open_tab_popup()   # click active tab -> full popup
                    else:
                        self.tab = key
                    return
                x += len(txt) + 1
            return
        if self.tab == "processes" and my >= 3:
            row = my - 3
            idx = self.scroll + row
            n = len(self.visible_processes())
            if 0 <= idx < n:
                if self.selected == idx and bstate & curses.BUTTON1_DOUBLE_CLICKED:
                    self._open_detail()
                self.selected = idx

    # ------------------------------------------------------------------
    # curses plumbing
    # ------------------------------------------------------------------
    def run(self, stdscr) -> None:
        _setup_curses(stdscr, self)
        # initial sample (two ticks so CPU% is real immediately)
        self.snapshot = self.sampler.snapshot()
        self._last_sample = time.monotonic()
        self._update_history(self.snapshot)

        while self.running:
            now = time.monotonic()
            self.maybe_sample(now)
            self.clear_status_if_expired(now)
            render(stdscr, self)
            stdscr.timeout(50)
            try:
                ch = stdscr.getch()
            except KeyboardInterrupt:
                break
            if ch != -1:
                try:
                    self.handle_key(ch)
                except curses.error:
                    pass


def _setup_curses(stdscr, app: App) -> None:
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    stdscr.keypad(True)
    try:
        curses.noecho()
    except curses.error:
        pass
    try:
        curses.cbreak()
    except curses.error:
        pass
    try:
        curses.meta(True)
    except curses.error:
        pass
    try:
        curses.set_escdelay(25)
    except (curses.error, AttributeError):
        pass
    if app.mouse:
        try:
            curses.mousemask(curses.ALL_MOUSE_EVENTS | curses.REPORT_MOUSE_POSITION)
            curses.mouseinterval(0)
        except curses.error:
            app.mouse = False
    app.theme.apply(curses)
    try:
        stdscr.bkgd(" ", app.theme.attr(curses, "text"))
    except curses.error:
        pass


def _matches(p, needle: str) -> bool:
    n = needle.lower()
    return (n in p.name.lower() or n in p.cmdline.lower()
            or n in p.user.lower() or n in str(p.pid))


def _sort_key_fn(key: str):
    if key == "cpu":
        return lambda p: p.cpu_percent
    if key == "mem":
        return lambda p: p.mem_percent
    if key == "pid":
        return lambda p: p.pid
    if key == "name":
        return lambda p: p.name.lower()
    if key == "user":
        return lambda p: p.user.lower()
    if key == "state":
        return lambda p: p.state
    if key == "ppid":
        return lambda p: p.ppid
    if key == "threads":
        return lambda p: p.num_threads
    if key == "command":
        return lambda p: p.cmdline_display.lower()
    if key == "io":
        return lambda p: p.io_read_rate + p.io_write_rate
    return lambda p: p.cpu_percent


def _ordered_tree(procs):
    shown = {p.pid for p in procs}
    children: dict[int, list] = {}
    by_pid = {}
    for p in procs:
        children.setdefault(p.ppid, []).append(p)
        by_pid[p.pid] = p
    out = []
    visited = set()

    def walk(p, depth):
        if p.pid in visited:
            return
        visited.add(p.pid)
        out.append(p)
        for k in sorted(children.get(p.pid, []), key=lambda c: c.pid):
            walk(k, depth + 1)

    roots = [p for p in procs if p.ppid not in shown or p.ppid == p.pid]
    for r in sorted(roots, key=lambda c: c.pid):
        walk(r, 0)
    for p in procs:  # anything not reached (cycles)
        if p.pid not in visited:
            walk(p, 0)
    return out


def _sig_name(sig: int) -> str:
    import signal as _signal
    try:
        return _signal.Signals(sig).name
    except (ValueError, KeyError):
        return f"SIG{sig}"


def actions_signal(name: str) -> int | None:
    sig, _err = actions.resolve_signal(name)
    return sig


_TABS_ORDER = (
    ("processes", "Processes"), ("cpu", "CPU"), ("memory", "Memory"),
    ("disk", "Disk"), ("network", "Network"), ("system", "System"),
)


# formatting helpers for popups
def _hb(n: float) -> str:
    from .render import human_bytes
    return human_bytes(n)


def _hbr(n: float) -> str:
    from .render import human_rate
    return human_rate(n)
