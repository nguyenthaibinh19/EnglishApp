"""What an account syncs is shown before anything is sent, and only that is sent.

Invented accounts, a server on this computer and one data folder per simulated PC.
"""

from __future__ import annotations

import json
import re
import time
import tkinter as tk
import unicodedata

import pytest

import account_client
import account_panel
import account_session
import account_store
import account_sync_engine
import config
import setup_wizard
import sync_http
import sync_notice
import ui_common
import updater
from attempt_history import LearningAttempt
from account_local_store import AccountLocalStore
from account_sync_bootstrap import maybe_start_account_sync
from account_sync_client import AccountSyncClient, SyncOfflineError
from legacy_attempt_import import import_attempt_bytes
from mistake_book import load_mistake_summaries
from study_data import open_study_data
from test_account_ux_two_device import sync_lab  # noqa: F401 - fixture
from vocab_identity import new_vocab_id


# Accents, a combining accent, inner double spaces, a tab, case, punctuation and emoji.
ANSWERS = [
    "één  fiets",
    unicodedata.normalize("NFD", "één café"),
    "xe đạp\tcũ",
    "De FIETS?!",
    "naïve – «œuvre» 🙂",
]


class Lab:
    """Two PCs, two accounts, and every sync request that leaves a PC."""

    def __init__(self, info, monkeypatch):
        self.info, self.monkeypatch = info, monkeypatch
        self.tokens = {}
        self.sent = []  # (token, path, payload)
        self.offline = False
        self.on_send = None
        real_post = AccountSyncClient._post

        def post(client, path, payload):
            self.sent.append((client.token, path, json.loads(json.dumps(payload))))
            if self.on_send is not None:
                self.on_send(path)
            if self.offline:
                raise SyncOfflineError("offline")
            return real_post(client, path, payload)

        monkeypatch.setattr(AccountSyncClient, "_post", post)
        monkeypatch.setenv("ACCOUNT_SERVER_URL", info["base"])
        monkeypatch.setattr(config, "ACCOUNT_TOKEN", "")  # restored for the next test file

    def use_pc(self, number: int) -> None:
        account_sync_engine.stop_active()
        self.folder = self.info[f"device{number}"]
        self.monkeypatch.setenv("LG_DATA_DIR", self.folder)
        config.reload()

    def sign_in(self, name: str, *, read: bool = True) -> int:
        user_id = self.info[f"{name}_id"]
        token = account_store.login(name, f"{name}pass")
        self.tokens[name] = token
        if read:
            sync_notice.mark_seen(user_id)
        account_session.commit_session(name, token, user_id)
        return user_id

    def store(self) -> AccountLocalStore:
        return AccountLocalStore(config.account_user_id(), data_root=self.folder)

    def answer(self, word: str, answers) -> str:
        """A word and wrong answers through the path that the study screens use."""
        data = open_study_data("nl")
        vocab_id = new_vocab_id()
        data.account_store.upsert_vocabulary(
            language_code="nl", vocab_id=vocab_id, payload={"word": word, "meaning": "x"}
        )
        for second, text in enumerate(answers):
            data.attempts.record(
                LearningAttempt(
                    timestamp=f"2026-12-26T10:00:{second:02d}+00:00", language_code="nl",
                    word=word, user_answer=text, expected_answer=word, correct=False, verdict="wrong", hint_used=False,
                    prompt="x", vocab_id=vocab_id,
                )
            )
        return vocab_id

    def waiting(self) -> int:
        store = self.store()
        try:
            status = store.status()
            return status.pending_vocab + status.pending_progress
        finally:
            store.close()

    def settle(self) -> None:
        """Wait until the running worker has sent and received everything."""
        engine = account_sync_engine.active_engine()
        assert engine is not None, "sync did not start"
        rounds = len(self.bodies(sync_http.SYNC_PREFERENCES_GET))
        until = time.monotonic() + 10
        while time.monotonic() < until:
            status = engine.status()
            assert not status.conflict, status
            # Two ends of a round: at least one whole round ran since this call.
            ended = len(self.bodies(sync_http.SYNC_PREFERENCES_GET)) - rounds
            if status.status == "Synced" and ended >= 2:
                return
            engine.notify()
            time.sleep(0.02)
        raise AssertionError(engine.status())

    def answers_here(self) -> list[str]:
        return [a.user_answer for a in open_study_data("nl").attempts.load_attempts()]

    def bodies(self, path: str) -> list[dict]:
        return [payload for _token, sent_path, payload in self.sent if sent_path == path]


