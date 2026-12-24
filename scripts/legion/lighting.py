"""Aggregated lighting state and setters for the panel."""

from __future__ import annotations

from . import aurora, keyboard_rgb, leds, legacy_keyboard


def get_lighting() -> dict:
    keyboard = keyboard_rgb.get_state()
    legacy = legacy_keyboard.get_keyboard()
    white = leds.keyboard_backlight()
    logo = leds.panel_logo_backlight()
    # LLT Spectrum PanelLogoBacklight requires the Full layout; other
    # laptops can still expose a LenovoLighting logo LED independently.
    if keyboard.get("available"):
        spectrum = (keyboard.get("layout") or {}).get("spectrumLayout")
        if spectrum != "full":
            logo = {"available": False, "on": None}
    # LLT WhiteKeyboardBacklightFeature hides white controls when any
    # controllable RGB/Spectrum keyboard is present.
    if keyboard.get("available") or legacy["available"]:
        white = {"available": False, "level": None, "max": None}
    return {
        "available": (keyboard.get("available", False) or legacy["available"]
                      or white["available"] or logo["available"]),
        "keyboard": keyboard,
        "legacy": legacy,
        "white": white,
        "logo": logo,
        "aurora": aurora.status(),
    }


def set_keyboard_power(on: bool) -> dict:
    return keyboard_rgb.set_power(on)


def set_keyboard_effect(effect: str, color: str | None = None, speed: int | None = None, direction: int | None = None) -> dict:
    return keyboard_rgb.set_effect(effect, color, speed, direction)


def set_keyboard_keys(keycodes: list[int], color: str) -> dict:
    return keyboard_rgb.set_keys(keycodes, color)


def set_keyboard_param(speed: int | None = None, direction: int | None = None) -> dict:
    return keyboard_rgb.apply_last(speed, direction)


def set_keyboard_brightness(level: int) -> dict:
    return keyboard_rgb.set_brightness(level)


def set_keyboard_profile(profile: int) -> dict:
    return keyboard_rgb.set_profile(profile)


def set_legacy_preset(preset: str) -> dict:
    return legacy_keyboard.set_keyboard(preset)


def set_legacy_level(level: int) -> dict:
    return legacy_keyboard.set_keyboard_level(level)


def set_logo(enabled: bool) -> dict:
    return leds.set_panel_logo_backlight(enabled)


def set_white_level(level: int) -> dict:
    return leds.set_keyboard_backlight(level)


def aurora_start() -> dict:
    return aurora.start()


def aurora_stop() -> dict:
    return aurora.stop()
