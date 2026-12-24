"""Tiện ích dùng chung cho các cửa sổ: khóa màn hình và gọi AI ở luồng nền."""

import threading
import time
import tkinter as tk
from contextlib import contextmanager
from tkinter import messagebox, ttk

import brand
import config
import tk_lifetime
import ui_foundation

# ============================================================
# Bảng màu & phông chữ dùng chung
# ============================================================

FONT_TITLE = (brand.FONT_DISPLAY_FAMILY, 22, "bold")
FONT_H2 = (brand.FONT_BODY_FAMILY, 14, "bold")
FONT_BODY = (brand.FONT_BODY_FAMILY, 12)
FONT_SMALL = (brand.FONT_BODY_FAMILY, 10)
FONT_QUESTION = (brand.FONT_DISPLAY_FAMILY, 26, "bold")
FONT_ANSWER = (brand.FONT_BODY_FAMILY, 20)
FONT_PAGE = (brand.FONT_DISPLAY_FAMILY, 18, "bold")
FONT_METRIC = (brand.FONT_DISPLAY_FAMILY, 16, "bold")

COLOR_OK = ui_foundation.COLOR_OK
COLOR_BAD = ui_foundation.COLOR_ERROR_TEXT
COLOR_WARN = ui_foundation.COLOR_WARM_TEXT
COLOR_MUTED = ui_foundation.COLOR_MUTED
COLOR_ACCENT = ui_foundation.COLOR_PRIMARY
COLOR_BG = ui_foundation.COLOR_BG
COLOR_CARD = ui_foundation.COLOR_CARD
COLOR_BORDER = ui_foundation.COLOR_BORDER

# Dashboard spacing
PAD_PAGE = 28
PAD_CARD = 16
GAP_SECTION = 16


def reset_window(window: tk.Misc):
    """Gỡ giao diện cũ trước khi vẽ màn hình mới trên cùng một cửa sổ.

    Nếu không gỡ, form đăng nhập còn nằm dưới màn hình sau và bị kéo fullscreen,
    trông như khung hình bị xé. Lần mở lại không dựng lại các form đó nên hết lỗi.

    Also restores a predictable normal (non-zoomed) window state so later
    ``geometry(...)`` calls work after a heavy ``release_display()`` left
    ``zoomed``. Not for micro-popups — only real page/root transitions.
    """
    try:
        window.attributes("-fullscreen", False)
        window.attributes("-topmost", False)
    except tk.TclError:
        pass
    try:
        # Heavy release_display() may leave state("zoomed"). A hidden window stays hidden.
        if window.state() != "withdrawn":
            window.state("normal")
    except tk.TclError:
        pass
    for child in list(window.winfo_children()):
        try:
            child.destroy()
        except tk.TclError:
            pass
    # The guard of the old screen, for example language setup, no longer locks anything.
    window._screen_guard = None
    window._free_home = None  # set again by FreeHome
    for sequence in ("<Return>", "<KP_Enter>", "<FocusOut>", "<Alt-F4>", "<Escape>"):
        try:
            window.unbind(sequence)
        except tk.TclError:
            pass
    try:
        window.protocol("WM_DELETE_WINDOW", window.destroy)
        window.resizable(True, True)
    except tk.TclError:
        pass


def launch_toplevel_app(parent: tk.Misc, builder, *, on_error=None):
    """Create a child Toplevel, run ``builder(window)``, destroy on failure.

    Success keeps the child. Failure destroys any partial window so callers never
    leave an orphan blank Toplevel. ``on_error(exc)`` if provided; otherwise
    re-raises after cleanup. Does not expose secrets — callers should log safely.
    """
    child = tk.Toplevel(parent)
    try:
        builder(child)
    except Exception as error:  # noqa: BLE001 - boundary must catch constructor failures
        try:
            if child.winfo_exists():
                child.destroy()
        except tk.TclError:
            pass
        if on_error is not None:
            on_error(error)
            return None
        raise
    return child