@pytest.fixture
def lab(sync_lab, monkeypatch):  # noqa: F811
    lab = Lab(sync_lab, monkeypatch)
    lab.use_pc(1)
    config.save_language_choices("en", ["nl"])
    yield lab
    account_sync_engine.stop_active()


# ---------- nothing leaves before the notice ----------


def test_a_saved_session_sends_nothing_until_the_notice_was_read(lab):
    lab.sign_in("alice", read=False)  # as v1.8.0 left it: a session, no notice
    lab.answer("fiets", ANSWERS)
    waiting = lab.waiting()
    assert waiting == 1 + len(ANSWERS)

    for _start in range(2):  # put off, and put off again at the next start
        assert maybe_start_account_sync() is None
        config.reload()
    assert lab.sent == []
    assert lab.waiting() == waiting
    label, _detail = account_session.describe_cloud_sync()
    assert label == account_session.NOTICE_STATE
    assert "waiting for you to read" in account_session.friendly_sync(label).sentence

    opened_for = account_session.session_stamp()
    assert sync_notice._apply(sync_notice.CONTINUE, None, opened_for) == sync_notice.CONTINUE
    lab.settle()
    assert lab.waiting() == 0
    assert [e["event"]["user_answer"] for e in lab.bodies(sync_http.SYNC_PROGRESS_ACCEPT)] == ANSWERS

    # Read once: the next start does not wait again.
    account_sync_engine.stop_active()
    config.reload()
    assert not sync_notice.due()
    assert maybe_start_account_sync() is not None


def test_each_account_has_to_read_it_and_a_new_text_is_shown_again(lab, monkeypatch):
    alice = lab.sign_in("alice")
    assert not sync_notice.due(alice)
    assert sync_notice.due(lab.info["bob_id"])
    assert not sync_notice.due(0)  # guest
    monkeypatch.setattr(sync_notice, "VERSION", sync_notice.VERSION + 1)
    assert sync_notice.due(alice)


def test_a_damaged_record_counts_as_not_read(lab):
    alice = lab.sign_in("alice")
    for damaged in ("x", [1], {str(alice): "1"}, {str(alice): None}):
        with config.edit_settings() as payload:
            payload["sync_notice_seen"] = damaged
        assert sync_notice.due(alice), damaged


# ---------- two PCs and two accounts ----------


def test_wrong_answers_arrive_unchanged_on_another_pc(lab):
    lab.sign_in("alice")
    vocab_id = lab.answer("fiets", ANSWERS)
    lab.settle()

    lab.use_pc(2)
    config.save_language_choices("en", ["nl"])
    lab.sign_in("alice")
    lab.settle()
    assert lab.answers_here() == ANSWERS
    book = load_mistake_summaries(language_code="nl")
    assert [(e.vocab_id, e.last_user_answer) for e in book] == [(vocab_id, ANSWERS[-1])]


def test_the_study_screen_removes_only_spaces_around_an_answer():
    """Before saving, not during sync. Everything inside the answer stays as typed."""
    from study_presentation import IndependentTyping, TypingExercise

    class Entry:
        def get(self):
            return " \t één  Fiets \n"

    for screen in (IndependentTyping, TypingExercise):
        typed = screen.__new__(screen)
        typed.entry = Entry()
        assert typed.answer_text() == "één  Fiets"


def test_offline_answers_wait_and_are_sent_once_after_reconnecting(lab):
    lab.offline = True
    lab.sign_in("alice")
    lab.answer("fiets", ANSWERS)
    engine = account_sync_engine.active_engine()
    engine.sync_once()
    assert engine.status().offline
    assert lab.waiting() == 1 + len(ANSWERS)

    lab.offline = False
    lab.sent.clear()
    lab.settle()
    sent = [e["event"]["user_answer"] for e in lab.bodies(sync_http.SYNC_PROGRESS_ACCEPT)]
    assert sent == ANSWERS


