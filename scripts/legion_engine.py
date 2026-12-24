#!/usr/bin/env python3
from __future__ import annotations

import fcntl
import json
import sys
import time
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import capabilities as caps_probe  # noqa: E402

from legion import (  # noqa: E402
    deactivate_dgpu,
    get_battery,
    get_fans,
    get_gpu,
    get_input,
    get_lighting,
    get_power,
    get_system,
    get_thermals,
    install_privileged,
    set_backlight,
    set_battery_mode,
    set_fan_mode,
    set_fan_point,
    set_fan_speed,
    set_flip_to_start,
    set_fn_lock,
    set_fullspeed,
    set_gpu_mode,
    set_gpu_oc,
    set_gsync,
    set_keyboard_brightness,
    set_keyboard_effect,
    set_keyboard_keys,
    set_keyboard_param,
    set_keyboard_power,
    set_keyboard_profile,
    set_microphone_mute,
    set_overnight,
    set_power,
    set_ppt,
    set_speaker_mute,
    set_speaker_volume,
    set_touchpad_lock,
    set_usb_charging,
    update_history,
)
from legion.battery import BATTERY_MODES, apply_overnight_policy  # noqa: E402
from legion.lighting import (  # noqa: E402
    aurora_start as lighting_aurora_start,
    aurora_stop as lighting_aurora_stop,
    set_legacy_level, set_legacy_preset, set_logo,
)
from legion import set_thresholds, set_tuning  # noqa: E402


def collect_all() -> dict:
    system = get_system()
    power = get_power()
    fans = get_fans()
    thermals = get_thermals()
    gpu = get_gpu()
    battery = get_battery()
    # Explicit overnight policy step (nightly hold / morning restore). This
    # is the only poll-time write; get_battery() itself stays read-only.
    # apply_overnight_policy() is idempotent: it writes at most once per
    # day/night transition.
    applied = apply_overnight_policy(
        BATTERY_MODES.get(battery.get("mode"), {}).get("sysfs")
    )
    if applied:
        battery = get_battery()
    controls = get_input()
    lighting = get_lighting()
    history = update_history(thermals, fans, gpu)
    try:
        caps = caps_probe.collect()
    except Exception:
        caps = {}
    return {
        "system": system,
        "power": power,
        "fans": fans,
        "thermals": thermals,
        "gpu": gpu,
        "battery": battery,
        "input": controls,
        "lighting": lighting,
        "history": history,
        "caps": caps,
    }


def _flag(value: str) -> bool:
    return value.lower() in ("1", "true", "on", "yes")


