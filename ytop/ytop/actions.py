"""Side effects on processes: send signals, renice. Follows Unix permissions.

`kill(2)` on a process you don't own requires root (or CAP_KILL); on failure we
return a human-readable error rather than raising. We never escalate, never
signal PID 0 (process group) or negative pids, and refuse to kill ourselves.
"""

from __future__ import annotations

import os
import signal

# Signals offered in the UI. Map friendly name -> number (portable subset).
def available_signals() -> list[tuple[str, int]]:
    names = [
        "SIGTERM", "SIGKILL", "SIGINT", "SIGHUP", "SIGQUIT", "SIGUSR1",
        "SIGUSR2", "SIGSTOP", "SIGCONT", "SIGABRT", "SIGPIPE", "SIGALRM",
    ]
    out = []
    for n in names:
        sig = getattr(signal, n, None)
        if sig is not None:
            out.append((n, int(sig)))
    return out


def resolve_signal(spec: str) -> tuple[int | None, str | None]:
    """Resolve a signal name ('TERM','SIGTERM','9','KILL') to a number.

    Returns (signum, error). Exactly one is None.
    """
    s = spec.strip().upper()
    if not s:
        return None, "empty signal"
    if s.lstrip("+-").isdigit():
        num = int(s)
        if 1 <= num <= 64:
            return num, None
        return None, f"signal number out of range: {num}"
    name = s if s.startswith("SIG") else "SIG" + s
    sig = getattr(signal, name, None)
    if isinstance(sig, signal.Signals):
        return int(sig), None
    if isinstance(sig, int):
        return sig, None
    # match against known list
    for nm, num in available_signals():
        if nm == name:
            return num, None
    return None, f"unknown signal: {spec!r}"


def send_signal(pid: int, sig: int, protect_self: bool = True) -> str | None:
    """Send `sig` to `pid`. Returns None on success or an error string."""
    if pid <= 1:
        return "refusing to signal pid <= 1"
    if protect_self and pid == os.getpid():
        return "refusing to signal ytop itself"
    try:
        os.kill(pid, sig)
        return None
    except ProcessLookupError:
        return "no such process (it may have exited)"
    except PermissionError:
        return "permission denied (not your process; try as root)"
    except OSError as e:
        return str(e)


def kill_process(pid: int, sig: int = signal.SIGTERM, protect_self: bool = True) -> str | None:
    return send_signal(pid, sig, protect_self)


def kill_tree(pids: list[int], sig: int = signal.SIGTERM) -> list[tuple[int, str]]:
    """Signal a set of pids; returns list of (pid, error) for failures."""
    failures: list[tuple[int, str]] = []
    for pid in pids:
        err = send_signal(pid, sig)
        if err:
            failures.append((pid, err))
    return failures


def renice(pid: int, niceness: int) -> str | None:
    """Set scheduling priority. Lowering nice (more priority) needs root."""
    if pid <= 1:
        return "refusing to renice pid <= 1"
    niceness = max(-20, min(19, int(niceness)))
    try:
        os.setpriority(os.PRIO_PROCESS, pid, niceness)
        return None
    except (AttributeError, NotImplementedError):
        return "renice not supported on this platform"
    except PermissionError:
        return "permission denied (lowering nice needs root)"
    except ProcessLookupError:
        return "no such process"
    except OSError as e:
        return str(e)
