from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

from .sysfs import read_text, run_cmd, safe_write

LEGION_BASE = Path("/sys/devices/platform/legion")
LEGION_IGPUMODE = LEGION_BASE / "igpumode"
LEGION_GSYNC = LEGION_BASE / "gsync"

LEGION_IGPU_MODES = [
    {
        "id": "hybrid",
        "legion": "0",
        "label": "Hybrid",
        "desc": "iGPU drives the panel. dGPU wakes on demand, then powers off.",
    },
    {
        "id": "igpu-only",
        "legion": "1",
        "label": "iGPU only",
        "desc": "dGPU disconnected for best battery. May need a reboot.",
    },
    {
        "id": "hybrid-auto",
        "legion": "2",
        "label": "Hybrid auto",
        "desc": "Firmware connects and disconnects the dGPU automatically.",
    },
    {
        "id": "dgpu",
        "legion": None,
        "label": "Discrete GPU",
        "desc": "Internal display driven by the dGPU with G-Sync (LLT HybridModeState.Off).",
    },
]


def _support_enabled(name: str) -> bool:
    """Firmware support query backing sysfs node existence (LLT WMI checks)."""
    raw = read_text(LEGION_BASE / f"issupport{name}")
    if raw is None:
        return True  # older kernels do not expose the query
    try:
        return int(raw.strip()) > 0
    except ValueError:
        return False


def _legion_igpu() -> str | None:
    if not _support_enabled("igpumode") or not LEGION_IGPUMODE.exists():
        return None
    value = read_text(LEGION_IGPUMODE)
    return value if value in ("0", "1", "2") else None


def get_gsync() -> dict:
    available = _support_enabled("gsync") and LEGION_GSYNC.exists()
    if not available:
        return {"available": False, "enabled": False}
    raw = read_text(LEGION_GSYNC)
    return {"available": True, "enabled": raw == "0" if raw in ("0", "1") else None}


def _set_gsync_raw(enabled: bool) -> dict:
    if not _support_enabled("gsync") or not LEGION_GSYNC.exists():
        return {"status": "error", "message": "G-Sync is not supported by this firmware"}
    target = "0" if enabled else "1"
    result = safe_write(LEGION_GSYNC, target)
    if result["status"] == "success":
        if read_text(LEGION_GSYNC) != target:
            return {"status": "error", "message": "Firmware did not apply the G-Sync change"}
        result["gsync"] = bool(enabled)
        result["message"] = "G-Sync on" if enabled else "G-Sync off"
    return result


def set_gsync(enabled: bool) -> dict:
    """LLT HybridModeFeature: G-Sync on = discrete, off = hybrid default."""
    result = _set_gsync_raw(enabled)
    if result["status"] != "success":
        return result
    if not enabled and _support_enabled("igpumode") and LEGION_IGPUMODE.exists():
        if read_text(LEGION_IGPUMODE) != "0":
            mode = safe_write(LEGION_IGPUMODE, "0")
            if mode["status"] != "success" or read_text(LEGION_IGPUMODE) != "0":
                return {"status": "error",
                        "message": "G-Sync disabled, but the hybrid iGPU policy could not be restored"}
    return result

WORKING_MODES = [
    {
        "id": "hybrid",
        "label": "Hybrid",
        "desc": "iGPU drives the panel. dGPU wakes on demand, then powers off.",
    },
    {
        "id": "dgpu",
        "label": "Discrete GPU",
        "desc": "Internal display on the NVIDIA GPU. Best performance, worst idle power.",
    },
    {
        "id": "igpu",
        "label": "iGPU only",
        "desc": "dGPU disconnected. Best battery. Set this in BIOS on current kernels.",
    },
]


def _find_pci(vendor_id: str) -> Path | None:
    for dev in sorted(Path("/sys/bus/pci/devices").iterdir()):
        if (read_text(dev / "class") or "").startswith("0x030") and (read_text(dev / "vendor") or "").lower() == vendor_id:
            return dev
    return None


def _is_display_pci(dev: Path, vendor: str) -> bool:
    cls = read_text(dev / "class") or ""
    return cls.startswith("0x030") and (read_text(dev / "vendor") or "").lower() == vendor


def _find_nvidia_pci() -> Path | None:
    return _find_pci("0x10de")


def _find_igpu_pci() -> Path | None:
    known = Path("/sys/bus/pci/devices/0000:00:02.0")
    if _is_display_pci(known, "0x8086"):
        return known
    return _find_pci("0x8086") or _find_pci("0x1022")