def own_toplevel(child: tk.Misc, parent: tk.Misc):
    """Mark ``child`` as an owned application window (not a second app root)."""
    try:
        child.transient(parent)
    except tk.TclError:
        pass


def open_owned_popup(
    parent: tk.Misc,
    *,
    title: str = "",
    modal: bool = False,
    topmost: bool = False,
) -> tk.Toplevel:
    """Create a small owned Toplevel without mutating the parent's display state.

    Callers must use ScreenGuard.enforcement_paused() (not release_display)
    when the parent is under lock. Does not withdraw/deiconify the parent.
    """
    pop = tk.Toplevel(parent)
    own_toplevel(pop, parent)
    if title:
        try:
            pop.title(title)
        except tk.TclError:
            pass
    try:
        pop.resizable(False, False)
    except tk.TclError:
        pass
    if topmost:
        try:
            pop.attributes("-topmost", True)
        except tk.TclError:
            pass
    if modal:
        try:
            pop.grab_set()
        except tk.TclError:
            pass
    return pop


def apply_theme(root: tk.Misc):
    """Đồng bộ phông chữ cho toàn bộ widget ttk."""
    style = ttk.Style(root)
    # "clam" draws every part itself, so ttk controls can carry the brand
    # colors. The native Windows theme ignores most color options.
    if "clam" in style.theme_names():
        style.theme_use("clam")
    ink = ui_foundation.COLOR_TEXT
    soft = ui_foundation.COLOR_SOFT
    soft_hover = ui_foundation.COLOR_SOFT_HOVER
    primary = ui_foundation.COLOR_PRIMARY
    style.configure(
        ".",
        font=FONT_BODY,
        background=COLOR_BG,
        foreground=ink,
        bordercolor=COLOR_BORDER,
        lightcolor=COLOR_BORDER,
        darkcolor=COLOR_BORDER,
        focuscolor=primary,
    )
    style.configure("TLabel", font=FONT_BODY)
    flat = {"relief": "flat", "borderwidth": 0}
    style.configure("TButton", font=FONT_BODY, padding=(14, 7), background=soft, **flat)
    style.map("TButton", background=[("active", soft_hover), ("pressed", soft_hover)])
    style.configure("Small.TButton", font=FONT_SMALL, padding=(10, 5))
    style.configure("TLabelframe.Label", font=FONT_H2)
    style.configure("TRadiobutton", font=FONT_BODY)
    style.map(
        "TRadiobutton",
        background=[("active", COLOR_BG)],
        indicatorcolor=[("selected", primary)],
    )
    style.configure("Title.TLabel", font=FONT_TITLE)
    style.configure("H2.TLabel", font=FONT_H2)
    style.configure("Muted.TLabel", font=FONT_SMALL, foreground=COLOR_MUTED)
    style.configure("Page.TLabel", font=FONT_PAGE)
    style.configure("Metric.TLabel", font=FONT_METRIC, foreground=COLOR_ACCENT)
    style.configure("CardTitle.TLabel", font=FONT_H2)
    style.configure(
        "Primary.TButton",
        font=(brand.FONT_BODY_FAMILY, 12, "bold"),
        padding=(16, 10),
        background=primary,
        foreground=ui_foundation.COLOR_ON_PRIMARY,
    )
    style.map(
        "Primary.TButton",
        background=[
            ("active", ui_foundation.COLOR_PRIMARY_ACTIVE),
            ("pressed", ui_foundation.COLOR_PRIMARY_ACTIVE),
        ],
    )
    style.configure("Secondary.TButton", font=FONT_BODY, padding=(14, 7))
    style.configure("Card.TLabelframe", padding=PAD_CARD)
    style.configure("Card.TLabelframe.Label", font=FONT_H2)
    style.configure(
        "TCombobox",
        fieldbackground=COLOR_CARD,
        background=soft,
        arrowcolor=primary,
        padding=(8, 5),
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", COLOR_CARD)],
        foreground=[("readonly", ink)],
        selectbackground=[("readonly", COLOR_CARD)],
        selectforeground=[("readonly", ink)],
        background=[("active", soft_hover)],
        bordercolor=[("focus", primary)],
    )
    # ttk changes the chosen value when the wheel passes over a combobox. Inside a
    # scrolling page that silently changes an answer.
    root.unbind_class("TCombobox", "<MouseWheel>")
    style.configure("TEntry", fieldbackground=COLOR_CARD, padding=(8, 6))
    style.map("TEntry", bordercolor=[("focus", primary)], lightcolor=[("focus", primary)])
    for bar in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
        style.configure(
            bar,
            background=ui_foundation.COLOR_SCROLLBAR,
            troughcolor=COLOR_BG,
            arrowcolor=COLOR_MUTED,
            **flat,
        )
        style.map(bar, background=[("active", ui_foundation.COLOR_SCROLLBAR_HOVER)])
    style.configure(
        "Horizontal.TProgressbar", background=primary, troughcolor=soft, **flat
    )
    for option, value in (
        ("background", COLOR_CARD),
        ("foreground", ink),
        ("selectBackground", soft),
        ("selectForeground", primary),
        ("font", " ".join(["{%s}" % FONT_BODY[0], str(FONT_BODY[1])])),
    ):
        root.option_add(f"*TCombobox*Listbox.{option}", value)
    return style


