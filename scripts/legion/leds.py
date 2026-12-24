"""Sysfs LED controls for Lenovo Legion and LOQ laptops.

LLT exposes these through Windows WMI/Lenovo Lighting; Linux exposes the
same hardware as LED class devices. All lookups are by name pattern and
every function degrades to "unavailable" when the node is absent, so the
plugin works on machines that do not have the LED.
"""

from __future__ import annotations

from pathlib import Path

from . import state as plugin_state
from .sysfs import safe_write

LEDS = Path("/sys/class/leds")


def _find(pattern: str) -> Path | None:
    try:
        matches = sorted(LEDS.glob(pattern))
    except OSError:
        return None
    for led in matches:
        name = led.name.lower()
        if any(word in name for word in ("usb", "bluetooth", "hid-")):
            continue
        if (led / "brightness").is_file():
            return led
    return None


def _read(led: Path) -> dict:
    try:
        value = int((led / "brightness").read_text().strip())
        maximum = int((led / "max_brightness").read_text().strip())
    except (OSError, ValueError):
        return {"available": False, "value": None, "max": None}
    return {"available": True, "value": value, "max": maximum,
            "label": led.name, "path": str(led)}


def _write(led: Path, value: int) -> dict:
    maximum = _read(led).get("max")
    if maximum is None:
        return {"status": "error", "message": f"LED {led.name} is not controllable"}
    value = max(0, min(int(maximum), int(value)))
    result = safe_write(led / "brightness", str(value))
    if result["status"] == "success":
        result["value"] = value
    return result


def _tracked_state(flag: str, led: Path) -> bool | None:
    saved = plugin_state.load().get(flag)
    if isinstance(saved, dict) and saved.get("path") == str(led) and isinstance(saved.get("on"), bool):
        return saved["on"]
    return None


def _save_tracked_state(flag: str, led: Path, enabled: bool | None) -> None:
    if enabled is None:
        plugin_state.update({flag: None})
    else:
        plugin_state.update({flag: {"path": str(led), "on": bool(enabled)}})


def _read_toggle(led: Path, flag: str) -> dict:
    state = _read(led)
    if not state.get("available"):
        return {"available": False, "on": None}
    hw_val = state.get("value")
    tracked = _tracked_state(flag, led)
    # Some Legion ECs accept brightness writes (turning the physical LED on/off)
    # while brightness_get continues to read back 0. Keep the toggle visible and
    # use the last written state when hardware reports 0 after a successful write.
    if hw_val and hw_val > 0:
        state["on"] = True
    elif tracked is not None:
        state["on"] = tracked
    else:
        state["on"] = False
    return state


def _write_toggle(led: Path, enabled: bool, flag: str, label: str) -> dict:
    target = 1 if enabled else 0  # LLT: Off / On
    result = _write(led, target)
    if result["status"] != "success":
        return result
    actual = _read(led).get("value")
    if actual == target:
        # Hardware readback works; no software override needed.
        _save_tracked_state(flag, led, None)
        result["method"] = "verified"
    else:
        # Kernel accepted the write, but EC readback does not reflect it.
        # Track the written state so the toggle stays usable and accurate.
        _save_tracked_state(flag, led, bool(enabled))
        result["method"] = "tracked"
    result["on"] = bool(enabled)
    result["message"] = f"{label} on" if enabled else f"{label} off"
    return result


def panel_logo_backlight() -> dict:
    """LLT PanelLogoBacklightFeature (YL logo backlight on Linux)."""
    led = _find("*ylogo*")
    if led is None:
        return {"available": False, "on": None}
    return _read_toggle(led, "led_logo_state")


def set_panel_logo_backlight(enabled: bool) -> dict:
    led = _find("*ylogo*")
    if led is None:
        return {"status": "error", "message": "Logo backlight is not present on this machine"}
    return _write_toggle(led, enabled, "led_logo_state", "Logo backlight")


def keyboard_backlight() -> dict:
    """White backlight on non-Spectrum Legion/LOQ keyboards (LLT WhiteKeyboard*)."""
    led = _find("*kbd_backlight*")
    if led is None:
        return {"available": False, "level": None, "max": None}
    state = _read(led)
    state["level"] = state.get("value")
    return state


def set_keyboard_backlight(level: int) -> dict:
    led = _find("*kbd_backlight*")
    if led is None:
        return {"status": "error", "message": "Keyboard backlight is not exposed on this machine"}
    result = _write(led, int(level))
    if result["status"] == "success":
        if _read(led).get("value") != int(level):
            return {"status": "error", "message": "Firmware did not apply the keyboard brightness"}
        result["level"] = int(level)
    return result
