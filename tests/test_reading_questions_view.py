"""What a learner sees in the Reading questions: whole texts, one label, a moving page."""

from __future__ import annotations

import tkinter as tk

import pytest

import config
import reading_schema
import reading_source
from reading_app import ReadingApp

LONG = "Noor en de verteller wonen al zes maanden samen in een klein huis aan de gracht. " * 2
GROUPS = [
    {
        "type": "multiple_choice_single",
        "questions": [
            {
                "number": 1,
                "text": LONG,
                "options": [{"key": "A", "text": LONG}, {"key": "B", "text": "Met de auto"}],
                "answer": "A",
            }
        ],
    },
    {
        "type": "true_false_notgiven",
        "questions": [{"number": 2, "text": "De bus is laat.", "answer": "FALSE"}],
    },
]


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


@pytest.fixture(params=["vi", "en"])
def app(request, tmp_path, monkeypatch):
    (tmp_path / "settings.json").write_text(
        f'{{"native": "{request.param}", "study_languages": ["nl"], "language": "nl"}}',
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "SETTINGS_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    config.reload()
    groups = [reading_schema.normalize_group(group) for group in GROUPS]
    test = {
        "title": "Het huis",
        "level": "A2",
        "source": "ai",
        "passage": "Noor woont in Utrecht.",
        "translation": "",
        "groups": groups,
    }
    monkeypatch.setattr(reading_source, "build_test", lambda *_a, **_k: test)
    root = tk.Tk()
    root.withdraw()
    window = tk.Toplevel(root)
    reading = ReadingApp(window, locked=False)
    reading._on_test_ready(test)
    for _ in range(5):
        root.update()
    yield reading
    root.destroy()


def boxes(app, start):
    return [
        w
        for w in walk(app._question_scroller)
        if isinstance(w, tk.Text) and w.get("1.0", "end-1c").startswith(start)
    ]


def test_long_questions_and_answers_are_shown_whole(app):
    found = boxes(app, "Noor en de verteller")
    assert len(found) == 2
    for box in found:
        assert box.dlineinfo("end-1c") is not None
        assert int(box.cget("height")) > 1


def test_true_false_shows_each_label_once(app):
    radios = [w for w in walk(app._question_scroller) if type(w).__name__ == "CTkRadioButton"]
    assert [w.cget("text") for w in radios] == ["A", "B", "", "", ""]
    assert [w.cget("value") for w in radios[2:]] == ["TRUE", "FALSE", "NOT GIVEN"]


def test_a_click_on_the_words_answers_true_false(app):
    box = boxes(app, "FALSE")[0]
    box.event_generate("<Button-1>", x=5, y=5)
    assert app.group_states[1]["vars"][0].get() == "FALSE"
    assert app._word_popup is None


def test_wheel_over_a_question_moves_like_the_rest_of_the_page(app, monkeypatch):
    seen = []
    monkeypatch.setattr(app._question_scroller, "_mouse_wheel_all", seen.append)
    event = tk.Event()
    assert app._scroll_questions(event) == "break"
    assert seen == [event]
