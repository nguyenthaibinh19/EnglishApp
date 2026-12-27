"""Account login / logout / switch lifecycle (Product Owner Account UX).

Stops and starts the sync engine, never deletes local account SQLite, never
auto-imports Guest data, and never silently falls back to Guest after errors.

Switching is transactional: account A stays active until B authenticates.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional, Tuple

import config

AuthResult = Tuple[str, str, int]  # username, token, user_id


@dataclass(frozen=True)
class PendingSyncSummary:
    pending_vocab: int = 0
    pending_progress: int = 0
    prefs_dirty: bool = False
    conflict: bool = False
    offline: bool = False
    held_progress: int = 0

    @property
    def has_pending(self) -> bool:
        return bool(
            self.pending_vocab
            or self.pending_progress
            or self.prefs_dirty
            or self.conflict
            or self.offline
            or self.held_progress
        )

    def user_message(self) -> str:
        parts = []
        if self.pending_vocab:
            parts.append(
                config.ui(
                    f"{self.pending_vocab} thay đổi về từ vựng chưa kịp lưu lên tài khoản",
                    f"{self.pending_vocab} word change(s) not saved to your account yet",
                )
            )
        if self.pending_progress:
            parts.append(
                config.ui(
                    f"{self.pending_progress} mục tiến độ chưa kịp lưu lên tài khoản",
                    f"{self.pending_progress} progress item(s) not saved to your account yet",
                )
            )
        if self.held_progress:
            parts.append(
                config.ui(
                    f"{self.held_progress} câu trả lời chỉ được giữ trên máy này",
                    f"{self.held_progress} answer(s) kept only on this PC",
                )
            )
        if self.prefs_dirty:
            parts.append(
                config.ui("cài đặt chưa kịp lưu lên tài khoản", "settings not saved to your account yet")
            )
        if self.conflict:
            parts.append(
                config.ui("có nội dung cần bạn chọn bản muốn giữ", "some items need you to choose a version")
            )
        if self.offline:
            parts.append(
                config.ui("máy đang không kết nối được", "this PC is offline")
            )
        if not parts:
            return ""
        return config.ui(
            "Còn dữ liệu chưa đồng bộ: " + "; ".join(parts) + ". "
            "Đăng xuất không xóa dữ liệu tài khoản trên máy này.",
            "Unsynced account data remains: " + "; ".join(parts) + ". "
            "Logging out does not delete this account's local data on this PC.",
        )


def is_signed_in() -> bool:
    from study_data import is_signed_in as _signed

    return _signed()


def session_stamp() -> tuple:
    """Who is signed in, and in which sign-in. Signing in again makes a new one.

    A window that acts on an account takes it when it opens and compares it before it
    acts, because the account can change while the window waits for the learner.
    """
    with config._settings_access():
        return config.account_token(), config.account_user_id(), config.account_auth_epoch()


def account_display_name() -> str:
    if not is_signed_in():
        return config.ui("Khách", "Guest")
    settings = config._read_settings()
    username = str(settings.get("account_username") or "").strip()
    if username:
        return username
    return config.ui("Đã đăng nhập", "Signed in")


def pending_sync_summary() -> PendingSyncSummary:
    if not is_signed_in():
        return PendingSyncSummary()
    try:
        from account_sync_engine import active_engine
        from account_local_store import AccountLocalStore

        engine = active_engine()
        owned = False
        if engine is not None and engine.store.user_id == config.account_user_id():
            store = engine.store
        else:
            store = AccountLocalStore(config.account_user_id())
            owned = True
        try:
            snap = store.status()
            prefs_dirty = snap.status == "pending" and not (
                snap.pending_vocab or snap.pending_progress
            )
            return PendingSyncSummary(
                pending_vocab=snap.pending_vocab,
                pending_progress=snap.pending_progress,
                prefs_dirty=prefs_dirty,
                conflict=snap.conflict,
                offline=snap.offline,
                held_progress=snap.held_progress,
            )
        finally:
            if owned:
                store.close()
    except Exception:
        return PendingSyncSummary()


NOTICE_STATE = "Signed in / Sync disabled until notice"


@dataclass(frozen=True)
class FriendlySync:
    """What the learner reads. Never more certain than the state behind it."""

    short: str
    sentence: str


def friendly_sync(label: str) -> FriendlySync:
    """Plain words for a ``describe_cloud_sync`` label.

    Only a confirmed "Synced" may say that the account holds the data.
    """
    state = str(label or "").strip().lower()
    if state == "synced":
        return FriendlySync(
            config.ui("Đã đồng bộ", "Synced"),
            config.ui(
                "Từ vựng và tiến độ đã được lưu vào tài khoản của bạn.",
                "Your words and progress are saved to your account.",
            ),
        )
    if state == "partial":
        return FriendlySync(
            config.ui("Chưa đồng bộ hết", "Partly synced"),
            config.ui(
                "Một vài câu trả lời chỉ được giữ trên máy này. "
                "Mọi thứ khác đã được lưu vào tài khoản.",
                "Some answers are kept only on this PC. "
                "Everything else is saved to your account.",
            ),
        )
    if state == "pending":
        return FriendlySync(
            config.ui("Đang đồng bộ…", "Syncing…"),
            config.ui(
                "Đang lưu những thay đổi mới nhất vào tài khoản. Bạn cứ học tiếp.",
                "Saving your latest changes to your account. You can keep studying.",
            ),
        )
    if state == "offline":
        return FriendlySync(
            config.ui("Chờ kết nối mạng", "Waiting for internet"),
            config.ui(
                "Chưa kết nối được. Bài học vẫn lưu trên máy này và sẽ đồng bộ khi có mạng.",
                "No connection. Your work is saved on this PC and will sync once you are online.",
            ),
        )
    if state.startswith("conflict"):
        return FriendlySync(
            config.ui("Cần bạn chọn", "Needs your choice"),
            config.ui(
                "Hai máy đang có nội dung khác nhau. Hãy chọn bản bạn muốn giữ.",
                "Two devices have different versions. Choose which one to keep.",
            ),
        )
    if state.startswith("guest"):
        return FriendlySync(
            config.ui("Lưu trên máy này", "Saved on this PC"),
            config.ui(
                "Đăng nhập nếu bạn muốn học trên nhiều máy. "
                "Khi đó dữ liệu học tự động đồng bộ với tài khoản.",
                "Sign in to study on more than one PC. "
                "Your study data then syncs to your account automatically.",
            ),
        )
    if state == NOTICE_STATE.lower():
        return FriendlySync(
            config.ui("Chưa đồng bộ", "Not synced"),
            config.ui(
                "Đồng bộ đang chờ bạn đọc thông báo. Bài học vẫn lưu trên máy này.",
                "Sync is waiting for you to read the notice. Your work is saved on this PC.",
            ),
        )
    return FriendlySync(
        config.ui("Chưa đồng bộ", "Not synced"),
        config.ui(
            "Đồng bộ tạm thời chưa dùng được. Bài học vẫn lưu trên máy này.",
            "Sync is not available right now. Your work is still saved on this PC.",
        ),
    )


def sync_sentence(label: str) -> str:
    """The sentence of ``friendly_sync``. Says which answers stay here and what helps."""
    sentence = friendly_sync(label).sentence
    if str(label or "").strip().lower() != "partial":
        return sentence
    try:
        from account_sync_engine import active_engine

        held = active_engine().store.held_progress()
    except Exception:
        return sentence
    answers = _words(item for item in held if item["too_long"] == ["user_answer"])
    entries = _words(item for item in held if set(item["too_long"]) - {"user_answer"})
    refused = _words(item for item in held if not item["too_long"])
    parts = []
    if answers:
        parts.append(
            config.ui(
                f"Câu trả lời dài hơn 500 ký tự cho {answers} chỉ được giữ trên máy này. "
                "Lần sau, bạn hãy trả lời ngắn hơn.",
                f"An answer over 500 characters for {answers} is kept only on this PC. "
                "Give a shorter answer next time.",
            )
        )
    if entries:
        parts.append(
            config.ui(
                f"Từ hoặc nghĩa dài hơn 500 ký tự: {entries}. Câu trả lời cho mục này chỉ "
                "được giữ trên máy này. Rút ngắn từ hoặc nghĩa để đồng bộ các câu sau.",
                f"Word or meaning over 500 characters: {entries}. Its answers are kept only "
                "on this PC. Shorten the word or its meaning to sync later answers.",
            )
        )
    if refused:
        parts.append(
            config.ui(
                f"Tài khoản chưa nhận câu trả lời cho {refused}, nên câu đó chỉ được giữ "
                "trên máy này. Ứng dụng sẽ thử lại ở lần mở sau.",
                f"Your account did not accept an answer for {refused}, so it is kept only on "
                "this PC. The app will try again the next time you open it.",
            )
        )
    if not parts:
        return sentence
    parts.append(
        config.ui(
            "Mọi thứ khác đã được lưu vào tài khoản.",
            "Everything else is saved to your account.",
        )
    )
    return " ".join(parts)


def _words(items) -> str:
    """Up to two words in quotes, shortened, and how many more there are."""
    words = list(dict.fromkeys(item["word"] for item in items))
    shown = ", ".join(f"“{word if len(word) <= 30 else word[:29] + '…'}”" for word in words[:2])
    more = len(words) - 2
    return shown + (config.ui(f" và {more} từ khác", f" and {more} more") if more > 0 else "")


def describe_cloud_sync() -> tuple[str, str]:
    """Internal Cloud Sync state + support detail. Never guess Synced.

    Learners see ``friendly_sync(label)``; these strings go to support details.
    """
    import app_environment

    if not is_signed_in():
        return app_environment.cloud_sync_ui_state(
            signed_in=False, engine_running=False
        )
    identity = config.environment_identity()
    if not identity.network_writes_allowed:
        return (
            "Unavailable",
            config.ui(
                "Cấu hình môi trường không cho phép ghi mạng.",
                "Environment identity blocks network writes.",
            ),
        )
    try:
        from account_sync_engine import active_engine

        engine = active_engine()
        if engine is None:
            import sync_notice

            if sync_notice.due():
                return NOTICE_STATE, "The sync notice has not been shown for this account yet."
            return (
                "Signed in / Server Sync disabled",
                config.ui(
                    "Đã đăng nhập nhưng đồng bộ tài khoản trên máy chủ chưa bật "
                    "hoặc worker chưa chạy. Dữ liệu vẫn lưu local theo tài khoản.",
                    "Signed in, but server account sync is off or the worker is "
                    "not running. Learning data still stays in this account's local store.",
                ),
            )
        snap = engine.status()
        caught_up = bool(snap.vocab_caught_up and snap.progress_caught_up) and not (
            snap.pending_vocab or snap.pending_progress or snap.conflict or snap.offline
        )
        label, detail = app_environment.cloud_sync_ui_state(
            signed_in=True,
            engine_running=True,
            engine_status=snap.status,
            engine_detail=snap.detail,
            caught_up=caught_up,
        )
        if label == "Conflict":
            return (
                "Conflict / Action required",
                detail
                or config.ui(
                    "Có xung đột — mở Sync conflicts để chọn Keep local/server.",
                    "Conflicts need a choice — open Sync conflicts.",
                ),
            )
        if label == "Server Sync unavailable":
            return (
                "Server Sync unavailable",
                detail
                or config.ui(
                    "Đã lưu local; máy chủ chưa bật đồng bộ — chưa tải lên.",
                    "Data saved locally; not uploaded",
                ),
            )
        if label == "Pending":
            return (
                "Pending",
                detail
                or config.ui(
                    "Đang chờ tải lên/xuống. Chưa coi là đã sao lưu xong.",
                    "Upload/download in progress. Not a confirmed backup yet.",
                ),
            )
        if label == "Synced":
            return (
                "Synced",
                config.ui(
                    "Máy chủ đã nhận và client đã bắt kịp.",
                    "Server accepted changes and this client caught up.",
                ),
            )
        return label, detail
    except Exception:
        return (
            "Unknown",
            config.ui(
                "Không đọc được trạng thái đồng bộ.",
                "Could not read sync status.",
            ),
        )


def stop_sync_engine() -> None:
    try:
        from account_sync_engine import stop_active

        stop_active()
    except Exception:
        pass


def start_sync_engine() -> None:
    try:
        from account_sync_bootstrap import maybe_start_account_sync

        maybe_start_account_sync()
    except Exception:
        pass


def logout_session() -> None:
    """Clear the session token only. Local account SQLite is kept on disk."""
    stop_sync_engine()
    config.clear_account()


def confirm_leave_account(parent) -> bool:
    """Warn about pending unsynced changes before logout/switch. Returns True to proceed.

    A yes counts only for the sign-in that the question was about.
    """
    asked_for = session_stamp()
    return _ask_to_leave(parent) and session_stamp() == asked_for


def _ask_to_leave(parent) -> bool:
    from tkinter import messagebox

    summary = pending_sync_summary()
    if not summary.has_pending:
        return messagebox.askyesno(
            config.ui("Đăng xuất", "Log out"),
            config.ui(
                "Đăng xuất khỏi tài khoản này?\n"
                "Dữ liệu học của tài khoản vẫn giữ trên máy này.",
                "Log out of this account?\n"
                "This account's learning data stays on this PC.",
            ),
            parent=parent,
        )
    return messagebox.askyesno(
        config.ui("Còn thay đổi chưa lưu lên tài khoản", "Changes not saved to your account"),
        summary.user_message()
        + "\n\n"
        + config.ui("Vẫn đăng xuất / đổi tài khoản?", "Still log out / switch account?"),
        parent=parent,
    )


def commit_session(username: str, token: str, user_id: int) -> None:
    """Persist B's session and start B's sync worker. Does not log tokens."""
    stop_sync_engine()
    config.save_account(username, token, user_id=user_id)
    start_sync_engine()


def login_dialog(parent, *, on_success: Optional[Callable[[], None]] = None) -> bool:
    """Open in-app login without restarting. Returns True if a session was established."""
    import setup_wizard

    ok = setup_wizard.ask(parent, commit_session=True)
    if ok:
        start_sync_engine()
        if on_success is not None:
            on_success()
    return ok


def switch_account(parent, *, on_success: Optional[Callable[[], None]] = None) -> bool:
    """Authenticate B before leaving A. Cancel/failure keeps A signed in.

    Sequence on success:
    1) confirm pending changes
    2) authenticate B (A session still active)
    3) stop A's sync worker (A SQLite remains on disk)
    4) commit B's session + start B's worker
    5) rebind views via on_success
    """
    import setup_wizard

    if is_signed_in():
        if not confirm_leave_account(parent):
            return False
        credentials = setup_wizard.authenticate(parent)
        if credentials is None:
            # Cancelled or auth failed — A remains active; sync still running.
            return False
        username, token, user_id = credentials
        commit_session(username, token, user_id)
        if on_success is not None:
            on_success()
        return True
    # Guest → login (same as login_dialog)
    return login_dialog(parent, on_success=on_success)


def close_account_bound_windows(*windows) -> None:
    """Destroy account-backed Toplevels so they cannot write the previous store."""
    for window in windows:
        if window is None:
            continue
        try:
            if window.winfo_exists():
                window.destroy()
        except Exception:
            pass
