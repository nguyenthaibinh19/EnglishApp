"""Đăng nhập tài khoản LangStudyGuard trong app.

API key không nhập ở đây. Key chỉ nằm trên server tài khoản.
"""

import tkinter as tk
from tkinter import ttk

import account_client
import account_session
import config
import street_scene
import sync_notice
import ui_common
import ui_foundation
import updater

_ORIG_TTK_LABEL = ttk.Label
_FORM_WIDTH, _TEXT_WIDTH = 620, 530


def _env_banner(parent) -> None:
    """Compact identity before credentials (ADR-025 F3). No secrets."""
    identity = config.environment_identity()
    if identity.identity_error:
        text = "ENVIRONMENT ERROR"
        color = ui_common.COLOR_BAD
    elif getattr(identity, "local_candidate", False):
        text = "LOCAL CANDIDATE — guest synthetic data"
        color = ui_common.COLOR_WARN
    elif getattr(identity, "isolated_rc", False):
        text = "ISOLATED RC — network disabled · synthetic data"
        color = ui_common.COLOR_WARN
    elif getattr(identity, "rc_smoke", False):
        # RC must not look like a fully activated production install.
        text = "PRODUCTION BACKEND · RC TEST DATA"
        color = ui_common.COLOR_WARN
    elif identity.runtime_environment == "production":
        # The normal build is not labelled. Every other one is.
        return
    elif identity.runtime_environment == "staging":
        text = "STAGING"
        color = ui_common.COLOR_WARN
    else:
        text = "DEVELOPMENT"
        color = ui_common.COLOR_WARN
    if not isinstance(parent, tk.Misc) or ttk.Label is not _ORIG_TTK_LABEL:
        ttk.Label(
            parent,
            text=text,
            foreground=color,
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 8))
        return
    if identity.identity_error:
        fg_color, text_color = ui_foundation.COLOR_ERROR_BG, ui_foundation.COLOR_ERROR_TEXT
    else:
        fg_color, text_color = ui_foundation.COLOR_WARM, ui_foundation.COLOR_TEXT
    ui_foundation.ctk_badge(
        parent, text, fg_color=fg_color, text_color=text_color
    ).pack(anchor="w", pady=(4, 8))


def _window_title() -> str:
    return ui_foundation.window_title(config.environment_identity())


def _login_problem(message: str) -> str:
    """The server answers in Vietnamese; say it in the learner's language."""
    if message == "Sai tên tài khoản hoặc mật khẩu.":
        return config.ui(message, "Wrong username or password.")
    if any("À" <= char <= "ỹ" for char in message):
        return config.ui(message, "Could not sign in. Please try again later.")
    return message


def _ask_native(parent, on_chosen) -> None:
    """First run: the learner's own language, in both languages, before signing in."""
    ctk = ui_foundation.init_ctk()
    shell = ui_foundation.ctk_shell(parent, padx=22, pady=20)
    outer = ui_foundation.ctk_card(shell, corner_radius=16)
    outer.pack(fill=tk.X)
    street_scene.pack_street(shell.master, content=1000, low=176, high=176)
    card = ctk.CTkFrame(outer, fg_color="transparent", corner_radius=0)
    card.pack(fill=tk.BOTH, expand=True, padx=22, pady=20)

    ui_foundation.ctk_brand_mark(card, bg=ui_foundation.COLOR_CARD).pack(anchor="w")
    ui_foundation.ctk_label(
        card, "Bạn dùng tiếng nào?", size=24, weight="bold"
    ).pack(anchor="w", pady=(16, 0))
    ui_foundation.ctk_label(
        card, "What is your language?", size=17, weight="bold"
    ).pack(anchor="w", pady=(2, 0))
    _env_banner(card)
    ui_foundation.ctk_label(
        card,
        "App sẽ dùng tiếng này cho các nút và lời dịch.\n"
        "Buttons and translations use this language.",
        size=13,
        muted=True,
        wraplength=390,
        justify="left",
    ).pack(anchor="w", pady=(8, 18))

    def choose(code):
        config.choose_native_before_login(code)
        on_chosen()

    for code, label in (("vi", "Tiếng Việt"), ("en", "English")):
        ui_foundation.ctk_secondary_button(
            card, label, lambda code=code: choose(code), width=380, height=50, font_size=16
        ).pack(fill=tk.X, pady=(0, 10))


