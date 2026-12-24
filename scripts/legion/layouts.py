"""Spectrum keyboard geometry, transcribed from Lenovo Legion Toolkit.

Source of truth: LLT SpectrumKeyboard{ANSI,ISO,Jis}Control.xaml (main
cluster StackPanels, and the numpad island Grid). Widths are LLT pixels;
the QML divides by 32 to get key units. A width with code 0 is a hidden
spacer (LLT Visibility="Hidden" cells).

Row 0 of "island" is the 17-20 cluster (Home/End/PgUp/PgDn) that sits
above the numpad, level with the F-row; island rows 1-5 are the numpad
itself, level with main rows 1-5. ISO/JIS Enter (LLT: a tall cell in its
own column spanning the Caps and Tab rows) is appended to the Caps row,
the closest this row model can express.
"""

from __future__ import annotations

# Extra light zones outside the key cluster, per LLT's SpectrumLayout
# controls (SpectrumDevice{Full,FullAlternative,KeyboardAndFront}Control.xaml),
# in XAML order. "area" is where the cell sits around the keyboard.
# Which set applies is decided from the device's own reported matrix
# dimensions (see keyboard_rgb.get_layout), never from the machine model:
#   (20, 7) -> keyboard-only        (20, 8) -> keyboard-and-front
#   (22, 9) -> full / full-alternative (83G0/83AG only, as in LLT)
ZONES: dict[str, list[dict]] = {
    "keyboard-only": [],
    "keyboard-and-front": [
        *[{"code": c, "label": f"Front {i}", "area": "front"}
          for i, c in enumerate((0x1F5, 0x1F6, 0x1F7, 0x1F8, 0x1F9, 0x1FA), 1)],
    ],
    "full": [
        {"code": 0x5DD, "label": "Logo", "area": "logo"},
        *[{"code": c, "label": f"Rear {i}", "area": "rear"}
          for i, c in enumerate((0x3EB, 0x3EC, 0x3ED, 0x3EE), 1)],
        *[{"code": c, "label": f"Left {i}", "area": "left"}
          for i, c in enumerate((0x3EA, 0x3E9, 0x1F5, 0x1F6), 1)],
        *[{"code": c, "label": f"Right {i}", "area": "right"}
          for i, c in enumerate((0x3EF, 0x3F0, 0x1FE, 0x1FD), 1)],
        *[{"code": c, "label": f"Front {i}", "area": "front"}
          for i, c in enumerate((0x1F7, 0x1F8, 0x1F9, 0x1FA, 0x1FB, 0x1FC), 1)],
    ],
    "full-alternative": [
        {"code": 0x5DD, "label": "Logo", "area": "logo"},
        *[{"code": c, "label": f"Rear {i}", "area": "rear"}
          for i, c in enumerate((0x3EA, 0x3EB, 0x3EC, 0x3ED, 0x3EE, 0x3EF), 1)],
        *[{"code": c, "label": f"Left {i}", "area": "left"}
          for i, c in enumerate((0x3E9, 0x1F5, 0x1F6), 1)],
        *[{"code": c, "label": f"Right {i}", "area": "right"}
          for i, c in enumerate((0x3F0, 0x1FE, 0x1FD), 1)],
        *[{"code": c, "label": f"Front {i}", "area": "front"}
          for i, c in enumerate((0x1F7, 0x1F8, 0x1F9, 0x1FA, 0x1FB, 0x1FC), 1)],
    ],
}

# The one machine-type distinction LLT itself makes (Compatibility.cs
# GetHasAlternativeFullSpectrumLayout): same (22, 9) matrix, different
# zone wiring. Everything else is derived from the device.
FULL_ALTERNATIVE_MACHINE_TYPES = ("83G0", "83AG")