def test_signing_out_during_an_upload_keeps_the_rest_for_the_same_account(lab):
    lab.sign_in("alice", read=False)
    lab.answer("fiets", ANSWERS)
    sync_notice.mark_seen(lab.info["alice_id"])

    # The connection drops after the second answer, and the learner signs out.
    accepted = []

    def drop(path):
        if path == sync_http.SYNC_PROGRESS_ACCEPT:
            accepted.append(path)
            lab.offline = len(accepted) > 2

    lab.on_send = drop
    account_session.start_sync_engine()
    until = time.monotonic() + 10
    while not lab.offline and time.monotonic() < until:
        time.sleep(0.02)
    account_session.logout_session()
    lab.on_send, lab.offline = None, False
    assert account_sync_engine.active_engine() is None
    lab.sent.clear()
    assert maybe_start_account_sync() is None

    # Another account signs in meanwhile. It gets nothing of Alice's.
    lab.sign_in("bob")
    lab.settle()
    assert lab.answers_here() == []
    assert lab.bodies(sync_http.SYNC_PROGRESS_ACCEPT) == []
    assert lab.bodies(sync_http.SYNC_PUT) == []
    assert {token for token, _path, _payload in lab.sent} == {lab.tokens["bob"]}

    lab.sent.clear()
    lab.sign_in("alice")
    lab.settle()
    left = [e["event"]["user_answer"] for e in lab.bodies(sync_http.SYNC_PROGRESS_ACCEPT)]
    assert left == ANSWERS[2:]
    assert lab.waiting() == 0
    lab.use_pc(2)
    lab.sign_in("alice")
    lab.settle()
    assert lab.answers_here() == ANSWERS


def test_an_account_that_postponed_is_not_sent_by_another_one(lab):
    lab.sign_in("alice", read=False)
    lab.answer("geheim", ["alleen van alice"])
    waiting = lab.waiting()
    lab.sign_in("bob")
    lab.answer("boom", ["van bob"])
    lab.settle()
    assert "alice" not in json.dumps([payload for _t, _p, payload in lab.sent])
    assert "geheim" not in json.dumps([payload for _t, _p, payload in lab.sent])

    lab.sign_in("alice", read=False)
    assert account_sync_engine.active_engine() is None
    assert lab.waiting() == waiting
    assert lab.answers_here() == ["alleen van alice"]


# ---------- guest ----------


def test_guest_sends_nothing_and_only_a_chosen_import_reaches_the_account(lab):
    config.ensure_language_data()
    guest = open_study_data("nl")
    assert not guest.signed_in
    vocab_id = new_vocab_id()
    guest.attempts.record(
        LearningAttempt(
            timestamp="2026-12-26T10:00:00+00:00", language_code="nl", word="fiets", user_answer=ANSWERS[1],
            expected_answer="fiets", correct=False, verdict="wrong", hint_used=False,
            prompt="bike", vocab_id=vocab_id,
        )
    )
    assert maybe_start_account_sync() is None
    assert lab.sent == []

    lab.sign_in("alice")
    lab.settle()
    assert lab.bodies(sync_http.SYNC_PUT) == []
    assert lab.bodies(sync_http.SYNC_PROGRESS_ACCEPT) == []

    store = account_sync_engine.active_engine().store
    path = config.attempts_path("nl")
    with open(path, "rb") as handle:
        data = handle.read()
    words = [{"id": vocab_id, "word": "fiets", "meaning": "bike"}]
    store.grant_legacy_consent("nl", "guest")
    store.import_guest_vocabulary("nl", words)
    store.grant_attempt_import_consent("nl", "file-1")
    import_attempt_bytes(
        store, language_code="nl", canonical_path=path, file_identity="file-1", data=data
    )
    lab.settle()
    sent = lab.bodies(sync_http.SYNC_PROGRESS_ACCEPT)
    assert [e["event"]["user_answer"] for e in sent] == [ANSWERS[1]]

    lab.sent.clear()
    lab.sign_in("bob")
    lab.settle()
    assert lab.answers_here() == []
    assert lab.bodies(sync_http.SYNC_PROGRESS_ACCEPT) == []


# ---------- the fields in docs/SYNC_DATA_FIELDS.md ----------


