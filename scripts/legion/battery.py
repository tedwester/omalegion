from __future__ import annotations

import time
from pathlib import Path

from . import charge_threshold, state as plugin_state
from .sysfs import first_existing, ideapad_dir, read_text, safe_write

IDEAPAD = ideapad_dir()
LEGION_BASE = Path("/sys/devices/platform/legion")
RAPIDCHARGE = LEGION_BASE / "rapidcharge"
CONSERVATION = LEGION_BASE / "battery_conservation"
NIGHT_START, NIGHT_END = 22, 7

BATTERY_MODES = {
    "rapid": {
        "id": "rapid",
        "sysfs": "Fast",
        "label": "Rapid Charge",
        "desc": "Charges as fast as the adapter allows.",
    },
    "normal": {
        "id": "normal",
        "sysfs": "Standard",
        "label": "Normal",
        "desc": "Standard charge to 100%. Everyday use.",
    },
    "conservation": {
        "id": "conservation",
        "sysfs": "Long_Life",
        "label": "Conservation",
        "desc": "Caps charge around 80% to extend battery lifespan.",
    },
}

SYSFS_TO_MODE = {v["sysfs"]: k for k, v in BATTERY_MODES.items()}


def _bat_dir() -> Path | None:
    return first_existing(*sorted(Path("/sys/class/power_supply").glob("BAT*")))


def _charge_types_path() -> Path | None:
    bat = _bat_dir()
    if bat and (bat / "charge_types").exists():
        return bat / "charge_types"
    return None


def _parse_charge_types(raw: str | None) -> tuple[str | None, list[str]]:
    if not raw:
        return None, []
    current = None
    choices = []
    for token in raw.replace("[", " [").replace("]", "] ").split():
        if token.startswith("[") and token.endswith("]"):
            name = token[1:-1]
            current = name
            choices.append(name)
        else:
            choices.append(token)
    return current, choices


def _is_night(hour: int | None = None) -> bool:
    hour = time.localtime().tm_hour if hour is None else hour
    return hour >= NIGHT_START or hour < NIGHT_END


def _charge_type_state() -> tuple[str | None, list[str]]:
    """Discover charge mode across charge_types, legion-laptop, ideapad_acpi."""
    path = _charge_types_path()
    current, choices = _parse_charge_types(read_text(path) if path else None)
    if current:
        return current, choices

    # legion-laptop exposes two mutually exclusive boolean attributes.
    legion_choices = []
    if CONSERVATION.exists() and read_text(CONSERVATION) in ("0", "1"):
        legion_choices.append("Long_Life")
    if RAPIDCHARGE.exists() and read_text(RAPIDCHARGE) in ("0", "1"):
        legion_choices.append("Fast")
    if legion_choices:
        if read_text(RAPIDCHARGE) == "1":
            return "Fast", ["Fast", "Standard", "Long_Life"]
        if read_text(CONSERVATION) == "1":
            return "Long_Life", ["Fast", "Standard", "Long_Life"]
        return "Standard", ["Fast", "Standard", "Long_Life"]

    if IDEAPAD.exists() and (IDEAPAD / "conservation_mode").is_file():
        raw = read_text(IDEAPAD / "conservation_mode")
        if raw in ("0", "1"):
            return ("Long_Life" if raw == "1" else "Standard"), ["Standard", "Long_Life"]
    return None, []


def _write_charge_type(sysfs_name: str) -> dict:
    """Write a charge mode and verify readback (LLT BatteryFeature behavior)."""
    path = _charge_types_path()
    if path:
        result = safe_write(path, sysfs_name)
        if result["status"] == "success":
            return result
    if sysfs_name == "Fast" and RAPIDCHARGE.exists():
        result = safe_write(RAPIDCHARGE, "1")
        if result["status"] == "success":
            return result
    if sysfs_name == "Long_Life" and CONSERVATION.exists():
        # The driver clears rapid charge before enabling conservation.
        return safe_write(CONSERVATION, "1")
    if sysfs_name == "Standard" and RAPIDCHARGE.exists() and CONSERVATION.exists():
        result = safe_write(CONSERVATION, "0")
        if result["status"] != "success":
            return result
        return safe_write(RAPIDCHARGE, "0")
    if IDEAPAD.exists() and sysfs_name in ("Standard", "Long_Life"):
        return safe_write(IDEAPAD / "conservation_mode", "1" if sysfs_name == "Long_Life" else "0")
    return {"status": "error", "message": "No battery charge-type interface found"}


def apply_overnight_policy(current_sysfs: str | None) -> str | None:
    st = plugin_state.load()
    if not st.get("overnight"):
        if st.get("overnight_hold_applied") and current_sysfs == "Long_Life":
            result = _write_charge_type("Standard")
            if result["status"] == "success" and _charge_type_state()[0] == "Standard":
                plugin_state.update({"overnight_hold_applied": False})
                return "Standard"
        return None

    if current_sysfs == "Fast":
        return None

    if _is_night():
        if current_sysfs != "Long_Life":
            result = _write_charge_type("Long_Life")
            if result["status"] == "success" and _charge_type_state()[0] == "Long_Life":
                # Only claim ownership when we actually changed the mode.
                plugin_state.update({"overnight_hold_applied": current_sysfs != "Long_Life"})
                return "Long_Life"
        return None

    if st.get("overnight_hold_applied") and current_sysfs == "Long_Life":
        result = _write_charge_type("Standard")
        if result["status"] == "success" and _charge_type_state()[0] == "Standard":
            plugin_state.update({"overnight_hold_applied": False})
            return "Standard"
    return None


