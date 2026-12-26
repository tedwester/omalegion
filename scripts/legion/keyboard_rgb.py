from __future__ import annotations

import array
import fcntl
import glob
import os
import re
import struct
import subprocess
from contextlib import contextmanager
from pathlib import Path

REPORT_SIZE = 960
# _IOC(_IOC_WRITE|_IOC_READ, 'H', 0x06/0x07, REPORT_SIZE): (3<<30)|(size<<16)|('H'<<8)|nr
HIDIOCSFEATURE = 0xC0004806 | (REPORT_SIZE << 16)
HIDIOCGFEATURE = 0xC0004807 | (REPORT_SIZE << 16)

HELPER = "/usr/local/bin/omalegion-write"

MARKER = b"\x06\x89\xff"

OP_EFFECT_CHANGE = 0xCB
OP_EFFECT = 0xCC
OP_GET_BRIGHTNESS = 0xCD
OP_BRIGHTNESS = 0xCE
OP_PROFILE_CHANGE = 0xC8
OP_PROFILE = 0xCA
OP_COMPATIBILITY = 0xD1
OP_KEY_COUNT = 0xC4
OP_KEY_PAGE = 0xC5

# LLT Native.cs LENOVO_SPECTRUM_EFFECT_TYPE.
EFFECTS = {
    "static": 11,
    "screw-rainbow": 1,
    "rainbow-wave": 2,
    "color-change": 3,
    "color-pulse": 4,
    "color-wave": 5,
    "smooth": 6,
    "rain": 7,
    "ripple": 8,
    "audio-ripple": 9,
    "audio-bounce": 10,
    "type": 12,
    "aurora-sync": 13,
    "horse-race": 20,
    "breath": 21,
    "wave": 22,
}
ETYPE_TO_EFFECT = {v: k for k, v in EFFECTS.items()}
# LLT SpectrumKeyboardBacklightEffectTypeExtensions.SupportsColorMode.
SUPPORTS_COLOR_MODE = frozenset({
    "static", "breath", "color-change", "color-pulse", "color-wave",
    "horse-race", "smooth", "rain", "ripple", "type",
})
SUPPORTS_SPEED = frozenset({
    "screw-rainbow", "rainbow-wave", "color-change", "color-pulse",
    "color-wave", "smooth", "rain", "ripple", "type",
    "horse-race", "breath", "wave",
})
SUPPORTS_DIRECTION = frozenset({
    "rainbow-wave", "color-wave", "wave",
})
ALL_LIGHTS_EFFECTS = frozenset({"audio-ripple", "audio-bounce", "aurora-sync"})

EFFECT_ORDER = (
    "static",
    "rainbow-wave",
    "screw-rainbow",
    "color-wave",
    "wave",
    "color-pulse",
    "color-change",
    "breath",
    "smooth",
    "rain",
    "ripple",
    "type",
    "horse-race",
)

COLORS = {
    "white": (255, 255, 255),
    "red": (255, 0, 0),
    "orange": (255, 128, 0),
    "yellow": (255, 255, 0),
    "green": (0, 255, 0),
    "cyan": (0, 255, 255),
    "blue": (0, 0, 255),
    "purple": (128, 0, 255),
    "magenta": (255, 0, 255),
}
COLOR_ORDER = list(COLORS.keys())
COLOR_HEX = {name: f"#{r:02x}{g:02x}{b:02x}" for name, (r, g, b) in COLORS.items()}

_device_cache: tuple[tuple[str, ...], str] | None = None


def _probe_spectrum(node: str) -> bool:
    """Require both replies needed by get_state(), as upstream does."""
    compat = _request(node, OP_COMPATIBILITY)
    if compat is None or compat[4] != 0:
        return False
    bright = _request(node, OP_GET_BRIGHTNESS)
    return bright is not None and bright[4] <= 9


