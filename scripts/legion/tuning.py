"""Advanced firmware tuning exposed by the legion-laptop driver.

The Legion driver exposes these WMI controls through sysfs. Numeric limits
are read-only until this backend has verified model-specific bounds and
units. LLT obtains those from capability data, not a universal wattage cap.
"""

from __future__ import annotations

from pathlib import Path

from .sysfs import read_int, safe_write

BASE = Path("/sys/devices/platform/legion")

CONTROLS = {
    "cpu_oc": ("CPU overclocking enable (EC prerequisite)", 0, 1),
    "gpu_oc": ("GPU overclock", 0, 1),
    "cpu_longterm_powerlimit": ("CPU sustained power (PL1)", None, None),
    "cpu_shortterm_powerlimit": ("CPU burst power (PL2)", None, None),
    "gpu_ctgp_powerlimit": ("GPU CTGP power limit", None, None),
    "gpu_ppab_powerlimit": ("GPU PPAB power limit", None, None),
    "gpu_temperature_limit": ("GPU temperature limit", None, None),
}

# WMI-backed support queries are separate from the writable status nodes.
OC_SUPPORT_NODES = {"cpu_oc": "issupportcpuoc", "gpu_oc": "issupportgpuoc"}


def _oc_supported(key: str) -> bool:
    name = OC_SUPPORT_NODES.get(key)
    if not name:
        return True
    node = _path(name)
    value = read_int(node) if node is not None else None
    return value is not None and value > 0


def _path(name: str) -> Path | None:
    path = BASE / name
    return path if path.is_file() else None


def get_tuning() -> dict:
    result: dict[str, dict] = {}
    for key, (label, minimum, maximum) in CONTROLS.items():
        path = _path(key)
        value = None
        if path:
            try:
                value = int(path.read_text().strip())
            except (OSError, ValueError):
                pass
        available = path is not None and value is not None and _oc_supported(key)
        writable = available and minimum is not None and maximum is not None
        if key in OC_SUPPORT_NODES:
            writable = writable and value in (0, 1)
        result[key] = {"label": label,
                       "available": available, "writable": writable,
                       "reason": "" if writable else
                           "Verified capability, bounds or readable status are unavailable.",
                       "value": value, "min": minimum, "max": maximum}
    return {"available": any(item["available"] for item in result.values()),
            "controls": result}


def set_tuning(key: str, value: int) -> dict:
    if key not in CONTROLS:
        return {"status": "error", "message": f"Unknown tuning control: {key}"}
    label, minimum, maximum = CONTROLS[key]
    path = _path(key)
    if path is None:
        return {"status": "error", "message": f"{label} is not exposed on this machine"}
    if not _oc_supported(key):
        return {"status": "error", "message": f"{label} is not supported by this firmware"}
    if minimum is None or maximum is None:
        return {"status": "error",
                "message": f"{label} is read-only: model-specific limits have not been verified"}
    if read_int(path) not in (0, 1):
        return {"status": "error", "message": f"{label} status could not be verified"}
    try:
        value = int(value)
    except (TypeError, ValueError):
        return {"status": "error", "message": "Bad tuning value"}
    if not minimum <= value <= maximum:
        return {"status": "error", "message": f"{label} must be {minimum}-{maximum}"}
    result = safe_write(path, str(value))
    if result["status"] == "success":
        if read_int(path) != value:
            return {"status": "error", "message": f"Firmware did not apply {label}: {value}"}
        result.update({"key": key, "value": value, "message": f"{label}: {value}"})
    return result