def get_battery() -> dict:
    bat = {
        "present": False,
        "status": "Unknown",
        "percent": None,
        "ac_connected": False,
        "mode": "normal",
        "mode_label": "Normal",
        "available_modes": [],
        "overnight": False,
        "overnight_active": False,
        "usb_charging": None,
        "capacity_wh": None,
        "full_wh": None,
        "design_wh": None,
        "health_percent": None,
        "cycle_count": None,
        "voltage_now": None,
        "power_now_w": None,
        "model": None,
        "manufacturer": None,
        "thresholds": charge_threshold.get_thresholds(),
    }

    bat_dir = _bat_dir()
    if bat_dir:
        bat["present"] = True
        bat["status"] = read_text(bat_dir / "status") or "Unknown"
        cap = read_text(bat_dir / "capacity")
        energy_now = read_text(bat_dir / "energy_now")
        energy_full = read_text(bat_dir / "energy_full")
        energy_design = read_text(bat_dir / "energy_full_design") or read_text(bat_dir / "energy_design")

        if energy_now and energy_full and energy_full != "0":
            try:
                now_i, full_i = int(energy_now), int(energy_full)
                bat["capacity_wh"] = round(now_i / 1_000_000, 2)
                bat["full_wh"] = round(full_i / 1_000_000, 2)
                bat["percent"] = round((now_i / full_i) * 100, 1)
                if energy_design:
                    design_i = int(energy_design)
                    bat["design_wh"] = round(design_i / 1_000_000, 2)
                    bat["health_percent"] = round((full_i / design_i) * 100, 1)
            except (ValueError, ZeroDivisionError):
                pass
        if bat["percent"] is None and cap and cap.isdigit():
            bat["percent"] = int(cap)

        cycles = read_text(bat_dir / "cycle_count")
        bat["cycle_count"] = int(cycles) if cycles and cycles.isdigit() else None
        bat["model"] = read_text(bat_dir / "model_name")
        bat["manufacturer"] = read_text(bat_dir / "manufacturer")
        voltage = read_text(bat_dir / "voltage_now")
        bat["voltage_now"] = round(int(voltage) / 1_000_000, 3) if voltage and voltage.isdigit() else None
        power = read_text(bat_dir / "power_now")
        bat["power_now_w"] = round(int(power) / 1_000_000, 2) if power and power.isdigit() else None

    from .power import ac_connected
    bat["ac_connected"] = ac_connected()

    current_sysfs, choices = _charge_type_state()
    mode_id = SYSFS_TO_MODE.get(current_sysfs or "", "normal")
    st = plugin_state.load()
    bat["mode"] = mode_id
    bat["mode_label"] = BATTERY_MODES[mode_id]["label"]
    bat["overnight"] = bool(st.get("overnight"))
    bat["overnight_active"] = bool(st.get("overnight") and (
        st.get("overnight_hold_applied") or (_is_night() and current_sysfs != "Fast")))
    bat["available_modes"] = [
        {**info, "selected": info["id"] == mode_id, "available": info["sysfs"] in choices}
        for info in BATTERY_MODES.values() if info["sysfs"] in choices
    ]

    if IDEAPAD.exists() and (IDEAPAD / "usb_charging").is_file():
        usb = read_text(IDEAPAD / "usb_charging")
        bat["usb_charging"] = usb == "1" if usb in ("0", "1") else None

    return bat


def set_battery_mode(mode: str) -> dict:
    info = BATTERY_MODES.get(mode)
    if not info:
        return {"status": "error", "message": f"Unknown battery mode: {mode}"}
    result = _write_charge_type(info["sysfs"])
    if result["status"] == "success":
        # LLT BatteryFeature verifies the mode readback after every change.
        actual, _ = _charge_type_state()
        if actual is not None and actual != info["sysfs"]:
            return {"status": "error",
                    "message": f"Firmware stayed on {actual} instead of {info['sysfs']}"}
        plugin_state.update({"overnight_hold_applied": False})
        result["battery_mode"] = info["label"]
    return result


def set_overnight(enabled: bool) -> dict:
    st = plugin_state.load()
    if not enabled:
        if st.get("overnight_hold_applied"):
            result = _write_charge_type("Standard")
            if result["status"] != "success" or _charge_type_state()[0] != "Standard":
                # Keep ownership so a later poll can retry the restoration.
                return {"status": "error", "message": "Could not restore Standard charging"}
            st["overnight_hold_applied"] = False
    st["overnight"] = bool(enabled)
    plugin_state.update({key: st[key] for key in ("overnight", "overnight_hold_applied")})
    apply_overnight_policy(_charge_type_state()[0])
    return {"status": "success", "overnight": bool(enabled)}


def set_usb_charging(enabled: bool) -> dict:
    if not (IDEAPAD / "usb_charging").is_file():
        return {"status": "error", "message": "Always-on USB is not exposed on this machine"}
    result = safe_write(IDEAPAD / "usb_charging", "1" if enabled else "0")
    if result["status"] == "success":
        result["usb_charging"] = bool(enabled)
    return result