def _to_int(value: str) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def dispatch(argv: list[str]) -> dict:
    # Defensive: QML signal marshaling once stringified ["--set-power", "x"]
    # into a single comma-joined arg ("--set-power,x"). Split it back so the
    # action is never "Unknown action: --set-power,balanced".
    if len(argv) == 1 and "," in argv[0]:
        argv = [part for part in argv[0].split(",") if part != ""]
    action = argv[0] if argv else ""
    arg = argv[1] if len(argv) > 1 else None
    arg2 = argv[2] if len(argv) > 2 else None

    if action == "--set-power" and arg:
        return set_power(arg)
    if action == "--set-ppt" and arg and arg2:
        return set_ppt(arg, arg2)
    if action == "--set-battery-mode" and arg:
        return set_battery_mode(arg)
    if action == "--set-thresholds":
        start = _to_int(arg)
        stop = _to_int(arg2)
        if start is None or stop is None:
            return {"status": "error", "message": "Bad threshold values"}
        return set_thresholds(start, stop)
    if action == "--clear-thresholds":
        return set_thresholds(None, None, enabled=False)
    if action == "--set-overnight" and arg:
        return set_overnight(_flag(arg))
    if action == "--set-usb-charging" and arg:
        return set_usb_charging(_flag(arg))
    if action == "--set-fn-lock" and arg:
        return set_fn_lock(_flag(arg))
    if action == "--set-backlight" and arg:
        level = _to_int(arg)
        if level is None:
            return {"status": "error", "message": "Bad backlight level"}
        return set_backlight(level)
    if action == "--set-gpu-mode" and arg:
        return set_gpu_mode(arg)
    if action == "--deactivate-dgpu":
        force = arg and arg.lower() in ("1", "true", "force", "kill", "yes")
        return deactivate_dgpu(kill_processes=force)
    if action == "--set-gpu-oc" and arg:
        return set_gpu_oc(_flag(arg))
    if action == "--set-fan-mode" and arg:
        return set_fan_mode(arg.lower() in ("auto", "1", "true"))
    if action == "--set-fan-speed" and arg:
        percent = _to_int(arg)
        if percent is None:
            return {"status": "error", "message": "Bad fan speed"}
        return set_fan_speed(percent)
    if action == "--set-fan-point" and arg and arg2:
        index = _to_int(arg)
        level = _to_int(arg2)
        if index is None or level is None:
            return {"status": "error", "message": "Bad fan curve point"}
        return set_fan_point(index, level)
    if action == "--set-fullspeed" and arg:
        return set_fullspeed(_flag(arg))
    if action == "--set-gsync" and arg:
        return set_gsync(_flag(arg))
    if action == "--set-kbd-power" and arg:
        return set_keyboard_power(_flag(arg))
    if action == "--set-kbd-brightness" and arg:
        level = _to_int(arg)
        if level is None:
            return {"status": "error", "message": "Bad brightness"}
        return set_keyboard_brightness(level)
    if action == "--set-kbd-slot" and arg:
        slot = _to_int(arg)
        if slot is None:
            return {"status": "error", "message": "Bad lighting slot"}
        return set_keyboard_profile(slot)
    if action == "--set-kbd-effect" and arg:
        color = argv[2] if len(argv) > 2 else None
        try:
            speed = int(argv[3]) if len(argv) > 3 else None
            direction = int(argv[4]) if len(argv) > 4 else None
        except (TypeError, ValueError):
            return {"status": "error", "message": "Bad speed or direction"}
        return set_keyboard_effect(arg, color, speed, direction)
    if action == "--set-kbd-keys" and arg and arg2:
        return set_keyboard_keys([int(x) for x in arg.split(",")[:512] if x.strip().isdigit()], arg2)
    if action == "--set-kbd-speed" and arg:
        try:
            return set_keyboard_param(speed=int(arg))
        except (TypeError, ValueError):
            return {"status": "error", "message": "Bad speed"}
    if action == "--set-kbd-direction" and arg:
        try:
            return set_keyboard_param(direction=int(arg))
        except (TypeError, ValueError):
            return {"status": "error", "message": "Bad direction"}
    if action == "--set-touchpad" and arg:
        return set_touchpad_lock(_flag(arg))
    if action == "--set-mic-mute" and arg:
        return set_microphone_mute(_flag(arg))
    if action == "--set-speaker-mute" and arg:
        return set_speaker_mute(_flag(arg))
    if action == "--set-speaker-volume" and arg:
        percent = _to_int(arg)
        if percent is None:
            return {"status": "error", "message": "Bad volume"}
        return set_speaker_volume(percent)
    if action == "--set-flip-to-start" and arg:
        return set_flip_to_start(_flag(arg))
    if action == "--set-tuning" and arg and arg2:
        value = _to_int(arg2)
        if value is None:
            return {"status": "error", "message": "Bad tuning value"}
        return set_tuning(arg, value)
    if action == "--set-legacy-preset" and arg:
        return set_legacy_preset(arg)
    if action == "--set-legacy-level" and arg:
        level = _to_int(arg)
        if level is None:
            return {"status": "error", "message": "Bad backlight level"}
        return set_legacy_level(level)
    if action == "--set-logo" and arg:
        return set_logo(_flag(arg))
    if action == "--aurora-start":
        return lighting_aurora_start()
    if action == "--aurora-stop":
        return lighting_aurora_stop()
    if action == "--install-privileged":
        return install_privileged()
    return {"status": "error", "message": f"Unknown action: {action}"}


@contextmanager
def _hardware_lock():
    """Serialize poll and control processes across multi-step HW writes."""
    lock_path = Path.home() / ".config" / "omarchy" / "legion_engine.lock"
    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with lock_path.open("a+") as fh:
            deadline = time.monotonic() + 120
            while True:
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Another Legion hardware operation is in progress")
                    time.sleep(0.05)
            try:
                yield
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        yield


def main() -> None:
    try:
        with _hardware_lock():
            if len(sys.argv) > 1:
                result = dispatch(sys.argv[1:])
            else:
                result = collect_all()
    except Exception as exc:
        result = {"status": "error", "message": f"Engine error: {exc}"}
    print(json.dumps(result, indent=2 if len(sys.argv) <= 1 else None))


if __name__ == "__main__":
    main()
