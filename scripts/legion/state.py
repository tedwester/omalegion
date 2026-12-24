"""Small JSON state store shared by the poll, control and Aurora processes.

Each update merges only the caller's changed keys under one file lock.
Atomic replacement lets readers see a complete old or new snapshot.
"""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

STATE_FILE = Path.home() / ".config" / "omarchy" / "legion_state.json"
LOCK_FILE = STATE_FILE.with_suffix(".lock")
DEFAULTS = {
    "overnight": False,
    "overnight_hold_applied": False,
    "gpu_oc": False,
    "touchpad_lock": False,
    "fan_manual": False,
    "fan_curve_default": None,
    "fan_percent": None,
    "kbd_brightness": 5,
    "kbd_last": None,
    "rgb_keyboard_preset": "off",
    "led_logo_state": None,
    "last_platform_profile": None,
    "last_ppd": None,
}


@contextmanager
def _locked():
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOCK_FILE.open("a+") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def load() -> dict:
    data = dict(DEFAULTS)
    try:
        saved = json.loads(STATE_FILE.read_text())
        if isinstance(saved, dict):
            data.update(saved)
    except (OSError, ValueError):
        pass
    return data


def update(changes: dict, *, remove: tuple[str, ...] = ()) -> bool:
    """Persist a partial update; never pass a stale load() snapshot here.

    Failure leaves the previous file intact and is reported to the caller.
    No hardware calls belong inside the state lock.
    """
    tmp = None
    try:
        with _locked():
            merged = load()
            merged.update(changes)
            for key in remove:
                merged.pop(key, None)
            with tempfile.NamedTemporaryFile(
                mode="w", dir=STATE_FILE.parent, prefix=f".{STATE_FILE.name}.",
                delete=False,
            ) as fh:
                tmp = Path(fh.name)
                json.dump(merged, fh)
                fh.flush()
                os.fsync(fh.fileno())
            tmp.replace(STATE_FILE)
        return True
    except OSError:
        return False
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
