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


def progress(msg: str):
    """One self-overwriting status line (TTY only; not logged)."""
    global _progress_on
    if VERBOSE or not sys.stdout.isatty():
        return
    sys.stdout.write("\r    " + msg[:100].ljust(100))
    sys.stdout.flush()
    _progress_on = True


def _clear_progress():
    global _progress_on
    if _progress_on:
        sys.stdout.write("\r" + " " * 104 + "\r")
        sys.stdout.flush()
        _progress_on = False


def fmt_s(sec: float) -> str:
    sec = int(round(sec))
    if sec < 60:
        return f"{sec}s"
    if sec < 3600:
        return f"{sec // 60}m{sec % 60:02d}"
    return f"{sec // 3600}h{(sec % 3600) // 60:02d}m"
