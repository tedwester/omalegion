from __future__ import annotations

import re
from pathlib import Path

MACHINE_TYPES = {
    "83F0": "legion-5", "83F1": "legion-5", "83M0": "legion-5",
    "83NX": "legion-5", "83N2": "legion-5", "83LY": "legion-5",
    "83DG": "legion-5", "83EW": "legion-5", "83EG": "legion-5",
    "83JJ": "legion-5", "82RC": "legion-5", "82RB": "legion-5",
    "82TB": "legion-5", "83EF": "legion-5", "82RE": "legion-5",
    "82RD": "legion-5", "83RD": "legion-5", "83Q7": "legion-5", "83Q6": "legion-5",
    "83RW": "legion-5", "83VK": "legion-5",
    "83DH": "legion-slim-5", "83EX": "legion-slim-5", "82Y5": "legion-slim-5",
    "82Y9": "legion-slim-5", "82YA": "legion-slim-5", "83D6": "legion-slim-5",
    "83LT": "legion-pro-5", "83F3": "legion-pro-5", "83DF": "legion-pro-5",
    "83F2": "legion-pro-5", "83LU": "legion-pro-5", "82WM": "legion-pro-5",
    "83NN": "legion-pro-5", "82WK": "legion-pro-5", "82JQ": "legion-pro-5",
    "83KY": "legion-7", "83FD": "legion-7", "82UH": "legion-7",
    "82TD": "legion-7", "82N6": "legion-7", "83V9": "legion-7",
    "83RU": "legion-pro-7", "83F5": "legion-pro-7", "83DE": "legion-pro-7",
    "82WR": "legion-pro-7", "82WQ": "legion-pro-7", "82WS": "legion-pro-7",
    "83G0": "legion-9", "83EY": "legion-9",
    "83E1": "legion-go",
}

MODEL_KEYWORDS = (
    ("loq", "loq"),
    ("ideapad gaming", "ideapad-gaming"),
    ("ideapad", "ideapad"),
    ("xiaoxin", "ideapad"),
    ("yoga", "yoga"),
    ("lenovo slim", "lenovo-slim"),
    ("thinkbook", "thinkbook"),
    ("legion", "legion-legacy"),
    ("motorola", "motorola"),
    ("motobook", "motorola"),
)

# LLT SpectrumKeyboardBacklightController.Is24ZoneKeyboard machine list.
KEYBOARD_24ZONE_TYPES = {
    "83F2", "83LT", "83F3", "83F0", "83LY", "83M0", "83F1", "83NX", "83N2",
    "83LU", "83NN", "83JE", "83JF", "83JG", "83JH", "83Q1", "83Q6", "83Q8", "83RW", "83VK",
}


# LLT SpectrumKeyboardBacklightController.IsPerKeyKeyboard machine list.
KEYBOARD_PER_KEY_TYPES = {
    "83KY", "83F5", "83LV", "83F6", "83F4", "83RU", "83RV", "83EY",
}


def is_1zone_keyboard(mtm: str | None, gen: int) -> bool:
    """LLT Is1ZoneKeyboard: gen >= 10, not per-key, not 24-zone.

    LLT additionally overrides this with WMI.LenovoLightingData keyboard
    type 4, which has no sysfs equivalent on Linux.
    """
    return (gen >= 10 and (mtm or "").upper() not in KEYBOARD_24ZONE_TYPES
            and (mtm or "").upper() not in KEYBOARD_PER_KEY_TYPES)


def read(node: str) -> str | None:
    try:
        text = (Path("/sys/class/dmi/id") / node).read_text().strip()
        return text or None
    except OSError:
        return None


def machine_type() -> str | None:
    sku = read("product_sku") or ""
    match = re.search(r"\b([0-9A-Z]{4})\b", sku)
    if match:
        return match.group(1).upper()
    product = read("product_name") or ""
    match = re.search(r"\b([0-9A-Z]{4})\b", product)
    return match.group(1).upper() if match else None


def series(model: str | None, mtm: str | None) -> str:
    if mtm and mtm in MACHINE_TYPES:
        return MACHINE_TYPES[mtm]
    low = (model or "").lower()
    for keyword, name in MODEL_KEYWORDS:
        if keyword in low:
            return name
    return "unknown"


def generation(model: str | None) -> int:
    model = model or ""
    match = re.search(r"(?<=[A-Z]{3})(\d{1,2})", model, re.IGNORECASE)
    if match:
        return int(match.group(1))
    match = re.search(r"g(\d+)", model, re.IGNORECASE)
    if match:
        return int(match.group(1))
    for match in re.finditer(r"(?<!\d)\d{1,2}(?!\d)", model):
        value = int(match.group(0))
        if 14 <= value <= 18:
            continue
        return value
    return 0


def get_machine() -> dict:
    vendor = read("sys_vendor")
    product = read("product_name")
    family = read("product_family")
    mtm = machine_type()
    series_name = series(product or family, mtm)
    # LLT derives generation from the model string. Linux DMI splits it
    # between product_family ("Legion 7 16IRX9") and product_name ("83FD"),
    # and a bare MTM can parse as "83" — implausible as a generation. Use
    # the first plausible value (1-18) so 1-zone detection stays correct
    # across models.
    candidates = (generation(family or ""), generation(product or ""))
    gen = next((g for g in candidates if 1 <= g <= 18), 0)
    return {
        "vendor": vendor,
        "product": product,
        "family": family,
        "board": read("board_name"),
        "bios_version": read("bios_version"),
        "bios_date": read("bios_date"),
        "machine_type": mtm,
        "series": series_name,
        "generation": gen,
        "keyboard_24zone": mtm in KEYBOARD_24ZONE_TYPES,
    }
