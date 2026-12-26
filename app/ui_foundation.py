"""Shared presentation tokens for the Phase 19.2A desktop shell.

Tkinter stays the toolkit. These helpers paint Today. They do not score
answers, write SRS, or complete a study session.
"""

from __future__ import annotations

import logging
import sys
import tkinter as tk
from typing import Callable, Optional

import brand
import config

_LOGGER = logging.getLogger(__name__)

# Palette of langstudyguard.com. Navy acts, paper sits behind, amber asks for
# attention, green only ever means a correct answer or a finished step.
COLOR_PRIMARY = "#283D6B"
COLOR_PRIMARY_ACTIVE = "#1E2F55"
COLOR_ON_PRIMARY = "#F5F2E8"
COLOR_SOFT = "#EDF1F7"
COLOR_SOFT_HOVER = "#DEE5F0"
# The sky over the street on every page, and the paper of fields inside a card.
COLOR_BG = "#E1EBF5"
COLOR_FIELD = "#FAF9F6"
COLOR_TRACK = "#C3D0DF"
COLOR_SAND = "#F4EFE7"
COLOR_CARD = "#FFFFFF"
COLOR_BORDER = "#E2DFD7"
COLOR_TEXT = "#1B2438"
COLOR_MUTED = "#5A667E"
COLOR_DISABLED = "#8790A3"
COLOR_FOX = "#D96B38"
COLOR_OK = "#33583F"
COLOR_OK_SOFT = "#E5EEE7"
COLOR_OK_BORDER = "#3F6A50"
COLOR_WARM = "#FBEFD3"
COLOR_WARM_HOVER = "#F5E2B8"
COLOR_WARM_TEXT = "#6B4A12"
COLOR_WARM_BORDER = "#E8B05C"
COLOR_SOFT_BLUE = COLOR_SOFT
COLOR_ERROR_BG = "#F9E6DF"
COLOR_ERROR_TEXT = "#8E3F2A"
COLOR_DANGER_SOFT = COLOR_ERROR_BG
COLOR_DANGER_SOFT_HOVER = "#F2D5CA"
COLOR_NEUTRAL_BTN = COLOR_SAND
COLOR_NEUTRAL_BTN_HOVER = "#E9E2D6"
COLOR_SCROLLBAR = "#93A7BF"
COLOR_SCROLLBAR_HOVER = "#6F86A3"

# Pixels per wheel step; one notch on Windows is 20 steps.
WHEEL_STEP = 4

_CTK_INITIALIZED = False

FONT_BRAND = (brand.FONT_DISPLAY_FAMILY, 16, "bold")
FONT_GREETING = (brand.FONT_DISPLAY_FAMILY, 22, "bold")
FONT_CARD_TITLE = (brand.FONT_DISPLAY_FAMILY, 18, "bold")
FONT_BODY = (brand.FONT_BODY_FAMILY, 12)
FONT_SMALL = (brand.FONT_BODY_FAMILY, 10)
FONT_BUTTON = (brand.FONT_BODY_FAMILY, 13, "bold")
FONT_NAV = (brand.FONT_BODY_FAMILY, 10)

# Bold text from this pixel size up is a heading and uses the display face.
DISPLAY_FONT_MIN_SIZE = 18

PAD_PAGE = 28
PAD_CARD = 20
GAP = 16


def sync_status_kind(label: str) -> str:
    """Map an existing Cloud Sync label to a compact visual state.

    The label itself stays the source of truth. This only picks a color.
    """
    text = str(label or "").strip().lower()
    if "conflict" in text:
        return "conflict"
    if "offline" in text:
        return "offline"
    if "pending" in text or "partial" in text:
        return "pending"
    if "synced" in text or "caught up" in text:
        return "synced"
    if "guest" in text or "disabled" in text or "local" in text:
        return "guest"
    return "error"


def sync_status_colors(kind: str) -> tuple[str, str]:
    if kind == "synced":
        return COLOR_OK_SOFT, COLOR_OK
    if kind == "pending":
        return COLOR_WARM, COLOR_TEXT
    if kind == "offline":
        return COLOR_SOFT_BLUE, COLOR_TEXT
    if kind == "conflict":
        return COLOR_WARM, COLOR_ERROR_TEXT
    if kind == "guest":
        return COLOR_NEUTRAL_BTN, COLOR_MUTED
    return COLOR_ERROR_BG, COLOR_ERROR_TEXT


