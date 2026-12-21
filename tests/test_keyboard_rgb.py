"""Device-selection tests for the Spectrum keyboard controller.

No hardware needed: sysfs and the HID wrappers are faked.
Run with: python3 -m unittest discover -s tests
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from legion import keyboard_rgb as kb  # noqa: E402
import legion.machine as machine_mod  # noqa: E402
import legion.state as state_mod  # noqa: E402


def _resp(op: int, status: int = 0) -> bytes:
    return bytes([0x07, op, 0xC0, 0x03, status]) + bytes(955)


class FakeIO:
    """Per-node Spectrum responses. compat/bright of None means no answer."""

    def __init__(self, devices: dict[str, dict]):
        self.devices = devices
        self.last_op: dict[str, int] = {}
        self.calls: list[tuple[str, str, int | None]] = []

    def set_report(self, node: str, data: bytes) -> bool:
        op = data[1]
        self.calls.append(("set", node, op))
        dev = self.devices.get(node)
        if dev is None:
            return False
        if op == kb.OP_COMPATIBILITY and dev["compat"] is not None:
            self.last_op[node] = op
            return True
        if op == kb.OP_GET_BRIGHTNESS and dev["bright"] is not None:
            self.last_op[node] = op
            return True
        return False

    def get_report(self, node: str, report_id: int = 0x07) -> bytes | None:
        self.calls.append(("get", node, None))
        op = self.last_op.get(node)
        dev = self.devices.get(node)
        if op is None or dev is None:
            return None
        if op == kb.OP_COMPATIBILITY:
            return _resp(kb.OP_COMPATIBILITY, dev["compat"])
        if op == kb.OP_GET_BRIGHTNESS:
            return _resp(kb.OP_GET_BRIGHTNESS, dev["bright"])
        return None


class FindDeviceTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.hidraws = ["hidraw1", "hidraw3"]
        for name, pid in (("hidraw1", "c193"), ("hidraw3", "c197")):
            dev = Path(self.tmp, name, "device")
            dev.mkdir(parents=True)
            (dev / "uevent").write_text(f"HID_ID=0003:0000048D:0000{pid}\n")
            (dev / "report_descriptor").write_bytes(b"\x06\x89\xff")

        orig_glob = kb.glob.glob
        self.addCleanup(setattr, kb.glob, "glob", orig_glob)
        kb.glob.glob = lambda pattern: [str(Path(self.tmp, n)) for n in self.hidraws]

        for module, name, value in (
            (machine_mod, "get_machine", lambda: {"series": "legion-pro-7", "generation": 10}),
            (machine_mod, "keyboard_pid_family", lambda series, gen: 0xC100),
        ):
            original = getattr(module, name)
            self.addCleanup(setattr, module, name, original)
            setattr(module, name, value)

        original_cache = kb._device_cache
        self.addCleanup(setattr, kb, "_device_cache", original_cache)
        kb._device_cache = None

    def use_io(self, devices: dict[str, dict]) -> FakeIO:
        io = FakeIO(devices)
        for name, fn in (("_set_report", io.set_report), ("_get_report", io.get_report)):
            patcher = mock.patch.object(kb, name, side_effect=fn)
            patcher.start()
            self.addCleanup(patcher.stop)
        return io

    def test_single_candidate_is_untouched(self) -> None:
        self.hidraws = ["hidraw1"]
        io = self.use_io({})
        self.assertEqual(kb.find_device(), "/dev/hidraw1")
        self.assertEqual(io.calls, [])

    def test_selects_only_responding_controller(self) -> None:
        io = self.use_io({
            "/dev/hidraw1": {"compat": None, "bright": None},
            "/dev/hidraw3": {"compat": 0, "bright": 5},
        })
        self.assertEqual(kb.find_device(), "/dev/hidraw3")
        self.assertFalse(any(node == "/dev/hidraw1" and op == kb.OP_GET_BRIGHTNESS
                             for _, node, op in io.calls))

    def test_skips_incompatible_status(self) -> None:
        self.use_io({
            "/dev/hidraw1": {"compat": 1, "bright": 5},
            "/dev/hidraw3": {"compat": 0, "bright": 5},
        })
        self.assertEqual(kb.find_device(), "/dev/hidraw3")

    def test_requires_brightness_not_only_compatibility(self) -> None:
        self.use_io({
            "/dev/hidraw1": {"compat": 0, "bright": None},
            "/dev/hidraw3": {"compat": 0, "bright": 5},
        })
        self.assertEqual(kb.find_device(), "/dev/hidraw3")

    def test_no_responder_falls_back_without_caching(self) -> None:
        io = self.use_io({
            "/dev/hidraw1": {"compat": None, "bright": None},
            "/dev/hidraw3": {"compat": None, "bright": None},
        })
        self.assertEqual(kb.find_device(), "/dev/hidraw1")
        once = len(io.calls)
        self.assertEqual(kb.find_device(), "/dev/hidraw1")
        self.assertGreater(len(io.calls), once)
        self.assertIsNone(kb._device_cache)

    def test_cache_reused_until_candidates_change(self) -> None:
        io = self.use_io({
            "/dev/hidraw1": {"compat": None, "bright": None},
            "/dev/hidraw3": {"compat": 0, "bright": 5},
        })
        self.assertEqual(kb.find_device(), "/dev/hidraw3")
        once = len(io.calls)
        self.assertEqual(kb.find_device(), "/dev/hidraw3")
        self.assertEqual(len(io.calls), once)
        self.hidraws = ["hidraw1", "hidraw3", "hidraw5"]
        dev = Path(self.tmp, "hidraw5", "device")
        dev.mkdir(parents=True)
        (dev / "uevent").write_text("HID_ID=0003:0000048D:0000c193\n")
        (dev / "report_descriptor").write_bytes(b"\x06\x89\xff")
        self.assertEqual(kb.find_device(), "/dev/hidraw3")
        self.assertGreater(len(io.calls), once)

    def test_get_state_uses_selected_controller(self) -> None:
        io = self.use_io({
            "/dev/hidraw1": {"compat": None, "bright": None},
            "/dev/hidraw3": {"compat": 0, "bright": 5},
        })
        original_load, original_save = state_mod.load, state_mod.save
        self.addCleanup(setattr, state_mod, "load", original_load)
        self.addCleanup(setattr, state_mod, "save", original_save)
        state_mod.load = lambda: {}
        state_mod.save = lambda state: None

        state = kb.get_state()
        self.assertTrue(state["available"])
        self.assertEqual(state["brightness"], 5)
        self.assertFalse(any(node == "/dev/hidraw1" and op == kb.OP_GET_BRIGHTNESS
                             for _, node, op in io.calls))


if __name__ == "__main__":
    unittest.main()
