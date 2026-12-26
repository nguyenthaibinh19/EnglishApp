"""Online translation needs a provider that is switched on and the learner's own yes.

The provider is on in the source, so a test without ``switched_off`` runs what ships.

Every test here replaces the network, so nothing real is contacted. The wire
records each attempt, also one made on a worker thread or swallowed by a caller.
"""

from __future__ import annotations

import io
import json
import re
import socket
import sqlite3
import threading
import tkinter as tk
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from tkinter import ttk

import pytest

import config
import dictionary
import language_setup
import online_translation
import online_translation_ui
import ui_common
import word_lookup_overlay

APP = Path(dictionary.__file__).parent
HOST = "api.mymemory.translated.net"
LANGUAGES = ("nl", "en", "de", "fr", "es", "it", "pt")
SENTENCE = "Ik fiets morgen naar mijn dokter in Utrecht."


class Wire:
    def __init__(self):
        self.requests = []

        self.meanwhile = lambda: None  # what happens while the answer is on its way

    def urlopen(self, request, *_args, **_kwargs):
        self.requests.append(getattr(request, "full_url", request))
        self.meanwhile()
        return io.BytesIO(
            json.dumps({"responseData": {"translatedText": "xe đạp"}, "matches": []}).encode()
        )

    def connect(self, address, *_args, **_kwargs):
        self.requests.append(address)
        raise OSError("no network in this test")


@pytest.fixture
def wire(monkeypatch):
    wire = Wire()
    monkeypatch.setattr(urllib.request, "urlopen", wire.urlopen)
    monkeypatch.setattr(socket, "create_connection", wire.connect)
    return wire


@pytest.fixture
def data(tmp_path, monkeypatch):
    (tmp_path / "settings.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(config, "SETTINGS_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "LOCK_SCREEN", False)
    monkeypatch.setattr(online_translation, "_withdrawn_unsaved", set())
    config.reload()
    config.save_language_choices("vi", ["nl"])
    return tmp_path


@pytest.fixture(params=["guest", "signed in"])
def person(request, data):
    if request.param == "signed in":
        config.save_account("alice", "tok", user_id=1)
        config.save_language_choices("vi", ["nl"])
    assert bool(config.account_token()) == (request.param == "signed in")
    return request.param


@pytest.fixture
def switched_off(monkeypatch):
    monkeypatch.setattr(dictionary, "ONLINE_LOOKUP_ENABLED", False)


@pytest.fixture
def links(monkeypatch):
    opened = []
    monkeypatch.setattr(online_translation_ui.webbrowser, "open", opened.append)
    return opened


def remove_language(source):
    dictionary.remove_language(source, online_translation.context())


def allow(yes=True):
    online_translation.decide(online_translation.owner(), yes)


@pytest.fixture
def root():
    window = tk.Tk()
    yield window
    try:
        window.destroy()
    except tk.TclError:
        pass


def english_pack(source="nl"):
    connection = sqlite3.connect(dictionary.pack_path(source, "en"))
    connection.execute(
        "CREATE TABLE simple_translation(written_rep TEXT, trans_list TEXT, max_score, rel_importance)"
    )
    connection.execute("INSERT INTO simple_translation VALUES ('fiets', 'bicycle | bike', 1, 1)")
    connection.commit()
    connection.close()


def saved_by_1_8_0(word="fiets", meaning="xe đạp", sentence_too=True):
    """The files that older versions kept for everybody on the PC."""
    folder = Path(dictionary.dict_dir())
    rows = [("nl-vi.sqlite", "gloss(word", word)]
    if sentence_too:
        rows.append(("nl-vi.phrases.sqlite", "phrase(text", SENTENCE))
    for name, table, key in rows:
        connection = sqlite3.connect(folder / name)
        connection.execute(f"CREATE TABLE IF NOT EXISTS {table} TEXT PRIMARY KEY, gloss TEXT)")
        connection.execute(f"INSERT INTO {table.split('(')[0]} VALUES (?, ?)", (key, meaning))
        connection.commit()
        connection.close()


@pytest.fixture
def at_once(monkeypatch):
    """Run the lookup worker inline: a real thread here can crash Tk on Linux."""

    def run(_widget, work, on_success, on_error=None):
        try:
            value = work()
        except Exception as error:  # noqa: BLE001 - as in run_async
            on_error(error)
        else:
            on_success(value)

    monkeypatch.setattr(ui_common, "run_async", run)


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def shown(widget) -> str:
    found = []
    for item in walk(widget):
        try:
            found.append(str(item.cget("text")))
        except (tk.TclError, ValueError, AttributeError):
            pass
    return "\n".join(found)


def notice(root):
    window = getattr(root, "_online_notice", None)
    return window if window is not None and window.winfo_exists() else None


def press(widget, label):
    for item in walk(widget):
        if hasattr(item, "invoke"):
            try:
                if item.cget("text") == label:
                    item.invoke()
                    return
            except (tk.TclError, ValueError):
                pass
    raise AssertionError(f"no button {label!r}")


# ---------- What ships ----------


def test_the_provider_ships_switched_on():
    source = (APP / "dictionary.py").read_text(encoding="utf-8")
    assert re.findall(r"^ONLINE_LOOKUP_ENABLED = .*$", source, re.M) == [
        "ONLINE_LOOKUP_ENABLED = True"
    ]
    assert dictionary.ONLINE_LOOKUP_ENABLED is True
    # No other product file may assign it.
    for path in APP.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert path.name == "dictionary.py" or not re.search(
            r"ONLINE_LOOKUP_ENABLED\s*=[^=]", text
        ), path


def test_one_function_knows_the_address():
    for path in APP.rglob("*.py"):
        count = path.read_text(encoding="utf-8").count(HOST)
        assert count == (1 if path.name == "dictionary.py" else 0), path


# ---------- Both conditions, every way in ----------


CALLS = {
    "word": lambda permit: dictionary.lookup("fiets", "nl", "vi", permit=permit),
    "word with headword": lambda permit: dictionary.lookup_with_headword(
        "fiets", "nl", "vi", permit=permit
    ),
    "sentence to Vietnamese": lambda permit: dictionary.translate_sentence(
        SENTENCE, "nl", "vi", permit=permit
    ),
    "sentence to English": lambda permit: dictionary.translate_sentence(
        SENTENCE, "nl", "en", permit=permit
    ),
}
every_call = pytest.mark.parametrize("call", CALLS.values(), ids=CALLS.keys())


@every_call
@pytest.mark.parametrize("answer", [None, False, True], ids=["not asked", "no", "yes"])
@pytest.mark.parametrize("provider", [False, True], ids=["switched off", "switched on"])
def test_only_both_conditions_together_send(call, answer, provider, person, wire, monkeypatch):
    monkeypatch.setattr(dictionary, "ONLINE_LOOKUP_ENABLED", provider)
    if answer is not None:
        allow(answer)
    if provider and answer:
        call(online_translation.permit())
        assert [urllib.parse.urlsplit(url).hostname for url in wire.requests] == [HOST]
        call(online_translation.permit())  # saved now
        assert len(wire.requests) == 1
        return
    expected = (
        dictionary.OnlineLookupNeedsPermission if provider else dictionary.OnlineLookupUnavailable
    )
    for _ in range(3):
        with pytest.raises(expected):
            call(online_translation.permit())
    assert wire.requests == []


