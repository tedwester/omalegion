"""4-zone RGB and white keyboard backlight support.

LLT's RGBKeyboardBacklightController drives ITE 048D:C9xx keyboards with a
33-byte feature report (header CC 16). This module reproduces its state
format and its four presets. White-backlight-only Legion/LOQ keyboards are
handled through the Linux LED class, like LLT's WhiteKeyboard* features.
"""

from __future__ import annotations

import array
import fcntl
import glob
import os
import re
import subprocess
from pathlib import Path

from . import state as plugin_state
from .leds import keyboard_backlight, set_keyboard_backlight

REPORT_SIZE = 33
HIDIOCSFEATURE = 0xC0004806 | (REPORT_SIZE << 16)
EFFECTS = ("static", "breath", "smooth", "wave-rtl", "wave-ltr")
SPEEDS = ("slowest", "slow", "fast", "fastest")
BRIGHTNESS = ("off", "low", "high")
PRESETS = ("off", "one", "two", "three", "four")

DEFAULT_PRESETS = {
    "one": {"effect": "static", "speed": "slowest", "brightness": "low",
            "zones": [(0, 255, 0), (0, 128, 128), (128, 0, 255), (255, 0, 255)]},
    "two": {"effect": "static", "speed": "slowest", "brightness": "low",
            "zones": [(255, 0, 0)] * 4},
    "three": {"effect": "breath", "speed": "slowest", "brightness": "low",
              "zones": [(255, 255, 255)] * 4},
    "four": {"effect": "smooth", "speed": "slowest", "brightness": "low",
             "zones": [(255, 255, 255)] * 4},
}

_EFFECT_CODE = {"static": 1, "breath": 3, "smooth": 6, "wave-rtl": 4, "wave-ltr": 4}
_SPEED_CODE = {name: i + 1 for i, name in enumerate(SPEEDS)}
_BRIGHTNESS_CODE = {"off": 0, "low": 1, "high": 2}


def _has_33byte_feature(desc: bytes) -> bool:
    """Parse HID items for a Feature report of 8*0x21 = 33 bytes (LLT)."""
    size = count = 0
    pos = 0
    while pos < len(desc):
        prefix = desc[pos]
        pos += 1
        data_len = prefix & 0x03
        if data_len == 3:
            data_len = 4
        tag = prefix & 0xFC
        value = int.from_bytes(desc[pos:pos + data_len], "little") if pos + data_len <= len(desc) else 0
        pos += data_len
        if tag == 0x74:  # Report Size (bits)
            size = value
        elif tag == 0x94:  # Report Count
            count = value
        elif tag == 0xB0 and size == 8 and count == REPORT_SIZE:  # Feature
            return True
    return False


def find_device() -> str | None:
    """LLT RGB keyboard: VID 048D, PID C9xx, 33-byte feature report."""
    for hidraw in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            uevent = Path(hidraw, "device", "uevent").read_text().upper()
            m = re.search(r"HID_ID=\w+:0000048D:0000(C9[0-9A-F]{2})", uevent)
            if not m:
                continue
            desc = Path(hidraw, "device", "report_descriptor").read_bytes()
            if b"\x06\x89\xff" in desc:  # Spectrum marker, not the 4-zone device
                continue
            if not _has_33byte_feature(desc):
                continue
            return f"/dev/{Path(hidraw).name}"
        except OSError:
            continue
    return None


def _set_feature(node: str, data: bytes) -> bool:
    buf = array.array("B", bytes(data[:REPORT_SIZE]).ljust(REPORT_SIZE, b"\x00"))
    try:
        fd = os.open(node, os.O_RDWR | os.O_NOFOLLOW)
        try:
            fcntl.ioctl(fd, HIDIOCSFEATURE, buf)
            return True
        finally:
            os.close(fd)
    except OSError:
        pass
    # Confinement: only /dev/hidrawN, fixed hex payload, no shell.
    if not re.fullmatch(r"/dev/hidraw\d+", node) or not re.fullmatch(r"[0-9a-fA-F]{66}", data.hex()):
        return False
    code = ("import fcntl,os,array;fd=os.open(%r,os.O_RDWR|os.O_NOFOLLOW);"
            "b=array.array('B',bytes.fromhex(%r));"
            "fcntl.ioctl(fd,%d,b);os.close(fd)" % (node, data.hex(), HIDIOCSFEATURE))
    try:
        result = subprocess.run(["pkexec", "python3", "-c", code],
                                capture_output=True, timeout=10)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _report(preset: str) -> bytes | None:
    if preset == "off":
        return bytes([0xCC, 0x16, 0, 0, 0]) + bytes(28)
    description = DEFAULT_PRESETS.get(preset)
    if description is None:
        return None
    effect = description["effect"]
    wave_rtl = 1 if effect == "wave-rtl" else 0
    wave_ltr = 1 if effect == "wave-ltr" else 0
    speed = _SPEED_CODE[description["speed"]] if effect != "static" else 0
    data = bytearray([0xCC, 0x16, _EFFECT_CODE[effect], speed,
                      _BRIGHTNESS_CODE[description["brightness"]]])
    for rgb in description["zones"]:
        data.extend(bytes(rgb))
    data.append(0)       # padding
    data.append(wave_ltr)
    data.append(wave_rtl)
    data.extend(bytes(13))
    return bytes(data)


def get_keyboard() -> dict:
    rgb_node = find_device()
    led = keyboard_backlight()
    if rgb_node:
        st = plugin_state.load().get("rgb_keyboard_preset", "off")
        if st not in PRESETS:
            st = "off"
        return {"available": True, "kind": "rgb", "preset": st,
                "presets": list(PRESETS), "device": rgb_node,
                "effects": list(EFFECTS), "speeds": list(SPEEDS)}
    if led.get("available"):
        return {"available": True, "kind": "white", "level": led["level"],
                "max": led["max"], "presets": []}
    return {"available": False, "kind": None, "presets": []}


def set_keyboard(preset: str) -> dict:
    if preset not in PRESETS:
        return {"status": "error", "message": f"Unknown preset: {preset}"}
    node = find_device()
    if not node:
        return {"status": "error", "message": "4-zone RGB keyboard not found"}
    report = _report(preset)
    if report is None or not _set_feature(node, report):
        return {"status": "error", "message": "Could not control RGB keyboard"}
    plugin_state.update({"rgb_keyboard_preset": preset})
    return {"status": "success", "preset": preset,
            "message": "RGB keyboard off" if preset == "off" else f"RGB preset {preset}"}


def set_keyboard_level(level: int) -> dict:
    return set_keyboard_backlight(level)
