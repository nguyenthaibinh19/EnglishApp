"""Compact Account section for FreeHome and StudyMaster (no visual redesign)."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

import account_session
import app_environment
import config
import sync_notice
import ui_common
import ui_foundation
import updater


class AccountSyncStatusPoller:
    """Tk main-thread poller that refreshes AccountPanel Cloud Sync labels.

    Does not talk to the network and does not restart the Sync worker. Reads the
    current local sync status via ``AccountPanel.refresh()`` after the worker has
    had time to record its first result (e.g. Sync endpoint 404 → unavailable).
    """

    def __init__(
        self,
        root: tk.Misc,
        panel: "AccountPanel",
        *,
        initial_delay_ms: int = 1500,
        interval_ms: int = 5000,
    ):
        self.root = root
        self.panel = panel
        self.initial_delay_ms = max(0, int(initial_delay_ms))
        self.interval_ms = max(250, int(interval_ms))
        self._generation = 0
        self._job: Optional[str] = None

    @property
    def active(self) -> bool:
        return self._job is not None

    def start(self) -> None:
        """Begin (or replace) a single poll loop for this FreeHome session."""
        self._generation += 1
        generation = self._generation
        self._cancel_job()
        try:
            self._job = self.root.after(
                self.initial_delay_ms, lambda: self._tick(generation)
            )
        except tk.TclError:
            self._job = None

    def stop(self) -> None:
        """Invalidate any scheduled ticks (window destroy / leave FreeHome)."""
        self._generation += 1
        self._cancel_job()

    def _cancel_job(self) -> None:
        job = self._job
        self._job = None
        if job is None:
            return
        try:
            self.root.after_cancel(job)
        except (tk.TclError, ValueError):
            pass

    def _tick(self, generation: int) -> None:
        if generation != self._generation:
            return
        try:
            if not bool(self.root.winfo_exists()):
                self._job = None
                return
            frame = getattr(self.panel, "frame", None)
            if frame is None or not bool(frame.winfo_exists()):
                self._job = None
                return
        except tk.TclError:
            self._job = None
            return
        try:
            self.panel.refresh()
        except Exception:
            pass
        try:
            self._job = self.root.after(
                self.interval_ms, lambda: self._tick(generation)
            )
        except tk.TclError:
            self._job = None


class AccountPanel:
    """Visible Guest / Signed-in controls with login, logout, and switch."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        on_session_changed: Optional[Callable[[], None]] = None,
        allow_logout: bool = True,
        embedded: bool = False,
    ):
        self.parent = parent
        self.on_session_changed = on_session_changed
        self.allow_logout = allow_logout
        self.embedded = bool(embedded)
        self.on_refreshed = None
        ctk = ui_foundation.init_ctk()
        if self.embedded:
            self.frame = ui_foundation.ctk_card(
                parent,
                fg_color="transparent",
                corner_radius=0,
                border_width=0,
            )
        else:
            self.frame = ui_foundation.ctk_card(parent)
        inner = ctk.CTkFrame(self.frame, fg_color="transparent", corner_radius=0)
        inner.pack(
            fill=tk.X,
            padx=0 if self.embedded else 16,
            pady=0 if self.embedded else 14,
        )

        # Settings already prints the section title above an embedded panel.
        if not self.embedded:
            ui_foundation.bilingual(
                ui_foundation.ctk_label(inner, "", size=14, weight="bold"),
                "Tài khoản",
                "Account",
            ).pack(anchor="w", pady=(0, 4))

        self.status_label = ui_foundation.ctk_label(
            inner, "", size=13, weight="bold", wraplength=460, justify="left"
        )
        self.status_label.pack(anchor="w")
        self.detail_label = ui_foundation.ctk_label(
            inner, "", size=12, muted=True, wraplength=460, justify="left"
        )
        self.sync_label = ui_foundation.ctk_label(
            inner, "", size=12, muted=True, wraplength=460, justify="left"
        )
        self.sync_label.pack(anchor="w", pady=(2, 10))

        buttons = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        buttons.pack(anchor="w", fill=tk.X)
        self.login_button = ui_foundation.ctk_primary_button(
            buttons,
            "",
            self._login,
            height=34,
            font_size=12,
            corner_radius=10,
        )
        self.logout_button = ui_foundation.ctk_quiet_button(
            buttons,
            "",
            self._logout,
            height=34,
            font_size=12,
        )
        self.switch_button = ui_foundation.ctk_secondary_button(
            buttons,
            "",
            self._switch,
            height=34,
            font_size=12,
            corner_radius=10,
        )
        for button, vi, en in (
            (self.login_button, "Đăng nhập", "Log in"),
            (self.logout_button, "Đăng xuất", "Log out"),
            (self.switch_button, "Đổi tài khoản", "Switch account"),
        ):
            ui_foundation.bilingual(button, vi, en)
        self.notice_button = ui_foundation.ctk_text_button(inner, "", self._show_notice)
        ui_foundation.bilingual(self.notice_button, "Dữ liệu nào được đồng bộ?", "What is synced?")
        self.refresh()

    def pack(self, **kwargs):
        self.frame.pack(**kwargs)
        return self

    def refresh(self, *, notify: bool = True) -> None:
        """Redraw account and sync labels.

        ``notify=False`` updates this panel only. The poller uses that for the
        visible Settings panel so its hook cannot call back into the poller.
        """
        identity = config.environment_identity()
        sync_label, sync_detail = account_session.describe_cloud_sync()
        signed_in = account_session.is_signed_in()
        if signed_in:
            name = account_session.account_display_name()
            status_text = config.ui(f"Đang đăng nhập: {name}", f"Signed in as {name}")
        else:
            status_text = config.ui("Bạn chưa đăng nhập", "You are not signed in")
        short = account_session.friendly_sync(sync_label).short
        sync_text = f"{short}. {account_session.sync_sentence(sync_label)}".replace("….", "…")
        # A test build must never pass for the real one, so it names its backend.
        detail_text = ""
        if ui_foundation.environment_badge(identity):
            host = app_environment.backend_host(str(config.ACCOUNT_SERVER_URL or ""))
            detail_text = (
                f"{ui_foundation.environment_badge(identity)} · "
                f"{identity.runtime_environment} · {host or '(none)'}"
            )
        # The dialog would cover the emergency exit, so not while the screen is locked.
        notice = signed_in and not updater.session_locked(self.parent.winfo_toplevel())
        signature = (signed_in, status_text, detail_text, sync_text, self.allow_logout, notice)
        if signature != getattr(self, "_display_signature", None):
            self._display_signature = signature
            self.status_label.configure(text=status_text)
            self.detail_label.configure(text=detail_text)
            if detail_text:
                self.detail_label.pack(
                    anchor="w", pady=(2, 0), before=self.sync_label
                )
            else:
                self.detail_label.pack_forget()
            self.sync_label.configure(text=sync_text)
            self._pack_account_actions(signed_in)
            if notice:
                self.notice_button.pack(anchor="w", pady=(6, 0))
            else:
                self.notice_button.pack_forget()
        if notify:
            hook = getattr(self, "on_refreshed", None)
            if callable(hook):
                try:
                    hook(sync_label, sync_detail)
                except Exception:
                    pass

    def _pack_account_actions(self, signed_in: bool) -> None:
        if signed_in:
            self.login_button.pack_forget()
            if self.allow_logout:
                self.logout_button.pack(side=tk.LEFT)
            else:
                self.logout_button.pack_forget()
            self.switch_button.pack(side=tk.LEFT, padx=(8, 0))
            return
        self.logout_button.pack_forget()
        self.switch_button.pack_forget()
        self.login_button.pack(side=tk.LEFT)

    def _notify(self) -> None:
        self.refresh()
        if self.on_session_changed is not None:
            self.on_session_changed()

    def _login(self) -> None:
        account_session.login_dialog(self.parent, on_success=self._notify)

    def _logout(self) -> None:
        if not account_session.is_signed_in():
            self.refresh()
            return
        if not account_session.confirm_leave_account(self.parent):
            return
        account_session.logout_session()
        self._notify()

    def _show_notice(self) -> None:
        if sync_notice.open_dialog(self.parent) == sync_notice.GUEST:
            self._notify()
        else:
            self.refresh()

    def _switch(self) -> None:
        account_session.switch_account(self.parent, on_success=self._notify)