def _island() -> list[dict]:
    return [
        {"row": 0, "col": 0, "rowspan": 1, "colspan": 1, "code": 17},
        {"row": 0, "col": 1, "rowspan": 1, "colspan": 1, "code": 18},
        {"row": 0, "col": 2, "rowspan": 1, "colspan": 1, "code": 19},
        {"row": 0, "col": 3, "rowspan": 1, "colspan": 1, "code": 20},
        {"row": 1, "col": 0, "rowspan": 1, "colspan": 1, "code": 38},
        {"row": 1, "col": 1, "rowspan": 1, "colspan": 1, "code": 39},
        {"row": 1, "col": 2, "rowspan": 1, "colspan": 1, "code": 40},
        {"row": 1, "col": 3, "rowspan": 1, "colspan": 1, "code": 41},
        {"row": 2, "col": 0, "rowspan": 1, "colspan": 1, "code": 79},
        {"row": 2, "col": 1, "rowspan": 1, "colspan": 1, "code": 80},
        {"row": 2, "col": 2, "rowspan": 1, "colspan": 1, "code": 81},
        {"row": 2, "col": 3, "rowspan": 2, "colspan": 1, "code": 104},
        {"row": 3, "col": 0, "rowspan": 1, "colspan": 1, "code": 121},
        {"row": 3, "col": 1, "rowspan": 1, "colspan": 1, "code": 123},
        {"row": 3, "col": 2, "rowspan": 1, "colspan": 1, "code": 124},
        {"row": 4, "col": 0, "rowspan": 1, "colspan": 1, "code": 142},
        {"row": 4, "col": 1, "rowspan": 1, "colspan": 1, "code": 144},
        {"row": 4, "col": 2, "rowspan": 1, "colspan": 1, "code": 146},
        {"row": 4, "col": 3, "rowspan": 2, "colspan": 1, "code": 167},
        {"row": 5, "col": 0, "rowspan": 1, "colspan": 2, "code": 163},
        {"row": 5, "col": 2, "rowspan": 1, "colspan": 1, "code": 165},
    ]