@every_call
def test_a_call_without_a_click_sends_nothing(call, person, wire):
    """Code that brings no permit cannot send, also when the learner has allowed it."""
    allow()
    with pytest.raises(dictionary.OnlineLookupNeedsPermission):
        call(None)
    assert dictionary.learner_gloss("fiets", "nl") == ""
    assert wire.requests == []


def test_the_request_holds_what_the_notice_says(data, wire):
    allow()
    dictionary.translate_sentence(SENTENCE, "nl", "vi", permit=online_translation.permit())
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(wire.requests[0]).query)
    assert query == {"q": [SENTENCE], "langpair": ["nl|vi"]}


# ---------- The choice ----------


def saved(data) -> dict:
    return json.loads((data / "settings.json").read_text(encoding="utf-8"))


def write(data, **values):
    payload = {**saved(data), **values}
    (data / "settings.json").write_text(json.dumps(payload) + "\n", encoding="utf-8")


def test_new_and_upgrading_learners_start_without_permission(person):
    assert online_translation.state() == online_translation.UNDECIDED
    assert online_translation.permit() is None


def test_the_record_has_the_notice_version_and_the_time(person, data):
    allow()
    ((who, record),) = saved(data)[online_translation.SETTINGS_KEY].items()
    assert who == ("guest" if person == "guest" else "account:1")
    assert record["allowed"] is True
    assert record["notice"] == online_translation.NOTICE_VERSION
    assert datetime.fromisoformat(record["at"]).utcoffset().total_seconds() == 0


def test_guest_and_accounts_choose_apart(data):
    allow()
    config.save_account("alice", "tok", user_id=1)
    assert online_translation.state() == online_translation.UNDECIDED
    allow(False)
    config.save_account("bob", "tok", user_id=2)
    assert online_translation.state() == online_translation.UNDECIDED
    allow()
    config.save_account("alice", "tok", user_id=1)
    assert online_translation.state() == online_translation.OFF
    config.clear_account()
    assert online_translation.state() == online_translation.ALLOWED


def test_an_account_without_a_known_id_cannot_allow(data):
    config.save_account("alice", "tok")
    assert online_translation.permit() is None
    with pytest.raises(online_translation.OwnerChanged):
        allow()


GOOD = {"allowed": True, "notice": online_translation.NOTICE_VERSION, "at": "2026-12-26T10:00:00+00:00"}


@pytest.mark.parametrize(
    "value",
    [
        True,
        "yes",
        [],
        {"guest": True},
        {"guest": {}},
        {"guest": {**GOOD, "allowed": "true"}},
        {"guest": {**GOOD, "allowed": 1}},
        {"guest": {**GOOD, "notice": online_translation.NOTICE_VERSION - 1}},
        {"guest": {**GOOD, "notice": online_translation.NOTICE_VERSION + 1}},
        {"guest": {**GOOD, "notice": True}},
        {"guest": {**GOOD, "at": None}},
        {"guest": {**GOOD, "at": "yesterday"}},
        {"account:1": GOOD},
    ],
    ids=str,
)
def test_a_damaged_or_old_choice_is_no_permission(value, data, wire):
    write(data, online_translation={"guest": GOOD})
    assert online_translation.permit()
    write(data, online_translation=value)
    assert online_translation.permit() is None
    allow()  # a new clear answer repairs it
    assert online_translation.permit()
    assert wire.requests == []


@pytest.mark.parametrize("content", ["{broken", "[]", ""])
def test_a_damaged_settings_file_is_no_permission_and_stays(content, data, wire):
    allow()
    before = online_translation.permit()
    (data / "settings.json").write_text(content, encoding="utf-8")
    assert online_translation.state() == online_translation.UNREADABLE
    assert not online_translation.is_valid(before)
    with pytest.raises(OSError):
        allow()
    assert online_translation.permit() is None
    assert (data / "settings.json").read_text(encoding="utf-8") == content
    assert wire.requests == []


def test_taking_it_back_counts_when_saving_fails(data, monkeypatch):
    allow()

    def full(_payload):
        raise OSError("disk full")

    monkeypatch.setattr(config, "_write_settings", full)
    with pytest.raises(OSError):
        allow(False)
    assert saved(data)["online_translation"]["guest"]["allowed"] is True
    assert online_translation.permit() is None


def test_the_choice_is_never_sent_to_the_account(data, monkeypatch):
    from account_local_store import AccountLocalStore
    from account_prefs import preferences_dirty, sync_preferences_once
    from test_native_language_switch import REMOTE, FakeServer

    config.save_account("alice", "tok", user_id=1)
    store = AccountLocalStore(1, data_root=str(data))
    server = FakeServer(REMOTE, revision=1)
    sync_preferences_once(store, server)
    allow()
    assert not preferences_dirty(store)
    config.set_native("en")
    sync_preferences_once(store, server)
    store.close()
    assert "online_translation" not in json.dumps(server.values)
    assert online_translation.permit()  # and syncing does not remove it


# ---------- Delayed requests ----------


def withdraw():
    allow(False)


def withdraw_and_allow_again():
    allow(False)
    allow()


def other_account():
    config.save_account("bob", "tok", user_id=2)
    allow()


def same_account_again():
    config.clear_account()
    config.save_account("alice", "tok", user_id=1)


def signed_out():
    config.clear_account()
    allow()


def there_and_back():
    config.save_account("bob", "tok", user_id=2)
    config.save_account("alice", "tok", user_id=1)


IDENTITY_CHANGES = [other_account, signed_out, same_account_again, there_and_back]
PERMISSION_CHANGES = [withdraw, withdraw_and_allow_again]
CHANGES = [*PERMISSION_CHANGES, *IDENTITY_CHANGES]
REFUSED = (dictionary.OnlineLookupNeedsPermission, dictionary.OnlineLookupOutdated)


@every_call
@pytest.mark.parametrize("change", CHANGES)
def test_a_waiting_request_is_not_sent_after_a_change(change, call, data, wire):
    config.save_account("alice", "tok", user_id=1)
    allow()
    permit = online_translation.permit()
    change()
    with pytest.raises(REFUSED):
        call(permit)
    assert wire.requests == []


@every_call
@pytest.mark.parametrize("change", CHANGES)
def test_an_answer_after_a_change_is_dropped(change, call, data, wire):
    config.save_account("alice", "tok", user_id=1)
    allow()
    wire.meanwhile = change
    with pytest.raises(REFUSED):
        call(online_translation.permit())
    assert not list(Path(dictionary.dict_dir()).rglob("*.sqlite"))


