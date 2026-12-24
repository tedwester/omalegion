"""Battery charge start/stop thresholds.

Uses the Linux power_supply charge_control_*_threshold ABI, not LLT's
IBMPmDrv IOCTL ChargeThresholdFeature. Keep both paths on one battery and
preserve start < end while changing the pair.
"""

from __future__ import annotations

from pathlib import Path

from .sysfs import safe_write

MIN_PERCENT = 2
MAX_PERCENT = 99
PS = Path("/sys/class/power_supply")


def _ps_paths() -> dict[str, Path]:
    for battery in sorted(PS.glob("*")):
        try:
            if (battery / "type").read_text().strip() != "Battery":
                continue
        except OSError:
            continue
        found: dict[str, Path] = {}
        for name, key in (("charge_control_start_threshold", "start"),
                          ("charge_control_end_threshold", "end")):
            path = battery / name
            if path.is_file():
                found[key] = path
        if "end" in found:
            return found
    return {}


def _paths() -> dict[str, Path]:
    return _ps_paths()


def _read_int(path: Path) -> int | None:
    try:
        return int(path.read_text().strip())
    except (OSError, ValueError):
        return None


def get_thresholds() -> dict:
    paths = _paths()
    if "end" not in paths:
        return {"available": False, "enabled": None, "start": None, "stop": None}
    start = _read_int(paths["start"]) if "start" in paths else None
    stop = _read_int(paths["end"])
    # A disabled firmware threshold is commonly reported as 100.
    enabled = stop is not None and stop < 100
    return {"available": stop is not None, "enabled": enabled,
            "start": start, "stop": stop, "min": MIN_PERCENT, "max": MAX_PERCENT,
            "battery": paths["end"].parent.name, "start_available": "start" in paths}


def set_thresholds(start: int | None, stop: int | None, enabled: bool = True) -> dict:
    paths = _paths()
    if "end" not in paths:
        return {"status": "error", "message": "Charge thresholds are not exposed on this machine"}
    old_start = _read_int(paths["start"]) if "start" in paths else None
    old_stop = _read_int(paths["end"])
    if old_stop is None or ("start" in paths and old_start is None):
        return {"status": "error", "message": "Current charge thresholds could not be read"}
    try:
        start = old_start if start is None else int(start)
        stop = old_stop if stop is None else int(stop)
    except (TypeError, ValueError):
        return {"status": "error", "message": "Bad threshold values"}
    if not enabled:
        start, stop = 0, 100
    if enabled:
        if not MIN_PERCENT <= stop <= MAX_PERCENT or (
            "start" in paths and (start is None or not MIN_PERCENT <= start < stop)
        ):
            return {"status": "error",
                    "message": f"Thresholds must satisfy {MIN_PERCENT} <= start < stop <= {MAX_PERCENT}"}
    targets = {"end": stop}
    order = ["end"]
    if "start" in paths:
        targets["start"] = start
        order = ["end", "start"] if start >= old_stop else ["start", "end"]
    written: list[str] = []
    for key in order:
        if _read_int(paths[key]) == targets[key]:
            continue
        result = safe_write(paths[key], str(targets[key]))
        if result["status"] != "success" or _read_int(paths[key]) != targets[key]:
            return {"status": "error",
                    "message": result.get("message", "Firmware did not accept the charge threshold"),
                    "written": written,
                    "start": _read_int(paths["start"]) if "start" in paths else None,
                    "stop": _read_int(paths["end"])}
        written.append("start" if key == "start" else "stop")
    return {"status": "success", "enabled": stop < 100,
            "start": start if "start" in paths else None, "stop": stop, "written": written}