LAYOUTS: dict[str, dict] = {
    "ansi": {
        "rows": [
            [[28.0, 1], [28.0, 2], [28.0, 3], [28.0, 4], [28.0, 5], [28.0, 6], [28.0, 7], [28.0, 8], [28.0, 9], [28.0, 10], [28.0, 11], [28.0, 12], [28.0, 13], [28.0, 14], [28.0, 15], [32.0, 16]],
            [[24.0, 22], [32.0, 23], [32.0, 24], [32.0, 25], [32.0, 26], [32.0, 27], [32.0, 28], [32.0, 29], [32.0, 30], [32.0, 31], [32.0, 32], [32.0, 33], [32.0, 34], [52.0, 56]],
            [[44.0, 64], [32.0, 66], [32.0, 67], [32.0, 68], [32.0, 69], [32.0, 70], [32.0, 71], [32.0, 72], [32.0, 73], [32.0, 74], [32.0, 75], [32.0, 76], [32.0, 77], [32.0, 78]],
            [[56.0, 85], [32.0, 109], [32.0, 110], [32.0, 88], [32.0, 89], [32.0, 90], [32.0, 113], [32.0, 114], [32.0, 91], [32.0, 92], [32.0, 93], [32.0, 95], [56.0, 119]],
            [[74.0, 106], [32.0, 130], [32.0, 131], [32.0, 111], [32.0, 112], [32.0, 135], [32.0, 136], [32.0, 115], [32.0, 116], [32.0, 117], [32.0, 118], [74.0, 141]],
            [[38.0, 127], [32.0, 128], [32.0, 150], [32.0, 151], [176.0, 152], [32.0, 154], [32.0, 155], [32.0, 0], [32.0, 157]],
            [[398.0, 0], [32.0, 156], [32.0, 159], [32.0, 161]],
        ],
        "island": _island(),
    },
    "iso": {
        "rows": [
            [[28.0, 1], [28.0, 2], [28.0, 3], [28.0, 4], [28.0, 5], [28.0, 6], [28.0, 7], [28.0, 8], [28.0, 9], [28.0, 10], [28.0, 11], [28.0, 12], [28.0, 13], [28.0, 14], [28.0, 15], [32.0, 16]],
            [[24.0, 22], [32.0, 23], [32.0, 24], [32.0, 25], [32.0, 26], [32.0, 27], [32.0, 28], [32.0, 29], [32.0, 30], [32.0, 31], [32.0, 32], [32.0, 33], [32.0, 34], [52.0, 56]],
            [[44.0, 64], [32.0, 66], [32.0, 67], [32.0, 68], [32.0, 69], [32.0, 70], [32.0, 71], [32.0, 72], [32.0, 73], [32.0, 74], [32.0, 75], [32.0, 76], [36.0, 77]],
            [[56.0, 85], [32.0, 109], [32.0, 110], [32.0, 88], [32.0, 89], [32.0, 90], [32.0, 113], [32.0, 114], [32.0, 91], [32.0, 92], [32.0, 93], [32.0, 95], [24.0, 168], [28.0, 119]],
            [[38.0, 106], [32.0, 78], [32.0, 130], [32.0, 131], [32.0, 111], [32.0, 112], [32.0, 135], [32.0, 136], [32.0, 115], [32.0, 116], [32.0, 117], [32.0, 118], [74.0, 141]],
            [[38.0, 127], [32.0, 128], [32.0, 150], [32.0, 151], [176.0, 152], [32.0, 154], [32.0, 155], [32.0, 0], [32.0, 157]],
            [[398.0, 0], [32.0, 156], [32.0, 159], [32.0, 161]],
        ],
        "island": _island(),
    },
    "jis": {
        "rows": [
            [[28.0, 1], [28.0, 2], [28.0, 3], [28.0, 4], [28.0, 5], [28.0, 6], [28.0, 7], [28.0, 8], [28.0, 9], [28.0, 10], [28.0, 11], [28.0, 12], [28.0, 13], [28.0, 14], [28.0, 15], [32.0, 16]],
            [[24.0, 22], [32.0, 23], [32.0, 24], [32.0, 25], [32.0, 26], [32.0, 27], [32.0, 28], [32.0, 29], [32.0, 30], [32.0, 31], [32.0, 32], [32.0, 33], [32.0, 34], [24.0, 168], [24.0, 56]],
            [[44.0, 64], [32.0, 66], [32.0, 67], [32.0, 68], [32.0, 69], [32.0, 70], [32.0, 71], [32.0, 72], [32.0, 73], [32.0, 74], [32.0, 75], [32.0, 96], [36.0, 76]],
            [[56.0, 85], [32.0, 109], [32.0, 110], [32.0, 88], [32.0, 89], [32.0, 90], [32.0, 113], [32.0, 114], [32.0, 91], [32.0, 92], [32.0, 93], [32.0, 95], [24.0, 77], [28.0, 119]],
            [[38.0, 106], [32.0, 78], [32.0, 130], [32.0, 131], [32.0, 111], [32.0, 112], [32.0, 135], [32.0, 136], [32.0, 115], [32.0, 116], [32.0, 117], [32.0, 118], [74.0, 141]],
            [[38.0, 127], [32.0, 128], [32.0, 150], [32.0, 151], [32.0, 169], [104.0, 152], [32.0, 170], [32.0, 171], [32.0, 155], [32.0, 0], [32.0, 157]],
            [[398.0, 0], [32.0, 156], [32.0, 159], [32.0, 161]],
        ],
        "island": _island(),
    },
    # LLT SpectrumKeyboard24ZoneControl: 24 vertical strips, codes 1-24.
    # The QML row model renders them as one row of narrow cells.
    "24zone": {
        "rows": [
            [[28.0, 1], [28.0, 2], [28.0, 3], [28.0, 4], [28.0, 5], [28.0, 6], [28.0, 7], [28.0, 8], [28.0, 9], [28.0, 10], [28.0, 11], [28.0, 12], [28.0, 13], [28.0, 14], [28.0, 15], [28.0, 16], [28.0, 17], [28.0, 18], [28.0, 19], [28.0, 20], [28.0, 21], [28.0, 22], [28.0, 23], [28.0, 24]],
        ],
        "island": [],
    },
}