# ============================================================
# Khóa màn hình
# ============================================================


class ScreenGuard:
    """Giữ cửa sổ ở chế độ toàn màn hình, luôn trên cùng và không cho tắt.

    Two suspension modes (do not conflate them):

    - ``enforcement_paused()`` / ``pause_enforcement()`` — stop focus/topmost
      fighting for owned popups. Does **not** change fullscreen, state, or
      geometry.
    - ``release_display()`` — rare heavy path that leaves fullscreen (true
      external dialogs). Prefer enforcement pause for internal UI.

    Owned popups:

        with guard.enforcement_paused():
            pop = open_owned_popup(window, modal=True)
            ...

    Đặt LOCK_SCREEN=0 trong .env để tắt hẳn khi đang dev.

    Lưu ý Windows: gọi focus_force() khi người dùng đang bấm chuột sẽ nuốt
    click (nút không phản hồi, kể cả thoát khẩn cấp). Vì vậy guard chỉ lift/
    topmost khi thật sự mất focus, và bỏ qua trong lúc đang bấm chuột.
    """

    # Trì hoãn kéo lại cửa sổ: đủ lâu để click kịp hoàn tất, đủ ngắn để
    # app khác không nằm trên quá lâu.
    _REFOCUS_DELAY_MS = 450
    # Sau mỗi lần bấm chuột, không được kéo focus trong khoảng này.
    _CLICK_GRACE_MS = 700
    # Lúc máy vừa đăng nhập, Windows và app khác tranh focus rất nhiều.
    _STARTUP_QUIET_MS = 2500

    def __init__(
        self,
        window: tk.Misc,
        enabled: bool = None,
        on_close_attempt=None,
        on_unlocked_close=None,
    ):
        import emergency_credential

        requested = config.LOCK_SCREEN if enabled is None else bool(enabled)
        # Read once: a session keeps the lock it started with, also on the pages it opens.
        session = getattr(getattr(window, "master", None), "_screen_guard", None)
        if not requested:
            self._turned_off = False
        elif isinstance(session, ScreenGuard):
            self._turned_off = session._turned_off
        else:
            self._turned_off = not config.screen_lock_on()
        if self._turned_off:
            requested = False
        usable = False
        if requested:
            try:
                usable = emergency_credential.lock_allowed()
            except Exception:
                usable = False
        # An explicit enabled=True cannot bypass a missing emergency credential.
        self.window = window
        self._lock_requested = bool(requested)
        self._credential_blocked = bool(requested and not usable)
        self._credential_lost = False
        self.enabled = bool(requested and usable)
        self.on_close_attempt = on_close_attempt
        self.on_unlocked_close = on_unlocked_close
        self._suspend_depth = 0
        self._combos = []
        self._refocus_after_ids = set()
        self._pointer_down = False
        self._quiet_until = 0.0
        self._was_fullscreen = False
        self._fullscreen_released = False

        # Để updater biết cửa sổ này đang khóa, và hộp thoại bên ngoài tạm ngưng được guard.
        try:
            window._screen_guard = self
        except (tk.TclError, AttributeError):
            pass

        window.protocol("WM_DELETE_WINDOW", self._handle_close_request)

        if self.enabled:
            window.attributes("-fullscreen", True)
            window.attributes("-topmost", True)
            window.bind("<Alt-F4>", lambda _e: "break")
            window.bind("<FocusOut>", self._on_focus_out)
            # Theo dõi chuột trên toàn app để không gọi focus_force giữa lúc click.
            window.bind_all("<ButtonPress-1>", self._on_pointer_down, add="+")
            window.bind_all("<ButtonRelease-1>", self._on_pointer_up, add="+")
            self._mark_quiet(self._STARTUP_QUIET_MS)
        else:
            window.geometry("1280x820")

    # ---------- Chặn đóng cửa sổ ----------

    def locks_the_user(self) -> bool:
        """True only while enforcement and a usable emergency credential both hold."""
        if not self.enabled:
            return False
        import emergency_credential

        try:
            usable = emergency_credential.lock_allowed()
        except Exception:
            usable = False
        if usable:
            return True
        self.disarm_lost_credential()
        return False

    def allows_unlocked_leave(self) -> bool:
        """Close without the lock gate: lock turned off, or credential missing or lost."""
        if self.enabled:
            self.locks_the_user()
        return bool(self._turned_off or self._credential_blocked or self._credential_lost)

    def disarm_lost_credential(self) -> None:
        """Drop enforcement so a lost credential cannot trap the session."""
        self.enabled = False
        self._credential_lost = True
        self._credential_blocked = True
        self._cancel_refocus()
        try:
            self.window.attributes("-fullscreen", False)
            self.window.attributes("-topmost", False)
        except tk.TclError:
            pass
        try:
            self.window.unbind("<Alt-F4>")
        except tk.TclError:
            pass

    def _handle_close_request(self):
        if self.locks_the_user():
            if self.on_close_attempt:
                self.on_close_attempt()
            return
        if self.allows_unlocked_leave():
            self._leave_without_completion()
            return
        if self.on_close_attempt:
            self.on_close_attempt()

    def _leave_without_completion(self):
        if callable(self.on_unlocked_close):
            self.on_unlocked_close()
            return
        try:
            self.window.destroy()
        except tk.TclError:
            pass

    # ---------- Giữ focus ----------

    def _mark_quiet(self, ms: int):
        self._quiet_until = max(self._quiet_until, time.monotonic() + ms / 1000.0)

    def _in_quiet_period(self) -> bool:
        return time.monotonic() < self._quiet_until

    def _on_pointer_down(self, _event=None):
        self._pointer_down = True
        self._mark_quiet(self._CLICK_GRACE_MS)
        self._cancel_refocus()

    def _on_pointer_up(self, _event=None):
        self._pointer_down = False
        self._mark_quiet(self._CLICK_GRACE_MS)

    def _on_focus_out(self, _event=None):
        if not self.locks_the_user() or self._suspend_depth:
            return
        # Hủy lịch cũ rồi hẹn lại — tránh xếp chồng hàng chục lần force_focus.
        self._cancel_refocus()
        self._schedule_refocus(self._REFOCUS_DELAY_MS)

    def _schedule_refocus(self, delay_ms: int):
        try:
            after_id = self.window.after(delay_ms, self._maybe_refocus)
        except tk.TclError:
            return
        self._refocus_after_ids.add(after_id)

    def _maybe_refocus(self):
        self._refocus_after_ids.clear()
        if not self.locks_the_user() or self._suspend_depth:
            return
        if self._pointer_down or self._in_quiet_period():
            # Người dùng đang tương tác — thử lại sau, đừng cướp click.
            self._schedule_refocus(self._CLICK_GRACE_MS)
            return
        try:
            # Popup của combobox / hộp thoại đang grab thì không kéo focus.
            if self.window.grab_current() is not None or self._popdown_visible():
                return
            # focus_displayof() trả về None khi tiêu điểm đã rời khỏi ứng dụng;
            # nếu focus chỉ nhảy sang widget con thì không cần kéo lại.
            if self.window.focus_displayof() is not None:
                return
        except (tk.TclError, KeyError):
            return
        self.force_focus()

    def _popdown_visible(self) -> bool:
        for widget in list(self._combos):
            try:
                if widget.winfo_exists() and self._popdown_mapped(widget):
                    return True
            except tk.TclError:
                continue
        return False

    def _popdown_path(self, widget: tk.Widget):
        try:
            return widget.tk.call("ttk::combobox::PopdownWindow", widget)
        except tk.TclError:
            return ""

    def _popdown_mapped(self, widget: tk.Widget) -> bool:
        path = self._popdown_path(widget)
        if not path:
            return False
        try:
            return bool(int(widget.tk.call("winfo", "ismapped", path)))
        except tk.TclError:
            return False

    def _raise_popdown(self, widget: tk.Widget):
        path = self._popdown_path(widget)
        if not path:
            return
        try:
            widget.tk.call("wm", "attributes", path, "-topmost", True)
            widget.tk.call("raise", path)
        except tk.TclError:
            pass

    def force_focus(self):
        if not self.locks_the_user() or self._suspend_depth:
            return
        if self._pointer_down or self._in_quiet_period():
            return
        try:
            # Hộp thoại đang mở thì không được kéo cửa sổ lên đè lên nó.
            if self.window.grab_current() is not None or self._popdown_visible():
                return
            self.window.attributes("-topmost", True)
            self.window.lift()
            # Không gọi focus_force() — trên Windows nó hủy click đang diễn ra,
            # khiến mọi nút (kể cả thoát khẩn cấp) gần như không bấm được.
            # topmost + lift đủ để giữ app phía trên; widget nhận focus khi
            # người dùng bấm bình thường.
            if self.window.focus_displayof() is None:
                try:
                    self.window.focus_set()
                except tk.TclError:
                    pass
        except tk.TclError:
            pass

    def _cancel_refocus(self):
        pending = list(self._refocus_after_ids)
        self._refocus_after_ids.clear()
        for after_id in pending:
            try:
                self.window.after_cancel(after_id)
            except (tk.TclError, ValueError):
                pass

    # ---------- Tạm ngưng ----------

    def pause_enforcement(self):
        """Stop focus/topmost enforcement without changing visible display state.

        Safe for owned popups and activity hand-off. Never toggles fullscreen,
        ``state()``, geometry, withdraw, or deiconify.
        """
        self._begin_pause(release_display=False)

    def resume_enforcement(self, refocus: bool = True):
        """Undo ``pause_enforcement`` / ``release_display`` (restores display if released)."""
        self._end_pause(refocus=refocus)

    def release_display(self):
        """Heavy path: leave fullscreen so a rare external dialog can be used.

        Prefer ``pause_enforcement`` for internal owned popups. This may flash
        because it changes fullscreen → zoomed.
        """
        self._begin_pause(release_display=True)

    def restore_display(self, refocus: bool = True):
        """Alias for ``resume_enforcement`` after ``release_display``."""
        self._end_pause(refocus=refocus)

    def _begin_pause(self, *, release_display: bool):
        self._cancel_refocus()
        self._suspend_depth += 1
        if self._suspend_depth == 1 and self.enabled:
            try:
                self.window.attributes("-topmost", False)
                if release_display:
                    self._was_fullscreen = bool(self.window.attributes("-fullscreen"))
                    if self._was_fullscreen:
                        self.window.attributes("-fullscreen", False)
                        self.window.state("zoomed")
                        self._fullscreen_released = True
            except tk.TclError:
                pass

    def _end_pause(self, *, refocus: bool):
        self._suspend_depth = max(self._suspend_depth - 1, 0)
        if self._suspend_depth == 0 and self.enabled:
            try:
                if self._fullscreen_released:
                    self.window.attributes("-fullscreen", True)
                    self._fullscreen_released = False
                self.window.attributes("-topmost", True)
            except tk.TclError:
                pass
            self._mark_quiet(self._CLICK_GRACE_MS)
            if refocus:
                self._cancel_refocus()
                self._schedule_refocus(self._REFOCUS_DELAY_MS)

    @contextmanager
    def enforcement_paused(self):
        """Lightweight pause for owned popups — no fullscreen/state/geometry change."""
        self.pause_enforcement()
        try:
            yield
        finally:
            self.resume_enforcement(refocus=False)

    # Backward-compatible names. Default is now lightweight (no display release).
    def suspend(self, leave_fullscreen: bool = False):
        if leave_fullscreen:
            self.release_display()
        else:
            self.pause_enforcement()

    def resume(self, refocus: bool = True):
        self.resume_enforcement(refocus=refocus)

    @contextmanager
    def suspended(self, leave_fullscreen: bool = False):
        if leave_fullscreen:
            self.release_display()
        else:
            self.pause_enforcement()
        try:
            yield
        finally:
            self.resume_enforcement()

    def track_combobox(self, widget: tk.Widget):
        """Giữ dropdown mở được khi cửa sổ đang topmost.

        Danh sách của combobox là một cửa sổ khác. Kéo focus hoặc bật lại
        topmost ngay lúc nó mở sẽ làm danh sách đóng hoặc nằm dưới app.
        """
        if widget not in self._combos:
            self._combos.append(widget)
        if not self.enabled:
            return
        widget.bind("<Button-1>", lambda _e, w=widget: self._suspend_for_popdown(w), add="+")
        widget.bind("<<ComboboxSelected>>", lambda _e: self._resume_if_suspended(), add="+")

    def bind_free_focus(self, widget: tk.Widget):
        self.track_combobox(widget)

    def _suspend_for_popdown(self, widget: tk.Widget):
        if self._suspend_depth == 0:
            self.pause_enforcement()
        self._watch_popdown(widget, 0, False)

    def _watch_popdown(self, widget: tk.Widget, tries: int, seen: bool):
        try:
            alive = widget.winfo_exists()
        except tk.TclError:
            alive = False
        if not alive:
            self._resume_if_suspended()
            return
        if self._popdown_mapped(widget):
            self._raise_popdown(widget)
            widget.after(50, lambda: self._watch_popdown(widget, tries, True))
            return
        if not seen and tries < 12:
            widget.after(40, lambda: self._watch_popdown(widget, tries + 1, False))
            return
        self._resume_if_suspended()

    def _resume_if_suspended(self):
        if self._suspend_depth:
            self.resume_enforcement(refocus=False)

    # ---------- Hộp thoại an toàn ----------

    def ask_yes_no(self, title: str, message: str) -> bool:
        with self.enforcement_paused():
            try:
                return bool(messagebox.askyesno(title, message, parent=self.window))
            except tk.TclError:
                return True

    def show_info(self, title: str, message: str):
        with self.enforcement_paused():
            try:
                messagebox.showinfo(title, message, parent=self.window)
            except tk.TclError:
                pass

    def show_error(self, title: str, message: str):
        with self.enforcement_paused():
            try:
                messagebox.showerror(title, message, parent=self.window)
            except tk.TclError:
                pass

    def confirm_emergency_exit(self) -> bool:
        if self.allows_unlocked_leave():
            # No usable code remains. Leaving must not wait for one.
            self.disarm_lost_credential()
            return True
        with self.enforcement_paused():
            return confirm_developer_exit(self.window)


