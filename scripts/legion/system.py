from __future__ import annotations

import os
from pathlib import Path

from .sysfs import helper_available, helper_outdated, read_text


def _format_uptime(seconds: float) -> str:
    mins = int(seconds // 60)
    days, rem = divmod(mins, 1440)
    hours, rem_mins = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours}h"
    if hours > 0:
        return f"{hours}h {rem_mins}m"
    return f"{rem_mins}m"


def _cpu_freq_ghz() -> float | None:
    freqs: list[int] = []
    try:
        for path in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq"):
            raw = read_text(path)
            if raw and raw.isdigit():
                freqs.append(int(raw))
    except OSError:
        return None
    if not freqs:
        return None
    return round((sum(freqs) / len(freqs)) / 1_000_000, 2)


def get_system() -> dict:
    info = {
        "product": "Lenovo",
        "family": "Legion",
        "cpu_model": "Unknown CPU",
        "cpu_cores": os.cpu_count(),
        "cpu_freq_ghz": _cpu_freq_ghz(),
        "hostname": os.uname().nodename,
        "kernel": os.uname().release,
        "ram_gb": None,
        "ram_total_gb": None,
        "ram_used_gb": None,
        "ram_percent": None,
        "disk_total_gb": None,
        "disk_used_gb": None,
        "disk_percent": None,
        "load_1m": None,
        "load_5m": None,
        "uptime_label": None,
        "privileged": helper_available(),
        "privileged_outdated": helper_outdated(),
    }
    for key, node in (
        ("vendor", "sys_vendor"),
        ("product", "product_name"),
        ("family", "product_family"),
        ("board", "board_name"),
        ("bios_version", "bios_version"),
    ):
        val = read_text(Path(f"/sys/class/dmi/id/{node}"))
        if val:
            info[key] = val

    try:
        with open("/proc/cpuinfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("model name"):
                    info["cpu_model"] = line.split(":", 1)[1].strip()
                    break
    except OSError:
        pass

    try:
        mem_total_kb = mem_avail_kb = None
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    mem_total_kb = int(line.split()[1])
                elif line.startswith("MemAvailable:"):
                    mem_avail_kb = int(line.split()[1])
                if mem_total_kb is not None and mem_avail_kb is not None:
                    break
        if mem_total_kb:
            total_gb = mem_total_kb / 1_048_576
            info["ram_gb"] = round(total_gb)
            info["ram_total_gb"] = round(total_gb, 1)
            if mem_avail_kb is not None:
                used_gb = max(0.0, (mem_total_kb - mem_avail_kb) / 1_048_576)
                info["ram_used_gb"] = round(used_gb, 1)
                info["ram_percent"] = round((used_gb / total_gb) * 100)
    except (OSError, ValueError):
        pass

    try:
        st = os.statvfs("/")
        total_bytes = st.f_blocks * st.f_frsize
        avail_bytes = st.f_bavail * st.f_frsize
        used_bytes = max(0, total_bytes - (st.f_bfree * st.f_frsize))
        if total_bytes > 0:
            gb = 1024 ** 3
            info["disk_total_gb"] = round(total_bytes / gb)
            info["disk_used_gb"] = round(used_bytes / gb)
            usable = used_bytes + avail_bytes
            info["disk_percent"] = round((used_bytes / usable) * 100) if usable > 0 else 0
    except OSError:
        pass

    try:
        load1, load5, _ = os.getloadavg()
        info["load_1m"] = round(load1, 2)
        info["load_5m"] = round(load5, 2)
    except OSError:
        pass

    try:
        raw_up = Path("/proc/uptime").read_text(encoding="utf-8").split()[0]
        info["uptime_label"] = _format_uptime(float(raw_up))
    except (OSError, ValueError, IndexError):
        pass

    return info