def paint_root(root: tk.Misc) -> None:
    try:
        root.configure(bg=COLOR_BG)
    except tk.TclError:
        pass


def label(
    parent: tk.Misc,
    text: str,
    *,
    font=None,
    fg: str = COLOR_TEXT,
    bg: str = COLOR_BG,
    wraplength: int = 0,
) -> tk.Label:
    widget = tk.Label(
        parent,
        text=text,
        font=font or FONT_BODY,
        fg=fg,
        bg=bg,
        justify="left",
        anchor="w",
    )
    if wraplength:
        widget.configure(wraplength=int(wraplength))
    return widget


def card(parent: tk.Misc) -> tk.Frame:
    """Warm card. Windows Tk does not clip children to a rounded mask, so the
    corner is a soft border and padding rather than a drawn radius.
    """
    return tk.Frame(
        parent,
        bg=COLOR_CARD,
        highlightbackground=COLOR_BORDER,
        highlightthickness=1,
        padx=PAD_CARD,
        pady=PAD_CARD,
        bd=0,
    )


def primary_button(parent: tk.Misc, text: str, command: Callable[[], None]) -> tk.Button:
    return tk.Button(
        parent,
        text=text,
        command=command,
        font=FONT_BUTTON,
        bg=COLOR_PRIMARY,
        fg=COLOR_ON_PRIMARY,
        activebackground=COLOR_PRIMARY_ACTIVE,
        activeforeground=COLOR_ON_PRIMARY,
        relief="flat",
        bd=0,
        padx=16,
        pady=10,
        cursor="hand2",
        highlightthickness=0,
    )


def quiet_button(parent: tk.Misc, text: str, command: Callable[[], None], *, selected: bool = False) -> tk.Button:
    bg = COLOR_SOFT if selected else COLOR_BG
    return tk.Button(
        parent,
        text=text,
        command=command,
        font=FONT_BODY,
        bg=bg,
        fg=COLOR_TEXT,
        activebackground=COLOR_SOFT,
        activeforeground=COLOR_TEXT,
        disabledforeground=COLOR_DISABLED,
        relief="flat",
        bd=0,
        padx=10,
        pady=6,
        cursor="hand2",
        highlightthickness=0,
    )


def status_chip(parent: tk.Misc, text: str, kind: str, command: Optional[Callable[[], None]] = None) -> tk.Button:
    bg, fg = sync_status_colors(kind)
    return tk.Button(
        parent,
        text=text,
        command=command,
        font=FONT_SMALL,
        bg=bg,
        fg=fg,
        activebackground=bg,
        activeforeground=fg,
        relief="flat",
        bd=0,
        padx=10,
        pady=4,
        cursor="hand2" if command else "",
        highlightthickness=0,
    )


def environment_badge(identity) -> str:
    """Compact non-production marker. Production stays blank."""
    if str(getattr(identity, "identity_error", "") or ""):
        return "ENVIRONMENT ERROR"
    if bool(getattr(identity, "rc_smoke", False)):
        return "RC TEST"
    env = str(getattr(identity, "runtime_environment", "production") or "production")
    if env == "production":
        return ""
    if env == "staging":
        return "STAGING"
    if env == "development":
        return "DEVELOPMENT"
    return env.replace("_", " ").upper()


def window_title(identity) -> str:
    """Product name for learners. Any other build says which one it is."""
    if environment_badge(identity):
        return identity.display_title(brand.NAME)
    return brand.NAME


def environment_chip(parent: tk.Misc, text: str) -> tk.Label:
    return tk.Label(
        parent,
        text=text,
        font=(brand.FONT_BODY_FAMILY, 9, "bold"),
        bg=COLOR_WARM,
        fg=COLOR_TEXT,
        padx=8,
        pady=3,
    )