@every_call
def test_a_withdrawal_waits_for_a_running_write(call, data, wire, monkeypatch):
    """No answer is saved after ``decide`` has returned: the check and the write are one step."""
    allow()
    order = []
    thread = threading.Thread(target=lambda: (allow(False), order.append("withdrawn")))

    def while_writing(write):
        def run(*args):
            thread.start()
            thread.join(0.2)
            assert thread.is_alive()  # it waits for this write
            write(*args)
            order.append("saved")

        return run

    for name in ("_store_cache", "_phrase_put"):
        monkeypatch.setattr(dictionary, name, while_writing(getattr(dictionary, name)))
    call(online_translation.permit())
    thread.join(5)
    assert order == ["saved", "withdrawn"]
    assert online_translation.state() == online_translation.OFF


def test_a_second_click_does_not_send_again(data, wire):
    allow()
    call = CALLS["word"]

    def again():
        with pytest.raises(dictionary.OnlineLookupBusy):
            call(online_translation.permit())

    wire.meanwhile = again
    assert call(online_translation.permit()) == ["xe đạp"]
    assert len(wire.requests) == 1


def test_a_failed_request_can_be_tried_again(data, wire):
    allow()

    def offline():
        raise OSError("offline")

    wire.meanwhile = offline
    for expected in (1, 2):
        with pytest.raises(dictionary.DictionaryError):
            CALLS["word"](online_translation.permit())
        assert len(wire.requests) == expected  # one for each click, no automatic retry


# ---------- No automatic requests ----------


@pytest.mark.parametrize("provider", [False, True], ids=["switched off", "switched on"])
@pytest.mark.parametrize("source", LANGUAGES)
def test_no_sample_word_is_sent_for_a_language(source, provider, data, wire, monkeypatch):
    monkeypatch.setattr(dictionary, "ONLINE_LOOKUP_ENABLED", provider)
    allow()
    progress = []
    assert dictionary.is_ready(source, "vi")
    dictionary.install(source, "vi", progress.append)
    assert progress == [1]
    assert wire.requests == []


# ---------- Local lookup keeps working ----------


def files_in_dicts() -> list:
    folder = Path(dictionary.dict_dir())
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def save_as_this_person(meaning="xe đạp"):
    dictionary._store_cache("nl", "fiets", [meaning])
    dictionary._phrase_put("nl", "vi", SENTENCE, meaning)


def test_saved_words_and_sentences_still_open(person, wire):
    dictionary._store_cache("nl", "fiets", ["xe đạp"])
    dictionary._phrase_put("nl", "vi", SENTENCE, "Mai tôi đạp xe.")
    dictionary._phrase_put("nl", "en", SENTENCE, "I cycle tomorrow.")
    assert dictionary.lookup("de fietsen", "nl", "vi") == ["xe đạp"]
    assert dictionary.lookup_with_headword("fiets", "nl", "vi") == ("fiets", ["xe đạp"])
    assert dictionary.learner_gloss("fiets", "nl") == "xe đạp"
    assert dictionary.translate_sentence(SENTENCE, "nl", "vi") == "Mai tôi đạp xe."
    assert dictionary.translate_sentence(SENTENCE, "nl", "en") == "I cycle tomorrow."
    assert wire.requests == []


def test_the_english_dictionary_file_still_works(data, wire):
    english_pack()
    assert dictionary.lookup("fiets", "nl", "en") == ["bicycle", "bike"]
    assert dictionary.lookup_with_headword("fiets", "nl", "en") == ("fiets", ["bicycle", "bike"])
    assert dictionary.lookup("auto", "nl", "en") == []
    assert wire.requests == []


def test_a_removed_language_is_not_looked_up_again(data, wire):
    """Removing a language deletes the learner's meanings, and adding it back sends nothing."""
    dictionary._store_cache("nl", "fiets", ["xe đạp"])
    dictionary._phrase_put("nl", "vi", SENTENCE, "Mai tôi đạp xe.")
    remove_language("nl")
    assert not files_in_dicts()
    dictionary.install("nl", "vi")
    with pytest.raises(dictionary.OnlineLookupNeedsPermission):
        dictionary.lookup("fiets", "nl", "vi")
    assert wire.requests == []


# ---------- The real screens ----------


def test_first_setup_in_vietnamese_finishes_without_a_request(root, data, wire):
    (data / "settings.json").write_text("{}", encoding="utf-8")
    config.reload()
    seen = {}

    def drive():
        try:
            press(root, "Tiếng Việt")
            box = next(w for w in walk(root) if isinstance(w, ttk.Combobox))
            box.set("Tiếng Hà Lan")
            box.event_generate("<<ComboboxSelected>>")
            root.update()
            seen["text"] = shown(root)
            press(root, "Bắt đầu")
        except Exception as error:  # noqa: BLE001 - leave the main loop first
            seen["error"] = error
            root.quit()

    root.after(200, drive)
    assert language_setup.run(root) is True, seen.get("error")
    assert config.study_codes() == ["nl"]
    assert "App sẽ tải từ điển" not in seen["text"]
    assert wire.requests == []


def test_study_page_start_and_language_changes_send_nothing(
    root, person, wire, monkeypatch
):
    from main import StudyMasterApp

    allow()
    app = StudyMasterApp(root)
    monkeypatch.setattr(
        app, "_download_pairs", lambda pairs: pytest.fail(f"asked to download {pairs}")
    )
    app._ensure_missing_dictionaries()
    app.add_var.set(next(v for v in app.add_box.cget("values") if "Đức" in str(v)))
    app._on_add_language()
    assert config.study_codes() == ["nl", "de"]
    assert "các bản dịch của bạn cho tiếng đó trên máy này bị xóa" in shown(app._shell)
    app._remove_language("de")
    assert "chưa có từ điển" not in app.warning_label.cget("text")
    app.native_var.set("English")
    monkeypatch.setattr(app, "_download_pairs", lambda _pairs: True)  # the WikDict file
    app._on_native_selected()
    assert "your saved translations are deleted from this PC" in shown(app._shell)
    app.native_var.set("Tiếng Việt")
    app._on_native_selected()
    assert wire.requests == []


def listening(root):
    return word_lookup_overlay.open_word_action_overlay(
        root,
        word="fiets",
        x_root=10,
        y_root=10,
        language_code="nl",
        native_code="vi",
        sentence_provider=lambda: SENTENCE,
    )


ALLOW, LATER, OFF_TEXT = "Cho phép dịch trực tuyến", "Để sau", "dịch trực tuyến đang tắt"
UNAVAILABLE = "dịch trực tuyến tạm thời chưa dùng được"
BUTTONS = pytest.mark.parametrize("button", ["Dịch từ", "Dịch câu"])


@pytest.mark.parametrize("answer", [None, False, True], ids=["not asked", "no", "yes"])
@BUTTONS
def test_when_switched_off_the_app_explains_and_does_not_ask(
    root, person, switched_off, wire, at_once, button, answer
):
    if answer is not None:
        allow(answer)
    pop = listening(root)
    press(pop, button)
    assert UNAVAILABLE in shown(pop)
    assert notice(root) is None
    assert wire.requests == []


@BUTTONS
def test_first_use_asks_and_then_translates(root, person, wire, at_once, button):
    pop = listening(root)
    press(pop, button)
    press(pop, button)  # a second click brings no second notice
    assert sum(isinstance(w, tk.Toplevel) for w in walk(root)) == 1
    assert online_translation.permit() is None and wire.requests == []
    press(notice(root), ALLOW)
    assert notice(root) is None
    assert "xe đạp" in shown(pop)
    assert len(wire.requests) == 1