def _lspci_name(pci: Path) -> str | None:
    if not pci.exists():
        return None
    addr = pci.name
    out = run_cmd(["lspci", "-s", addr], timeout=1.0)
    if not out:
        return None
    parts = out.split(":", 2)
    if len(parts) >= 3:
        name = parts[2].strip()
        for junk in ("NVIDIA Corporation ", "Intel Corporation ", "[AMD/ATI] "):
            name = name.replace(junk, "")
        name = re.sub(r"\s*\(rev [0-9a-fA-F]+\)", "", name).strip()
        if "[" in name and "]" in name:
            inner = name[name.find("[") + 1 : name.find("]")]
            if inner:
                return inner
        return name.strip()
    return None


def _smi_gpu_args(nvidia: Path | None) -> list[str]:
    # Scope every nvidia-smi query/kill to the selected PCI display device.
    if not nvidia or not nvidia.exists():
        return []
    return ["-i", nvidia.name.replace("0000:", "00000000:", 1)]


def _nvidia_smi_query(nvidia: Path | None = None) -> dict | None:
    if not Path("/dev/nvidia0").exists() and not Path("/dev/nvidiactl").exists():
        return None
    out = run_cmd(
        ["nvidia-smi", *_smi_gpu_args(nvidia),
         "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total,"
         "power.draw,power.limit,driver_version,clocks.current.graphics,clocks.current.memory,pstate",
         "--format=csv,noheader,nounits"],
        timeout=2.5,
    )
    if not out:
        return None
    parts = [p.strip() for p in out.splitlines()[0].split(",")]
    if len(parts) < 8:
        return None

    def num(idx, cast=float):
        try:
            return cast(parts[idx])
        except (ValueError, IndexError):
            return None

    return {
        "name": parts[0],
        "temp": num(1),
        "utilization": num(2, int),
        "memory_used_mb": num(3),
        "memory_total_mb": num(4),
        "power_draw_w": num(5),
        "power_cap_w": num(6),
        "driver": parts[7],
        "clock_core_mhz": num(8, int),
        "clock_memory_mhz": num(9, int) if len(parts) > 9 else None,
        "pstate": parts[10] if len(parts) > 10 else None,
    }


def _nvidia_processes(nvidia: Path | None = None) -> list[dict]:
    out = run_cmd(
        ["nvidia-smi", *_smi_gpu_args(nvidia),
         "--query-compute-apps=pid,process_name,used_gpu_memory", "--format=csv,noheader,nounits"],
        timeout=1.5,
    )
    if not out:
        return []
    procs = []
    for line in out.splitlines():
        bits = [b.strip() for b in line.split(",")]
        if len(bits) >= 2 and bits[0].isdigit():
            procs.append({
                "pid": int(bits[0]),
                "name": Path(bits[1]).name,
                "mem_mb": bits[2] if len(bits) > 2 else "—",
            })
    return procs[:8]


def dgpu_asleep() -> bool:
    """True when runtime PM reports the dGPU suspended (D3cold).

    nvidia-smi wakes a suspended dGPU, so callers must skip nvidia-smi
    probes while this is true or monitoring alone keeps the dGPU awake.
    """
    nvidia = _find_nvidia_pci()
    if not nvidia or not nvidia.exists():
        return True
    return (
        read_text(nvidia / "power/runtime_status") == "suspended"
        or read_text(nvidia / "power_state") == "D3cold"
    )


def _pci_of_drm_connector(connector: Path) -> Path | None:
    """Walk the connector's device chain up to the owning PCI device."""
    current = connector / "device"
    for _ in range(8):
        if not current.is_dir():
            return None
        if (current / "vendor").is_file() and (current / "class").is_file():
            return current
        parent = current.parent.resolve()
        if parent == current or parent == Path("/"):
            return None
        current = parent
    return None


def _external_nvidia_displays() -> bool:
    for status in Path("/sys/class/drm").glob("card*-*/status"):
        connector = status.parent
        port = connector.name.split("-", 1)[-1] if "-" in connector.name else ""
        # The internal laptop panel is eDP, not an external display.
        if not port or port.startswith("eDP") or read_text(status) != "connected":
            continue
        pci = _pci_of_drm_connector(connector)
        if pci and (read_text(pci / "vendor") or "").lower() == "0x10de":
            return True
    return False