def test_only_the_documented_fields_are_sent(lab):
    lab.sign_in("alice", read=False)
    vocab_id = lab.answer("fiets", ["fitz"])
    config.set_native("vi")
    sync_notice.mark_seen(lab.info["alice_id"])
    account_session.start_sync_engine()
    lab.settle()
    store = account_sync_engine.active_engine().store
    store.delete_vocabulary(language_code="nl", vocab_id=vocab_id)
    lab.settle()

    fields = {}
    for _token, path, payload in lab.sent:
        fields.setdefault(path, set()).update(payload)
    assert fields == {
        sync_http.SYNC_PUT: {
            "language_code", "vocab_id", "payload", "expected_revision", "operation_id",
        },
        sync_http.SYNC_DELETE: {
            "language_code", "vocab_id", "expected_revision", "operation_id",
        },
        sync_http.SYNC_CHANGES: {"after_cursor", "limit"},
        sync_http.SYNC_PROGRESS_ACCEPT: {"event"},
        sync_http.SYNC_PROGRESS_CHANGES: {"after_cursor", "limit"},
        sync_http.SYNC_PREFERENCES_GET: set(),
        sync_http.SYNC_PREFERENCES_PUT: {"values", "expected_revision"},
    }
    (accepted,) = lab.bodies(sync_http.SYNC_PROGRESS_ACCEPT)
    assert set(accepted["event"]) == {
        "event_id", "device_id", "language_code", "vocab_id", "verdict", "mastered",
        "hint_used", "occurred_at", "algorithm_id", "word_snapshot", "user_answer",
        "expected_answer", "prompt",
    }
    for body in lab.bodies(sync_http.SYNC_PREFERENCES_PUT):
        assert set(body["values"]) <= {"study_languages", "reading_level", "native", "activities"}


# ---------- windows ----------


@pytest.fixture
def root(lab):
    window = tk.Tk()
    yield window
    try:
        window.destroy()
    except tk.TclError:
        pass


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def texts(widget):
    found = []
    for item in walk(widget):
        try:
            found.append(str(item.cget("text")))
        except (tk.TclError, ValueError, AttributeError):
            pass
    return found


def press(widget, text):
    next(
        w for w in walk(widget) if type(w).__name__ == "CTkButton" and w.cget("text") == text
    ).invoke()


def drive(root, steps):
    """Run ``steps`` while a window waits. A failure ends the wait and is raised after it."""
    problem = []

    def go():
        try:
            steps()
        except Exception as error:  # noqa: BLE001
            problem.append(error)
            for child in root.winfo_children():
                if isinstance(child, tk.Toplevel):
                    child.destroy()
            root.quit()

    root.after(200, go)
    return problem


def dialog_of(root):
    return next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))


def test_the_words_the_tech_lead_approved():
    for text, words in (
        (sync_notice._VI, ["tự động", "nguyên văn câu trả lời đúng và sai", "chế độ Khách"]),
        (sync_notice._EN, ["automatically", "exact right and wrong answers", "Use Guest"]),
    ):
        assert all(word in text for word in words)


def test_the_approved_sentence_on_online_translation():
    """Word for word from the Tech Lead's decision of 2026-12-26."""
    assert (
        "Dịch trực tuyến hoạt động độc lập với Đồng bộ. Nội dung chỉ được gửi đến nhà cung cấp "
        "dịch khi dịch vụ khả dụng và bạn đã cho phép trên thiết bị này."
    ) in sync_notice._VI
    assert (
        "Online translation works independently of sync. Text is sent to the translation provider "
        "only when the service is available and you have given permission on this device."
    ) in sync_notice._EN
    assert "Tra cứu trực tuyến" not in sync_notice._VI
    assert "Online lookups" not in sync_notice._EN