@pytest.mark.parametrize("answer", [LATER, ALLOW])
def test_an_update_from_1_8_0_asks_before_anything_is_sent(
    root, person, data, wire, at_once, answer
):
    """1.8.0 looked up online without asking and wrote no choice. Nothing counts as a yes."""
    assert online_translation.SETTINGS_KEY not in saved(data)
    saved_by_1_8_0("huis", "ngôi nhà", sentence_too=False)

    assert online_translation.state() == online_translation.UNDECIDED
    assert dictionary.lookup("huis", "nl", "vi") == ["ngôi nhà"]
    pop = listening(root)
    press(pop, "Dịch từ")
    assert notice(root) is not None and wire.requests == []
    press(notice(root), answer)
    assert len(wire.requests) == (answer == ALLOW)
    press(pop, "Dịch câu")
    assert notice(root) is None  # asked once
    assert len(wire.requests) == (2 if answer == ALLOW else 0)


@BUTTONS
def test_after_a_withdrawal_nothing_is_sent_and_saved_results_stay(
    root, person, wire, at_once, button
):
    pop = listening(root)
    press(pop, button)
    press(notice(root), ALLOW)
    assert len(wire.requests) == 1
    allow(False)
    pop.destroy()
    pop = listening(root)
    press(pop, button)
    assert "xe đạp" in shown(pop)  # from this PC
    other = "Dịch câu" if button == "Dịch từ" else "Dịch từ"
    for _ in range(3):
        press(pop, other)
        assert OFF_TEXT in shown(pop)
    assert notice(root) is None
    assert len(wire.requests) == 1


def escape(window):
    window.event_generate("<Escape>")


def close_box(window):
    window.tk.call(window.protocol("WM_DELETE_WINDOW"))


@pytest.mark.parametrize("leave", [escape, close_box])
def test_closing_the_notice_decides_nothing(root, person, wire, at_once, leave):
    pop = listening(root)
    press(pop, "Dịch từ")
    root.update()
    notice(root).focus_force()
    leave(notice(root))
    root.update()
    assert notice(root) is None
    assert online_translation.state() == online_translation.UNDECIDED
    assert OFF_TEXT in shown(pop)
    press(pop, "Dịch từ")
    assert notice(root) is not None  # asked again at the next use
    assert wire.requests == []


def test_enter_alone_allows_nothing(root, data, wire, at_once):
    press(listening(root), "Dịch từ")
    root.update()
    notice(root).focus_force()
    for key in ("<Return>", "<space>"):
        notice(root).event_generate(key)
    root.update()
    assert notice(root) is not None
    assert online_translation.permit() is None


def test_not_now_is_remembered(root, person, wire, at_once):
    pop = listening(root)
    press(pop, "Dịch câu")
    press(notice(root), LATER)
    assert online_translation.state() == online_translation.OFF
    press(pop, "Dịch câu")
    assert notice(root) is None
    assert OFF_TEXT in shown(pop)
    assert wire.requests == []


def test_an_answer_after_an_account_change_grants_nothing(root, data, wire, at_once):
    pop = listening(root)
    press(pop, "Dịch từ")
    config.save_account("alice", "tok", user_id=1)
    press(notice(root), ALLOW)
    assert online_translation.permit() is None
    config.clear_account()
    assert online_translation.permit() is None
    assert wire.requests == []


def test_a_choice_that_cannot_be_saved_grants_nothing(
    root, data, wire, at_once, monkeypatch
):
    pop = listening(root)
    press(pop, "Dịch từ")

    def full(_payload):
        raise OSError("disk full")

    monkeypatch.setattr(config, "_write_settings", full)
    press(notice(root), ALLOW)
    assert "Chưa lưu được lựa chọn" in shown(notice(root))
    assert online_translation.permit() is None
    assert wire.requests == []


def test_a_locked_screen_shows_no_notice(root, data, wire, at_once):
    class Locked:
        def locks_the_user(self):
            return True

    pop = listening(root)
    root._screen_guard = Locked()
    press(pop, "Dịch từ")
    assert notice(root) is None
    assert OFF_TEXT in shown(pop)
    assert wire.requests == []


def test_a_saved_translation_needs_no_permission(root, person, wire, at_once):
    dictionary._store_cache("nl", "fiets", ["xe đạp"])
    pop = listening(root)
    press(pop, "Dịch từ")
    assert "xe đạp" in shown(pop)
    assert notice(root) is None and wire.requests == []


# The Tech Lead's text of 2026-12-26, word for word.
APPROVED_VI = (
    "Theo điều khoản của MyMemory, nội dung gửi đến dịch vụ có thể được lưu giữ lâu dài và sử "
    "dụng để cải thiện dịch vụ.",
    "Việc rút lại quyền sẽ ngăn các yêu cầu dịch trực tuyến mới. Thao tác này không tự động xóa "
    "nội dung đã gửi cho MyMemory hoặc các bản dịch đã lưu trên máy.",
)
APPROVED_EN = (
    "Under MyMemory’s terms, submitted content may be stored long-term and used to improve "
    "services.",
    "Withdrawing permission prevents new online translation requests. It does not automatically "
    "delete content previously sent to MyMemory or translations saved on your device.",
)


@pytest.mark.parametrize("native", ["vi", "en"])
@pytest.mark.parametrize("provider", [False, True], ids=["switched off", "switched on"])
def test_the_notice_says_what_it_must(root, data, links, native, provider, monkeypatch):
    monkeypatch.setattr(dictionary, "ONLINE_LOOKUP_ENABLED", provider)
    config.set_native(native)
    window = online_translation_ui.open_notice(root)
    text = shown(window)
    for part in ("MyMemory", "IP", "LangStudyGuard") + (
        ("cặp ngôn ngữ", "nhạy cảm", "từ chối và vẫn tiếp tục học offline", "Cài đặt", *APPROVED_VI)
        if native == "vi"
        else ("language pair", "sensitive", "say no and keep studying offline", "Settings", *APPROVED_EN)
    ):
        assert part in text
    allow_label = config.ui(ALLOW, "Allow online translation")
    assert (allow_label in text) == provider
    assert ("tạm thời chưa dùng được" in text or "temporarily unavailable" in text) != provider
    press(
        window,
        config.ui("Chính sách quyền riêng tư của LangStudyGuard", "LangStudyGuard Privacy Policy"),
    )
    press(window, config.ui("Điều khoản của MyMemory", "MyMemory Terms"))
    assert links == [
        "https://langstudyguard.com/privacy",
        "https://mymemory.translated.net/terms-and-conditions",
    ]


