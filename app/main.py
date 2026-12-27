"""langstudyguard — mỗi lần mở máy, học các ngôn ngữ đã chọn.

Từ vựng luôn bắt buộc. Bài đọc và các phần sau này chỉ bắt khi người dùng tick.
Khi đang khóa màn hình, xong hết các phần đang bật mới đóng được app.
"""

if __name__ == "__main__":
    # Before config: importing it can already change data. See single_instance.
    import single_instance

    single_instance.claim()

import json
import os
import traceback
import uuid
import tkinter as tk
from datetime import datetime, timezone
from tkinter import messagebox, ttk

import brand
import config
import dictionary
import fox_companion
import install
import language_setup
import languages
import online_translation
import setup_wizard
import single_instance
import street_scene
import tk_lifetime
import ui_common
import ui_foundation
from daily_study import plan_for_language
from quiz_app import VocabQuizApp
from listening import resolve_listening_audio_provider
from listening_app import ListeningApp
from reading_app import ReadingApp
from study_data import open_study_data
from study_session import (
    KIND_LISTENING,
    KIND_READING,
    KIND_VOCABULARY,
    STATUS_UNAVAILABLE,
    StudySession,
    build_study_session,
)

DIAGNOSTICS_EVIDENCE_BASENAME = "diagnostics_evidence.json"


def _diagnostics_nonce() -> str:
    return (os.environ.get("LG_DIAGNOSTICS_NONCE") or "").strip() or uuid.uuid4().hex


def _path_looks_like_learner_or_protected_root(path: str) -> bool:
    """True when a path must not receive refusal-diagnostic writes."""
    raw = os.path.normcase(os.path.abspath(str(path or "")).rstrip("\\/"))
    if not raw:
        return True
    parts = [part for part in raw.replace("/", os.sep).split(os.sep) if part]
    protected = {
        "langstudyguard",
        "langstudyguard-rc",
        "dutchguard",
        "languageguard-recovery",
        "20d3-release",
        "20d2-readiness",
        "20d1-candidate",
    }
    return any(part in protected for part in parts)


def _refusal_diagnostics_destination() -> str:
    """Safe TEMP-only channel for refusal evidence. Never uses config.data_dir()."""
    for key in ("LG_DIAGNOSTICS_TEMP", "TEMP", "TMP"):
        raw = (os.environ.get(key) or "").strip()
        if not raw:
            continue
        try:
            abs_root = os.path.abspath(raw)
        except OSError:
            continue
        if _path_looks_like_learner_or_protected_root(abs_root):
            continue
        return abs_root
    return ""