def _form(
    parent,
    on_success,
    *,
    commit_session: bool = True,
    result_holder: dict = None,
    on_other_language=None,
    on_guest=None,
):
    """Vẽ form đăng nhập. `on_success` chạy trên luồng giao diện sau khi có token.

    When ``commit_session`` is False, credentials are returned via ``result_holder``
    as ``{"username", "token", "user_id"}`` without saving or starting sync — used
    for transactional account switch (keep A until B authenticates).
    """
    ctk = ui_foundation.init_ctk()
    ui_foundation.paint_root(parent)
    shell = ui_foundation.ctk_shell(parent, padx=22, pady=20)
    card_outer = ui_foundation.ctk_card(shell, corner_radius=16)
    card_outer.pack(fill=tk.X)
    street_scene.pack_street(shell.master, content=1000, low=176, high=176)
    card = ctk.CTkFrame(card_outer, fg_color="transparent", corner_radius=0)
    card.pack(fill=tk.BOTH, expand=True, padx=22, pady=20)

    ui_foundation.ctk_brand_mark(card, bg=ui_foundation.COLOR_CARD).pack(anchor="w")
    ui_foundation.ctk_label(
        card, config.ui("Chào mừng quay lại.", "Welcome back."), size=24, weight="bold"
    ).pack(anchor="w", pady=(16, 0))
    _env_banner(card)
    ui_foundation.ctk_label(
        card,
        config.ui(
            "Đăng nhập để học trên nhiều máy và dùng AI chấm câu, viết bài đọc.",
            "Sign in to study on more than one PC and use AI feedback and readings.",
        ),
        size=13,
        muted=True,
        wraplength=_TEXT_WIDTH,
        justify="left",
    ).pack(anchor="w", pady=(2, 10))
    # Above the fields, so that it is read before the sign-in starts the sync.
    ui_foundation.ctk_label(card, sync_notice.text(), size=12, wraplength=_TEXT_WIDTH).pack(
        anchor="w", pady=(0, 14)
    )

    ui_foundation.ctk_label(
        card,
        config.ui("Email hoặc tên đăng nhập", "Email or username"),
        size=12,
        weight="bold",
    ).pack(anchor="w")
    user_var = tk.StringVar()
    user_entry = ui_foundation.ctk_entry(card, textvariable=user_var, width=380, height=42)
    user_entry.pack(fill=tk.X, pady=(4, 12))

    ui_foundation.ctk_label(
        card, config.ui("Mật khẩu", "Password"), size=12, weight="bold"
    ).pack(anchor="w")
    password_var = tk.StringVar()
    pass_entry = ui_foundation.ctk_entry(card, textvariable=password_var, width=380, height=42)
    pass_entry.configure(show="*")
    pass_entry.pack(fill=tk.X, pady=(4, 8))

    error_label = ui_foundation.ctk_label(
        card,
        "",
        size=12,
        color=ui_foundation.COLOR_ERROR_TEXT,
        wraplength=_TEXT_WIDTH,
        justify="left",
    )
    error_label.pack(anchor="w", pady=(4, 8))

    button = ui_foundation.ctk_primary_button(
        card, config.ui("Đăng nhập", "Sign in"), lambda: None, height=44
    )
    button.pack(fill=tk.X, pady=(4, 0))
    opened_for = [account_session.session_stamp()]
    if not ui_foundation.environment_badge(config.environment_identity()):
        ui_foundation.ctk_label(
            card,
            config.ui(
                "Chưa có tài khoản? Xem cách tham gia tại langstudyguard.com",
                "No account yet? See how to join at langstudyguard.com",
            ),
            size=12,
            muted=True,
            wraplength=_TEXT_WIDTH,
        ).pack(pady=(14, 0))

    links = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
    links.pack(pady=(8, 0))
    if on_guest is not None:
        ui_foundation.ctk_text_button(
            links, config.ui("Dùng chế độ Khách", "Use Guest"), on_guest
        ).pack(side=tk.LEFT)
    sync_notice.add_policy_link(
        links, locked=updater.session_locked(parent.master), side=tk.LEFT
    )
    if on_other_language is not None:
        ui_foundation.ctk_text_button(
            links, config.ui("English", "Tiếng Việt"), on_other_language
        ).pack(side=tk.LEFT)

    def submit(_event=None):
        username = user_var.get().strip()
        password = password_var.get()
        if not username or not password:
            error_label.configure(
                text=config.ui(
                    "Hãy nhập email hoặc tên đăng nhập và mật khẩu.",
                    "Enter your email or username, and your password.",
                )
            )
            return
        ui_foundation.set_widget_enabled(button, False)
        error_label.configure(text=config.ui("Đang đăng nhập…", "Signing in…"))

        def work():
            return account_client.login_session(username, password)

        def ok(result):
            token, user_id = result
            now = account_session.session_stamp()
            if now != opened_for[0]:
                # Do not replace that account. Pressing the button again is a new choice.
                opened_for[0] = now
                ui_foundation.set_widget_enabled(button, True)
                error_label.configure(
                    text=config.ui(
                        "Tài khoản trên máy này vừa thay đổi. Nếu vẫn muốn đăng nhập, "
                        "hãy bấm Đăng nhập lần nữa.",
                        "The account on this PC has changed. To sign in anyway, "
                        "press Sign in again.",
                    )
                )
                return
            if commit_session:
                config.save_account(username, token, user_id=user_id)
            sync_notice.mark_seen(user_id)  # it is on this form
            if commit_session:
                try:
                    from account_sync_bootstrap import maybe_start_account_sync

                    # Never auto-import guest vocabulary on login.
                    maybe_start_account_sync()
                except Exception:
                    pass
            elif result_holder is not None:
                result_holder["username"] = username
                result_holder["token"] = token
                result_holder["user_id"] = int(user_id)
            on_success()

        def failed(error):
            ui_foundation.set_widget_enabled(button, True)
            # Never surface tokens; account_client errors are user-facing messages.
            error_label.configure(text=_login_problem(str(error)))

        ui_common.run_async(parent, work, ok, failed)

    button.configure(command=submit)
    parent.bind("<Return>", submit)
    user_entry.focus_set()
    return card