@pytest.mark.parametrize("button", ["Dịch từ", "Dịch câu", "Lưu từ"])
@pytest.mark.parametrize("answer", ["unavailable", "no", "yes"])
def test_reading_buttons(root, person, wire, at_once, button, answer, monkeypatch):
    from progress import Progress
    from test_reading_lemmatization import _make_minimal_reading_app
    from vocab_store import VocabStore

    monkeypatch.setattr(dictionary, "ONLINE_LOOKUP_ENABLED", answer != "unavailable")
    folder = Path(config.data_dir())
    store = VocabStore(str(folder / "vocab.json"))
    app = _make_minimal_reading_app(root, store, Progress(str(folder / "progress.json")))
    passage = tk.Text(root)
    passage.insert("1.0", SENTENCE)
    passage.pack()

    def drive(pop):
        press(pop, button)
        if answer != "unavailable":
            press(notice(root), ALLOW if answer == "yes" else LATER)
        if answer == "yes":
            assert "xe đạp" in shown(pop) + pop._meaning_var.get()
        else:
            assert (UNAVAILABLE if answer == "unavailable" else OFF_TEXT) in shown(pop)
            # Typing the meaning is the way on, and it needs no network.
            pop._meaning_var.set("xe đạp")
        if button != "Lưu từ" or answer != "yes":
            pop._meaning_var.set("xe đạp")
            press(pop, "Lưu từ")
        pop.destroy()

    monkeypatch.setattr(root, "wait_window", drive)
    app._open_word_popup(passage, "fiets", "1.3", "1.8", "1.4", 100, 100)
    assert store.count() == 1
    assert len(wire.requests) == (1 if answer == "yes" else 0)


# ---------- The person changes while a lookup is under way ----------


@pytest.fixture
def steps(monkeypatch):
    """Lookups stop twice: before the worker runs, and before its result reaches the window."""
    waiting = []

    def run(_widget, work, on_success, on_error=None):
        def worker():
            try:
                value = work()
            except Exception as error:  # noqa: BLE001 - as in run_async
                waiting.append(lambda problem=error: on_error(problem))
            else:
                waiting.append(lambda: on_success(value))

        waiting.append(worker)

    monkeypatch.setattr(ui_common, "run_async", run)

    def step():
        waiting.pop(0)()

    step.waiting = waiting
    return step


def as_guest(allowed=None):
    config.clear_account()
    if allowed is not None:
        allow(allowed)


def as_account(name, user_id, allowed=None):
    config.save_account(name, "tok", user_id=user_id)
    if allowed is not None:
        allow(allowed)


# who asks, who comes after; the second one may already have a valid permission
SWITCHES = {
    "guest to account": (as_guest, lambda yes: as_account("bob", 2, yes)),
    "account to guest": (lambda: as_account("alice", 1), as_guest),
    "account to account": (
        lambda: as_account("alice", 1),
        lambda yes: as_account("bob", 2, yes),
    ),
}
switches = pytest.mark.parametrize("before, after", SWITCHES.values(), ids=SWITCHES.keys())
next_one = pytest.mark.parametrize("theirs", [None, False, True], ids=["unasked", "no", "yes"])
OUTDATED = "Tài khoản đang dùng đã thay đổi"


@switches
@next_one
@BUTTONS
def test_a_change_before_the_notice(
    root, data, wire, steps, before, after, theirs, button
):
    before()
    pop = listening(root)
    press(pop, button)
    steps()  # the worker found nothing on this PC
    after(theirs)
    state = online_translation.state()
    steps()
    assert notice(root) is None and not steps.waiting
    assert OUTDATED in shown(pop)
    assert online_translation.state() == state
    assert wire.requests == []


@switches
@next_one
@BUTTONS
@pytest.mark.parametrize("answer", [ALLOW, LATER, None], ids=["allow", "not now", "close"])
def test_a_change_while_the_notice_is_open(
    root, data, wire, steps, before, after, theirs, button, answer
):
    before()
    pop = listening(root)
    press(pop, button)
    steps()
    steps()
    after(theirs)
    state = online_translation.state()
    if answer:
        press(notice(root), answer)
    else:
        close_box(notice(root))
    assert notice(root) is None and not steps.waiting  # the lookup did not start again
    assert OUTDATED in shown(pop)
    assert online_translation.state() == state  # the answer was not given to the next person
    assert wire.requests == []


@pytest.mark.parametrize("had", [None, True], ids=["unasked", "allowed"])
@BUTTONS
def test_signing_in_again_to_the_same_account(root, data, wire, steps, button, had):
    as_account("alice", 1, had)
    pop = listening(root)
    press(pop, button)
    if had is None:
        steps()
        steps()
        same_account_again()
        press(notice(root), ALLOW)
        assert online_translation.state() == online_translation.UNDECIDED
    else:
        same_account_again()
        assert online_translation.permit()  # valid, but not for the earlier click
        steps()
        steps()
        assert notice(root) is None
    assert not steps.waiting
    assert OUTDATED in shown(pop)
    assert wire.requests == []


def test_reading_does_not_use_the_next_persons_permission(
    root, data, wire, steps, monkeypatch
):
    from progress import Progress
    from test_reading_lemmatization import _make_minimal_reading_app
    from vocab_store import VocabStore

    as_account("bob", 2, True)
    as_account("alice", 1)
    store = VocabStore(str(data / "vocab.json"))
    app = _make_minimal_reading_app(root, store, Progress(str(data / "progress.json")))
    passage = tk.Text(root)
    passage.insert("1.0", SENTENCE)
    passage.pack()

    def drive(pop):
        press(pop, "Lưu từ")
        steps()
        steps()
        as_account("bob", 2)
        press(notice(root), ALLOW)
        assert not steps.waiting
        pop.destroy()

    monkeypatch.setattr(root, "wait_window", drive)
    app._open_word_popup(passage, "fiets", "1.3", "1.8", "1.4", 100, 100)
    assert store.count() == 0
    assert wire.requests == []


def test_a_new_person_gets_a_new_notice(root, data, wire, steps):
    pop = listening(root)
    press(pop, "Dịch từ")
    steps()
    steps()
    first = notice(root)
    as_account("alice", 1)
    second = online_translation_ui.open_notice(root)
    assert second is not first and not first.winfo_exists()
    assert "tài khoản này" in shown(second)
    assert OUTDATED in shown(pop)


@pytest.mark.parametrize("change", CHANGES)
@BUTTONS
def test_an_online_result_is_checked_again_before_it_is_shown(
    root, data, wire, steps, change, button
):
    as_account("alice", 1, True)
    pop = listening(root)
    press(pop, button)
    steps()  # sent and answered; the window has not heard yet
    assert len(wire.requests) == 1
    change()
    steps()
    text = shown(pop)
    assert "xe đạp" not in text
    assert (OUTDATED if change in IDENTITY_CHANGES else OFF_TEXT) in text
    assert notice(root) is None and len(wire.requests) == 1


@pytest.fixture(params=[False, True], ids=["switched off", "switched on"])
def either_provider(request, monkeypatch):
    monkeypatch.setattr(dictionary, "ONLINE_LOOKUP_ENABLED", request.param)


@pytest.mark.parametrize("change", PERMISSION_CHANGES)
@BUTTONS
def test_a_saved_result_is_shown_after_a_withdrawal(
    root, person, either_provider, wire, steps, change, button
):
    allow()
    save_as_this_person()
    pop = listening(root)
    press(pop, button)
    steps()
    change()
    steps()
    assert "xe đạp" in shown(pop)
    assert wire.requests == []


