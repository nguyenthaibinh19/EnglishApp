"""Decision D3 is open: no word or sentence may leave the computer for MyMemory.

Every test here replaces the network, so nothing real is contacted. The wire
records each attempt, also one made on a worker thread or swallowed by a caller.
"""

from __future__ import annotations

import io
import json
import re
import socket
import sqlite3
import tkinter as tk
import urllib.parse
import urllib.request
from pathlib import Path
from tkinter import ttk

import pytest

import config
import dictionary
import language_setup
import ui_common
import word_lookup_overlay

APP = Path(dictionary.__file__).parent
HOST = "api.mymemory.translated.net"
LANGUAGES = ("nl", "en", "de", "fr", "es", "it", "pt")
SENTENCE = "Ik fiets morgen naar mijn dokter in Utrecht."


class Wire:
    def __init__(self):
        self.requests = []

    def urlopen(self, request, *_args, **_kwargs):
        self.requests.append(getattr(request, "full_url", request))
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


def test_online_lookups_ship_switched_off():
    source = (APP / "dictionary.py").read_text(encoding="utf-8")
    assert re.findall(r"^ONLINE_LOOKUP_APPROVED = .*$", source, re.M) == [
        "ONLINE_LOOKUP_APPROVED = False"
    ]
    # No other product file may assign it.
    for path in APP.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert path.name == "dictionary.py" or not re.search(
            r"ONLINE_LOOKUP_APPROVED\s*=[^=]", text
        ), path


def test_one_function_knows_the_address():
    for path in APP.rglob("*.py"):
        count = path.read_text(encoding="utf-8").count("mymemory.translated.net")
        assert count == (1 if path.name == "dictionary.py" else 0), path


# ---------- Every way in ----------


CALLS = {
    "word": lambda: dictionary.lookup("fiets", "nl", "vi"),
    "word with headword": lambda: dictionary.lookup_with_headword("fiets", "nl", "vi"),
    "sentence to Vietnamese": lambda: dictionary.translate_sentence(SENTENCE, "nl", "vi"),
    "sentence to English": lambda: dictionary.translate_sentence(SENTENCE, "nl", "en"),
}


@pytest.mark.parametrize("call", CALLS.values(), ids=CALLS.keys())
def test_nothing_is_sent_even_when_asked_again(call, person, wire):
    for _ in range(3):
        with pytest.raises(dictionary.OnlineLookupBlocked) as error:
            call()
        assert "tra cứu trực tuyến đang tắt" in str(error.value)
    assert wire.requests == []


@pytest.mark.parametrize("call", CALLS.values(), ids=CALLS.keys())
def test_the_wire_would_have_caught_it(call, data, wire, monkeypatch):
    """Without the block the same calls do reach the mock, so the tests above mean something."""
    monkeypatch.setattr(dictionary, "ONLINE_LOOKUP_APPROVED", True)
    call()
    assert [urllib.parse.urlsplit(url).hostname for url in wire.requests] == [HOST]


def test_quiz_meaning_stays_quiet(person, wire):
    assert dictionary.learner_gloss("fiets", "nl") == ""
    assert wire.requests == []


@pytest.mark.parametrize("source", LANGUAGES)
def test_no_sample_word_is_sent_for_a_language(source, data, wire):
    progress = []
    assert dictionary.is_ready(source, "vi")
    dictionary.install(source, "vi", progress.append)
    assert progress == [1]
    assert wire.requests == []


# ---------- Local lookup keeps working ----------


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
    """Removing a language still deletes its saved meanings, and adding it back sends nothing."""
    dictionary._store_cache("nl", "fiets", ["xe đạp"])
    dictionary._phrase_put("nl", "vi", SENTENCE, "Mai tôi đạp xe.")
    dictionary.remove_language("nl")
    assert not list(Path(dictionary.dict_dir()).iterdir())
    dictionary.install("nl", "vi")
    with pytest.raises(dictionary.OnlineLookupBlocked):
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


def test_study_page_start_and_language_changes_send_nothing(root, person, wire, monkeypatch):
    from main import StudyMasterApp

    app = StudyMasterApp(root)
    monkeypatch.setattr(
        app, "_download_pairs", lambda pairs: pytest.fail(f"asked to download {pairs}")
    )
    app._ensure_missing_dictionaries()
    app.add_var.set(next(v for v in app.add_box.cget("values") if "Đức" in str(v)))
    app._on_add_language()
    assert config.study_codes() == ["nl", "de"]
    assert "hiện chưa tra lại được" in shown(app._shell)
    app._remove_language("de")
    assert "chưa có từ điển" not in app.warning_label.cget("text")
    assert wire.requests == []


@pytest.mark.parametrize("button", ["Dịch từ", "Dịch câu"])
def test_listening_buttons_explain_and_send_nothing(root, person, wire, at_once, button):
    pop = word_lookup_overlay.open_word_action_overlay(
        root,
        word="fiets",
        x_root=10,
        y_root=10,
        language_code="nl",
        native_code="vi",
        sentence_provider=lambda: SENTENCE,
    )
    press(pop, button)
    assert "tra cứu trực tuyến đang tắt" in shown(pop)
    assert wire.requests == []


@pytest.mark.parametrize("button", ["Dịch từ", "Dịch câu", "Lưu từ"])
def test_reading_buttons_explain_and_send_nothing(
    root, person, wire, at_once, button, monkeypatch
):
    from progress import Progress
    from test_reading_lemmatization import _make_minimal_reading_app
    from vocab_store import VocabStore

    folder = Path(config.data_dir())
    store = VocabStore(str(folder / "vocab.json"))
    app = _make_minimal_reading_app(root, store, Progress(str(folder / "progress.json")))
    passage = tk.Text(root)
    passage.insert("1.0", SENTENCE)
    passage.pack()

    def drive(pop):
        press(pop, button)
        assert "tra cứu trực tuyến đang tắt" in shown(pop)
        # Typing the meaning is the way on, and it needs no network.
        pop._meaning_var.set("xe đạp")
        press(pop, "Lưu từ")
        pop.destroy()

    monkeypatch.setattr(root, "wait_window", drive)
    app._open_word_popup(passage, "fiets", "1.3", "1.8", "1.4", 100, 100)
    assert store.count() == 1
    assert wire.requests == []