WITHOUT_CODE = object()


def prompt_password(parent: tk.Misc, title: str, prompt: str, *, without_code: str = ""):
    """Hộp thoại mật khẩu. Trả về chuỗi đã nhập, hoặc None nếu hủy.

    ``without_code`` is the text of a further button, which returns ``WITHOUT_CODE``.

    Owned popup only — callers under ScreenGuard should wrap with
    ``enforcement_paused()`` (already done by ``confirm_emergency_exit``).
    """
    result = {"value": None}
    dialog = open_owned_popup(parent, title=title, modal=True, topmost=True)

    body = ui_foundation.ctk_dialog_body(dialog)
    ui_foundation.ctk_label(body, title, size=18, weight="bold").pack(anchor="w")
    ui_foundation.ctk_label(body, prompt, size=13, muted=True, wraplength=360).pack(
        anchor="w", pady=(4, 12)
    )
    var = tk.StringVar()
    entry = ui_foundation.ctk_entry(body, textvariable=var, width=360, height=40)
    entry.configure(show="*")
    entry.pack(fill=tk.X)
    entry.focus_set()

    def submit(_event=None):
        result["value"] = var.get()
        dialog.destroy()

    def cancel(_event=None):
        result["value"] = None
        dialog.destroy()

    ui_foundation.ctk_dialog_buttons(
        body,
        config.ui("Đồng ý", "OK"),
        submit,
        config.ui("Hủy", "Cancel"),
        cancel,
    )

    if without_code:

        def leave_without():
            result["value"] = WITHOUT_CODE
            dialog.destroy()

        ui_foundation.ctk_secondary_button(
            body, without_code, leave_without, height=38
        ).pack(fill=tk.X, pady=(12, 0))

    dialog.bind("<Return>", submit)
    dialog.bind("<KP_Enter>", submit)
    dialog.bind("<Escape>", cancel)
    dialog.protocol("WM_DELETE_WINDOW", cancel)

    dialog.update_idletasks()
    try:
        px = parent.winfo_rootx() + max((parent.winfo_width() - dialog.winfo_width()) // 2, 0)
        py = parent.winfo_rooty() + max((parent.winfo_height() - dialog.winfo_height()) // 3, 0)
        dialog.geometry(f"+{px}+{py}")
    except tk.TclError:
        pass

    dialog.grab_set()
    dialog.wait_window()
    return result["value"]


def _confirm_exit_without_code(parent: tk.Misc) -> bool:
    try:
        return messagebox.askyesno(
            config.ui("Thoát không cần mã", "Leave without the code"),
            config.ui(
                "Đóng app và mở khóa màn hình ngay bây giờ?\n\n"
                "Buổi học này sẽ không được tính là xong.",
                "Close the app and unlock the screen now?\n\n"
                "This session will not count as finished.",
            ),
            default="no",
            parent=parent,
        )
    except tk.TclError:
        return False


def confirm_developer_exit(parent: tk.Misc) -> bool:
    """Thoát khi nhập đúng mã khẩn cấp cục bộ. Không cần mạng.

    The Store app also lets the learner out without the code, after a clear question.
    """
    import distribution
    import emergency_credential

    store = distribution.is_store()
    if store and not emergency_credential.lock_allowed():
        return _confirm_exit_without_code(parent)
    if not emergency_credential.lock_allowed():
        try:
            messagebox.showerror(
                config.ui("Chưa có mã", "No emergency code"),
                config.ui(
                    "Chưa có mã thoát khẩn cấp trên máy này nên không thoát khẩn cấp được.",
                    "This PC has no emergency code yet, so emergency exit is not available.",
                ),
                parent=parent,
            )
        except tk.TclError:
            pass
        return False

    entered = prompt_password(
        parent,
        config.ui("Thoát khẩn cấp", "Emergency exit"),
        config.ui(
            "Nhập mã thoát khẩn cấp để đóng app. "
            "Buổi học này sẽ không được tính là xong.",
            "Enter your emergency code to close the app. "
            "This session will not count as finished.",
        ),
        without_code=config.ui("Thoát không cần mã", "Leave without the code") if store else "",
    )
    if entered is None:
        return False
    if entered is WITHOUT_CODE:
        return _confirm_exit_without_code(parent)
    if not emergency_credential.validate_offline(entered):
        try:
            messagebox.showerror(
                config.ui("Sai mã", "Wrong code"),
                config.ui("Không đúng mã thoát khẩn cấp.", "That is not the emergency code."),
                parent=parent,
            )
        except tk.TclError:
            pass
        return False
    return True


# ============================================================
# Gọi hàm chậm (AI) mà không làm đơ giao diện
# ============================================================


def run_async(widget: tk.Misc, work, on_success, on_error=None):
    """Chạy `work()` ở luồng nền rồi gọi callback trên luồng giao diện.

    Callback bị bỏ qua nếu cửa sổ đã bị đóng trong lúc chờ.
    """

    # Only this list keeps the window and its callbacks for the worker, so that the
    # window thread can release them when the worker ends after the window closed.
    held = [widget, work, on_success, on_error]
    del widget, work, on_success, on_error

    def invoke():
        window, callback, value = held[0], held[4], held[5]
        try:
            if window.winfo_exists():
                callback(value)
        except Exception:
            # Surface callback failures (do not treat them as silent success).
            import traceback

            traceback.print_exc()

    def runner():
        try:
            try:
                value = held[1]()
                held.extend((held[2], value))
                del value
            except Exception as error:  # noqa: BLE001 - lỗi được đẩy về UI để hiển thị
                held.extend((held[3], error))
            if held[4] is not None:
                try:
                    held[0].after(0, invoke)
                except (tk.TclError, RuntimeError):
                    pass
        finally:
            tk_lifetime.release_on_window(held)

    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    return thread


# ============================================================
# Widget tiện dụng
# ============================================================


class ScrollableFrame(ttk.Frame):
    """Khung cuộn dọc, dùng cho danh sách câu hỏi dài."""

    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)

        self.canvas = tk.Canvas(self, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.body = ttk.Frame(self.canvas)
        self._window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")

        self.body.bind("<Configure>", self._on_body_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Enter>", lambda _e: self._bind_wheel())
        self.canvas.bind("<Leave>", lambda _e: self._unbind_wheel())

    def _on_body_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self._window, width=event.width)

    def _bind_wheel(self):
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)

    def _unbind_wheel(self):
        self.canvas.unbind_all("<MouseWheel>")

    def _on_wheel(self, event):
        self.canvas.yview_scroll(int(-event.delta / 120), "units")


def make_text(parent, **kwargs) -> tk.Text:
    """tk.Text kèm thanh cuộn, trả về chính widget Text."""
    frame = ttk.Frame(parent)
    frame.pack(fill=tk.BOTH, expand=True)

    text = tk.Text(frame, wrap="word", relief=tk.FLAT, **kwargs)
    scrollbar = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
    text.configure(yscrollcommand=scrollbar.set)

    text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    return text


def set_text(widget: tk.Text, content: str):
    """Ghi nội dung vào một Text hoặc CTkTextbox đang ở trạng thái disabled."""
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    if content:
        widget.insert("1.0", content)
    widget.configure(state="disabled")