def find_device() -> str | None:
    global _device_cache
    # LLT-style discovery (Devices.GetSpectrumRGBKeyboard): VID 0x048D,
    # PID family C900 (masked 0xFF00), 960-byte feature reports. Rather
    # than gate on a PID family derived from the machine model, probe
    # every 048D hidraw carrying the Spectrum report marker and keep the
    # first that actually answers the compatibility request; family is
    # only a preference order (LLT's C900 first).
    preference = {0xC900: 0, 0xC100: 1, 0xC600: 2}
    candidates: list[tuple[int, str]] = []
    for hidraw in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            uevent = Path(hidraw, "device", "uevent").read_text().upper()
            m = re.search(r"HID_ID=\w+:0000048D:0000([0-9A-F]{4})", uevent)
            if not m:
                continue
            desc = Path(hidraw, "device", "report_descriptor").read_bytes()
            if MARKER not in desc:
                continue
            pid_family = int(m.group(1), 16) & 0xFF00
            candidates.append((preference.get(pid_family, 3), f"/dev/{Path(hidraw).name}"))
        except OSError:
            continue
    candidates.sort()
    key = tuple(node for _rank, node in candidates)
    if _device_cache is not None and _device_cache[0] == key:
        return _device_cache[1]
    for _rank, node in candidates:
        if _probe_spectrum(node):
            _device_cache = (key, node)
            return node
    # No direct answer (e.g. only the sudo helper can open it): fall back
    # to the best candidate so the helper path still gets its chance.
    return candidates[0][1] if candidates else None


def get_layout(keymap: dict | None = None) -> dict:
    """Detect the exact keyboard from the device, as LLT does.

    LLT's GetKeyboardLayoutAsync derives everything from what the
    firmware reports: matrix (width, height) selects the SpectrumLayout
    (with LLT's one machine-type list for FullAlternative), and the
    presence of codes 0xA9 / 0xA8 in the full key set (matrix +
    secondary page) selects JIS / ISO over ANSI. Geometry tables are
    only the rendering of each detected variant; nothing is assumed
    from the machine model, and the selected layout is rendered
    unconditionally. "verified" is a diagnostic: whether every code
    the firmware reports is accounted for by the detected geometry.
    """
    from . import layouts, machine

    if keymap is None:
        keymap = get_keymap()
    if not keymap.get("available"):
        return {"name": "ansi", "spectrumLayout": "keyboard-only", "rows": [],
                "island": [], "zones": [], "matches": False, "verified": False}

    codes = {c for r in keymap["rows"] for c in r if c}
    codes |= {c for c in keymap.get("additional", []) if c}

    mtm = (machine.get_machine().get("machine_type") or "").upper()
    # LLT checks the 24-zone machine list before anything else.
    if mtm in machine.KEYBOARD_24ZONE_TYPES:
        name = "24zone"
        spectrum = "keyboard-only"
        layout = layouts.LAYOUTS.get(name, {})
        rows = layout.get("rows", [])
        return {"name": name, "spectrumLayout": spectrum, "rows": rows,
                "island": [], "zones": [],
                "width": keymap.get("width"), "height": keymap.get("height"),
                "matches": True, "verified": True}

    if 0xA9 in codes:
        name = "jis"
    elif 0xA8 in codes:
        name = "iso"
    else:
        name = "ansi"

    dims = (keymap.get("width"), keymap.get("height"))
    if dims == (22, 9):
        spectrum = ("full-alternative" if mtm in layouts.FULL_ALTERNATIVE_MACHINE_TYPES
                    else "full")
    elif dims == (20, 8):
        spectrum = "keyboard-and-front"
    else:  # LLT's default branch; (20, 7) is the common case
        spectrum = "keyboard-only"

    layout = layouts.LAYOUTS.get(name, {})
    rows = layout.get("rows", [])
    island = layout.get("island", [])
    # Only zones this firmware actually reports get a cell.
    zones = [dict(z) for z in layouts.ZONES.get(spectrum, []) if z["code"] in codes]
    known = ({c for r in rows for _, c in r if c}
             | {cell["code"] for cell in island}
             | {z["code"] for z in zones}
             | {c for c in keymap.get("additional", []) if c})
    return {"name": name, "spectrumLayout": spectrum, "rows": rows,
            "island": island, "zones": zones,
            "width": keymap.get("width"), "height": keymap.get("height"),
            "matches": True, "verified": codes <= known}


