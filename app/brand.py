"""LangStudyGuard brand assets: name, bundled fonts, and the pixel fox.

The colors, fonts and fox are the ones langstudyguard.com uses, so the app and
the website read as one product. Nothing here touches learner data.
"""

from __future__ import annotations

import logging
import os
import sys
import tkinter as tk

import config

_LOGGER = logging.getLogger(__name__)

NAME = "LangStudyGuard"

_BODY = "Be Vietnam Pro"
_DISPLAY = "Bricolage Grotesque"
_FALLBACK = "Segoe UI"
_FR_PRIVATE = 0x10  # visible to this process only, nothing is installed


def asset_path(*parts: str) -> str:
    return os.path.join(config.resource_dir(), "assets", *parts)


def _load_private_font(filename: str) -> bool:
    """Register one bundled font for this process. False keeps the fallback."""
    path = asset_path("fonts", filename)
    if not os.path.isfile(path):
        return False
    if sys.platform != "win32":
        # Development only: Tk uses the font when it is installed and
        # substitutes its default when it is not.
        return True
    try:
        import ctypes

        return bool(ctypes.windll.gdi32.AddFontResourceExW(path, _FR_PRIVATE, 0))
    except Exception as error:  # noqa: BLE001 - a missing font must not stop the app
        _LOGGER.debug("Bundled font %s was not loaded: %s", filename, error)
        return False


_body_ready = all(
    [
        _load_private_font("BeVietnamPro-Regular.ttf"),
        _load_private_font("BeVietnamPro-Bold.ttf"),
    ]
)
_display_ready = _load_private_font("BricolageGrotesque-Bold.ttf")

FONT_BODY_FAMILY = _BODY if _body_ready else _FALLBACK
# The display face ships in bold only. Use it for bold headings.
FONT_DISPLAY_FAMILY = _DISPLAY if _display_ready else FONT_BODY_FAMILY


def pixel_image(master: tk.Misc, filename: str, scale: int = 1):
    """Pixel art at a whole-number scale, or None when it cannot be drawn."""
    try:
        image = tk.PhotoImage(master=master, file=asset_path(filename))
        return image.zoom(scale, scale) if scale > 1 else image
    except (tk.TclError, OSError, RuntimeError) as error:
        _LOGGER.debug("Brand image %s was not loaded: %s", filename, error)
        return None


def pixel_label(parent: tk.Misc, filename: str, *, scale: int, bg: str):
    """A label holding pixel art. Returns None instead of an empty box."""
    image = pixel_image(parent, filename, scale)
    if image is None:
        return None
    label = tk.Label(parent, image=image, bg=bg, bd=0, highlightthickness=0)
    label.image = image  # Tk drops an image nobody references
    return label


def set_window_icon(root: tk.Misc) -> None:
    """Fox icon for this window and every window opened from it."""
    image = pixel_image(root, "icon.png")
    if image is None:
        return
    try:
        root.iconphoto(True, image)
        root._brand_icon = image
    except (tk.TclError, AttributeError) as error:
        _LOGGER.debug("Window icon was not set: %s", error)