def guest_there_and_back():
    as_account("alice", 1)
    as_guest()


# who asks, and what changes before the window hears of the saved result
IDENTITY_CASES = {
    "account to account": (lambda: as_account("alice", 1), lambda: as_account("bob", 2)),
    "guest to account": (as_guest, lambda: as_account("alice", 1)),
    "account to guest": (lambda: as_account("alice", 1), as_guest),
    "same account again": (lambda: as_account("alice", 1), same_account_again),
    "account there and back": (lambda: as_account("alice", 1), there_and_back),
    "guest there and back": (as_guest, guest_there_and_back),
}


@pytest.mark.parametrize("asks, change", IDENTITY_CASES.values(), ids=IDENTITY_CASES.keys())
@pytest.mark.parametrize("moment", ["before the worker", "after the worker"])
@BUTTONS
def test_a_saved_result_is_not_shown_to_the_next_person(
    root, data, either_provider, wire, steps, asks, change, moment, button
):
    saved_by_1_8_0()  # everybody may read these, so the next click finds them again
    asks()
    pop = listening(root)
    press(pop, button)
    if moment == "before the worker":
        change()
        steps()
    else:
        steps()
        change()
    steps()
    assert "xe đạp" not in shown(pop)
    assert OUTDATED in shown(pop)
    # Nothing is lost: the next click finds it on this PC, without a request.
    press(pop, button)
    steps()
    steps()
    assert "xe đạp" in shown(pop)
    assert notice(root) is None and wire.requests == []


# ---------- Settings ----------


def settings_page(root):
    page = tk.Frame(root)
    page.pack()
    online_translation_ui.add_settings(page)
    return page


def box(page):
    return next(w for w in walk(page) if type(w).__name__ == "CTkCheckBox")


def test_settings_switch_goes_through_the_notice(root, person, wire):
    page = settings_page(root)
    assert not box(page).get()
    box(page).toggle()
    assert online_translation.permit() is None and not box(page).get()
    press(notice(root), ALLOW)
    assert online_translation.permit() and box(page).get()
    box(page).toggle()
    assert online_translation.state() == online_translation.OFF and not box(page).get()
    assert notice(root) is None
    assert wire.requests == []


def test_settings_when_switched_off_offer_no_switch_but_a_way_out(
    root, person, switched_off, wire
):
    allow()
    page = settings_page(root)
    assert "tạm thời chưa dùng được" in shown(page)
    assert not any(type(w).__name__ == "CTkCheckBox" for w in walk(page))
    press(page, "Rút lại quyền")
    assert online_translation.state() == online_translation.OFF
    assert "Rút lại quyền" not in shown(page)


def test_home_settings_have_the_section(root, person, wire):
    from home_app import FreeHome

    home = FreeHome(root)
    home._open_settings()
    assert "Dịch trực tuyến" in shown(home._settings_dialog).splitlines()
    assert wire.requests == []


# ---------- Saved translations belong to one person ----------


PEOPLE = {
    "guest": as_guest,
    "alice": lambda: as_account("alice", 1),
    "bob": lambda: as_account("bob", 2),
}


def found() -> set:
    """What the person using the app finds without a permission."""
    results = set()
    for name, call in CALLS.items():
        if name == "sentence to English":
            continue
        try:
            value = call(None)
        except dictionary.OnlineLookupNeedsPermission:
            value = ""
        results.add(str(value))
    return results


NOTHING = {""}


@pytest.mark.parametrize("saver", PEOPLE)
def test_nobody_finds_what_another_person_saved(saver, data, wire):
    PEOPLE[saver]()
    save_as_this_person(saver)
    for name, sign_in in PEOPLE.items():
        sign_in()
        if name == saver:
            assert all(saver in value for value in found())
            assert dictionary.has_headword("fiets", "nl")
            assert dictionary.learner_gloss("fiets", "nl") == saver
        else:
            assert found() == NOTHING
            assert not dictionary.has_headword("fiets", "nl")
            assert dictionary.learner_gloss("fiets", "nl") == ""
            assert not dictionary.has_own_translations()
    assert wire.requests == []


def test_an_online_answer_goes_into_the_folder_of_the_person(person, wire):
    allow()
    for call in CALLS.values():
        call(online_translation.permit())
    folder = "people/guest" if person == "guest" else "people/account-1"
    assert files_in_dicts() == [
        f"{folder}/nl-en.phrases.sqlite",
        f"{folder}/nl-vi.phrases.sqlite",
        f"{folder}/nl-vi.sqlite",
    ]


def test_an_account_without_a_known_id_reads_the_old_files_only(data, wire):
    saved_by_1_8_0()
    as_guest()
    save_as_this_person("của Khách")
    config.save_account("alice", "tok")
    assert dictionary.lookup("fiets", "nl", "vi") == ["xe đạp"]
    save_as_this_person("không ai")
    assert not any("alice" in name or "account" in name for name in files_in_dicts())
    assert dictionary.lookup("fiets", "nl", "vi") == ["xe đạp"]


def shared_files(data) -> dict:
    return {path.name: path.read_bytes() for path in (data / "dicts").glob("*.sqlite")}


def test_the_old_files_are_read_by_everybody_and_never_changed(data, wire):
    saved_by_1_8_0()
    before = shared_files(data)
    assert len(before) == 2
    for name, sign_in in PEOPLE.items():
        sign_in()
        assert all("xe đạp" in value for value in found())
        assert dictionary.has_headword("fiets", "nl")
        save_as_this_person(name)
        assert all(name in value for value in found())  # the learner's own comes first
        remove_language("nl")
        assert all("xe đạp" in value for value in found())
    assert shared_files(data) == before
    assert wire.requests == []


def test_an_exact_old_word_comes_before_a_guessed_own_one(data):
    dictionary._store_cache("nl", "fiets", ["của tôi"])
    saved_by_1_8_0("fietsen", "đi xe đạp")
    assert dictionary.lookup_with_headword("fietsen", "nl", "vi") == ("fietsen", ["đi xe đạp"])
    assert dictionary.lookup("fietsen", "nl", "vi") == ["đi xe đạp"]


def test_removing_a_language_keeps_what_others_saved(data, wire):
    as_guest()
    save_as_this_person("của Khách")
    as_account("alice", 1)
    save_as_this_person("của alice")
    dictionary._store_cache("de", "Haus", ["ngôi nhà"])
    remove_language("nl")
    assert found() == NOTHING
    assert dictionary.lookup("Haus", "de", "vi") == ["ngôi nhà"]
    as_guest()
    assert all("của Khách" in value for value in found())


@pytest.mark.parametrize("content", [b"", b"broken" * 200])
def test_a_damaged_own_file_can_be_deleted(content, data):
    save_as_this_person()
    file = data / "dicts" / "people" / "guest" / "nl-vi.sqlite"
    file.write_bytes(content)
    assert dictionary.has_headword("fiets", "nl") is False
    with pytest.raises(dictionary.DictionaryError):
        dictionary.lookup("fiets", "nl", "vi")
    dictionary.clear_own_translations(online_translation.context())
    assert files_in_dicts() == []


