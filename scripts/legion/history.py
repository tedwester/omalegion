"""Bounded rolling telemetry history for the in-panel charts."""

from __future__ import annotations

import fcntl
import json
import tempfile
from pathlib import Path

HISTORY_FILE = Path.home() / ".config" / "omarchy" / "legion_history.json"
LOCK_FILE = HISTORY_FILE.with_suffix(".lock")
MAX_HISTORY = 30
KEYS = ("temps", "fan_rpm", "gpu_temp")


def _sanitize(loaded: object) -> dict[str, list[float]]:
    result: dict[str, list[float]] = {key: [] for key in KEYS}
    if not isinstance(loaded, dict):
        return result
    for key in KEYS:
        series = loaded.get(key)
        if not isinstance(series, list):
            continue
        for item in series[-MAX_HISTORY:]:
            if isinstance(item, (int, float)) and not isinstance(item, bool):
                result[key].append(float(item))
    return result


def _number(value: object) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def update(thermals: dict, fans: dict, gpu: dict) -> dict:
    tmp = None
    try:
        LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOCK_FILE.open("a+") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                try:
                    history = _sanitize(json.loads(HISTORY_FILE.read_text()))
                except (OSError, ValueError):
                    history = {key: [] for key in KEYS}
                history["temps"].append(_number(thermals.get("cpu_package")))
                history["fan_rpm"].append(_number(fans.get("rpm")))
                history["gpu_temp"].append(_number(gpu.get("temp")))
                for key in KEYS:
                    history[key] = history[key][-MAX_HISTORY:]
                with tempfile.NamedTemporaryFile(
                    mode="w", dir=HISTORY_FILE.parent,
                    prefix=f".{HISTORY_FILE.name}.", delete=False,
                ) as fh:
                    tmp = Path(fh.name)
                    json.dump(history, fh)
                    fh.flush()
                tmp.replace(HISTORY_FILE)
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        return history
    except OSError:
        return history if "history" in locals() else {key: [] for key in KEYS}
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