@pytest.mark.parametrize("native, policy", [("vi", "Chính sách quyền riêng tư"), ("en", "Privacy Policy")])
@pytest.mark.parametrize("window", ["start", "ask", "authenticate"])
def test_every_sign_in_shows_it_before_the_button(root, monkeypatch, native, policy, window):
    """``ask`` is also the sign-in that a reading opens when it only needs the AI."""
    config.choose_native_before_login(native)
    monkeypatch.setattr(ui_common, "run_async", lambda _w, work, ok, _failed: ok(work()))
    monkeypatch.setattr(account_client, "login_session", lambda _u, _p: ("synthetic", 41))
    started = []
    monkeypatch.setattr(
        "account_sync_bootstrap.maybe_start_account_sync", lambda: started.append(sync_notice.due(41))
    )
    opened = []
    monkeypatch.setattr(sync_notice.webbrowser, "open", opened.append)

    def steps():
        page = root if window == "start" else dialog_of(root)
        root.update()
        assert sync_notice.due(41)
        assert sync_notice.text() in texts(page)
        assert not [w for w in walk(page) if type(w).__name__ in ("CTkCheckBox", "CTkSwitch")]
        notice = next(
            w for w in walk(page)
            if type(w).__name__ == "CTkLabel" and w.cget("text") == sync_notice.text()
        )
        button = next(
            w for w in walk(page)
            if type(w).__name__ == "CTkButton" and w.cget("text") == config.ui("Đăng nhập", "Sign in")
        )
        assert notice.winfo_viewable()
        assert notice.winfo_rooty() + notice.winfo_height() <= button.winfo_rooty()
        bottom = page.winfo_rooty() + page.winfo_height()
        assert button.winfo_rooty() + button.winfo_height() <= bottom
        press(page, policy)
        assert opened == ["https://langstudyguard.com/privacy"]
        for box in [w for w in walk(page) if type(w).__name__ == "CTkEntry"]:
            box.insert(0, "alice")
        button.invoke()

    problem = drive(root, steps)
    result = {
        "start": lambda: setup_wizard.run(root),
        "ask": lambda: setup_wizard.ask(root),
        "authenticate": lambda: setup_wizard.authenticate(root),
    }[window]()
    assert not problem, problem
    assert result
    assert not sync_notice.due(41)
    assert started == ([] if window == "authenticate" else [False])


def test_guest_can_be_chosen_on_the_first_window(root):
    config.choose_native_before_login("en")
    problem = drive(root, lambda: press(root, "Use Guest"))
    assert setup_wizard.run(root) is True
    assert not problem, problem
    assert not account_session.is_signed_in()


@pytest.mark.parametrize("choice", ["Continue", "Not now", "close", "Sign out and use Guest"])
def test_a_saved_session_is_asked_at_the_start(root, lab, monkeypatch, choice):
    lab.sign_in("alice", read=False)
    lab.answer("fiets", ANSWERS)
    waiting = lab.waiting()
    monkeypatch.setattr(account_session, "confirm_leave_account", lambda _parent: True)

    def steps():
        assert sync_notice.text() in texts(root)
        assert lab.sent == []
        if choice == "close":
            root.tk.call(root.protocol("WM_DELETE_WINDOW"))
        else:
            press(root, choice)

    problem = drive(root, steps)
    sync_notice.show_at_start(root)
    assert not problem, problem
    if choice == "Continue":
        lab.settle()
        assert not sync_notice.due()
        problem = drive(root, lambda: pytest.fail("shown twice"))
        sync_notice.show_at_start(root)
        assert not problem
        return
    assert account_sync_engine.active_engine() is None
    assert lab.sent == []
    assert account_session.is_signed_in() is (choice != "Sign out and use Guest")
    if choice == "Sign out and use Guest":
        lab.sign_in("alice", read=False)
    assert sync_notice.due()
    assert lab.waiting() == waiting


def test_the_account_panel_opens_it_but_not_on_a_locked_screen(root, lab, monkeypatch):
    lab.sign_in("alice", read=False)
    panel = account_panel.AccountPanel(root).pack()
    assert "waiting for you to read" in panel.sync_label.cget("text")
    problem = drive(root, lambda: press(dialog_of(root), "Continue"))
    panel.notice_button.invoke()
    assert not problem, problem
    lab.settle()
    problem = drive(root, lambda: press(dialog_of(root), config.ui("Đóng", "Close")))
    panel.notice_button.invoke()
    assert not problem, problem
    assert account_session.is_signed_in()

    monkeypatch.setattr(updater, "session_locked", lambda _window: True)
    panel.refresh()
    assert not panel.notice_button.winfo_manager()


def test_other_places_that_ask_to_sign_in_mention_the_sync():
    source = (setup_wizard.__file__, "main.py", "account_session.py")
    folder = re.sub(r"[^/\\]+$", "", source[0])
    for name in source[1:]:
        with open(folder + name, encoding="utf-8") as handle:
            assert "to your account automatically" in handle.read(), name