OWN, OLD = "Xóa bản dịch của tôi", "Xóa bản dịch cũ"


@pytest.fixture
def asked(monkeypatch):
    """The confirmation: ``questions`` were shown, ``answer()`` is what the learner does."""

    class Asked:
        questions = []
        answer = staticmethod(lambda: True)

    asked = Asked()
    asked.questions = []

    def askyesno(_title, question, **_options):
        asked.questions.append(question)
        return asked.answer()

    monkeypatch.setattr(online_translation_ui.messagebox, "askyesno", askyesno)
    return asked


def test_settings_offer_only_what_can_be_deleted(root, person):
    assert OWN not in shown(settings_page(root)) and OLD not in shown(settings_page(root))
    save_as_this_person()
    page = settings_page(root)
    assert OWN in shown(page) and OLD not in shown(page)
    dictionary.clear_own_translations(online_translation.context())
    saved_by_1_8_0()
    page = settings_page(root)
    assert OWN not in shown(page) and OLD in shown(page)


@pytest.mark.parametrize("provider", [False, True], ids=["switched off", "switched on"])
def test_deleting_my_translations(root, person, wire, asked, provider, monkeypatch):
    monkeypatch.setattr(dictionary, "ONLINE_LOOKUP_ENABLED", provider)
    english_pack()
    saved_by_1_8_0()
    old = files_in_dicts()
    save_as_this_person("của tôi")
    allow()
    page = settings_page(root)

    asked.answer = lambda: False
    press(page, OWN)
    assert all("của tôi" in value for value in found_offline())

    asked.answer = lambda: True
    press(page, OWN)
    assert len(asked.questions) == 2
    assert ("chế độ Khách" if person == "guest" else "tài khoản này") in asked.questions[-1]
    assert files_in_dicts() == old
    assert OWN not in shown(page) and OLD in shown(page)
    assert online_translation.state() == online_translation.ALLOWED  # another matter
    assert wire.requests == []


def found_offline() -> list:
    return [str(call(None)) for name, call in CALLS.items() if name != "sentence to English"]


def test_deleting_the_old_translations_keeps_everything_else(root, person, wire, asked):
    english_pack()
    saved_by_1_8_0()
    (Path(dictionary.dict_dir()) / "nl-vi.phrases.sqlite-journal").write_bytes(b"left behind")
    save_as_this_person("của tôi")
    page = settings_page(root)
    asked.answer = lambda: False
    press(page, OLD)
    assert dictionary.has_shared_translations()
    asked.answer = lambda: True
    press(page, OLD)
    assert "mọi người dùng app trên máy này" in asked.questions[-1]
    assert not dictionary.has_shared_translations() and OLD not in shown(page)
    assert "nl-en.sqlite3" in files_in_dicts()
    assert not any("journal" in name for name in files_in_dicts())
    assert all("của tôi" in value for value in found_offline())
    assert wire.requests == []


delete_buttons = pytest.mark.parametrize("button", [OWN, OLD], ids=["own", "old"])
identity_cases = pytest.mark.parametrize(
    "asks, change", IDENTITY_CASES.values(), ids=IDENTITY_CASES.keys()
)


@delete_buttons
@identity_cases
def test_a_change_while_the_question_is_open_deletes_nothing(
    root, data, asked, asks, change, button
):
    for sign_in in PEOPLE.values():
        sign_in()
        save_as_this_person()
    saved_by_1_8_0()
    asks()
    before = files_in_dicts()
    page = settings_page(root)
    asked.answer = lambda: change() or True
    press(page, button)
    assert files_in_dicts() == before
    assert "chưa xóa gì" in shown(page)
    asked.answer = lambda: True
    press(page, button)  # the person who is here now can delete
    assert len(files_in_dicts()) == len(before) - 2
    assert "chưa xóa gì" not in shown(page)


@delete_buttons
def test_cancelling_deletes_nothing(root, person, asked, button):
    save_as_this_person()
    saved_by_1_8_0()
    before = files_in_dicts()
    page = settings_page(root)
    asked.answer = lambda: False
    press(page, button)
    assert files_in_dicts() == before and len(asked.questions) == 1
    assert "Chưa xóa được" not in shown(page) and "chưa xóa gì" not in shown(page)


@pytest.mark.parametrize("clear", ["clear_own_translations", "clear_shared_translations"])
def test_a_sign_in_waits_for_a_running_deletion(data, clear, monkeypatch):
    """The check and the deletion are one step."""
    save_as_this_person()
    saved_by_1_8_0()
    order = []
    thread = threading.Thread(target=lambda: (as_account("bob", 2), order.append("signed in")))
    remove = dictionary.os.remove

    def while_deleting(path):
        if "dicts" in Path(path).parts and not thread.ident:
            thread.start()
            thread.join(0.2)
            assert thread.is_alive()  # it waits for the deletion
            order.append("deleting")
        remove(path)

    monkeypatch.setattr(dictionary.os, "remove", while_deleting)
    getattr(dictionary, clear)(online_translation.context())
    thread.join(5)
    assert order == ["deleting", "signed in"]


@pytest.mark.parametrize("button", [OWN, OLD])
def test_a_file_that_cannot_be_deleted_is_reported(root, data, asked, button, monkeypatch):
    save_as_this_person()
    saved_by_1_8_0()
    page = settings_page(root)
    remove = dictionary.os.remove

    def in_use(path):
        if path.endswith("phrases.sqlite"):
            raise PermissionError("in use")
        remove(path)

    monkeypatch.setattr(dictionary.os, "remove", in_use)
    others = set(files_in_dicts())
    press(page, button)
    left = others - set(files_in_dicts())
    assert [name.rsplit("/")[-1] for name in left] == ["nl-vi.sqlite"]  # the rest is gone
    assert "Chưa xóa được hết" in shown(page)
    assert button in shown(page)  # to try again
    monkeypatch.setattr(dictionary.os, "remove", remove)
    press(page, button)
    assert "Chưa xóa được hết" not in shown(page) and button not in shown(page)


def test_a_result_of_ones_own_is_not_shown_to_the_next_person(root, data, wire, steps):
    as_account("alice", 1)
    save_as_this_person()
    pop = listening(root)
    press(pop, "Dịch câu")
    steps()
    as_account("bob", 2)
    steps()
    assert "xe đạp" not in shown(pop) and OUTDATED in shown(pop)
    press(pop, "Dịch câu")
    steps()
    steps()
    assert "xe đạp" not in shown(pop)
    assert notice(root) is not None  # bob has to decide, and nothing was sent
    assert wire.requests == []


# ---------- A deletion also counts for lookups that are under way ----------


def clear_own():
    dictionary.clear_own_translations(online_translation.context())


DELETIONS = {"all of mine": clear_own, "one language": lambda: remove_language("nl")}
deletions = pytest.mark.parametrize("delete", DELETIONS.values(), ids=DELETIONS.keys())


