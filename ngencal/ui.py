"""Terminal output: one line per step by default, details with -v, everything in the run log."""

import sys
import time
from pathlib import Path

VERBOSE = False
_log = None  # open file: the current run's log (gets every line, verbose or not)


def set_log(path: Path | None):
    global _log
    if _log:
        _log.close()
    _log = open(path, "a") if path else None


def _write_log(msg: str):
    if _log:
        _log.write(time.strftime("%H:%M:%S ") + msg + "\n")
        _log.flush()


def info(msg: str):
    """Always shown."""
    _clear_progress()
    print(msg, flush=True)
    _write_log(msg)


def detail(msg: str):
    """Shown with -v; always logged."""
    if VERBOSE:
        _clear_progress()
        print("    " + msg, flush=True)
    _write_log("  " + msg)


def warn(msg: str):
    _clear_progress()
    print(f"  ! {msg}", flush=True)
    _write_log("WARNING " + msg)


_progress_on = False
_progress_last = 0.0
_progress_t0 = None
PROGRESS_EVERY = 10.0  # seconds between status-line updates


def progress_reset():
    """Call at the start of a step: restarts the elapsed clock and shows the next update at once."""
    global _progress_last, _progress_t0
    _progress_last, _progress_t0 = 0.0, time.time()


def progress(msg: str):
    """One self-overwriting status line (TTY only; not logged), at most every PROGRESS_EVERY s."""
    global _progress_on, _progress_last
    if VERBOSE or not sys.stdout.isatty():
        return
    now = time.time()
    if now - _progress_last < PROGRESS_EVERY:
        return
    _progress_last = now
    import shutil
    width = shutil.get_terminal_size((80, 20)).columns - 1
    el = f"[{fmt_s(now - _progress_t0)}] " if _progress_t0 else ""
    line = ("    " + el + " ".join(msg.split()))[:width]  # one row only: no wrapping, no tabs/CRs
    sys.stdout.write("\r" + line.ljust(width))
    sys.stdout.flush()
    _progress_on = True


def _clear_progress():
    global _progress_on
    if _progress_on:
        import shutil
        width = shutil.get_terminal_size((80, 20)).columns - 1
        sys.stdout.write("\r" + " " * width + "\r")
        sys.stdout.flush()
        _progress_on = False


def fmt_s(sec: float) -> str:
    sec = int(round(sec))
    if sec < 60:
        return f"{sec}s"
    if sec < 3600:
        return f"{sec // 60}m{sec % 60:02d}"
    return f"{sec // 3600}h{(sec % 3600) // 60:02d}m"