def _direct_set(node: str, data: bytes) -> bool:
    try:
        fd = os.open(node, os.O_RDWR | os.O_NOFOLLOW)
    except OSError:
        return False
    try:
        buf = array.array("B", bytes(data[:REPORT_SIZE]).ljust(REPORT_SIZE, b"\x00"))
        fcntl.ioctl(fd, HIDIOCSFEATURE, buf)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def _direct_get(node: str, report_id: int = 0x07) -> bytes | None:
    try:
        fd = os.open(node, os.O_RDWR | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        buf = array.array("B", [report_id] + [0] * (REPORT_SIZE - 1))
        fcntl.ioctl(fd, HIDIOCGFEATURE, buf)
        return bytes(buf)
    except OSError:
        return None
    finally:
        os.close(fd)


def _helper(args: list[str], timeout: float = 15.0) -> str | None:
    from .sysfs import helper_available

    if not helper_available():
        return None
    try:
        result = subprocess.run(
            ["sudo", "-n", HELPER] + args,
            capture_output=True, text=True, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def _set_report(node: str, data: bytes) -> bool:
    if _direct_set(node, data):
        return True
    padded = bytes(data[:REPORT_SIZE]).ljust(REPORT_SIZE, b"\x00")
    return _helper(["hid-set", node, padded.hex()]) is not None


def _get_report(node: str, report_id: int = 0x07) -> bytes | None:
    direct = _direct_get(node, report_id)
    if direct is not None and any(direct[1:]):
        return direct
    hexdata = _helper(["hid-get", node, str(report_id)])
    if not hexdata:
        return None
    try:
        raw = bytes.fromhex(hexdata)
    except ValueError:
        return None
    if len(raw) != REPORT_SIZE or not any(raw[1:]):
        return None
    return raw


_HID_LOCK_FH = None


@contextmanager
def hid_transaction():
    """Reentrant cross-process lock for Spectrum HID SET+GET exchanges."""
    global _HID_LOCK_FH
    try:
        if _HID_LOCK_FH is None:
            runtime = os.environ.get("XDG_RUNTIME_DIR") or str(Path.home() / ".cache")
            lock_path = Path(runtime) / "omalegion-hid.lock"
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            _HID_LOCK_FH = lock_path.open("a+")
        fcntl.flock(_HID_LOCK_FH.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(_HID_LOCK_FH.fileno(), fcntl.LOCK_UN)
    except OSError:
        yield


def _request(node: str, op: int, payload: bytes = b"") -> bytes | None:
    """One atomic Spectrum request/response; validate the echoed header."""
    with hid_transaction():
        if not _set_report(node, _req(op, payload)):
            return None
        resp = _get_report(node)
    if resp is None or len(resp) < 5 or resp[0] != 0x07 or resp[1] != op:
        return None
    return resp


def _read_page(node: str, param: int, index: int, width: int) -> list[int] | None:
    # A page response is only believable if its header echoes the request
    # (report 7, op KeyPage, parameter, index) and each item's leading index
    # byte matches its column. Without this, a stale/garbled response was
    # once cached as row 0, poisoning the layout match and every key list
    # built from the keymap (the whole F-row stopped lighting).
    for _attempt in range(3):
        page = _request(node, OP_KEY_PAGE, bytes([param, index]))
        if page is None or page[4] != param or page[5] != index:
            continue
        # Matrix pages carry a per-item index byte; the secondary page does
        # not (firmware zeroes it), so only enforce it for param 7.
        if param == 0x07 and any(page[6 + x * 3] != x for x in range(width)):
            continue
        return [page[6 + x * 3 + 1] | (page[6 + x * 3 + 2] << 8) for x in range(width)]
    return None


def _req(op: int, payload: bytes = b"") -> bytes:
    return bytes([0x07, op, 0xC0, 0x03]) + bytes(payload)


KEYMAP_CACHE_KEY = "kbd_keymap_v2"
# Matrix keycodes are small (<= 0xA9 on KeyboardOnly machines, <= 0x3F0 for
# the Full layout's light zones). Anything at/above this in a matrix row is
# a garbled read, never a key.
MAX_MATRIX_CODE = 0x400


def _sane_keymap(cached: object) -> bool:
    if not isinstance(cached, dict) or not cached.get("rows") or "additional" not in cached:
        return False
    rows = cached["rows"]
    width, height = cached.get("width"), cached.get("height")
    if (not isinstance(width, int) or not isinstance(height, int)
            or not (1 <= width <= 32 and 1 <= height <= 32)):
        return False
    if not isinstance(rows, list) or len(rows) != height:
        return False
    if any(not isinstance(r, list) or len(r) != width for r in rows):
        return False
    if not all(isinstance(c, int) and 0 <= c < MAX_MATRIX_CODE for r in rows for c in r):
        return False
    additional = cached["additional"]
    return (isinstance(additional, list)
            and all(isinstance(c, int) and 0 <= c < 65535 for c in additional))


def get_keymap() -> dict:
    from . import machine, state as plugin_state

    mtm = machine.get_machine().get("machine_type")
    st = plugin_state.load()
    cached = st.get(KEYMAP_CACHE_KEY)
    if _sane_keymap(cached) and cached.get("machine_type") == mtm:
        return {"available": True, **{k: cached[k] for k in ("width", "height", "rows", "additional") if k in cached}}
    node = find_device()
    if not node:
        return {"available": False}
    count = None
    for _attempt in range(3):
        resp = _request(node, OP_KEY_COUNT, bytes([0x07]))
        if resp is not None and resp[4] == 0x07:
            count = resp
            break
    if count is None:
        return {"available": False}
    height, width = count[5], count[6]
    if not 0 < width <= 32 or not 0 < height <= 32:
        return {"available": False}
    rows = []
    for y in range(height):
        row = _read_page(node, 0x07, y, width)
        if row is None or any(c >= MAX_MATRIX_CODE for c in row):
            return {"available": False}
        rows.append(row)
    # LLT also reads the secondary page (param 8): extra keycodes outside the
    # main matrix (e.g. the lid logo, 0x5DD). Tolerate failure so RGB keeps
    # working if it is absent.
    sec = _read_page(node, 0x08, 0, width)
    additional = [c for c in sec if c] if sec else []
    result = {"width": width, "height": height, "rows": rows,
              "additional": additional, "machine_type": mtm}
    if _sane_keymap(result):
        plugin_state.update({KEYMAP_CACHE_KEY: result}, remove=("kbd_keymap",))
    return {"available": True, **result}


def get_state() -> dict:
    node = find_device()
    if not node:
        return {"available": False}
    compat = _request(node, OP_COMPATIBILITY)
    if compat is None or compat[4] != 0:
        return {"available": False}
    bright = _request(node, OP_GET_BRIGHTNESS)
    if bright is None:
        return {"available": False}
    prof = _request(node, OP_PROFILE)
    profile = prof[4] if prof is not None else None
    keymap = get_keymap()
    from . import state as plugin_state

    st = plugin_state.load()
    last = st.get("kbd_last") if isinstance(st.get("kbd_last"), dict) else None
    # LLT never writes an effect when the user changes slots: it only
    # re-reads the selected profile's description. Mirror that, and read
    # the active effect and per-key static colors from firmware so the UI
    # reflects reality after a restart or an Fn+Space slot change.
    key_colors: dict[str, str] = {}
    if profile is not None:
        desc = _read_description(node, profile)
        fw, key_colors = _summarize_description(desc)
        if fw and fw != last:
            last = fw
            plugin_state.update({"kbd_last": fw})

    from . import machine

    layout = get_layout(keymap)
    info = machine.get_machine()
    one_zone = machine.is_1zone_keyboard(info.get("machine_type"), info.get("generation") or 0)
    # LLT SpectrumRGBKeyboard1ZoneControl exposes only Static/Color-pulse
    # and profiles 1-3 for these machines; per-key editing is replaced by
    # a single zone (key code 1).
    if one_zone:
        effects = ["static", "color-pulse"]
    else:
        # LLT GetHiddenEffectTypes: 24-zone keyboards hide Lighting (type),
        # Raining and Ripples (plus Aurora, which the plugin runs separately).
        # Audio-reactive and Aurora-sync firmware effects need a live loop
        # that this plugin does not implement for those types.
        hidden = {"audio-ripple", "audio-bounce", "aurora-sync"}
        if info.get("keyboard_24zone"):
            hidden |= {"type", "rain", "ripple"}
        effects = [e for e in EFFECT_ORDER if e in EFFECTS and e not in hidden]
    slots = [1, 2, 3] if one_zone else [1, 2, 3, 4, 5, 6]
    return {
        "available": True,
        "on": bright[4] > 0,
        "brightness": bright[4],
        "profile": profile,
        "last": last,
        "key_colors": key_colors,
        "layout": layout,
        "one_zone": one_zone,
        "effects": effects,
        "color_effects": sorted(SUPPORTS_COLOR_MODE),
        "speed_effects": sorted(SUPPORTS_SPEED),
        "direction_effects": sorted(SUPPORTS_DIRECTION),
        "slots": slots,
        "colors": COLOR_ORDER,
        "color_hex": COLOR_HEX,
        "keymap": keymap if keymap.get("available") else None,
    }


def set_profile(profile: int) -> dict:
    node = find_device()
    if not node:
        return {"status": "error", "message": "Spectrum keyboard not found"}
    profile = max(0, min(6, int(profile)))
    with hid_transaction():
        if not _set_report(node, _req(OP_PROFILE_CHANGE, bytes([profile]))):
            return {"status": "error", "message": "Spectrum keyboard not accessible"}
        actual = _request(node, OP_PROFILE)
    if actual is None or actual[4] != profile:
        return {"status": "error", "message": "Lighting slot did not change"}
    from . import state as plugin_state

    plugin_state.update({"kbd_profile_seen": profile})
    return {"status": "success", "profile": profile,
            "message": f"Lighting slot {profile}"}


def set_brightness(level: int) -> dict:
    from . import state as plugin_state

    node = find_device()
    if not node:
        return {"status": "error", "message": "Spectrum keyboard not found"}
    level = max(0, min(9, int(level)))
    with hid_transaction():
        if not _set_report(node, _req(OP_BRIGHTNESS, bytes([level]))):
            return {"status": "error", "message": "Spectrum keyboard not accessible"}
        actual = _request(node, OP_GET_BRIGHTNESS)
    if actual is None or actual[4] != level:
        return {"status": "error", "message": "Keyboard brightness did not change"}
    if level > 0:
        plugin_state.update({"kbd_brightness": level})
    return {"status": "success", "brightness": level,
            "message": f"Keyboard brightness {level}" if level else "Keyboard lighting off"}


def _dedupe(codes: list[int]) -> list[int]:
    seen: set[int] = set()
    out = []
    for c in codes:
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out


def _all_keys() -> list[int] | None:
    keymap = get_keymap()
    if not keymap.get("available"):
        return None
    # LLT builds whole-keyboard effects from its visible buttons: the
    # matrix keys plus the detected layout's zone cells. Secondary-page
    # codes are NOT buttons (LLT uses them only for layout detection and
    # Aurora fill) — e.g. 0x5DD appears in the secondary page of
    # KeyboardOnly machines with no lid light at all, and no cell is
    # rendered for it. Wide keys repeat across matrix cells; dedupe.
    from . import machine

    info = machine.get_machine()
    if machine.is_1zone_keyboard(info.get("machine_type"), info.get("generation") or 0):
        return [1]  # LLT's single-zone control writes key code 1 only
    keys = [c for r in keymap["rows"] for c in r if c]
    keys += [z["code"] for z in get_layout(keymap).get("zones", [])]
    return _dedupe(keys)


def _effect_blob(effect: dict) -> bytes:
    """Encode one LLT LENOVO_SPECTRUM_EFFECT (14-byte header + colours + keys)."""
    etype = EFFECTS[effect["effect"]]
    colors = effect.get("colors") or []
    color_mode = effect.get("color_mode", 0x02 if colors else 0x01)
    header = bytes([
        0x06, 0x01, etype, 0x02,
        int(effect.get("speed", 0)), 0x03,
        int(effect.get("clockwise", 0)), 0x04,
        int(effect.get("direction", 0)), 0x05,
        color_mode, 0x06, 0x00,
    ])
    keys = _dedupe([int(k) for k in effect.get("keys", []) if 0 < int(k) < 65535])
    if len(keys) > 255 or len(colors) > 255:
        raise ValueError("Effect exceeds the 960-byte Spectrum report")
    blob = bytes([int(effect.get("effect_no", 1))]) + header + bytes([len(colors)])
    for rgb in colors:
        blob += bytes(rgb)
    blob += bytes([len(keys)])
    for kc in keys:
        blob += struct.pack("<H", kc)
    return blob


def _decode_description(resp: bytes) -> dict | None:
    """Decode a full LLT LENOVO_SPECTRUM_EFFECT_DESCRIPTION response."""
    if resp is None or len(resp) < 8 or resp[0] != 0x07 or resp[1] != OP_EFFECT:
        return None
    pos = 7
    last_no = 1
    effects = []
    while pos + 22 <= REPORT_SIZE:
        start = pos
        effect_no = resp[pos]
        if effect_no < last_no:
            break
        last_no = effect_no
        type_id = resp[pos + 3]
        name = ETYPE_TO_EFFECT.get(type_id)
        if name is None:
            return None
        ncolors = resp[pos + 14]
        pos += 15
        if pos + ncolors * 3 + 1 > REPORT_SIZE:
            return None
        colors = [list(resp[pos + i * 3:pos + i * 3 + 3]) for i in range(ncolors)]
        pos += ncolors * 3
        nkeys = resp[pos]
        pos += 1
        if pos + nkeys * 2 > REPORT_SIZE:
            return None
        keys = [struct.unpack_from("<H", resp, pos + i * 2)[0] for i in range(nkeys)]
        pos += nkeys * 2
        effects.append({
            "effect_no": effect_no,
            "effect": name,
            "speed": resp[start + 5],
            "clockwise": resp[start + 7],
            "direction": resp[start + 9],
            "color_mode": resp[start + 11],
            "colors": colors,
            "keys": [] if keys == [0x65] else keys,
        })
    return {"profile": resp[4], "effects": effects}


def _encode_description(profile: int, effects: list[dict]) -> bytes | None:
    """Encode a complete profile description, refusing oversized reports."""
    try:
        body = bytes([int(profile), 0x01, 0x01]) + b"".join(
            _effect_blob({**effect, "effect_no": i + 1})
            for i, effect in enumerate(effects)
        )
    except (KeyError, TypeError, ValueError):
        return None
    if not 3 <= len(body) <= REPORT_SIZE - 4:
        return None
    # LLT patches u16 size at offset 2 as (total bytes - 4) == len(body).
    return bytes([0x07, OP_EFFECT_CHANGE]) + struct.pack("<H", len(body)) + body


def set_power(on: bool) -> dict:
    """LLT changes brightness only; never rewrites the active profile."""
    from . import state as plugin_state

    if not on:
        return set_brightness(0)
    level = int(plugin_state.load().get("kbd_brightness") or 5)
    return set_brightness(level)


def _read_description(node: str, profile: int) -> dict | None:
    return _decode_description(_request(node, OP_EFFECT, bytes([profile])))


def _send_description(node: str, profile: int, effects: list[dict]) -> bool:
    data = _encode_description(profile, effects)
    if data is None:
        return False
    with hid_transaction():
        return _set_report(node, data)


def _rgb_to_hex(rgb: list[int] | tuple[int, int, int]) -> str:
    return f"#{int(rgb[0]):02x}{int(rgb[1]):02x}{int(rgb[2]):02x}"


def _summarize_description(desc: dict | None) -> tuple[dict | None, dict[str, str]]:
    """Return (UI summary of active profile, per-key static hex color map)."""
    if not desc or not desc.get("effects"):
        return None, {}
    effects = desc["effects"]
    key_colors: dict[str, str] = {}
    for item in effects:
        if item.get("effect") == "static" and item.get("colors"):
            hex_color = _rgb_to_hex(item["colors"][0])
            for kc in item.get("keys", []):
                key_colors[str(kc)] = hex_color

    # Prefer a non-static base effect if the profile layers painted keys over an animation.
    primary = next((e for e in effects if e.get("effect") != "static"), effects[0])
    multiple = len(effects) > 1
    if primary.get("effect") == "static" and multiple:
        # Multi-color per-key static layout: no single solid color chip should be active.
        color = None
    else:
        rgb = tuple(primary["colors"][0]) if primary.get("colors") else None
        color = next((n for n, c in COLORS.items() if c == rgb), None)

    summary = {
        "effect": primary["effect"],
        "color": color,
        "speed": primary["speed"],
        "direction": primary["direction"],
        "custom_keys": multiple,
        "painted_count": len(key_colors) if multiple else 0,
    }
    return summary, key_colors


def _read_effect(node: str, profile: int) -> dict | None:
    """Summarize the first active effect for the UI (non-lossy codec exists above)."""
    summary, _ = _summarize_description(_read_description(node, profile))
    if not summary:
        return None
    return {k: summary[k] for k in ("effect", "color", "speed", "direction")}


def _current_profile(node: str) -> int | None:
    resp = _request(node, OP_PROFILE)
    return resp[4] if resp is not None else None


def _is_one_zone() -> bool:
    from . import machine

    info = machine.get_machine()
    return machine.is_1zone_keyboard(info.get("machine_type"), info.get("generation") or 0)


def _make_effect(effect: str, rgb: tuple[int, int, int] | None,
                 keys: list[int], speed: int, direction: int) -> dict:
    """Apply LLT's one-zone and color-mode serialization rules."""
    one_zone = _is_one_zone()
    if one_zone:
        keys = [1]
        direction = 4  # LENOVO_SPECTRUM_DIRECTION.LeftToRight
        if effect == "static":
            speed = 0
    supports_colors = effect in SUPPORTS_COLOR_MODE
    color_mode = (0x02 if rgb else 0x01) if supports_colors else 0x00
    return {"effect": effect, "speed": speed, "clockwise": 0,
            "direction": direction, "color_mode": color_mode,
            "colors": ([list(rgb)] if rgb and color_mode == 0x02 else []),
            "keys": keys}


def _store(profile: int | None, effect: str, color: str | None, speed: int, direction: int) -> None:
    from . import state as plugin_state

    st = plugin_state.load()
    cfg = {"effect": effect, "color": color, "speed": speed, "direction": direction}
    slots = st.get("kbd_slots")
    if not isinstance(slots, dict):
        slots = {}
    if profile is not None:
        slots[str(profile)] = cfg
        st["kbd_profile_seen"] = profile
    st["kbd_slots"] = slots
    st["kbd_last"] = dict(cfg)
    plugin_state.update({key: st[key] for key in
                         ("kbd_profile_seen", "kbd_slots", "kbd_last") if key in st})


def _stop_aurora_if_running() -> None:
    try:
        from . import aurora
        if aurora._pid() is not None:
            aurora.stop()
    except Exception:
        pass


def set_effect(effect: str, color: str | None = None, speed: int | None = None, direction: int | None = None) -> dict:
    from . import state as plugin_state

    if effect not in EFFECTS:
        return {"status": "error", "message": f"Unknown effect: {effect}"}
    if isinstance(color, str) and color.lower() in ("", "random", "none"):
        color = None
    if effect not in SUPPORTS_COLOR_MODE:
        color = None
    if effect == "static" and not color:
        color = "white"
    rgb = None
    if color:
        rgb = COLORS.get(color.lower())
        if rgb is None:
            return {"status": "error", "message": f"Unknown color: {color}"}
    try:
        st = plugin_state.load()
        last = st.get("kbd_last") if isinstance(st.get("kbd_last"), dict) else {}
        if effect in SUPPORTS_SPEED:
            if speed is None:
                prev_speed = last.get("speed")
                speed = prev_speed if isinstance(prev_speed, int) and 1 <= prev_speed <= 3 else 2
            speed = max(1, min(3, int(speed)))
        else:
            speed = 0
        if effect in SUPPORTS_DIRECTION:
            if direction is None:
                prev_dir = last.get("direction")
                direction = prev_dir if isinstance(prev_dir, int) and 1 <= prev_dir <= 4 else 4
            direction = max(0, min(4, int(direction)))
        else:
            direction = 0
    except (TypeError, ValueError):
        return {"status": "error", "message": "Bad speed or direction"}
    _stop_aurora_if_running()
    node = find_device()
    if not node:
        return {"status": "error", "message": "Spectrum keyboard not found"}
    keys = _all_keys()
    if not keys:
        return {"status": "error", "message": "Spectrum keyboard not accessible"}
    profile = _current_profile(node)
    if profile is None:
        return {"status": "error", "message": "Spectrum keyboard not accessible"}
    if effect in ALL_LIGHTS_EFFECTS:
        keys = [0x65]
    item = _make_effect(effect, rgb, keys, speed, direction)
    if not _send_description(node, profile, [item]):
        return {"status": "error", "message": "Spectrum keyboard not accessible or report too large"}
    _store(profile, effect, color, speed, direction)
    return {"status": "success", "effect": effect,
            "message": f"Keyboard effect: {effect}" + (f" {color}" if color else "")}


def apply_last(speed: int | None = None, direction: int | None = None) -> dict:
    from . import state as plugin_state

    st = plugin_state.load()
    last = st.get("kbd_last")
    if not isinstance(last, dict) or not last.get("effect"):
        return {"status": "error", "message": "Pick an effect first"}
    if speed is None:
        try:
            speed = int(last.get("speed") or 2)
        except (TypeError, ValueError):
            speed = 2
    if direction is None:
        try:
            direction = int(last.get("direction") or 0)
        except (TypeError, ValueError):
            direction = 0
    return set_effect(last["effect"], last.get("color"), speed, direction)


def set_keys(keycodes: list[int], color: str) -> dict:
    """Read-modify-write the profile so other keys/effects keep their colors."""
    rgb = COLORS.get((color or "").lower())
    if rgb is None:
        return {"status": "error", "message": f"Unknown color: {color}"}
    _stop_aurora_if_running()
    node = find_device()
    if not node:
        return {"status": "error", "message": "Spectrum keyboard not found"}
    try:
        keys = _dedupe([int(kc) for kc in list(keycodes)[:512] if 0 < int(kc) < 65535])
    except (TypeError, ValueError):
        return {"status": "error", "message": "Bad key selection"}
    if not keys:
        return {"status": "error", "message": "No keys selected"}
    profile = _current_profile(node)
    if profile is None:
        return {"status": "error", "message": "Spectrum keyboard not accessible"}
    desc = _read_description(node, profile)
    if desc is None:
        return {"status": "error", "message": "Could not read the current keyboard profile"}
    painted = set(keys)
    target_rgb = list(rgb)
    effects = []
    merged_keys: list[int] = []
    for item in desc["effects"]:
        remaining = [kc for kc in item["keys"] if kc not in painted]
        if (item.get("effect") == "static" and item.get("colors") == [target_rgb]
                and item.get("color_mode") == 0x02):
            merged_keys.extend(remaining)
            continue
        if remaining:
            effects.append({**item, "keys": remaining})
    combined = _dedupe(merged_keys + keys)
    effects.append(_make_effect("static", rgb, combined, 0, 0))
    if not _send_description(node, profile, effects):
        return {"status": "error", "message": "Spectrum keyboard not accessible or report too large"}
    summary, _ = _summarize_description({"profile": profile, "effects": effects})
    if summary:
        _store(profile, summary["effect"], summary["color"], summary["speed"], summary["direction"])
    return {"status": "success", "keys": len(keys),
            "message": f"{len(keys)} keys painted {color}"}