def _detect_working_mode(nvidia: Path | None) -> str:
    intel = _find_igpu_pci()
    intel_boot = read_text(intel / "boot_vga") == "1" if intel and intel.exists() else False
    nvidia_present = nvidia is not None and nvidia.exists()
    nvidia_boot = read_text(nvidia / "boot_vga") == "1" if nvidia_present else False
    nvidia_bound = (nvidia / "driver").exists() if nvidia_present else False

    if nvidia_boot and nvidia_present:
        return "dgpu"
    if intel_boot and nvidia_present and nvidia_bound:
        return "hybrid"
    if intel_boot and not nvidia_present:
        return "igpu"
    if intel_boot and nvidia_present and not nvidia_bound:
        return "igpu"
    if nvidia_present:
        return "hybrid"
    return "unknown"


def _kill_dgpu_processes(procs: list[dict], nvidia: Path | None = None) -> list[str]:
    for proc in procs:
        pid = proc.get("pid")
        if not pid:
            continue
        try:
            subprocess.run(["kill", "-TERM", str(pid)], timeout=1.0, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass

    time.sleep(0.5)  # give normal clients time to release the device
    remaining = {p["pid"] for p in _nvidia_processes(nvidia)}
    failed = []
    for proc in procs:
        pid = proc.get("pid")
        if pid and pid in remaining:
            failed.append(proc.get("name") or str(pid))
    return failed


def get_gpu() -> dict:
    nvidia = _find_nvidia_pci()
    runtime = read_text(nvidia / "power/runtime_status") if nvidia else None
    power_state = read_text(nvidia / "power_state") if nvidia else None
    # Skip nvidia-smi while suspended: probing wakes the dGPU and polling
    # alone would keep it awake (see dgpu_asleep).
    asleep = runtime == "suspended" or power_state == "D3cold"
    smi = None if asleep else _nvidia_smi_query(nvidia)
    powered = bool(smi) or runtime == "active"
    gsync = get_gsync()
    igpumode = _legion_igpu()
    # LLT HybridModeFeature.Pack: G-Sync on means discrete; otherwise the
    # iGPU policy determines hybrid / iGPU-only / hybrid-auto.
    if gsync["enabled"] is True:
        working = "dgpu"
    elif igpumode is not None:
        working = next((m["id"] for m in LEGION_IGPU_MODES if m["legion"] == igpumode),
                       _detect_working_mode(nvidia))
    else:
        working = _detect_working_mode(nvidia)
    from . import tuning

    oc = tuning.get_tuning()["controls"]["gpu_oc"]
    procs = _nvidia_processes(nvidia) if smi or powered else []
    external = _external_nvidia_displays()

    name = (smi or {}).get("name") or (_lspci_name(nvidia) if nvidia else None) or "NVIDIA GPU"
    intel = _find_igpu_pci()
    intel_name = (_lspci_name(intel) if intel else None) or "Integrated Graphics"

    status = "Unknown"
    if not nvidia or not nvidia.exists():
        status = "Not found"
    elif runtime == "suspended" or power_state == "D3cold":
        status = "Powered off"
    elif smi and (smi.get("utilization") or 0) > 0:
        status = "Active"
    elif powered:
        status = "Idle"
    else:
        status = "Unavailable"

    modes = []
    if gsync["available"] or igpumode is not None:
        for mode in LEGION_IGPU_MODES:
            switchable = (mode["id"] == "dgpu" and gsync["available"]) or (
                mode["id"] != "dgpu" and igpumode is not None and gsync["available"]
            )
            modes.append({**mode, "selected": mode["id"] == working, "switchable": switchable})
    else:
        for mode in WORKING_MODES:
            modes.append({**mode, "selected": mode["id"] == working, "switchable": False})

    can_deactivate = (
        working == "hybrid"
        and powered
        and status in ("Active", "Idle")
        and not external
    )

    return {
        "available": nvidia is not None and nvidia.exists(),
        "name": name,
        "igpu_name": intel_name,
        "working_mode": working,
        "working_label": next((m["label"] for m in modes if m["id"] == working), working),
        "working_modes": modes,
        "working_note": "Applies immediately. A reboot may be needed on some firmware." if modes[0]["switchable"] else "Mux changes need a BIOS reboot on this kernel. Detection stays live.",
        "gsync": gsync,
        "status": status,
        "powered": powered,
        "runtime": runtime,
        "power_state": power_state,
        "external_display": external,
        "can_deactivate": can_deactivate,
        "can_kill_processes": bool(procs),
        "overclock": oc["value"] == 1 if oc["available"] else None,
        "overclock_available": oc["writable"],
        "processes": procs,
        "temp": (smi or {}).get("temp"),
        "utilization": (smi or {}).get("utilization"),
        "memory_used_mb": (smi or {}).get("memory_used_mb"),
        "memory_total_mb": (smi or {}).get("memory_total_mb"),
        "power_draw_w": (smi or {}).get("power_draw_w"),
        "power_cap_w": (smi or {}).get("power_cap_w"),
        "driver": (smi or {}).get("driver"),
        "clock_core_mhz": (smi or {}).get("clock_core_mhz"),
        "clock_memory_mhz": (smi or {}).get("clock_memory_mhz"),
        "pstate": (smi or {}).get("pstate"),
    }


def set_gpu_mode(mode: str) -> dict:
    """LLT HybridModeFeature.Pack/Unpack: G-Sync and iGPU policy together."""
    gsync = get_gsync()
    igpumode = _legion_igpu()
    if mode == "dgpu":
        if not gsync["available"]:
            return {"status": "error",
                    "message": "Discrete mode needs G-Sync firmware support or a BIOS mux switch"}
        if gsync["enabled"] is True:
            return {"status": "success", "gpu_mode": mode, "message": "GPU mode: dgpu (already active)"}
        result = _set_gsync_raw(True)
        if result["status"] == "success":
            result["gpu_mode"] = mode
            result["message"] = "GPU mode: Discrete GPU (G-Sync on; reboot may be needed)"
        return result

    legion_ids = {m["id"]: m["legion"] for m in LEGION_IGPU_MODES if m["legion"] is not None}
    if mode not in legion_ids:
        return {"status": "error", "message": f"Unknown GPU mode: {mode}"}
    if not gsync["available"] or igpumode is None:
        return {"status": "error",
                "message": "GPU mode switching needs G-Sync and iGPU policy support on this firmware"}
    if _external_nvidia_displays() and mode == "igpu-only":
        return {"status": "error", "message": "Disconnect external displays on the dGPU first."}

    if gsync["enabled"] is True:
        result = _set_gsync_raw(False)
        if result["status"] != "success":
            return result
    target = legion_ids[mode]
    if read_text(LEGION_IGPUMODE) == target:
        return {"status": "success", "gpu_mode": mode, "message": f"GPU mode: {mode} (already active)"}
    result = safe_write(LEGION_IGPUMODE, target)
    if result["status"] == "success":
        if read_text(LEGION_IGPUMODE) != target:
            return {"status": "error", "message": "Firmware did not apply the GPU mode change"}
        result["gpu_mode"] = mode
        result["message"] = f"GPU mode: {mode}"
    return result


def deactivate_dgpu(kill_processes: bool = False) -> dict:
    nvidia = _find_nvidia_pci()
    if not nvidia or not nvidia.exists():
        return {"status": "error", "message": "Discrete GPU not found"}
    if _detect_working_mode(nvidia) != "hybrid":
        return {"status": "error", "message": "Deactivate dGPU only works in Hybrid mode."}
    if _external_nvidia_displays():
        return {"status": "error", "message": "Disconnect external displays on the dGPU first."}

    procs = _nvidia_processes(nvidia)
    if procs:
        if not kill_processes:
            names = ", ".join(p["name"] for p in procs[:4])
            return {
                "status": "error",
                "message": f"dGPU is in use ({names}). End those apps or use force deactivate.",
                "processes": procs,
                "can_kill": True,
            }
        failed = _kill_dgpu_processes(procs, nvidia)
        if failed:
            return {
                "status": "error",
                "message": f"Could not stop: {', '.join(failed)}",
                "processes": _nvidia_processes(nvidia),
            }
        procs = _nvidia_processes(nvidia)
        if procs:
            return {
                "status": "error",
                "message": "Some dGPU processes are still running.",
                "processes": procs,
            }

    control = nvidia / "power" / "control"
    result = safe_write(control, "auto")
    if result["status"] == "success":
        result["dgpu"] = "suspend-requested"
        if kill_processes:
            result["killed_processes"] = True
    return result


def set_gpu_oc(enabled: bool) -> dict:
    """Set only the firmware OC switch; clock locking is not an OC offset."""
    from . import tuning

    result = tuning.set_tuning("gpu_oc", int(enabled))
    if result["status"] == "success":
        result["gpu_oc"] = bool(enabled)
    return result