def _round_rect(canvas: tk.Canvas, x1: int, y1: int, x2: int, y2: int, radius: int, **kwargs):
    radius = max(0, min(radius, (x2 - x1) // 2, (y2 - y1) // 2))
    points = [
        x1 + radius, y1,
        x2 - radius, y1,
        x2, y1,
        x2, y1 + radius,
        x2, y2 - radius,
        x2, y2,
        x2 - radius, y2,
        x1 + radius, y2,
        x1, y2,
        x1, y2 - radius,
        x1, y1 + radius,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=16, **kwargs)


def rounded_panel(parent: tk.Misc, *, fill: str, radius: int = 18) -> tk.Frame:
    """Canvas plate with content inset past the corner radius.

    Windows Tk does not clip a child widget to a rounded mask. The inner frame
    stays square and is inset so the painted corners remain visible.
    """
    try:
        outer_bg = parent.cget("bg")
    except tk.TclError:
        outer_bg = COLOR_BG
    holder = tk.Frame(parent, bg=outer_bg)
    canvas = tk.Canvas(holder, bg=outer_bg, highlightthickness=0, bd=0, height=1)
    canvas.pack(fill=tk.BOTH, expand=True)
    body = tk.Frame(canvas, bg=fill)
    window_id = canvas.create_window(radius, radius, window=body, anchor="nw")
    state = {"drawing": False}

    def redraw(_event=None):
        if state["drawing"]:
            return
        state["drawing"] = True
        try:
            width = max(body.winfo_reqwidth() + radius * 2, 40)
            height = max(body.winfo_reqheight() + radius * 2, 40)
            canvas.configure(width=width, height=height)
            canvas.delete("plate")
            _round_rect(
                canvas, 1, 1, width - 2, height - 2, radius, fill=fill, outline=fill, tags="plate"
            )
            canvas.coords(window_id, radius, radius)
            canvas.tag_raise(window_id)
        finally:
            state["drawing"] = False

    body.bind("<Configure>", redraw, add="+")
    holder.body = body
    holder.redraw = redraw
    return holder


def feedback_banner(parent: tk.Misc, text: str, kind: str = "info") -> tk.Label:
    """Inline feedback. ``kind`` is ok, warn, or error. No score is implied."""
    if kind == "ok":
        bg, fg = COLOR_OK_SOFT, COLOR_OK
    elif kind == "warn":
        bg, fg = COLOR_WARM, COLOR_TEXT
    elif kind == "error":
        bg, fg = COLOR_ERROR_BG, COLOR_ERROR_TEXT
    else:
        bg, fg = COLOR_SOFT_BLUE, COLOR_TEXT
    return tk.Label(
        parent,
        text=text,
        font=FONT_SMALL,
        bg=bg,
        fg=fg,
        padx=10,
        pady=6,
        justify="left",
        anchor="w",
    )


# =====================================================================
# Shared CustomTkinter components (Phase UI Unification — Wave 1)
# =====================================================================


def init_ctk():
    """Lazily initialize CustomTkinter appearance once per process."""
    global _CTK_INITIALIZED
    import customtkinter as ctk

    if not _CTK_INITIALIZED:
        try:
            ctk.deactivate_automatic_dpi_awareness()
        except Exception:
            pass
        try:
            ctk.set_appearance_mode("light")
        except Exception:
            pass
        _CTK_INITIALIZED = True
    return ctk


def ctk_brand_mark(parent: tk.Misc, *, bg: str = COLOR_BG, size: int = 17):
    """Fox head and name, as in the header of the website."""
    ctk = init_ctk()
    row = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
    fox = brand.pixel_label(row, "fox_head.png", scale=1, bg=bg)
    if fox is not None:
        fox.pack(side=tk.LEFT, padx=(0, 8))
    ctk.CTkLabel(
        row,
        text=brand.NAME,
        font=ctk.CTkFont(
            family=brand.FONT_DISPLAY_FAMILY, size=int(size), weight="bold"
        ),
        text_color=COLOR_TEXT,
        fg_color="transparent",
    ).pack(side=tk.LEFT)
    return row


def _bind_ctk_activation(widget) -> None:
    try:
        from ctk_keyboard import bind_activation

        bind_activation(widget)
    except Exception:
        pass


def ctk_font(size: int = 13, weight: str = "normal"):
    ctk = init_ctk()
    heading = weight == "bold" and int(size) >= DISPLAY_FONT_MIN_SIZE
    family = brand.FONT_DISPLAY_FAMILY if heading else brand.FONT_BODY_FAMILY
    return ctk.CTkFont(family=family, size=int(size), weight=weight)


def ctk_shell(parent: tk.Misc, *, padx: int = 20, pady: int = 20):
    """Outer page frame."""
    ctk = init_ctk()
    paint_root(parent)
    outer = ctk.CTkFrame(parent, fg_color=COLOR_BG, corner_radius=0)
    outer.pack(fill=tk.BOTH, expand=True)
    if padx or pady:
        inner = ctk.CTkFrame(outer, fg_color=COLOR_BG, corner_radius=0)
        inner.pack(fill=tk.BOTH, expand=True, padx=padx, pady=pady)
        return inner
    return outer


def ctk_dialog_body(dialog: tk.Misc):
    """Padded page for a small dialog that sizes itself to its content."""
    ctk = init_ctk()
    paint_root(dialog)
    body = ctk.CTkFrame(dialog, fg_color=COLOR_BG, corner_radius=0)
    body.pack(fill=tk.BOTH, expand=True, padx=24, pady=20)
    return body


def ctk_dialog_buttons(
    parent: tk.Misc,
    accept_text: str,
    accept: Callable[[], None],
    cancel_text: str,
    cancel: Callable[[], None],
):
    """Cancel, then the main action on the right."""
    ctk = init_ctk()
    row = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
    row.pack(fill=tk.X, pady=(18, 0))
    ctk_primary_button(row, accept_text, accept, height=38, width=120).pack(side=tk.RIGHT)
    ctk_quiet_button(row, cancel_text, cancel, height=38, width=84).pack(
        side=tk.RIGHT, padx=(0, 8)
    )
    return row


def ctk_scrollable(parent: tk.Misc, *, fg_color: str = COLOR_BG):
    """Scrollable page with a bar that is easy to see and to grab."""
    ctk = init_ctk()
    frame = ctk.CTkScrollableFrame(
        parent,
        fg_color=fg_color,
        corner_radius=0,
        scrollbar_button_color=COLOR_SCROLLBAR,
        scrollbar_button_hover_color=COLOR_SCROLLBAR_HOVER,
    )
    # CustomTkinter 5.2.2 has no public option for either of these. On Windows
    # it moves 20 steps of one pixel for a wheel notch, which feels stuck.
    try:
        frame._scrollbar.configure(width=20)
        if sys.platform == "win32":
            frame._parent_canvas.configure(yscrollincrement=WHEEL_STEP)
    except (AttributeError, tk.TclError, ValueError):
        pass
    return frame


def size_window(window: tk.Misc, width: int, height: int) -> None:
    """Open at this size, or shorter when the screen has less room."""
    height = min(height, window.winfo_screenheight() - 90)
    window.geometry(f"{width}x{height}")


def bilingual(widget, vi: str, en: str):
    """Give a widget a text that follows the learner's language."""
    widget.ui_text = (vi, en)
    widget.configure(text=config.ui(vi, en))
    return widget


def respeak(widget: tk.Misc) -> None:
    """Show every ``bilingual`` text under ``widget`` in the current language."""
    pair = getattr(widget, "ui_text", None)
    if pair is not None:
        widget.configure(text=config.ui(*pair))
    for child in widget.winfo_children():
        respeak(child)


def ctk_card(
    parent: tk.Misc,
    *,
    fg_color: str = COLOR_CARD,
    corner_radius: int = 16,
    border_width: int = 0,
    border_color: str = COLOR_BORDER,
):
    """Rounded card matching Today / Adaptive / Sentence surfaces."""
    ctk = init_ctk()
    return ctk.CTkFrame(
        parent,
        fg_color=fg_color,
        corner_radius=corner_radius,
        border_width=border_width,
        border_color=border_color,
    )


def ctk_label(
    parent: tk.Misc,
    text: str = "",
    *,
    size: int = 13,
    weight: str = "normal",
    muted: bool = False,
    color: Optional[str] = None,
    wraplength: int = 0,
    justify: str = "left",
    anchor: str = "w",
):
    """Label in the brand face with navy ink or muted foreground."""
    ctk = init_ctk()
    fg = color if color is not None else (COLOR_MUTED if muted else COLOR_TEXT)
    kwargs = {
        "text": text,
        "font": ctk_font(size=size, weight=weight),
        "text_color": fg,
        "justify": justify,
        "anchor": anchor,
    }
    if wraplength:
        kwargs["wraplength"] = int(wraplength)
    return ctk.CTkLabel(parent, **kwargs)


def ctk_primary_button(
    parent: tk.Misc,
    text: str,
    command: Callable[[], None],
    *,
    height: int = 40,
    font_size: int = 13,
    width: int = 0,
    corner_radius: int = 10,
):
    ctk = init_ctk()
    btn = ctk.CTkButton(
        parent,
        text=text,
        command=command,
        height=height,
        width=width,
        corner_radius=corner_radius,
        fg_color=COLOR_PRIMARY,
        hover_color=COLOR_PRIMARY_ACTIVE,
        text_color=COLOR_ON_PRIMARY,
        font=ctk_font(size=font_size, weight="bold"),
    )
    _bind_ctk_activation(btn)
    return btn


def ctk_secondary_button(
    parent: tk.Misc,
    text: str,
    command: Callable[[], None],
    *,
    height: int = 36,
    font_size: int = 13,
    width: int = 0,
    corner_radius: int = 10,
):
    ctk = init_ctk()
    btn = ctk.CTkButton(
        parent,
        text=text,
        command=command,
        height=height,
        width=width,
        corner_radius=corner_radius,
        fg_color=COLOR_SOFT,
        hover_color=COLOR_SOFT_HOVER,
        text_color=COLOR_TEXT,
        font=ctk_font(size=font_size, weight="bold"),
    )
    _bind_ctk_activation(btn)
    return btn


def ctk_quiet_button(
    parent: tk.Misc,
    text: str,
    command: Callable[[], None],
    *,
    height: int = 34,
    font_size: int = 12,
    width: int = 0,
    corner_radius: int = 10,
):
    ctk = init_ctk()
    btn = ctk.CTkButton(
        parent,
        text=text,
        command=command,
        height=height,
        width=width,
        corner_radius=corner_radius,
        fg_color=COLOR_NEUTRAL_BTN,
        hover_color=COLOR_NEUTRAL_BTN_HOVER,
        text_color=COLOR_TEXT,
        font=ctk_font(size=font_size, weight="normal"),
    )
    _bind_ctk_activation(btn)
    return btn


def ctk_text_button(
    parent: tk.Misc, text: str, command: Callable[[], None], *, font_size: int = 12
):
    """Muted link-like button for things people rarely need."""
    ctk = init_ctk()
    button = ctk.CTkButton(
        parent,
        text=text,
        command=command,
        width=0,
        height=30,
        corner_radius=10,
        fg_color="transparent",
        hover_color=COLOR_SOFT,
        text_color=COLOR_MUTED,
        font=ctk_font(font_size),
    )
    _bind_ctk_activation(button)
    return button


def ctk_danger_button(
    parent: tk.Misc,
    text: str,
    command: Callable[[], None],
    *,
    height: int = 34,
    font_size: int = 12,
    width: int = 0,
    corner_radius: int = 10,
):
    ctk = init_ctk()
    btn = ctk.CTkButton(
        parent,
        text=text,
        command=command,
        height=height,
        width=width,
        corner_radius=corner_radius,
        fg_color=COLOR_DANGER_SOFT,
        hover_color=COLOR_DANGER_SOFT_HOVER,
        text_color=COLOR_ERROR_TEXT,
        font=ctk_font(size=font_size, weight="bold"),
    )
    _bind_ctk_activation(btn)
    return btn


def ctk_entry(
    parent: tk.Misc,
    *,
    textvariable=None,
    placeholder_text: str = "",
    width: int = 240,
    height: int = 36,
):
    ctk = init_ctk()
    kwargs = {
        "width": int(width),
        "height": int(height),
        "corner_radius": 10,
        "border_width": 1,
        "border_color": COLOR_BORDER,
        "fg_color": COLOR_FIELD,
        "text_color": COLOR_TEXT,
        "placeholder_text_color": COLOR_DISABLED,
        "font": ctk_font(size=13),
    }
    if textvariable is not None:
        kwargs["textvariable"] = textvariable
    if placeholder_text:
        kwargs["placeholder_text"] = placeholder_text
    return ctk.CTkEntry(parent, **kwargs)


def _cleanup_option_menu_dropdown(widget, *, cleaned: dict) -> None:
    """Idempotent cleanup for CustomTkinter 5.2.2 CTkOptionMenu dropdown leaks.

    In CustomTkinter 5.2.2, ``CTkOptionMenu.destroy()`` unregisters its font and
    variable trace callbacks, but does not destroy ``_dropdown_menu`` or detach
    its ``ScalingTracker`` callback when a parent ``Toplevel`` cascades
    ``<Destroy>``. Keep this private-API compatibility shim localized here.
    """
    if cleaned.get("done"):
        return
    cleaned["done"] = True
    try:
        dropdown = getattr(widget, "_dropdown_menu", None)
        if dropdown is None:
            return
        callback = getattr(dropdown, "_set_scaling", None)
        if callable(callback):
            try:
                from customtkinter.windows.widgets.scaling.scaling_tracker import (
                    ScalingTracker,
                )

                ScalingTracker.remove_widget(callback, dropdown)
                widgets_dict = getattr(ScalingTracker, "window_widgets_dict", None)
                if isinstance(widgets_dict, dict):
                    for callbacks in list(widgets_dict.values()):
                        if not isinstance(callbacks, list):
                            continue
                        callbacks[:] = [
                            cb
                            for cb in callbacks
                            if not (
                                cb == callback
                                and getattr(cb, "__self__", None) is dropdown
                            )
                        ]
            except (tk.TclError, AttributeError, RuntimeError) as error:
                _LOGGER.debug("CTK option menu ScalingTracker cleanup skipped: %s", error)
        try:
            if dropdown.winfo_exists():
                dropdown.destroy()
        except tk.TclError:
            pass
    except (tk.TclError, AttributeError, RuntimeError) as error:
        _LOGGER.debug("CTK option menu dropdown cleanup skipped: %s", error)
    except Exception as error:
        _LOGGER.debug("Unexpected CTK option menu cleanup failure: %s", error)


def ctk_option_menu(
    parent: tk.Misc,
    *,
    variable=None,
    values=(),
    command=None,
    width: int = 220,
    height: int = 36,
):
    ctk = init_ctk()
    kwargs = {
        "values": list(values) if values else [""],
        "width": int(width),
        "height": int(height),
        "corner_radius": 10,
        "fg_color": COLOR_SOFT,
        "button_color": COLOR_SOFT,
        "button_hover_color": COLOR_SOFT_HOVER,
        "text_color": COLOR_TEXT,
        "dropdown_fg_color": COLOR_CARD,
        "dropdown_text_color": COLOR_TEXT,
        "dropdown_hover_color": COLOR_SOFT,
        "font": ctk_font(size=13),
        "dropdown_font": ctk_font(size=12),
    }
    if variable is not None:
        kwargs["variable"] = variable
    if command is not None:
        kwargs["command"] = command
    menu = ctk.CTkOptionMenu(parent, **kwargs)
    cleaned = {"done": False}

    def _on_destroy(event=None, widget=menu, state=cleaned):
        if event is not None and event.widget is not widget:
            return
        _cleanup_option_menu_dropdown(widget, cleaned=state)

    try:
        tk.Misc.bind(menu, "<Destroy>", _on_destroy, add="+")
    except (tk.TclError, AttributeError) as error:
        _LOGGER.debug("Could not bind CTK option menu destroy cleanup: %s", error)
    return menu


def ctk_checkbox(
    parent: tk.Misc,
    text: str,
    *,
    variable=None,
    command=None,
    state: str = "normal",
):
    ctk = init_ctk()
    kwargs = {
        "text": text,
        "font": ctk_font(size=13),
        "text_color": COLOR_TEXT,
        "fg_color": COLOR_PRIMARY,
        "hover_color": COLOR_PRIMARY_ACTIVE,
        "border_color": COLOR_SCROLLBAR_HOVER,
        "border_width": 2,
        "checkmark_color": COLOR_ON_PRIMARY,
        "corner_radius": 6,
        "onvalue": True,
        "offvalue": False,
        "state": state,
    }
    if variable is not None:
        kwargs["variable"] = variable
    if command is not None:
        kwargs["command"] = command
    return ctk.CTkCheckBox(parent, **kwargs)


def ctk_badge(
    parent: tk.Misc,
    text: str,
    *,
    fg_color: str = COLOR_WARM,
    text_color: str = COLOR_TEXT,
):
    ctk = init_ctk()
    return ctk.CTkLabel(
        parent,
        text=text,
        font=ctk_font(size=10, weight="bold"),
        fg_color=fg_color,
        text_color=text_color,
        corner_radius=10,
        padx=10,
        pady=4,
    )


def set_widget_enabled(widget, enabled: bool) -> None:
    """Safely toggle enabled/disabled state across CTK, tk, and ttk widgets."""
    if widget is None:
        return
    try:
        module_name = type(widget).__module__
        if module_name.startswith("tkinter.ttk") and hasattr(widget, "state"):
            widget.state(["!disabled" if enabled else "disabled"])
        else:
            widget.configure(state="normal" if enabled else "disabled")
    except (tk.TclError, AttributeError):
        pass
