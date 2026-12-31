"""The interface's colours: the operating system's accent on its light or dark background, always readable."""

from textual.color import Color
from textual.theme import Theme

from modules.core import os_accent

FALLBACK_ACCENT = "#0078D4"
DARK_BACKGROUND, LIGHT_BACKGROUND = "#181818", "#F7F7F7"
# WCAG 1.4.3 for text: the accent colours the title and the keys in the footer.
MIN_CONTRAST = 4.5
STEPS = 20


def _channel(value):
    value /= 255
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def luminance(color):
    """WCAG relative luminance."""
    return 0.2126 * _channel(color.r) + 0.7152 * _channel(color.g) + 0.0722 * _channel(color.b)


def contrast(one, other):
    """WCAG contrast ratio, 1 to 21."""
    low, high = sorted((luminance(one), luminance(other)))
    return (high + 0.05) / (low + 0.05)


def readable(accent, background):
    """`accent`, moved towards white or black only as far as it takes to read on `background`."""
    accent, background = Color.parse(accent), Color.parse(background)
    target = Color.parse("white" if luminance(background) < 0.18 else "black")
    shades = (accent.blend(target, step / STEPS) for step in range(STEPS + 1))
    return next(shade for shade in shades if contrast(shade, background) >= MIN_CONTRAST)


def text_on(color):
    """Black or white, whichever reads better on `color`."""
    return max(("#FFFFFF", "#000000"), key=lambda text: contrast(Color.parse(text), color))


DARK = {"background": DARK_BACKGROUND, "surface": "#202020", "panel": "#2B2B2B", "foreground": "#EDEDED"}
DARK |= {"success": "#6CCB5F", "warning": "#FCE100", "error": "#FF99A4"}
LIGHT = {"background": LIGHT_BACKGROUND, "surface": "#FFFFFF", "panel": "#E9E9E9", "foreground": "#1B1B1B"}
LIGHT |= {"success": "#0F7B0F", "warning": "#8A5700", "error": "#C42B1C"}


def build(accent, dark):
    """The theme for an accent and a preference; None for either takes the fallback."""
    dark = dark is not False
    name, colours = ("dark", DARK) if dark else ("light", LIGHT)
    shade = readable(accent or FALLBACK_ACCENT, colours["background"])
    return Theme(
        name=f"system-{shade.hex.lstrip('#').lower()}-{name}",
        primary=shade.hex,
        accent=shade.hex,
        secondary=shade.hex,
        dark=dark,
        variables={
            "button-color-foreground": text_on(shade),
            "block-cursor-foreground": text_on(shade),
            "block-cursor-background": shade.hex,
            "footer-key-foreground": shade.hex,
        },
        **colours,
    )


def from_system():
    """The theme for what the operating system says now."""
    return build(*os_accent.read())