def run(root: tk.Tk) -> bool:
    """Hiện form đăng nhập. Trả về True nếu đã đăng nhập hoặc chọn chế độ Khách."""
    ui_common.reset_window(root)
    root.title(_window_title())
    root.resizable(False, False)
    ui_foundation.paint_root(root)
    root.withdraw()

    done = {"ok": False}

    def success():
        done["ok"] = True
        root.quit()

    def clear():
        root.unbind("<Return>")
        for child in root.winfo_children():
            child.destroy()

    def show_form():
        clear()
        _form(root, success, on_other_language=other_language, on_guest=success)
        ui_common.center_window(root, _FORM_WIDTH, 500)

    def other_language():
        config.choose_native_before_login("vi" if config.native_code() == "en" else "en")
        show_form()

    if config.native_chosen():
        show_form()
    else:
        _ask_native(root, show_form)
        ui_common.center_window(root, 480, 500)
    root.deiconify()
    root.protocol("WM_DELETE_WINDOW", root.quit)
    root.mainloop()
    root.unbind("<Return>")
    return done["ok"]


def ask(parent, *, commit_session: bool = True) -> bool:
    """Hỏi đăng nhập lại khi server từ chối phiên cũ. Không đụng cửa sổ bài học."""
    dialog = tk.Toplevel(parent)
    dialog.title(_window_title())
    dialog.resizable(False, False)
    dialog.transient(parent)
    try:
        dialog.attributes("-topmost", True)
    except tk.TclError:
        pass
    ui_foundation.paint_root(dialog)

    done = {"ok": False}

    def success():
        done["ok"] = True
        dialog.destroy()

    _form(dialog, success, commit_session=commit_session)
    ui_common.center_window(dialog, _FORM_WIDTH, 500)
    dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
    dialog.grab_set()
    parent.wait_window(dialog)
    return done["ok"]


def authenticate(parent):
    """Authenticate without committing the session. Returns (username, token, user_id) or None.

    Used for transactional account switch: keep the current account until this succeeds.
    Tokens are never written to logs or dialog text.
    """
    dialog = tk.Toplevel(parent)
    dialog.title(_window_title())
    dialog.resizable(False, False)
    dialog.transient(parent)
    try:
        dialog.attributes("-topmost", True)
    except tk.TclError:
        pass
    ui_foundation.paint_root(dialog)

    holder = {}
    done = {"ok": False}

    def success():
        done["ok"] = True
        dialog.destroy()

    _form(dialog, success, commit_session=False, result_holder=holder)
    ui_common.center_window(dialog, _FORM_WIDTH, 500)
    dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
    dialog.grab_set()
    parent.wait_window(dialog)
    if not done["ok"]:
        return None
    username = str(holder.get("username") or "").strip()
    token = str(holder.get("token") or "").strip()
    try:
        user_id = int(holder.get("user_id") or 0)
    except (TypeError, ValueError):
        user_id = 0
    if not username or not token or user_id < 1:
        return None
    return username, token, user_id