def _write_diagnostics_to_root(root: str, payload: dict) -> str:
    if not root:
        return ""
    path = os.path.join(root, DIAGNOSTICS_EVIDENCE_BASENAME)
    try:
        os.makedirs(root, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
        return path
    except OSError:
        return ""


def write_diagnostics_success_evidence(*, lines: list[str]) -> str:
    """Success diagnostics only — uses already-authorized runtime data_dir."""
    nonce = _diagnostics_nonce()
    identity = config.environment_identity()
    mode = "unknown"
    anchor = ""
    data_root = ""
    try:
        from learning_runtime import (
            authorized_release_rc_base,
            resolve_learning_runtime_mode,
        )

        mode = str(resolve_learning_runtime_mode().value)
        ok_anchor, anchor_detail = authorized_release_rc_base()
        anchor = anchor_detail if ok_anchor else ""
    except Exception:
        pass
    try:
        data_root = config.data_dir()
    except Exception as error:
        data_root = f"unavailable:{error}"
    payload = {
        "schema": "langstudyguard.diagnostics_evidence.v1",
        "status": "ok",
        "nonce": nonce,
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "build_channel": getattr(identity, "build_channel", ""),
        "runtime_environment": getattr(identity, "runtime_environment", ""),
        "version": getattr(identity, "version", ""),
        "commit_sha": getattr(identity, "commit_sha", ""),
        "rc_smoke": bool(getattr(identity, "rc_smoke", False)),
        "runtime_mode": mode,
        "verified_rc_anchor": anchor,
        "resolved_data_root": data_root,
        "diagnostics_completed": True,
        "line_count": len(lines),
    }
    # Authorized success path only.
    try:
        root = config.data_dir()
    except Exception:
        root = _refusal_diagnostics_destination()
    written = _write_diagnostics_to_root(root, payload)
    if not written:
        raise OSError("diagnostics evidence write failed")
    return written


def write_diagnostics_failure_evidence(*, reason: str) -> str:
    """Refusal diagnostics — never calls config.data_dir() or creates learner roots."""
    nonce = _diagnostics_nonce()
    payload = {
        "schema": "langstudyguard.diagnostics_evidence.v1",
        "status": "refused",
        "nonce": nonce,
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "diagnostics_completed": False,
        "refusal_reason": str(reason or "activation refused")[:500],
    }
    try:
        identity = config.environment_identity()
        payload["build_channel"] = getattr(identity, "build_channel", "")
        payload["runtime_environment"] = getattr(identity, "runtime_environment", "")
        payload["version"] = getattr(identity, "version", "")
        payload["commit_sha"] = getattr(identity, "commit_sha", "")
    except Exception:
        pass
    root = _refusal_diagnostics_destination()
    if not root:
        return ""
    return _write_diagnostics_to_root(root, payload)


class StudyMasterApp:
    _shown_native = ""  # the language the static texts were drawn in

    def __init__(self, root: tk.Tk, on_finished=None, prefer_adaptive: bool = False):
        ui_common.reset_window(root)
        self.root = root
        identity = config.environment_identity()
        self.root.title(ui_foundation.window_title(identity))
        brand.set_window_icon(root)
        self.on_finished = on_finished
        self.prefer_adaptive = bool(prefer_adaptive)
        self._force_exit = False
        self._account_generation = 0

        bundle = open_study_data()
        self.store = bundle.vocab
        self.progress = bundle.progress
        self.attempts = bundle.attempts
        self.study_bundle = bundle

        # Session Runner v1: one StudySession per study language (from DailyStudyPlan).
        self.sessions: dict[str, StudySession] = {}
        self._rebuild_sessions()

        self.vocab_window = None
        self.reading_window = None
        self.listening_window = None
        self.sentence_window = None
        self._sentence_binding_language = None
        self._sentence_after_vocab = None  # (code, generation) when deferring Reading/Listening
        self._resume_after_sentence = None  # (code, generation) resume StudySession once
        self._sentence_resume_done = False
        self.reading_unavailable = False
        self.listening_unavailable = False
        # Lazy TTS: never discover Windows voices during StudyMaster construction.
        # Listening-off users must not pay PowerShell enumeration cost.
        self._listening_audio_provider = None
        self._listening_provider_resolved = False
        self._listening_provider_resolving = False
        # Latest Listening language requested while discovery is in flight
        # (latest-request-wins). Cleared when discovery finishes.
        self._listening_resolve_code = None
        self._menu_hidden = False
        self._dict_check_job = None
        self._preferred_adaptive_job = None
        self._sync_refresh_job = None
        self._shell = None
        self.row_status = {}
        self.row_buttons = {}

        ui_common.apply_theme(root)
        self.root.resizable(True, True)
        self.guard = ui_common.ScreenGuard(
            root,
            on_close_attempt=self._on_close_root,
            on_unlocked_close=self._leave_unlocked,
        )

        self._build_ui()
        self._refresh_status()
        try:
            self.root._study_master = self  # demo / diagnostics handle
        except Exception:
            pass
        self._dict_check_job = self.root.after(300, self._ensure_missing_dictionaries)
        if self.prefer_adaptive:
            self._preferred_adaptive_job = self.root.after(250, self._open_preferred_adaptive)

    def _rebuild_sessions(self):
        """(Re)build StudySession objects for current study languages from plans."""
        next_sessions: dict[str, StudySession] = {}
        for code in config.study_codes():
            previous = self.sessions.get(code)
            plan = plan_for_language(code)
            session = build_study_session(plan)
            if previous is not None:
                # Preserve completed vocabulary across optional-activity rebuilds.
                if previous.vocabulary_complete() and session.has_activity(KIND_VOCABULARY):
                    session.complete(KIND_VOCABULARY)
                for kind in (KIND_READING, KIND_LISTENING):
                    if previous.has_activity(kind) and session.has_activity(kind):
                        prior = previous.status(kind)
                        if prior == "completed":
                            session.complete(kind)
                        elif prior == "skipped":
                            session.skip(kind)
                        elif prior == STATUS_UNAVAILABLE:
                            session.mark_unavailable(kind)
            next_sessions[code] = session
        self.sessions = next_sessions

    def _session_for(self, code: str = None) -> StudySession:
        code = code or config.active_code()
        session = self.sessions.get(code)
        if session is None:
            session = build_study_session(plan_for_language(code))
            self.sessions[code] = session
        return session

    # ============================================================
    # Giao diện
    # ============================================================

    def _build_ui(self):
        ctk = ui_foundation.init_ctk()
        ui_foundation.paint_root(self.root)
        try:
            self.root.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass

        shell = ctk.CTkFrame(self.root, fg_color=ui_foundation.COLOR_BG, corner_radius=0)
        shell.pack(fill=tk.BOTH, expand=True)
        self._shell = shell
        self._shown_native = config.native_code()
        try:
            tk.Misc.bind(shell, "<Destroy>", self._cancel_pending_jobs, add="+")
        except (tk.TclError, AttributeError):
            pass

        # The emergency button sits on this bar, clear of the street.
        ctk.CTkFrame(
            shell, fg_color=ui_foundation.COLOR_CARD, corner_radius=0, height=64
        ).pack(side=tk.BOTTOM, fill=tk.X)
        scroll = ui_foundation.ctk_scrollable(shell)
        scroll.pack(fill=tk.BOTH, expand=True, padx=16, pady=(16, 8))
        street_scene.pack_street(shell, content=760, low=1, high=336)

        card = ctk.CTkFrame(scroll, fg_color=ui_foundation.COLOR_BG, corner_radius=0)
        card.pack(anchor="n", fill=tk.X, expand=True, padx=24, pady=8)

        identity = config.environment_identity()
        title_row = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
        title_row.pack(anchor="w", fill=tk.X)
        ui_foundation.ctk_brand_mark(title_row).pack(side=tk.LEFT)
        # Learners do not need to read "PRODUCTION". Every other build must
        # say what it is before anyone types into it (ADR-025).
        self.env_banner = None
        badge_text = ui_foundation.environment_badge(identity)
        if badge_text:
            ui_foundation.ctk_badge(title_row, badge_text).pack(
                side=tk.LEFT, padx=(10, 0)
            )
            self.env_banner = ui_foundation.ctk_label(
                card,
                identity.banner_text(),
                size=12,
                weight="bold",
                color=ui_common.COLOR_WARN,
                wraplength=760,
                justify="left",
            )
            self.env_banner.pack(anchor="w", pady=(4, 0))

        self.status_label = ui_foundation.ctk_label(
            card, "", size=26, weight="bold", justify="left", wraplength=820
        )
        self.status_label.pack(anchor="w", pady=(20, 0))
        self.intro_label = ui_foundation.ctk_label(
            card,
            "",
            size=14,
            muted=True,
            wraplength=820,
            justify="left",
        )
        self.intro_label.pack(anchor="w", pady=(2, 8))
        self.warning_label = ui_foundation.ctk_label(
            card,
            "",
            size=12,
            color=ui_common.COLOR_WARN,
            wraplength=820,
            justify="left",
        )
        self.listening_check_label = ui_foundation.ctk_label(
            card,
            "",
            size=12,
            muted=True,
            wraplength=820,
            justify="left",
        )

        self.lang_list = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
        self.lang_list.pack(anchor="w", fill=tk.X, pady=(0, 8))

        # ``speak`` keeps the pair, so changing the language redraws the text.
        speak = ui_foundation.bilingual
        self.early_button = speak(
            ui_foundation.ctk_secondary_button(
                card, "", self._skip_reading, height=36, font_size=12
            ),
            "Bài đọc không kết nối được. Kết thúc sớm",
            "Reading couldn't connect. Finish early",
        )

        # What to study: extra parts and languages in one place.
        activities_card = ui_foundation.ctk_card(card, corner_radius=14)
        activities_card.pack(anchor="w", fill=tk.X, pady=(0, 12))
        activities = ctk.CTkFrame(activities_card, fg_color="transparent", corner_radius=0)
        activities.pack(fill=tk.X, padx=18, pady=16)
        speak(
            ui_foundation.ctk_label(activities, "", size=15, weight="bold"),
            "Bạn muốn học gì?",
            "What do you want to study?",
        ).pack(anchor="w", pady=(0, 8))
        parts = ctk.CTkFrame(activities, fg_color="transparent", corner_radius=0)
        parts.pack(anchor="w", fill=tk.X)
        self.vocab_required = tk.BooleanVar(value=True)
        speak(
            ui_foundation.ctk_checkbox(
                parts, "", variable=self.vocab_required, state="disabled"
            ),
            "Từ vựng (luôn có)",
            "Vocabulary (always on)",
        ).pack(side=tk.LEFT)
        self.activity_vars = {}
        for activity in config.OPTIONAL_ACTIVITIES:
            variable = tk.BooleanVar(value=config.activity_enabled(activity["id"]))
            self.activity_vars[activity["id"]] = variable
            speak(
                ui_foundation.ctk_checkbox(
                    parts,
                    "",
                    variable=variable,
                    command=lambda activity_id=activity["id"]: self._on_activity_toggled(activity_id),
                ),
                activity["vi"],
                activity["en"],
            ).pack(side=tk.LEFT, padx=(20, 0))

        # Keep ttk.Combobox for native/add pickers so ScreenGuard popdown tracking
        # stays 100% compatible under lock enforcement.
        pickers = ctk.CTkFrame(activities, fg_color="transparent", corner_radius=0)
        pickers.pack(fill=tk.X, pady=(14, 0))
        self.native_caption = ui_foundation.ctk_label(
            pickers, "", size=12, muted=True
        )
        self.native_caption.pack(side=tk.LEFT)
        self.native_var = tk.StringVar(value=config.native_label())
        self.native_box = ttk.Combobox(
            pickers,
            textvariable=self.native_var,
            values=["Tiếng Việt", "English"],
            state="readonly",
            width=16,
        )
        self.native_box.pack(side=tk.LEFT, padx=(8, 22))
        self.guard.track_combobox(self.native_box)
        self.native_box.bind("<<ComboboxSelected>>", self._on_native_selected)

        self.add_caption = ui_foundation.ctk_label(
            pickers, "", size=12, muted=True
        )
        self.add_caption.pack(side=tk.LEFT)
        self.add_var = tk.StringVar()
        self.add_box = ttk.Combobox(
            pickers, textvariable=self.add_var, state="readonly", width=22
        )
        self.add_box.pack(side=tk.LEFT, padx=(8, 0))
        self.guard.track_combobox(self.add_box)
        self.add_box.bind("<<ComboboxSelected>>", self._on_add_language)
        speak(
            ui_foundation.ctk_label(
                activities, "", size=12, muted=True, wraplength=780
            ),
            "Bấm Bỏ nếu bạn chưa muốn học một tiếng. Từ đã lưu và tiến độ vẫn còn. "
            "Từ điển và các bản dịch của bạn cho tiếng đó trên máy này bị xóa. Các bản "
            "dịch có thể không lấy lại được. Bản dịch từ phiên bản cũ vẫn còn, bạn có thể "
            "xóa trong Cài đặt.",
            "Press Remove to pause a language. Your saved words and progress stay. Its "
            "dictionary and your saved translations are deleted from this PC. You may not "
            "be able to get the translations back. Translations of older versions stay; "
            "you can delete them in Settings.",
        ).pack(anchor="w", pady=(12, 0))

        self._build_language_rows()

        from account_panel import AccountPanel

        # Account UX: login/logout/switch without restart. Under --lock, logout is
        # allowed but must not finish/bypass ScreenGuard (session stays open).
        self.account_panel = AccountPanel(
            card,
            on_session_changed=self._on_account_session_changed,
            allow_logout=True,
        )
        self.account_panel.pack(anchor="w", fill=tk.X)

        # Only shown when there is something for the learner to decide.
        self.sync_row = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
        self.sync_status_label = ui_foundation.ctk_label(
            self.sync_row, "", size=12, color=ui_common.COLOR_WARN, wraplength=480
        )
        self.sync_status_label.bind("<Destroy>", self._cancel_sync_refresh, add="+")
        self.vocab_conflict_button = speak(
            ui_foundation.ctk_secondary_button(
                self.sync_row, "", self._open_sync_conflicts, height=32, font_size=12
            ),
            "Chọn bản từ vựng muốn giữ",
            "Choose which words to keep",
        )
        self.prefs_conflict_button = speak(
            ui_foundation.ctk_secondary_button(
                self.sync_row, "", self._open_prefs_conflict, height=32, font_size=12
            ),
            "Chọn cài đặt muốn giữ",
            "Choose which settings to keep",
        )

        self.support_row = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
        self.support_row.pack(anchor="w", fill=tk.X, pady=(4, 0))
        speak(
            ui_foundation.ctk_text_button(
                self.support_row, "", self._open_environment_details
            ),
            "Thông tin hỗ trợ",
            "Support details",
        ).pack(side=tk.LEFT)

        # Emergency exit belongs to the lock. Without it the learner simply leaves.
        self.emergency_button = None
        if self.guard.locks_the_user():
            leave = self.emergency_button = speak(
                ui_foundation.ctk_danger_button(
                    shell, "", self.emergency_exit_all, height=34, font_size=12
                ),
                "Thoát khẩn cấp",
                "Emergency exit",
            )
        else:
            home = callable(self.on_finished)
            leave = speak(
                ui_foundation.ctk_secondary_button(
                    shell, "", self._leave_unlocked, height=34, font_size=12
                ),
                "Về trang chính" if home else "Đóng",
                "Back to home" if home else "Close",
            )
        leave.configure(bg_color=ui_foundation.COLOR_CARD)
        leave.place(relx=1.0, rely=1.0, x=-24, y=-15, anchor="se")
        self._schedule_sync_refresh(1500)

    def _code_for_label(self, label: str):
        return next(
            (code for code in languages.codes() if config.language_name(code) == label),
            None,
        )

    def _refresh_add_box(self):
        selected = set(config.study_codes())
        labels = [config.language_name(code) for code in languages.codes() if code not in selected]
        self.add_box.configure(values=labels or [config.ui("(đã chọn hết)", "(all selected)")])
        self.add_var.set("")

    def _build_language_rows(self):
        ctk = ui_foundation.init_ctk()
        for child in self.lang_list.winfo_children():
            child.destroy()
        self.row_status = {}
        self.row_buttons = {}
        self._refresh_add_box()
        from adaptive_study import adaptive_unlocked_allowed, adaptive_vocab_allowed

        use_adaptive_vocab = adaptive_vocab_allowed(self.guard)
        show_sentence = adaptive_unlocked_allowed(self.guard)
        for code in config.study_codes():
            row_card = ui_foundation.ctk_card(self.lang_list, corner_radius=14)
            row_card.pack(fill=tk.X, pady=4)
            row = ctk.CTkFrame(row_card, fg_color="transparent", corner_radius=0)
            row.pack(fill=tk.X, padx=16, pady=12)

            name_lbl = ui_foundation.ctk_label(
                row, config.language_name(code), size=14, weight="bold"
            )
            name_lbl.configure(width=150)
            name_lbl.pack(side=tk.LEFT)

            status = ui_foundation.ctk_label(row, "", size=12, muted=True)
            status.configure(width=200)
            status.pack(side=tk.LEFT, padx=(8, 12))
            self.row_status[code] = status

            btn_box = ctk.CTkFrame(row, fg_color="transparent", corner_radius=0)
            btn_box.pack(side=tk.RIGHT)

            if use_adaptive_vocab:
                vocab_button = ui_foundation.ctk_primary_button(
                    btn_box,
                    config.ui("Từ vựng", "Vocabulary"),
                    lambda c=code: self.open_adaptive_vocab_section(c),
                    height=32,
                    font_size=12,
                    width=92,
                    corner_radius=10,
                )
                vocab_button.pack(side=tk.LEFT, padx=(0, 6))
                if show_sentence:
                    sentence_button = ui_foundation.ctk_secondary_button(
                        btn_box,
                        config.ui("Câu", "Sentence"),
                        lambda c=code: self.open_sentence_practice_section(c),
                        height=32,
                        font_size=12,
                        width=64,
                        corner_radius=10,
                    )
                    sentence_button.pack(side=tk.LEFT, padx=(0, 6))
            else:
                vocab_button = ui_foundation.ctk_primary_button(
                    btn_box,
                    config.ui("Từ vựng", "Vocabulary"),
                    lambda c=code: self.open_vocab_section(c),
                    height=32,
                    font_size=12,
                    width=92,
                    corner_radius=10,
                )
                vocab_button.pack(side=tk.LEFT, padx=(0, 6))
            reading_button = ui_foundation.ctk_quiet_button(
                btn_box,
                config.ui("Đọc", "Reading"),
                lambda c=code: self.open_reading_section(c),
                height=32,
                font_size=12,
                width=66,
            )
            reading_button.pack(side=tk.LEFT, padx=(0, 6))
            listening_button = ui_foundation.ctk_quiet_button(
                btn_box,
                config.ui("Nghe", "Listen"),
                lambda c=code: self.open_listening_section(c),
                height=32,
                font_size=12,
                width=66,
            )
            listening_button.pack(side=tk.LEFT, padx=(0, 6))
            remove_button = ui_foundation.ctk_danger_button(
                btn_box,
                config.ui("Bỏ", "Remove"),
                lambda c=code: self._remove_language(c),
                height=32,
                font_size=12,
                width=52,
            )
            remove_button.pack(side=tk.LEFT)
            self.row_buttons[code] = (vocab_button, reading_button, listening_button)
            self._sync_reading_button(reading_button)
            self._sync_listening_button(listening_button)

    def _ensure_missing_dictionaries(self):
        self._dict_check_job = None
        try:
            if not self.root.winfo_exists():
                return
            shell = getattr(self, "_shell", None)
            if shell is not None and not shell.winfo_exists():
                return
        except tk.TclError:
            return
        pairs = [(code, config.native_code()) for code in config.study_codes()]
        if self._ensure_dictionary(pairs):
            self._refresh_status()

    def _ensure_dictionary(self, pairs) -> bool:
        missing = [pair for pair in pairs if pair[0] != pair[1] and not dictionary.is_ready(*pair)]
        if not missing:
            return True
        return self._download_pairs(missing)

    def _download_pairs(self, pairs) -> bool:
        result = {"ok": False, "error": ""}
        self.guard.pause_enforcement()
        dialog = ui_common.open_owned_popup(
            self.root,
            title=config.ui("Tải từ điển", "Download dictionary"),
            modal=True,
            topmost=True,
        )
        frame = ttk.Frame(dialog, padding=16)
        frame.pack()
        label = ttk.Label(frame, text=config.ui("Đang tải từ điển…", "Downloading the dictionary…"), wraplength=420)
        label.pack(anchor="w")
        bar = ttk.Progressbar(frame, mode="determinate", length=420, maximum=1)
        bar.pack(anchor="w", pady=8)

        def work():
            count = len(pairs)
            for index, (source, native) in enumerate(pairs):
                name = config.language_name(source)

                def report(fraction, index=index, name=name):
                    overall = (index + fraction) / max(count, 1)
                    self.root.after(
                        0,
                        lambda name=name, overall=overall: (
                            label.config(text=config.ui(
                                f"Đang tải từ điển {name}…",
                                f"Downloading the {name} dictionary…",
                            )),
                            bar.config(value=overall),
                        ),
                    )

                dictionary.install(source, native, report)
            result["ok"] = True

        def finish(_value):
            try:
                dialog.destroy()
            except tk.TclError:
                pass
            self.guard.resume_enforcement(refocus=False)

        def fail(error):
            result["error"] = str(error)
            try:
                dialog.destroy()
            except tk.TclError:
                pass
            self.guard.resume_enforcement(refocus=False)
            self.guard.show_error(config.ui("Không tải được từ điển", "Dictionary download failed"), str(error))

        ui_common.run_async(dialog, work, finish, fail)
        dialog.wait_window()
        return result["ok"]

    def _on_native_selected(self, _event=None):
        native = "en" if self.native_var.get() == "English" else "vi"
        if native == config.native_code():
            return
        pairs = [(code, native) for code in config.study_codes()]
        if not self._ensure_dictionary(pairs):
            self.native_var.set(config.native_label())
            return
        config.set_native(native)
        self._follow_native_language()

    def _follow_native_language(self) -> None:
        """Redraw this page after the learner or another device changed it."""
        if self._shown_native in ("", config.native_code()):
            return
        self._shown_native = config.native_code()
        self.native_var.set(config.native_label())
        ui_foundation.respeak(self._shell)
        self.account_panel.refresh(notify=False)
        self._build_language_rows()
        self._refresh_status()

    def _on_add_language(self, _event=None):
        code = self._code_for_label(self.add_var.get())
        self.add_var.set("")
        if not code or code in config.study_codes():
            return
        if not self._ensure_dictionary([(code, config.native_code())]):
            return
        config.add_study_code(code)
        self.sessions[code] = build_study_session(plan_for_language(code))
        self._build_language_rows()
        self._refresh_status()

    def _remove_language(self, code: str):
        asked_by = online_translation.context()
        result = config.remove_study_code(code)
        # Another device may have added it again since, and then its files are needed.
        if result == config.LANGUAGE_REMOVED and code not in config.study_codes():
            dictionary.remove_language(code, asked_by)
            if code in config.study_codes():
                self._ensure_dictionary([(code, config.native_code())])
        chosen = config.study_codes()
        for gone in set(self.sessions) - set(chosen):
            del self.sessions[gone]
        for current in chosen:
            self._session_for(current)
        self._build_language_rows()
        self._refresh_status()
        if result == config.LANGUAGE_IS_LAST:
            self.guard.show_info(
                config.ui("Cần ít nhất một ngôn ngữ", "Keep at least one language"),
                config.ui(
                    "Hãy giữ lại ít nhất một ngôn ngữ để học.",
                    "Keep at least one language to study.",
                ),
            )

    def _sync_reading_button(self, button):
        ui_foundation.set_widget_enabled(button, bool(config.activity_enabled("reading")))

    def _sync_reading_buttons(self):
        for buttons in self.row_buttons.values():
            reading_button = buttons[1] if len(buttons) > 1 else None
            if reading_button is not None:
                self._sync_reading_button(reading_button)

    def _sync_listening_button(self, button):
        ui_foundation.set_widget_enabled(button, bool(config.activity_enabled("listening")))

    def _sync_listening_buttons(self):
        for buttons in self.row_buttons.values():
            listening_button = buttons[2] if len(buttons) > 2 else None
            if listening_button is not None:
                self._sync_listening_button(listening_button)

    def _on_activity_toggled(self, activity_id: str):
        variable = self.activity_vars.get(activity_id)
        if variable is None:
            return
        enabled = bool(variable.get())
        config.set_activity_enabled(activity_id, enabled)
        if activity_id == "reading":
            self.reading_unavailable = False
            for session in self.sessions.values():
                session.set_optional_enabled(KIND_READING, enabled)
            self._sync_reading_buttons()
        elif activity_id == "listening":
            self.listening_unavailable = False
            for session in self.sessions.values():
                session.set_optional_enabled(KIND_LISTENING, enabled)
            self._sync_listening_buttons()
        self._refresh_status()
        if self._all_done():
            self.root.after(200, self._finish_if_all_done)

    def _vocab_all_done(self) -> bool:
        return all(
            self._session_for(code).vocabulary_complete()
            for code in config.study_codes()
        )

    def _language_pending(self, code: str) -> list:
        session = self._session_for(code)
        missing = []
        if session.has_activity(KIND_VOCABULARY) and not session.vocabulary_complete():
            missing.append("từ vựng")
        if session.has_activity(KIND_READING) and not session.is_resolved(KIND_READING):
            missing.append("reading")
        if session.has_activity(KIND_LISTENING) and not session.is_resolved(KIND_LISTENING):
            missing.append("listening")
        return missing

    def _all_done(self) -> bool:
        return all(
            self._session_for(code).can_finish for code in config.study_codes()
        )

    def _activate(self, code: str):
        """Bind StudyMaster stores to ``code``. Same-language calls keep an open vocab window."""
        code = str(code or "").strip().lower()
        previous = str(config.active_code() or "").strip().lower()
        if code not in config.study_codes():
            config.add_study_code(code)
            self.sessions[code] = build_study_session(plan_for_language(code))
            self._build_language_rows()
        language_changed = bool(previous) and previous != code
        config.set_language(code)
        if language_changed and self.vocab_window is not None:
            try:
                exists = self.vocab_window.winfo_exists()
            except tk.TclError:
                exists = False
            if exists:
                self._close_window(self.vocab_window)
            self.vocab_window = None
            self._vocab_binding_language = None
        if language_changed and self.sentence_window is not None:
            try:
                exists = self.sentence_window.winfo_exists()
            except tk.TclError:
                exists = False
            if exists:
                self._close_window(self.sentence_window)
            self.sentence_window = None
            self._sentence_binding_language = None
            self._invalidate_sentence_transitions()
        elif language_changed:
            self._invalidate_sentence_transitions()
        bundle = open_study_data(code)
        self.store = bundle.vocab
        self.progress = bundle.progress
        self.attempts = bundle.attempts
        self.study_bundle = bundle
        self._session_for(code)

    def _lift_vocab_window_if_same(self, code: str) -> bool:
        """True when an in-progress vocab window for ``code`` was lifted."""
        code = str(code or "").strip().lower()
        window = self.vocab_window
        if window is None:
            return False
        try:
            exists = bool(window.winfo_exists())
        except tk.TclError:
            exists = False
        if not exists:
            self.vocab_window = None
            return False
        bound = str(getattr(self, "_vocab_binding_language", "") or "").strip().lower()
        if bound and bound != code:
            return False
        if not bound and str(config.active_code() or "").strip().lower() != code:
            return False
        try:
            window.lift()
            window.focus_force()
        except tk.TclError:
            pass
        return True

    def _refresh_status(self):
        required = config.study_codes()
        done_count = 0
        for code in required:
            label = self.row_status.get(code)
            if label is None:
                continue
            missing = self._language_pending(code)
            names = {"từ vựng": config.ui("từ vựng", "vocabulary")}
            for activity in config.OPTIONAL_ACTIVITIES:
                names[activity["id"]] = config.ui(activity["vi"].lower(), activity["en"].lower())
            if not missing:
                done_count += 1
                label.configure(text=config.ui("Đã xong", "Done"))
            else:
                shown = [names.get(item, item) for item in missing]
                label.configure(text=config.ui("Còn " + ", ".join(shown), "Left: " + ", ".join(shown)))

        target = config.QUIZ_TARGET_CORRECT
        self.intro_label.configure(text=config.ui(
            f"Trả lời đúng {target} câu từ vựng cho mỗi ngôn ngữ là xong.",
            f"Get {target} vocabulary answers right in each language and you are done.",
        ))
        if (
            (
                self.reading_unavailable
                or any(
                    self._session_for(code).status(KIND_READING) == STATUS_UNAVAILABLE
                    for code in config.study_codes()
                )
            )
            and config.activity_enabled("reading")
            and self._vocab_all_done()
            and not self._all_done()
        ):
            self.early_button.pack(anchor="w", pady=(0, 8))
        else:
            self.early_button.pack_forget()
        self.native_caption.configure(text=config.ui("Tiếng của bạn", "Your language"))
        self.add_caption.configure(text=config.ui("Học thêm tiếng", "Add a language"))

        self.status_label.configure(
            text=config.ui(
                f"Đã xong {done_count}/{len(required)} ngôn ngữ",
                f"{done_count} of {len(required)} languages done",
            )
        )

        warnings = []
        native = config.native_code()
        for code in required:
            if code != native and not dictionary.is_ready(code, native):
                name = config.language_name(code)
                warnings.append(config.ui(
                    f"{name} chưa có từ điển. Bấm Bỏ rồi thêm lại để tải. "
                    "Các bản dịch bạn đã lưu cho tiếng đó sẽ bị xóa.",
                    f"{name} has no dictionary yet. Press Remove, then add it again to download. "
                    "Your saved translations for it will be deleted.",
                ))
            count = open_study_data(code).vocab.count()
            if count == 0:
                name = config.language_name(code)
                warnings.append(config.ui(
                    f"{name} chưa có từ nào. Hãy thêm từ trước khi học.",
                    f"{name} has no words yet. Add some before you study.",
                ))
        if not config.ai_is_configured():
            if config.is_frozen():
                warnings.append(config.ui(
                    "Đăng nhập để AI chấm câu và viết bài đọc cho bạn. "
                    "Khi đó dữ liệu học cũng tự động đồng bộ với tài khoản.",
                    "Sign in so the AI can check your sentences and write readings for you. "
                    "Your study data then also syncs to your account automatically.",
                ))
            else:
                warnings.append(config.ui(
                    "Chưa có OPENAI_API_KEY trong file .env nên AI sẽ không chấm câu và "
                    "không tự viết bài đọc được.",
                    "OPENAI_API_KEY is missing from .env, so the AI cannot grade sentences or write readings.",
                ))
        self.warning_label.configure(text="\n".join(warnings))
        if warnings:
            self.warning_label.pack(anchor="w", pady=(0, 8), after=self.intro_label)
        else:
            self.warning_label.pack_forget()
        self._refresh_sync_status()

    def _open_conflicts(self) -> tuple[int, bool]:
        """(words, settings) waiting for a choice. Guest or no store: (0, False)."""
        try:
            from study_data import active_account_store, is_signed_in

            store = active_account_store() if is_signed_in() else None
            if store is None:
                return 0, False
            words = len(store.list_open_vocab_conflicts() or [])
            prefs = store.get_preferences() or {}
            return words, bool(prefs.get("_prefs_conflict_remote_values"))
        except Exception:
            return 0, False

    def _on_account_session_changed(self):
        """Rebind StudyMaster data after login/logout/switch. Does not bypass lock."""
        import account_session

        # Close every account-bound child so stale callbacks cannot write the old store.
        windows = []
        for attr in (
            "vocab_window",
            "reading_window",
            "listening_window",
            "sentence_window",
            "mistake_window",
            "progress_window",
            "bank_window",
        ):
            windows.append(getattr(self, attr, None))
            setattr(self, attr, None)
        account_session.close_account_bound_windows(*windows)
        self._account_generation = int(getattr(self, "_account_generation", 0) or 0) + 1
        self._vocab_binding_language = None
        self._sentence_binding_language = None
        self._invalidate_sentence_transitions()
        # A new account identity does not keep the previous account's completed flags.
        self.sessions = {}
        bundle = open_study_data()
        self.store = bundle.vocab
        self.progress = bundle.progress
        self.attempts = bundle.attempts
        self.study_bundle = bundle
        self._rebuild_sessions()
        self._refresh_status()
        try:
            self.account_panel.refresh()
        except Exception:
            pass

    def _cancel_pending_jobs(self, event=None) -> None:
        shell = getattr(self, "_shell", None)
        if event is not None and shell is not None and event.widget is not shell:
            return
        for attr in ("_dict_check_job", "_preferred_adaptive_job"):
            job = getattr(self, attr, None)
            setattr(self, attr, None)
            if job is None:
                continue
            try:
                self.root.after_cancel(job)
            except (tk.TclError, ValueError):
                pass
        self._cancel_sync_refresh()

    def _cancel_sync_refresh(self, _event=None) -> None:
        job = getattr(self, "_sync_refresh_job", None)
        self._sync_refresh_job = None
        if job is None:
            return
        try:
            self.root.after_cancel(job)
        except (tk.TclError, ValueError):
            pass

    def _schedule_sync_refresh(self, delay_ms: int) -> None:
        self._cancel_sync_refresh()
        try:
            self._sync_refresh_job = self.root.after(delay_ms, self._refresh_sync_status)
        except tk.TclError:
            self._sync_refresh_job = None

    def _sync_label_alive(self) -> bool:
        label = getattr(self, "sync_status_label", None)
        try:
            return label is not None and bool(label.winfo_exists())
        except tk.TclError:
            return False

    def _refresh_sync_status(self):
        pending = getattr(self, "_sync_refresh_job", None)
        self._sync_refresh_job = None
        if pending is not None:
            try:
                self.root.after_cancel(pending)
            except (tk.TclError, ValueError):
                pass
        if not self._sync_label_alive():
            return
        self._follow_native_language()
        label = self.sync_status_label
        vocab_conflicts, prefs_conflict = self._open_conflicts()
        # The account card already tells the sync state. This line only asks.
        text = ""
        if vocab_conflicts:
            text = config.ui(
                f"{vocab_conflicts} từ đang khác nhau giữa hai máy.",
                f"{vocab_conflicts} word(s) differ between your devices.",
            )
        try:
            configure = getattr(label, "configure", None) or label.config
            configure(text=text)
            for widget, visible in (
                (label, bool(text)),
                (getattr(self, "vocab_conflict_button", None), vocab_conflicts > 0),
                (getattr(self, "prefs_conflict_button", None), prefs_conflict),
            ):
                if widget is None or not hasattr(widget, "pack_forget"):
                    continue
                widget.pack_forget()
                if visible:
                    widget.pack(side=tk.LEFT, padx=(0, 10), pady=(10, 0))
            row = getattr(self, "sync_row", None)
            if row is not None:
                if text or prefs_conflict:
                    row.pack(anchor="w", fill=tk.X, before=self.support_row)
                else:
                    row.pack_forget()
        except tk.TclError:
            return
        try:
            if getattr(self, "account_panel", None) is not None:
                self.account_panel.refresh()
        except Exception:
            pass
        if self._sync_label_alive():
            self._schedule_sync_refresh(5000)

    def _open_environment_details(self):
        from support_info import show_support_info

        show_support_info(self.root)

    def _open_sync_conflicts(self):
        from sync_conflict_app import open_sync_conflicts

        open_sync_conflicts(self.root, on_resolved=self._refresh_sync_status)

    def _open_prefs_conflict(self):
        from prefs_conflict_app import open_prefs_conflict

        open_prefs_conflict(self.root, on_resolved=self._refresh_sync_status)

    # ============================================================
    # Mở từng phần
    # ============================================================

    def _open_preferred_adaptive(self):
        """Open Adaptive Vocabulary for the first unfinished language."""
        from adaptive_study import adaptive_vocab_allowed

        if not adaptive_vocab_allowed(self.guard):
            return
        for code in config.study_codes():
            session = self._session_for(code)
            if session.has_activity(KIND_VOCABULARY) and not session.vocabulary_complete():
                self.open_adaptive_vocab_section(code)
                return

    def open_vocab_section(self, code=None):
        """Required Study route: locked VocabQuizApp (legacy quiz). Unchanged for frozen installs."""
        code = config.active_code() if code is None else code
        if self._lift_vocab_window_if_same(code):
            return
        self._activate(code)
        session = self._session_for(code)
        if not session.has_activity(KIND_VOCABULARY):
            self.guard.show_info(
                config.ui("Chưa có từ vựng", "No vocabulary yet"),
                config.ui(
                    "Ngôn ngữ này chưa có từ nào để luyện. Hãy thêm từ trước.",
                    "This language has no words to practice yet. Add some first.",
                ),
            )
            return
        if session.vocabulary_complete():
            # Already done — allow review with required=False.
            pass
        if self._lift_vocab_window_if_same(code):
            return

        generation = int(getattr(self, "_account_generation", 0) or 0)
        bound_progress = self.progress
        self._suspend_for_activity()
        started = False

        def build(window):
            nonlocal started
            window.bind("<Destroy>", self._on_child_destroy, add="+")
            if not session.vocabulary_complete():
                session.start(KIND_VOCABULARY)
                started = True
            VocabQuizApp(
                window,
                store=self.store,
                progress=bound_progress,
                on_completed=lambda: self._deliver_vocab_completed(generation, code),
                on_request_switch=(
                    self._switch_to_reading
                    if config.activity_enabled("reading")
                    else None
                ),
                on_emergency=self._force_emergency_terminate,
                required=not session.vocabulary_complete(),
                locked=True,
                target=session.planned_vocab_count,
                language_code=code,
            )

        def failed(error):
            self._report_activity_launch_error("Vocabulary", error)
            self._resume_after_activity()

        self.vocab_window = ui_common.launch_toplevel_app(
            self.root, build, on_error=failed
        )
        if self.vocab_window is not None:
            self._vocab_binding_language = str(code).strip().lower()
        if self.vocab_window is None and started:
            # Constructor failed after start — leave vocab pending for retry.
            pass

    def open_adaptive_vocab_section(self, code=None):
        """Adaptive Vocabulary route for both unlocked and locked ScreenGuard sessions.

        When ScreenGuard is locking the learner, ScreenGuard enforcement,
        required completion, and emergency exit remain active. Recognition and
        assisted practice never emit authoritative SRS writes; only the
        adaptive bridge marks vocabulary complete, once.
        """
        from adaptive_study import (
            adaptive_vocab_allowed,
            attach_bridge,
            build_integrated_session,
            capture_identity,
            incomplete_target_message,
            open_practice_availability,
            practice_unavailable_message,
        )
        from adaptive_vocabulary_app import AdaptiveVocabularyApp

        if not adaptive_vocab_allowed(self.guard):
            self.guard.show_info(
                config.ui("Chưa mở được phần này", "Not available"),
                config.ui(
                    "Hiện chưa dùng được kiểu học này. Bạn vẫn học được bằng bài gõ từ.",
                    "This way of studying is not available now. You can still use the typing quiz.",
                ),
            )
            return

        is_locked = bool(
            self.guard is not None
            and callable(getattr(self.guard, "locks_the_user", None))
            and self.guard.locks_the_user()
        )

        code = config.active_code() if code is None else code
        if self._lift_vocab_window_if_same(code):
            return
        self._activate(code)
        session = self._session_for(code)
        if not session.has_activity(KIND_VOCABULARY):
            self.guard.show_info(
                config.ui("Chưa có từ vựng", "No vocabulary yet"),
                config.ui(
                    "Ngôn ngữ này chưa có từ nào để luyện. Hãy thêm từ trước.",
                    "This language has no words to practice yet. Add some first.",
                ),
            )
            return
        if self._lift_vocab_window_if_same(code):
            return
        review_only = bool(session.vocabulary_complete())
        if review_only:
            planned = min(int(self.store.count() or 0), int(config.QUIZ_TARGET_CORRECT or 0))
        else:
            planned = int(session.planned_vocab_count or 0)
        if planned <= 0:
            self.guard.show_info(
                config.ui("Chưa sẵn sàng", "Not ready"),
                config.ui(
                    "Hôm nay chưa có từ nào phù hợp để học. Hãy thêm từ mới.",
                    "There are no words ready for today. Add some new ones.",
                ),
            )
            return

        from adaptive_vocabulary import (
            SESSION_PURPOSE_FREE_REVIEW,
            SESSION_PURPOSE_PLANNED,
        )

        generation = int(getattr(self, "_account_generation", 0) or 0)
        identity = capture_identity(code, account_generation=generation)
        practice = open_practice_availability(identity)
        purpose = SESSION_PURPOSE_FREE_REVIEW if review_only else SESSION_PURPOSE_PLANNED
        built = build_integrated_session(
            self.study_bundle,
            planned_count=planned,
            practice=practice,
            allow_future_fallback=True,
            session_purpose=purpose,
        )
        if not built.ok:
            if practice.store is not None:
                try:
                    practice.store.close()
                except Exception:
                    pass
            title, body = incomplete_target_message(
                built.required_count, built.selected_count
            )
            self.guard.show_info(title, body)
            return

        adaptive_session = built.session
        practice_store = built.practice.store if built.practice.ok else (
            built.practice.store if built.practice.unavailable else None
        )
        # When unavailable, keep the store closed for writes but show the notice.
        if built.practice.unavailable and built.practice.store is not None:
            # History failed: close so appends are not silently half-open.
            try:
                built.practice.store.close()
            except Exception:
                pass
            practice_store = None

        # Defense-in-depth: free-review sessions receive no completion bridge and
        # no authoritative Progress/Attempt writers (domain also enforces write=None).
        bound_progress = None if review_only else self.progress
        bound_attempts = None if review_only else self.attempts
        try:
            bridge = None if review_only else attach_bridge(session, adaptive_session, locked=is_locked)
        except Exception:
            if built.practice.store is not None:
                try:
                    built.practice.store.close()
                except Exception:
                    pass
            raise
        self._suspend_for_activity()

        def _still_same_binding() -> bool:
            return identity.still_current(account_generation=self._account_generation)

        def _on_completed() -> None:
            if review_only or not _still_same_binding():
                return
            self._deliver_vocab_completed(generation, code)

        def _on_leave() -> None:
            if not _still_same_binding():
                return

        def build(window):
            window.bind("<Destroy>", self._on_child_destroy, add="+")
            app = AdaptiveVocabularyApp(
                window,
                adaptive_session,
                bridge=bridge,
                progress=bound_progress,
                attempts=bound_attempts,
                practice_store=practice_store if built.practice.ok else None,
                practice_persistence=(
                    "ok"
                    if built.practice.ok
                    else ("unavailable" if built.practice.unavailable else "disabled")
                ),
                identity=identity,
                account_generation_reader=lambda: int(
                    getattr(self, "_account_generation", 0) or 0
                ),
                on_completed=None if review_only else _on_completed,
                on_leave=_on_leave,
                on_sentence_practice=(
                    None
                    if is_locked
                    else (lambda c=code: self._offer_sentence_after_vocab(c, generation))
                ),
                on_emergency=self._force_emergency_terminate if is_locked else None,
                locked=is_locked,
                required=not review_only,
            )
            if built.practice.unavailable:
                app._unsaved_notice = practice_unavailable_message()
                app._show_unsaved_notice()
            try:
                window._adaptive_app = app
            except Exception:
                pass

        def failed(error):
            store = built.practice.store
            if store is not None:
                try:
                    store.close()
                except Exception:
                    pass
            self._report_activity_launch_error("Adaptive Study", error)
            self._resume_after_activity()

        self.vocab_window = ui_common.launch_toplevel_app(
            self.root, build, on_error=failed
        )
        if self.vocab_window is not None:
            self._vocab_binding_language = str(code).strip().lower()
        elif built.practice.store is not None:
            try:
                built.practice.store.close()
            except Exception:
                pass

    def _offer_sentence_after_vocab(self, code: str, generation: int) -> None:
        """Optional sentence round after adaptive vocab — does not affect vocab completion."""
        if int(getattr(self, "_account_generation", 0) or 0) != int(generation):
            return
        code = str(code or "").strip().lower()
        # Defer Reading/Listening until sentence ends; avoid competing delayed windows.
        self._sentence_after_vocab = (code, int(generation))
        self._resume_after_sentence = (code, int(generation))
        self._sentence_resume_done = False
        self.root.after(
            100,
            lambda c=code, g=generation: self._open_sentence_after_vocab_guarded(c, g),
        )

    def _open_sentence_after_vocab_guarded(self, code: str, generation: int) -> None:
        if int(getattr(self, "_account_generation", 0) or 0) != int(generation):
            self._sentence_after_vocab = None
            return
        if str(config.active_code() or "").strip().lower() != str(code).strip().lower():
            self._sentence_after_vocab = None
            return
        self.open_sentence_practice_section(
            code, after_vocab=True, account_generation=generation
        )

    def open_sentence_practice_section(
        self, code=None, *, after_vocab: bool = False, account_generation: int = None
    ):
        """Optional sentence practice. Never required for StudySession vocabulary completion."""
        from adaptive_study import adaptive_unlocked_allowed, capture_identity
        from sentence_ai_route import prepare_sentence_grade_service
        from sentence_practice import SentencePracticeSession
        from sentence_practice_app import SentencePracticeApp

        if account_generation is not None and int(
            getattr(self, "_account_generation", 0) or 0
        ) != int(account_generation):
            return
        if not adaptive_unlocked_allowed(self.guard):
            self.guard.show_info(
                config.ui("Chưa luyện câu được", "Sentence practice unavailable"),
                config.ui(
                    "Phần luyện câu chưa dùng được trên bản này.",
                    "Sentence practice is not available in this version.",
                ),
            )
            return
        code = config.active_code() if code is None else code
        code = str(code or "").strip().lower()
        if (
            self.sentence_window is not None
            and self.sentence_window.winfo_exists()
            and str(getattr(self, "_sentence_binding_language", "") or "") == code
        ):
            try:
                self.sentence_window.lift()
            except tk.TclError:
                pass
            return
        self._activate(code)
        generation = int(getattr(self, "_account_generation", 0) or 0)
        identity = capture_identity(code, account_generation=generation)
        skill_store = None
        skill_history = ()
        skill_persist_status = "disabled"  # disabled | ok | unavailable
        skill_persist_note = ""
        try:
            from adaptive_study import open_sentence_skill_store
            from sentence_skill_store import SentenceSkillStoreError, load_sentence_skill_history

            skill_store = open_sentence_skill_store(identity)
            try:
                skill_history = tuple(load_sentence_skill_history(skill_store, code))
                skill_persist_status = "ok"
            except SentenceSkillStoreError as error:
                try:
                    skill_store.close()
                except Exception:
                    pass
                skill_store = None
                skill_history = ()
                skill_persist_status = "unavailable"
                skill_persist_note = str(error) or "sentence skill history unavailable"
        except Exception as error:
            if skill_store is not None:
                try:
                    skill_store.close()
                except Exception:
                    pass
            skill_store = None
            skill_history = ()
            skill_persist_status = "unavailable"
            skill_persist_note = str(error) or "sentence skill store unavailable"
        try:
            session = SentencePracticeSession.from_language(
                code,
                "A1",
                skill_store=skill_store,
                skill_history=skill_history,
            )
        except Exception as error:
            if skill_store is not None:
                try:
                    skill_store.close()
                except Exception:
                    pass
            self.guard.show_info(
                config.ui("Chưa có bài luyện câu", "No sentence practice yet"),
                config.ui(
                    "Ngôn ngữ này chưa có bài luyện câu.",
                    "There is no sentence practice for this language yet.",
                ),
            )
            if after_vocab:
                self._resume_study_after_sentence(code, generation)
            return

        if skill_persist_status == "unavailable":
            self.guard.show_info(
                config.ui("Luyện câu", "Sentence practice"),
                config.ui(
                    "Không mở được lưu lịch sử kỹ năng câu. Bạn vẫn luyện được, "
                    "nhưng lịch sử không được lưu trong phiên này.\n"
                    f"{skill_persist_note}",
                    "Sentence skill history could not be opened. You can still practice, "
                    "but history will not be saved in this session.\n"
                    f"{skill_persist_note}",
                ),
            )

        self._suspend_for_activity()
        # Phase 20.2: route via sentence_ai_route (no live AI in this phase).
        grade_decision = prepare_sentence_grade_service()
        grade_service = grade_decision.grade_service
        if after_vocab:
            self._resume_after_sentence = (code, generation)
            self._sentence_resume_done = False
        self._active_sentence_skill_store = skill_store

        def _still() -> bool:
            return identity.still_current(account_generation=self._account_generation)

        def _close_sentence_skill_store() -> None:
            store = getattr(self, "_active_sentence_skill_store", None)
            self._active_sentence_skill_store = None
            if store is None:
                return
            try:
                store.close()
            except Exception:
                pass

        def _on_sentence_done() -> None:
            _close_sentence_skill_store()
            if not _still():
                return
            self._refresh_status()
            self.root.after(
                50, lambda c=code, g=generation: self._resume_study_after_sentence(c, g)
            )

        def _on_sentence_leave() -> None:
            _close_sentence_skill_store()
            if not _still():
                return
            self.root.after(
                50, lambda c=code, g=generation: self._resume_study_after_sentence(c, g)
            )

        def _on_standalone_done() -> None:
            _close_sentence_skill_store()
            if _still():
                self._refresh_status()

        def _on_standalone_leave() -> None:
            _close_sentence_skill_store()

        def build(window):
            window.bind("<Destroy>", self._on_sentence_destroy, add="+")
            SentencePracticeApp(
                window,
                session,
                identity=identity,
                account_generation_reader=lambda: int(
                    getattr(self, "_account_generation", 0) or 0
                ),
                grade_service=grade_service,
                on_completed=_on_sentence_done if after_vocab else _on_standalone_done,
                on_leave=_on_sentence_leave if after_vocab else _on_standalone_leave,
                locked=False,
            )

        def failed(error):
            _close_sentence_skill_store()
            self._report_activity_launch_error("Sentence Practice", error)
            self._resume_after_activity()
            if after_vocab:
                self._resume_study_after_sentence(code, generation)

        self.sentence_window = ui_common.launch_toplevel_app(
            self.root, build, on_error=failed
        )
        if self.sentence_window is not None:
            self._sentence_binding_language = code
            self._sentence_after_vocab = None
        elif after_vocab:
            self._resume_study_after_sentence(code, generation)

    def _resume_study_after_sentence(self, code: str, generation: int) -> None:
        """Resume Reading/Listening / finish exactly once after optional sentence."""
        if self._sentence_resume_done:
            return
        if int(getattr(self, "_account_generation", 0) or 0) != int(generation):
            return
        if str(config.active_code() or "").strip().lower() != str(code).strip().lower():
            return
        pending = self._resume_after_sentence
        if pending is None:
            return
        pending_code, pending_gen = pending
        if str(pending_code) != str(code) or int(pending_gen) != int(generation):
            return
        self._sentence_resume_done = True
        self._resume_after_sentence = None
        self._sentence_after_vocab = None
        session = self._session_for(code)
        nxt = session.next_activity()
        if nxt is not None and nxt.kind == KIND_READING:
            self.root.after(
                100, lambda g=generation, c=code: self._open_one_reading(c, account_generation=g)
            )
            return
        if nxt is not None and nxt.kind == KIND_LISTENING:
            self.root.after(
                100, lambda g=generation, c=code: self._open_one_listening(c, account_generation=g)
            )
            return
        self.root.after(100, lambda g=generation: self._finish_if_all_done_for(g))

    def _invalidate_sentence_transitions(self) -> None:
        """Drop deferred Reading/Listening and pending sentence open callbacks."""
        self._sentence_after_vocab = None
        self._resume_after_sentence = None
        self._sentence_resume_done = True

    def _on_sentence_destroy(self, event):
        if event.widget is not self.sentence_window:
            return
        store = getattr(self, "_active_sentence_skill_store", None)
        self._active_sentence_skill_store = None
        if store is not None:
            try:
                store.close()
            except Exception:
                pass
        code = str(getattr(self, "_sentence_binding_language", "") or "")
        generation = int(getattr(self, "_account_generation", 0) or 0)
        resume = self._resume_after_sentence
        self.sentence_window = None
        self._sentence_binding_language = None
        self.root.after(50, self._show_menu)
        self.root.after(50, self._refresh_status)
        if resume is not None and not self._sentence_resume_done:
            c, g = resume
            if int(g) != int(generation):
                self._invalidate_sentence_transitions()
                return
            if c == code or not code:
                self.root.after(
                    80, lambda cc=c, gg=g: self._resume_study_after_sentence(cc, gg)
                )

    def open_reading_section(self, code=None):
        if not config.activity_enabled("reading"):
            return
        if code is not None:
            self._activate(code)
        else:
            code = config.active_code()
            self._activate(code)
        session = self._session_for(code)
        if not session.has_activity(KIND_READING):
            return
        if self.reading_window is not None and self.reading_window.winfo_exists():
            self.reading_window.lift()
            return

        self._suspend_for_activity()
        started = False

        def build(window):
            nonlocal started
            window.bind("<Destroy>", self._on_child_destroy, add="+")
            if not session.is_resolved(KIND_READING):
                session.start(KIND_READING)
                started = True
            # Reading is optional in StudySession — unresolved ≠ required.
            ReadingApp(
                window,
                store=self.store,
                progress=self.progress,
                on_completed=self._on_reading_completed,
                on_request_switch=self._switch_to_vocab,
                on_emergency=self._force_emergency_terminate,
                on_failed=self._mark_reading_unavailable,
                on_skip=self._skip_reading,
                required=False,
                locked=True,
                account_generation_reader=lambda: int(
                    getattr(self, "_account_generation", 0) or 0
                ),
            )

        def failed(error):
            self._report_activity_launch_error("Reading", error)
            if started or session.has_activity(KIND_READING):
                try:
                    session.mark_unavailable(KIND_READING)
                except Exception:
                    pass
            self.reading_unavailable = True
            self._resume_after_activity()
            self._refresh_status()
            self.root.after(200, self._finish_if_all_done)

        self.reading_window = ui_common.launch_toplevel_app(
            self.root, build, on_error=failed
        )

    def open_listening_section(self, code=None):
        if not config.activity_enabled("listening"):
            return
        if code is not None:
            self._activate(code)
        else:
            code = config.active_code()
            self._activate(code)
        session = self._session_for(code)
        if not session.has_activity(KIND_LISTENING):
            return
        if self.listening_window is not None and self.listening_window.winfo_exists():
            self.listening_window.lift()
            return

        # First Listening open: resolve/discover off the Tk thread.
        if not self._listening_provider_resolved:
            self._begin_listening_provider_resolve(code)
            return

        self._open_listening_with_resolved_provider(code)

    def _blocking_resolve_listening_provider(self):
        """Resolve + voice discovery. Call only from a background worker."""
        provider = resolve_listening_audio_provider()
        if provider is None:
            return None
        if not provider.is_available():
            return None
        return provider

    def _show_listening_check_status(self):
        try:
            self.listening_check_label.configure(
                text=config.ui(
                    "Đang chuẩn bị giọng đọc…",
                    "Getting the voice ready…",
                )
            )
            self.listening_check_label.pack(anchor="w", before=self.lang_list)
        except (tk.TclError, AttributeError):
            pass

    def _clear_listening_check_status(self):
        try:
            self.listening_check_label.configure(text="")
            self.listening_check_label.pack_forget()
        except (tk.TclError, AttributeError):
            pass

    def _begin_listening_provider_resolve(self, code: str):
        """Kick off one background discovery; keep StudyMaster responsive.

        Multiple clicks while discovery is in flight update
        ``_listening_resolve_code`` (latest-request-wins) but do not start a
        second PowerShell discovery. Auto-open after completion is gated by
        ``_should_auto_open_listening``.
        """
        self._listening_resolve_code = code
        self._show_listening_check_status()
        if self._listening_provider_resolving:
            return
        self._listening_provider_resolving = True

        def work():
            return self._blocking_resolve_listening_provider()

        def on_success(provider):
            self._finish_listening_provider_resolve(provider)

        def on_error(_error):
            self._finish_listening_provider_resolve(None)

        ui_common.run_async(self.root, work, on_success, on_error)

    def _finish_listening_provider_resolve(self, provider):
        """Cache discovery result; auto-open only if still safe/current."""
        self._listening_audio_provider = provider
        self._listening_provider_resolved = True
        self._listening_provider_resolving = False
        self._clear_listening_check_status()
        pending = self._listening_resolve_code
        self._listening_resolve_code = None
        if not config.activity_enabled("listening"):
            return
        if not self._should_auto_open_listening(pending):
            return
        self._open_listening_with_resolved_provider(pending)

    def _should_auto_open_listening(self, code: str) -> bool:
        """Whether async discovery may auto-open Listening for ``code``.

        Suppresses stale opens when another study child is already active or
        the learner has navigated away from the pending language. Provider
        cache remains valid either way.
        """
        if not code:
            return False
        if self._child_open():
            return False
        try:
            if config.active_code() != code:
                return False
        except Exception:
            return False
        return True

    def _open_listening_with_resolved_provider(self, code: str):
        """Open Listening using the cached provider (or mark unavailable)."""
        session = self._session_for(code)
        if not session.has_activity(KIND_LISTENING):
            return
        if self.listening_window is not None and self.listening_window.winfo_exists():
            self.listening_window.lift()
            return

        provider = self._listening_audio_provider
        # Provider / per-language voice support → unavailable (never trap lock).
        if provider is None or not provider.is_available():
            try:
                session.mark_unavailable(KIND_LISTENING)
            except Exception:
                pass
            self.listening_unavailable = True
            self._refresh_status()
            self.guard.show_info(
                config.ui("Nghe", "Listening"),
                config.ui(
                    "Máy này chưa có giọng đọc nên chưa nghe được. "
                    "Bạn vẫn có thể kết thúc phiên học.",
                    "This PC has no voice installed, so listening is not available. "
                    "You can still finish the study session.",
                ),
            )
            self.root.after(200, self._finish_if_all_done)
            return
        if not provider.supports(code):
            try:
                session.mark_unavailable(KIND_LISTENING)
            except Exception:
                pass
            self.listening_unavailable = True
            self._refresh_status()
            missing = getattr(provider, "missing_voice_message", None)
            detail = (
                missing(code)
                if callable(missing)
                else config.ui(
                    f"Máy này chưa có giọng đọc {config.language_name(code)}.",
                    f"No Windows text-to-speech voice is installed for "
                    f"{config.language_name(code)}.",
                )
            )
            self.guard.show_info(
                config.ui("Nghe", "Listening"),
                detail
                + "\n\n"
                + config.ui(
                    "Bạn vẫn có thể kết thúc phiên học.",
                    "You can still finish the study session.",
                ),
            )
            self.root.after(200, self._finish_if_all_done)
            return

        self._suspend_for_activity()
        started = False

        def build(window):
            nonlocal started
            window.bind("<Destroy>", self._on_child_destroy, add="+")
            if not session.is_resolved(KIND_LISTENING):
                session.start(KIND_LISTENING)
                started = True
            # Bind callbacks to this window's language — not mutable active_code().
            ListeningApp(
                window,
                language_code=code,
                audio_provider=provider,
                vocab_store=self.store,
                on_completed=lambda c=code: self._on_listening_completed(c),
                on_failed=lambda c=code: self._mark_listening_unavailable(c),
                on_skip=lambda c=code: self._skip_listening(c),
                on_emergency=self._force_emergency_terminate,
                required=False,
                locked=True,
            )

        def failed(error):
            self._report_activity_launch_error("Listening", error)
            if started or session.has_activity(KIND_LISTENING):
                try:
                    session.mark_unavailable(KIND_LISTENING)
                except Exception:
                    pass
            self.listening_unavailable = True
            self._resume_after_activity()
            self._refresh_status()
            self.root.after(200, self._finish_if_all_done)

        self.listening_window = ui_common.launch_toplevel_app(
            self.root, build, on_error=failed
        )

    def _report_activity_launch_error(self, label: str, error: BaseException):
        """Log full traceback for developers; show a safe message to the learner."""
        traceback.print_exc()
        detail = f"{type(error).__name__}: {error}"
        print(f"[StudyMaster] {label} launch failed: {detail}", flush=True)
        try:
            self.guard.show_error(
                config.ui(f"Không mở được {label}", f"Could not open {label}"),
                config.ui(
                    f"Có lỗi khi mở {label}.\n\n{detail}\n\n"
                    "Bạn có thể bỏ qua phần này và học tiếp.",
                    f"Failed to open {label}.\n\n{detail}\n\n"
                    "Optional activities can be skipped so you can still finish.",
                ),
            )
        except Exception:
            pass

    def _suspend_for_activity(self):
        """Pause parent enforcement; keep StudyMaster mapped and fullscreen stable."""
        if self._menu_hidden:
            return
        self._menu_hidden = True
        # Child activity owns its own ScreenGuard. Do not zoom/unfullscreen parent.
        self.guard.pause_enforcement()

    def _child_open(self) -> bool:
        for window in (
            self.vocab_window,
            self.reading_window,
            self.listening_window,
            self.sentence_window,
        ):
            try:
                if window is not None and window.winfo_exists():
                    return True
            except tk.TclError:
                continue
        return False

    def _resume_after_activity(self):
        """Resume parent guard after a failed launch or when no child remains."""
        if getattr(self, "_force_exit", False):
            return
        if self._child_open() or not self._menu_hidden:
            return
        self._menu_hidden = False
        self.guard.resume_enforcement()

    def _show_menu(self):
        self._resume_after_activity()

    def _on_child_destroy(self, event):
        if event.widget not in (
            self.vocab_window,
            self.reading_window,
            self.listening_window,
        ):
            return
        if event.widget is self.vocab_window:
            self.vocab_window = None
            self._vocab_binding_language = None
        elif event.widget is self.reading_window:
            self.reading_window = None
        elif event.widget is self.listening_window:
            self.listening_window = None
        if getattr(self, "_force_exit", False):
            return
        self.root.after(50, self._show_menu)
        self.root.after(50, self._refresh_status)

    def _close_window(self, window):
        if window is not None and window.winfo_exists():
            window.destroy()

    def _switch_to_reading(self):
        self._close_window(self.vocab_window)
        self.open_reading_section()

    def _switch_to_vocab(self):
        self._close_window(self.reading_window)
        from adaptive_study import adaptive_vocab_allowed

        if adaptive_vocab_allowed(self.guard):
            self.open_adaptive_vocab_section()
        else:
            self.open_vocab_section()

    # ============================================================
    # Hoàn thành
    # ============================================================

    def _on_vocab_completed(self):
        """Legacy entrypoint — capture generation/language at call time."""
        self._deliver_vocab_completed(
            int(getattr(self, "_account_generation", 0) or 0),
            str(config.active_code() or "").strip().lower(),
        )

    def _deliver_vocab_completed(self, generation: int, code: str):
        """Complete vocabulary only when the binding that finished is still current."""
        if int(getattr(self, "_account_generation", 0) or 0) != int(generation):
            return
        code = str(code or "").strip().lower()
        if str(config.active_code() or "").strip().lower() != code:
            return
        session = self._session_for(code)
        session.complete(KIND_VOCABULARY)
        self._refresh_status()
        # Optional sentence after vocab owns the next transition; do not open
        # Reading/Listening in parallel with a competing delayed window.
        pending = getattr(self, "_sentence_after_vocab", None)
        if pending is not None:
            pending_code, pending_gen = pending
            if (
                str(pending_code).strip().lower() == code
                and int(pending_gen) == int(generation)
            ):
                self._resume_after_sentence = (code, int(generation))
                self._sentence_resume_done = False
                return
        nxt = session.next_activity()
        if nxt is not None and nxt.kind == KIND_READING:
            self.root.after(
                200, lambda g=generation, c=code: self._open_one_reading(c, account_generation=g)
            )
            return
        if nxt is not None and nxt.kind == KIND_LISTENING:
            self.root.after(
                200, lambda g=generation, c=code: self._open_one_listening(c, account_generation=g)
            )
            return
        self.root.after(
            200, lambda g=generation: self._finish_if_all_done_for(g)
        )

    def _open_one_reading(self, code: str, *, account_generation: int = None):
        if account_generation is not None and int(
            getattr(self, "_account_generation", 0) or 0
        ) != int(account_generation):
            return
        if self._child_open():
            return
        session = self._session_for(code)
        if session.is_resolved(KIND_READING):
            self._advance_after_reading(code, account_generation=account_generation)
            return
        if not session.has_activity(KIND_READING):
            self._advance_after_reading(code, account_generation=account_generation)
            return
        self.open_reading_section(code)

    def _open_one_listening(self, code: str, *, account_generation: int = None):
        if account_generation is not None and int(
            getattr(self, "_account_generation", 0) or 0
        ) != int(account_generation):
            return
        if self._child_open():
            return
        session = self._session_for(code)
        if session.is_resolved(KIND_LISTENING) or not session.has_activity(KIND_LISTENING):
            self._finish_if_all_done_for(account_generation)
            return
        self.open_listening_section(code)

    def _advance_after_reading(self, code: str, *, account_generation: int = None):
        if account_generation is not None and int(
            getattr(self, "_account_generation", 0) or 0
        ) != int(account_generation):
            return
        session = self._session_for(code)
        nxt = session.next_activity()
        if nxt is not None and nxt.kind == KIND_LISTENING:
            self.root.after(
                200,
                lambda g=account_generation, c=code: self._open_one_listening(
                    c, account_generation=g
                ),
            )
            return
        self.root.after(200, lambda g=account_generation: self._finish_if_all_done_for(g))

    def _finish_if_all_done_for(self, account_generation: int = None):
        if account_generation is not None and int(
            getattr(self, "_account_generation", 0) or 0
        ) != int(account_generation):
            return
        self._finish_if_all_done()

    def _mark_reading_unavailable(self):
        """Mark Reading unavailable for the active study language only."""
        code = config.active_code()
        session = self._session_for(code)
        if session.has_activity(KIND_READING):
            try:
                session.mark_unavailable(KIND_READING)
            except Exception:
                pass
        self.reading_unavailable = True
        self._refresh_status()
        self._advance_after_reading(code)

    def _skip_reading(self):
        """Skip Reading for the active study language only."""
        code = config.active_code()
        session = self._session_for(code)
        if session.has_activity(KIND_READING) and not session.is_resolved(KIND_READING):
            try:
                session.skip(KIND_READING)
            except Exception:
                try:
                    session.mark_unavailable(KIND_READING)
                except Exception:
                    pass
        self.reading_unavailable = False
        self._close_window(self.reading_window)
        self._refresh_status()
        self._advance_after_reading(code)

    def _on_reading_completed(self):
        code = config.active_code()
        session = self._session_for(code)
        if session.has_activity(KIND_READING):
            session.complete(KIND_READING)
        self.reading_unavailable = False
        self._refresh_status()
        self._advance_after_reading(code)

    def _on_listening_completed(self, code: str):
        """Complete Listening for the language that owns the window."""
        session = self._session_for(code)
        if session.has_activity(KIND_LISTENING):
            session.complete(KIND_LISTENING)
        self.listening_unavailable = False
        self._refresh_status()
        self.root.after(200, self._finish_if_all_done)

    def _mark_listening_unavailable(self, code: str):
        """Mark Listening unavailable for the language that owns the window."""
        session = self._session_for(code)
        if session.has_activity(KIND_LISTENING):
            try:
                session.mark_unavailable(KIND_LISTENING)
            except Exception:
                pass
        self.listening_unavailable = True
        self._refresh_status()
        if self._all_done():
            self.root.after(200, self._finish_if_all_done)

    def _skip_listening(self, code: str):
        """Skip Listening for the language that owns the window (like Reading)."""
        session = self._session_for(code)
        if session.has_activity(KIND_LISTENING) and not session.is_resolved(
            KIND_LISTENING
        ):
            try:
                session.skip(KIND_LISTENING)
            except Exception:
                try:
                    session.mark_unavailable(KIND_LISTENING)
                except Exception:
                    pass
        self.listening_unavailable = False
        self._close_window(self.listening_window)
        self._refresh_status()
        self.root.after(200, self._finish_if_all_done)

    def _finish_if_all_done(self):
        if self._child_open() or not self._all_done():
            return

        if self._menu_hidden and not self._child_open():
            self._show_menu()

        names = ", ".join(config.language_name(code) for code in config.study_codes())
        lines = []
        for code in config.study_codes():
            session = self._session_for(code)
            parts = []
            if session.has_activity(KIND_VOCABULARY):
                parts.append(config.ui("Từ vựng ✓", "Vocabulary ✓"))
            if session.has_activity(KIND_READING):
                st = session.status(KIND_READING)
                if st == "completed":
                    parts.append(config.ui("Đọc ✓", "Reading ✓"))
                elif st == "skipped":
                    parts.append(config.ui("Đọc: bỏ qua", "Reading: skipped"))
                elif st == STATUS_UNAVAILABLE:
                    parts.append(config.ui("Đọc: chưa mở được", "Reading: unavailable"))
            if session.has_activity(KIND_LISTENING):
                st = session.status(KIND_LISTENING)
                if st == "completed":
                    parts.append(config.ui("Nghe ✓", "Listening ✓"))
                elif st == "skipped":
                    parts.append(config.ui("Nghe: bỏ qua", "Listening: skipped"))
                elif st == STATUS_UNAVAILABLE:
                    parts.append(
                        config.ui("Nghe: chưa mở được", "Listening: unavailable")
                    )
            if parts:
                lines.append(f"{config.language_name(code)} — " + ", ".join(parts))
        detail = "\n".join(lines) if lines else names
        self.guard.show_info(
            config.ui("Xong rồi!", "All done!"),
            config.ui(
                f"Đã học hôm nay:\n{detail}\n\n"
                "Hẹn gặp bạn ở lần học sau.",
                f"Today's study:\n{detail}\n\n"
                "See you next time.",
            ),
        )
        self.quit_all()

    # ============================================================
    # Thoát
    # ============================================================

    def _on_close_root(self):
        if self.guard.allows_unlocked_leave():
            self._leave_unlocked()
            return
        if self._all_done():
            self.quit_all()
            return
        lines = []
        for code in config.study_codes():
            missing = self._language_pending(code)
            if missing:
                names = {"từ vựng": config.ui("từ vựng", "vocabulary")}
                for activity in config.OPTIONAL_ACTIVITIES:
                    names[activity["id"]] = config.ui(activity["vi"].lower(), activity["en"].lower())
                shown = ", ".join(names.get(item, item) for item in missing)
                lines.append(f"• {config.language_name(code)}: {shown}")
        with self.guard.suspended():
            messagebox.showwarning(
                config.ui("Chưa hoàn thành", "Not finished"),
                config.ui(
                    "Bạn còn các phần này:\n\n",
                    "You still have:\n\n",
                )
                + "\n".join(lines)
                + config.ui(
                    "\n\nNếu app bị lỗi, hãy dùng nút “Thoát khẩn cấp”.",
                    "\n\nIf the app is stuck, use Emergency exit.",
                ),
                parent=self.root,
            )

    def _leave_unlocked(self):
        """Return home or exit without marking an unfinished session complete."""
        self.quit_all()

    def emergency_exit_all(self):
        if not self.guard.confirm_emergency_exit():
            return
        self._force_emergency_terminate()

    def _force_emergency_terminate(self):
        """Terminate immediately after an authorized emergency exit confirmation.

        Persistence is best-effort: a failure in progress.save() is logged
        honestly as unsaved and never blocks releasing ScreenGuard or exiting.
        Never marks unfinished activities complete.
        """
        self._force_exit = True
        try:
            self.progress.save()
        except Exception as error:
            print(
                f"[StudyMaster] Emergency exit: progress.save() failed (unsaved): "
                f"{type(error).__name__}: {error}",
                flush=True,
            )
        self._teardown_windows_and_exit(force_destroy=True)

    def _teardown_windows_and_exit(self, *, force_destroy: bool):
        # Invalidate deferred sentence → Reading/Listening before closing children.
        self._invalidate_sentence_transitions()
        for attr in ("_dict_check_job", "_preferred_adaptive_job", "_sync_refresh_job"):
            job = getattr(self, attr, None)
            setattr(self, attr, None)
            if job is not None:
                try:
                    self.root.after_cancel(job)
                except (tk.TclError, ValueError):
                    pass
        for window in (
            self.vocab_window,
            self.reading_window,
            self.listening_window,
            self.sentence_window,
        ):
            try:
                self._close_window(window)
            except Exception:
                pass
        self.vocab_window = None
        self.reading_window = None
        self.listening_window = None
        self.sentence_window = None
        self._vocab_binding_language = None
        self._sentence_binding_language = None
        # FreeHome dashboard: return and refresh plan. Lock/boot or emergency: exit app.
        if callable(self.on_finished) and not force_destroy and not self._force_exit:
            try:
                self.guard.enabled = False
            except Exception:
                pass
            try:
                ui_common.reset_window(self.root)
            except tk.TclError:
                pass
            self.on_finished()
            self.root.after(800, self._offer_waiting_update)
            return
        try:
            self.guard.enabled = False
            if hasattr(self.guard, "_cancel_refocus"):
                self.guard._cancel_refocus()
        except Exception:
            pass
        try:
            self.root.attributes("-fullscreen", False)
            self.root.attributes("-topmost", False)
        except Exception:
            pass
        # The lock is off. An emergency exit closes at once, without any question.
        if force_destroy:
            self._destroy_root()
        elif not self._offer_waiting_update(self._leave_root):
            self._leave_root()

    def _leave_root(self):
        """The study is done. The app ends, or waits behind Home for the fox."""
        if not fox_companion.needs_home_after_study(self.root):
            self._destroy_root()
            return
        from home_app import FreeHome

        self.root.withdraw()
        FreeHome(self.root)
        if not fox_companion.ask_after_study(self.root):
            fox_companion.close_window(self.root)

    def _destroy_root(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def _offer_waiting_update(self, on_closed=None) -> bool:
        """Offer an update that was held back during the locked session."""
        try:
            import updater

            if on_closed is not None:
                self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)
            return updater.offer_deferred(self.root, on_closed)
        except Exception:
            traceback.print_exc()
            return False

    def quit_all(self):
        if getattr(self, "_force_exit", False):
            self._force_emergency_terminate()
            return
        self.progress.save()
        self._teardown_windows_and_exit(force_destroy=False)


def run_diagnostics():
    """`python main.py --check` — xem môi trường đã sẵn sàng chưa, không mở cửa sổ."""
    import importlib
    import os
    import sys

    lines: list[str] = []

    def out(message: str = "") -> None:
        print(message)
        lines.append(message)

    out(f"{config.APP_NAME} — kiểm tra môi trường\n")
    out(f"Python  : {sys.version.split()[0]}")
    out(f"Đường dẫn: {sys.executable}")
    out(f"Dữ liệu : {config.data_dir()}")
    out(f"Bản đóng gói: {'có' if config.is_frozen() else 'không'}\n")

    for module, needed_for in (
        ("tkinter", "giao diện"),
        ("dotenv", "đọc file .env"),
        ("openai", "chấm câu và viết bài đọc"),
        ("PyPDF2", "đọc bài tự soạn dạng PDF"),
    ):
        try:
            importlib.import_module(module)
            out(f"  [ok] {module}")
        except ImportError:
            out(f"  [thiếu] {module} — cần cho {needed_for}")

    bundle = open_study_data()
    store = bundle.vocab
    summary = bundle.progress.summary()
    out(f"\nTừ vựng : {store.count()} từ trong vocab.json")
    duplicates = store.find_duplicates()
    if duplicates:
        out(f"  Trùng lặp: {', '.join(duplicates[:5])}")
    if config.ai_is_configured():
        key_status = "đã cấu hình"
    elif config.OPENAI_API_KEY:
        key_status = "đang là giá trị mẫu, hãy điền key thật vào .env"
    else:
        key_status = "chưa có — xem .env.example"
    out(f"API key : {key_status}")
    out(f"Model   : {config.OPENAI_MODEL}")
    out(
        f"Mục tiêu: {config.QUIZ_TARGET_CORRECT} câu đúng mỗi lần mở máy, "
        f"bài đọc trình độ {config.READING_LEVEL}"
    )
    out("Gốc    : " + config.native_label())
    out("Học    : " + ", ".join(languages.resolve_language(code).label for code in config.study_codes()))
    out(f"Hôm nay : đã ôn {summary['asked_today']} từ, "
          f"bài đọc {'xong' if summary['reading_done'] else 'chưa xong'}")

    # Phase 17B: Listening / Windows local TTS capability (no console flash).
    out("\nListening TTS:")
    try:
        from listening import resolve_listening_audio_provider

        provider = resolve_listening_audio_provider()
        if provider is None or not provider.is_available():
            out("  provider: unavailable")
        else:
            out(f"  provider: {type(provider).__name__}")
            for lang in languages.SUPPORTED_LANGUAGES:
                if provider.supports(lang.code):
                    out(f"  {lang.code} ({lang.label}): available")
                else:
                    out(f"  {lang.code} ({lang.label}): missing voice")
            # Optional audible self-test for frozen/source packaging QA.
            if os.environ.get("STUDYGUARD_TTS_SELFTEST", "").strip() == "1":
                speak_code = next(
                    (lang.code for lang in languages.SUPPORTED_LANGUAGES if provider.supports(lang.code)),
                    None,
                )
                if speak_code is None:
                    out("  selftest: skipped (no supported voice)")
                else:
                    provider.play(
                        "StudyGuard listening self test.",
                        speak_code,
                    )
                    out(f"  selftest: played ({speak_code})")
    except Exception as error:
        out(f"  provider error: {type(error).__name__}")

    # Windowed frozen exe has no console; persist output for packaging QA.
    try:
        report = os.path.join(config.data_dir(), "diagnostics_last.txt")
        with open(report, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        out(f"\nĐã ghi: {report}")
    except Exception:
        pass
    try:
        evidence = write_diagnostics_success_evidence(lines=lines)
        out(f"Diagnostics evidence: {evidence}")
    except Exception as error:
        out(f"Diagnostics evidence write failed: {type(error).__name__}")
        raise SystemExit(3) from error


def _stop_before_startup(message: str) -> None:
    """Show refusal UI and exit nonzero for --check diagnostics.

    Diagnostic write failure must not convert refusal into success. Never
    creates learner-data roots for refusal evidence.
    """
    import sys

    try:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(brand.NAME, message)
        root.destroy()
    except Exception:
        pass
    try:
        write_diagnostics_failure_evidence(reason=message)
    except Exception:
        pass
    if "--check" in sys.argv:
        raise SystemExit(2)
    return


def main():
    import sys

    from learning_runtime import (
        isolated_rc_isolation_error,
        is_isolated_rc,
        network_refused_for_20d3_trial,
        production_rc_isolation_error,
        screen_lock_activation_allowed,
        startup_activation_refusal,
        trial_guest_boundary_active,
    )
    from local_candidate import candidate_isolation_error, is_local_candidate

    # Fail closed before install.prepare / settings / stores / network.
    problem = config.data_root_error()
    if problem:
        if is_local_candidate():
            label = "Local candidate stopped before opening data.\n"
        elif is_isolated_rc():
            label = "Isolated RC stopped before opening data.\n"
        elif network_refused_for_20d3_trial():
            label = "20d3 network-refused RC stopped before opening data.\n"
        else:
            label = "RC smoke stopped before opening data.\n"
        _stop_before_startup(label + problem)
        return

    candidate_problem = candidate_isolation_error()
    if candidate_problem:
        _stop_before_startup(
            "Local candidate stopped before opening data.\n" + candidate_problem
        )
        return

    isolated_problem = isolated_rc_isolation_error()
    if isolated_problem:
        _stop_before_startup(
            "Isolated RC stopped before opening data.\n" + isolated_problem
        )
        return

    # Unified RC / conflicting-claim refusal (same decision as runtime classifier).
    startup_problem = startup_activation_refusal() or production_rc_isolation_error()
    if startup_problem:
        _stop_before_startup(
            "Production RC stopped before opening data.\n" + startup_problem
        )
        return
    if "--check" in sys.argv:
        run_diagnostics()
        return

    instance = single_instance.current()
    if instance is not None and instance.problem:
        if not _resolve_blocked_start(instance):
            return
        config.reload()  # the copy that just closed may have changed the settings

    try:
        stay = install.prepare()
    except Exception as error:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(brand.NAME, f"Không cài được ứng dụng:\n{error}")
        root.destroy()
        return
    if not stay:
        return

    # Single policy: local-candidate / isolated 20d2 / network-refused 20d3.
    # Production-connected RC is NOT a guest trial (account/sync may run later).
    guest_trial = trial_guest_boundary_active()
    allow_lock = screen_lock_activation_allowed()
    if config.is_frozen() and config.account_token() and not guest_trial:
        import account_client
        account_client.session_still_valid()

    # Before the first background thread: see tk_lifetime.
    with tk_lifetime.window_collection() as collector:
        root = tk.Tk()
        collector.attach(root)
        if instance is not None:
            instance.serve(
                root,
                show=lambda: _bring_forward(root),
                lock=lambda: _lock_for_new_start(root, allow_lock=allow_lock),
                close=lambda: _close_for_new_start(root),
            )
        try:
            _run_window(root, guest_trial=guest_trial, allow_lock=allow_lock)
        except tk.TclError:
            if not _closed_for_new_start:
                raise  # otherwise a later start closed the window during sign-in or setup
        finally:
            _stop_account_sync()


def _resolve_blocked_start(instance) -> bool:
    import emergency_credential
    import start_blocked_app
    from learning_runtime import screen_lock_activation_allowed

    lock = (
        config.LOCK_SCREEN
        and screen_lock_activation_allowed()
        and emergency_credential.screen_lock_enabled()
    )
    if lock and instance.problem == single_instance.OTHER_SESSION:
        instance.ask_to_close()
        if instance.owner:
            return True
    return start_blocked_app.resolve(instance, lock=lock)


def _bring_forward(root: tk.Tk) -> bool:
    """The learner opened the app again: show the window that is already there."""
    import updater

    if updater.session_locked(root):
        root._screen_guard.force_focus()
        return True
    fox_companion.show_hidden(root)
    if root.state() == "iconic":
        root.deiconify()
    children = [child for child in root.winfo_children() if isinstance(child, tk.Toplevel)]
    for window in [root, *children]:
        # The fox has no frame and never takes the keyboard.
        if window.winfo_viewable() and not window.overrideredirect():
            window.lift()
            window.focus_force()
    return True


def _native_dialog_open(root: tk.Tk) -> bool:
    """A Windows message box disables its parent window, and a page behind it stays dead."""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    enabled = ctypes.windll.user32.IsWindowEnabled
    enabled.argtypes = [wintypes.HWND]
    windows = [root] + [c for c in root.winfo_children() if isinstance(c, tk.Toplevel)]
    return any(not enabled(int(window.wm_frame(), 16)) for window in windows)


# A ``--lock`` start came during language setup. The setup goes on, then the app locks.
_lock_after_setup = False


def _lock_eligible(*, allow_lock: bool) -> bool:
    import emergency_credential

    return (
        allow_lock
        and config.LOCK_SCREEN
        and config.screen_lock_on()
        and emergency_credential.lock_allowed()
    )


def _lock_for_new_start(root: tk.Tk, *, allow_lock: bool) -> bool:
    """A ``--lock`` start came while the app was open. False: closing, so that it can lock."""
    global _lock_after_setup
    import updater

    home = getattr(root, "_free_home", None)
    if home is None and getattr(root, "_study_master", None) is None:
        _lock_after_setup = True  # checked again when the setup is done
    if updater.session_locked(root):
        return _bring_forward(root)
    if not _lock_eligible(allow_lock=allow_lock):
        return _bring_forward(root)  # that start would not have been locked either
    try:
        if home is not None and root.grab_current() is None and not _native_dialog_open(root):
            fox_companion.show_hidden(root)
            home.start_locked_study()
            if updater.session_locked(root):
                return True
    except Exception:
        traceback.print_exc()
    _close_window_for_new_start(root)
    return False


def _close_for_new_start(root: tk.Tk) -> bool:
    """A ``--lock`` start in another Windows session needs the data. A locked page stays."""
    import updater

    if updater.session_locked(root):
        return True
    _close_window_for_new_start(root)
    return False


_closed_for_new_start = False


def _close_window_for_new_start(root: tk.Tk) -> None:
    global _closed_for_new_start
    _closed_for_new_start = True
    study = getattr(root, "_study_master", None)
    if study is not None and getattr(root, "_free_home", None) is None:
        study._force_emergency_terminate()  # saves the progress, then closes everything
        return
    root.destroy()


def _stop_account_sync():
    try:
        from account_sync_engine import stop_active

        stop_active()
    except Exception:
        traceback.print_exc()


def _run_window(root: tk.Tk, *, guest_trial: bool, allow_lock: bool):
    from home_app import FreeHome

    if config.is_frozen() and not config.is_ready():
        # Guest trials: synthetic data — skip mandatory account setup/login.
        if not guest_trial:
            if not setup_wizard.run(root):
                root.destroy()
                return

    if not config.language_setup_done():
        if not language_setup.run(root):
            root.destroy()
            return

    # Screen lock choice and the emergency code it needs — never on RC/trial.
    if config.is_frozen() and allow_lock:
        import emergency_enroll

        emergency_enroll.offer_at_start(root)

    # Account learning sync worker (ADR-022). Guest trials never start it.
    if not guest_trial:
        try:
            import atexit

            from account_sync_bootstrap import maybe_start_account_sync
            from account_sync_engine import stop_active

            maybe_start_account_sync()
            atexit.register(stop_active)
        except Exception:
            pass
        import sync_notice

        sync_notice.show_at_start(root)

    import emergency_credential

    locked = emergency_credential.screen_lock_enabled() and allow_lock
    if _lock_after_setup and _lock_eligible(allow_lock=allow_lock):
        locked = True
    if locked:
        StudyMasterApp(root)
    else:
        FreeHome(root)
    fox_companion.start(root, lambda: _close_window_for_new_start(root))
    if config.is_frozen():
        import updater

        # RC smoke / local candidate never schedule the production auto-updater.
        if updater.updates_allowed():
            # Chờ desktop ổn định rồi mới hỏi cập nhật — tránh tranh focus lúc login.
            delay = 3500 if locked else 800
            root.after(delay, lambda: updater.prompt_if_needed(root))
    root.mainloop()


if __name__ == "__main__":
    main()
