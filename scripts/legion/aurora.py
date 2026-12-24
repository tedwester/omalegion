"""Aurora Sync (screen-to-keyboard) for Spectrum keyboards.

LLT's SpectrumKeyboardBacklightController starts a 60 ms refresh loop that
captures the screen, samples one colour per matrix cell, and sends a
960-byte HID report (op 0xA1) with (keycode, RGB) pairs. This module is the
Linux equivalent: grim captures Wayland output, Pillow samples the grid,
and the existing HID writer sends the bitmap. Run it as a separate process
via the engine's --aurora-start command; --aurora-stop terminates it.
"""

from __future__ import annotations

import fcntl
import io
import os
import shutil
import signal
import struct
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from . import machine
from .keyboard_rgb import find_device, hid_transaction, _set_report

STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local" / "state"))) / "omarchy"
PID_FILE = STATE_DIR / "legion_aurora.pid"
LOG_FILE = STATE_DIR / "legion_aurora.log"
REFRESH_SECONDS = 0.06

OP_AURORA_START_STOP = 0xD0
OP_AURORA_SEND_BITMAP = 0xA1


def _pid() -> int | None:
    try:
        pid = int(PID_FILE.read_text().strip())
        os.kill(pid, 0)
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ")
        if b"aurora_runner.py" not in cmdline:
            PID_FILE.unlink(missing_ok=True)
            return None
        return pid
    except (OSError, ValueError):
        return None


@contextmanager
def _lifecycle_lock():
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with (STATE_DIR / "legion_aurora_control.lock").open("a+") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def _supported_by_model() -> bool:
    """LLT GetHiddenEffectTypes hides Aurora on 1-zone, 24-zone and Gen 10+."""
    info = machine.get_machine()
    gen = info.get("generation") or 0
    return (not machine.is_1zone_keyboard(info.get("machine_type"), gen)
            and not info.get("keyboard_24zone") and gen < 10)


def _deps_ok() -> bool:
    return shutil.which("grim") is not None and _has_pillow()


def _has_pillow() -> bool:
    try:
        from PIL import Image  # noqa: F401
        return True
    except ImportError:
        return False


def status() -> dict:
    pid = _pid()
    return {"available": _supported_by_model() and _deps_ok() and find_device() is not None,
            "running": pid is not None, "pid": pid}


def start() -> dict:
    with _lifecycle_lock():
        if _pid() is not None:
            return {"status": "success", "running": True, "message": "Aurora Sync already running"}
        if not _supported_by_model():
            return {"status": "error", "message": "Aurora Sync is not supported on this keyboard"}
        if find_device() is None:
            return {"status": "error", "message": "Spectrum keyboard not found"}
        if shutil.which("grim") is None:
            return {"status": "error", "message": "Aurora needs the grim Wayland screenshot tool"}
        if not _has_pillow():
            return {"status": "error", "message": "Aurora needs Python Pillow"}
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        runner = Path(__file__).resolve().parent.parent / "aurora_runner.py"
        try:
            with LOG_FILE.open("ab") as log:
                proc = subprocess.Popen([sys.executable, str(runner)],
                                        cwd=str(runner.parent),
                                        stdin=subprocess.DEVNULL, stdout=log,
                                        stderr=log, start_new_session=True)
        except OSError as exc:
            return {"status": "error", "message": f"Could not start Aurora: {exc}"}
        time.sleep(0.3)
        if proc.poll() is not None:
            PID_FILE.unlink(missing_ok=True)
            return {"status": "error", "message": f"Aurora exited immediately (code {proc.returncode})"}
        PID_FILE.write_text(str(proc.pid))
        return {"status": "success", "running": True, "pid": proc.pid,
                "message": "Aurora Sync started"}


def stop() -> dict:
    with _lifecycle_lock():
        pid = _pid()
        if pid is None:
            PID_FILE.unlink(missing_ok=True)
            return {"status": "success", "running": False, "message": "Aurora Sync not running"}
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError as exc:
            return {"status": "error", "message": f"Could not stop Aurora: {exc}"}
        for _ in range(40):
            try:
                os.kill(pid, 0)
            except OSError:
                break
            time.sleep(0.05)
        PID_FILE.unlink(missing_ok=True)
        return {"status": "success", "running": False, "message": "Aurora Sync stopped"}


def _capture(width: int, height: int):
    result = subprocess.run(["grim", "-"], stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=5)
    if result.returncode != 0:
        raise RuntimeError("grim could not capture the screen")
    from PIL import Image

    image = Image.open(io.BytesIO(result.stdout)).convert("RGB")
    return image.resize((max(1, width), max(1, height)), Image.Resampling.BOX)


def run() -> None:  # pragma: no cover - runs in a background process
    node = find_device()
    if node is None:
        return
    from . import keyboard_rgb

    keymap = keyboard_rgb.get_keymap()
    if not keymap.get("available"):
        return
    width, height = keymap["width"], keymap["height"]

    profile = 1
    def stop_signal(_signum, _frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop_signal)
    signal.signal(signal.SIGINT, stop_signal)
    try:
        with hid_transaction():
            # LLT stops Aurora on startup, then starts it for the active profile.
            _set_report(node, bytes([0x07, OP_AURORA_START_STOP, 0xC0, 0x03, 2, 0]))
            current = keyboard_rgb._request(node, 0xCA)
            if current is not None:
                profile = current[4]
            _set_report(node, bytes([0x07, OP_AURORA_START_STOP, 0xC0, 0x03, 1, profile]))
        while True:
            try:
                image = _capture(width, height)
                pixels = image.load()
                report = bytearray([0x07, OP_AURORA_SEND_BITMAP, 0xC0, 0x03])
                totals = [0, 0, 0]
                count = 0
                for y in range(height):
                    for x in range(width):
                        code = keymap["rows"][y][x]
                        if not code:
                            continue
                        r, g, b = pixels[x, y]
                        totals[0] += r
                        totals[1] += g
                        totals[2] += b
                        count += 1
                        report += struct.pack("<HBBB", code, r, g, b)
                # LLT fills secondary-page zones (lid logo etc.) with the
                # average of the sampled screen colours.
                if count and keymap.get("additional"):
                    avg = tuple(v // count for v in totals)
                    for code in keymap["additional"]:
                        if code:
                            report += struct.pack("<HBBB", code, *avg)
                with hid_transaction():
                    if not _set_report(node, bytes(report)):
                        raise RuntimeError("Aurora HID write failed")
                time.sleep(REFRESH_SECONDS)
            except (KeyboardInterrupt, SystemExit):
                break
            except Exception as exc:
                sys.stderr.write(f"aurora: {exc}\n")
                time.sleep(1)
    finally:
        # Always restore the profile currently active on the keyboard.
        with hid_transaction():
            current = keyboard_rgb._request(node, 0xCA)
            if current is not None:
                profile = current[4]
            _set_report(node, bytes([0x07, OP_AURORA_START_STOP, 0xC0, 0x03, 2, profile]))
        try:
            if PID_FILE.read_text().strip() == str(os.getpid()):
                PID_FILE.unlink(missing_ok=True)
        except OSError:
            pass


if __name__ == "__main__":
    if __package__ is None:
        raise SystemExit("Run Aurora with: python3 -m legion.aurora run")
    run()