def own_files() -> list:
    return [name for name in files_in_dicts() if name.startswith("people/")]


@every_call
@deletions
def test_an_answer_after_a_deletion_is_not_saved(call, delete, person, wire):
    allow()
    dictionary._store_cache("nl", "huis", ["ngôi nhà"])
    wire.meanwhile = delete
    assert call(online_translation.permit())  # the learner still gets the answer
    assert own_files() == []
    assert online_translation.state() == online_translation.ALLOWED
    wire.meanwhile = lambda: None
    assert call(online_translation.permit())  # a new lookup sends and saves as before
    assert len(wire.requests) == 2 and len(own_files()) == 1
    call(online_translation.permit())
    assert len(wire.requests) == 2


@deletions
@pytest.mark.parametrize("moment", ["before the worker", "on its way", "before it is shown"])
@BUTTONS
def test_a_click_before_a_deletion_saves_nothing_after_it(
    root, person, wire, steps, delete, moment, button
):
    allow()
    pop = listening(root)
    press(pop, button)
    if moment == "before the worker":
        delete()
    elif moment == "on its way":
        wire.meanwhile = delete
    steps()
    wire.meanwhile = lambda: None
    if moment == "before it is shown":
        assert own_files()
        delete()
    steps()
    assert "xe đạp" in shown(pop)
    assert own_files() == []
    press(pop, button)
    steps()
    steps()
    assert len(wire.requests) == 2 and len(own_files()) == 1


@BUTTONS
def test_a_click_that_had_to_ask_first_is_still_older_than_a_deletion(
    root, person, wire, at_once, button
):
    pop = listening(root)
    press(pop, button)
    clear_own()  # while the notice is open
    press(notice(root), ALLOW)
    assert "xe đạp" in shown(pop) and len(wire.requests) == 1
    assert own_files() == []


@deletions
def test_a_new_lookup_does_not_wait_for_one_from_before_the_deletion(delete, person, wire):
    """The same text twice: the older answer arrives last and changes nothing."""
    allow()
    call = CALLS["word"]

    def delete_and_ask_again():
        wire.meanwhile = lambda: None
        delete()
        assert call(online_translation.permit()) == ["xe đạp"]
        dictionary._store_cache("nl", "fiets", ["câu trả lời mới"])

    wire.meanwhile = delete_and_ask_again
    assert call(online_translation.permit()) == ["xe đạp"]
    assert len(wire.requests) == 2
    assert call(None) == ["câu trả lời mới"]


def test_several_lookups_under_way_save_nothing_after_a_deletion(data, wire):
    allow()
    calls = [call for name, call in CALLS.items() if name != "word with headword"]

    def next_one():
        if calls:
            calls.pop()(online_translation.permit())
        else:
            clear_own()

    wire.meanwhile = next_one
    next_one()
    assert len(wire.requests) == 3
    assert own_files() == []


def test_a_real_thread_saves_nothing_after_a_deletion(data, wire):
    allow()
    sent, deleted = threading.Event(), threading.Event()

    def slow_network():
        sent.set()
        assert deleted.wait(5)

    wire.meanwhile = slow_network
    answers = []
    permit = online_translation.permit()
    thread = threading.Thread(target=lambda: answers.append(CALLS["word"](permit)))
    thread.start()
    assert sent.wait(5)
    clear_own()  # would hang here if a lock were held while the network is slow
    deleted.set()
    thread.join(5)
    assert answers == [["xe đạp"]]
    assert own_files() == []


def test_removing_one_language_leaves_lookups_in_another(data, wire):
    allow()
    wire.meanwhile = lambda: remove_language("nl")
    dictionary.lookup("Haus", "de", "vi", permit=online_translation.permit())
    assert own_files() == ["people/guest/de-vi.sqlite"]


def test_a_deletion_does_not_touch_the_lookups_of_others(data, wire):
    as_guest()
    clear_own()
    as_account("alice", 1)
    allow()
    CALLS["word"](online_translation.permit())
    as_account("bob", 2)
    clear_own()
    remove_language("nl")
    assert own_files() == ["people/account-1/nl-vi.sqlite"]


def test_a_cancelled_or_outdated_deletion_does_not_stop_saving(root, data, wire, asked):
    as_account("alice", 1, True)
    save_as_this_person()
    page = settings_page(root)
    earlier = online_translation.context()

    def nothing_deleted():
        asked.answer = lambda: False
        press(page, OWN)
        same_account_again()
        with pytest.raises(dictionary.OnlineLookupOutdated):
            dictionary.clear_own_translations(earlier)

    nothing_deleted()
    dictionary.lookup("huis", "nl", "vi", permit=online_translation.permit())
    assert dictionary.lookup("huis", "nl", "vi") == ["xe đạp"]


def test_a_language_removed_for_somebody_else_keeps_my_translations(data):
    as_guest()
    save_as_this_person()
    before = files_in_dicts()
    as_account("alice", 1)
    asked_by = online_translation.context()
    as_guest()  # for example, the session ended meanwhile
    dictionary.remove_language("nl", asked_by)
    assert files_in_dicts() == before


FOREIGN = [
    "notes.txt",
    "my-vi.sqlite",
    "nl-vi.sqlite.bak",
    "old nl-vi.sqlite",
    "nl-fr.phrases.sqlite",
    "nl-en.sqlite3",
    "nl-en.sqlite3.part",
    "folder/nl-vi.sqlite",
]
SIDECARS = ["nl-vi.sqlite-journal", "nl-vi.sqlite-wal", "nl-en.phrases.sqlite-shm"]


@pytest.mark.parametrize("which", ["own", "shared"])
def test_only_translation_files_and_their_sidecars_are_deleted(which, data):
    save_as_this_person()
    saved_by_1_8_0()
    folder = data / "dicts" / ("people/guest" if which == "own" else ".")
    other = data / "dicts" / ("." if which == "own" else "people/guest")
    for name in FOREIGN + SIDECARS:
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_bytes(b"synthetic")
    untouched = sorted(path.name for path in other.glob("*.sqlite"))
    clear = getattr(dictionary, f"clear_{which}_translations")
    clear(online_translation.context())
    left = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
    left = [name for name in left if not name.startswith("people/")]
    assert left == sorted(FOREIGN)
    assert sorted(path.name for path in other.glob("*.sqlite")) == untouched
    has = getattr(dictionary, f"has_{which}_translations")
    assert not has()


def test_the_sidecars_of_a_file_that_stays_are_kept(data, monkeypatch):
    """SQLite may need the journal to repair the database."""
    save_as_this_person()
    folder = data / "dicts" / "people" / "guest"
    (folder / "nl-vi.sqlite-journal").write_bytes(b"synthetic")
    remove = dictionary.os.remove

    def in_use(path):
        if path.endswith("nl-vi.sqlite"):
            raise PermissionError("in use")
        remove(path)

    monkeypatch.setattr(dictionary.os, "remove", in_use)
    with pytest.raises(OSError):
        clear_own()
    assert sorted(path.name for path in folder.iterdir()) == [
        "nl-vi.sqlite",
        "nl-vi.sqlite-journal",
    ]
