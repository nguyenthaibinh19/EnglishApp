"""AI text is labelled and can be reported (ADR-032). Nothing is sent in these tests."""

from __future__ import annotations

import os
import tkinter as tk
from types import SimpleNamespace
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

import ai_notice
import config
import home_app
import listening_app
import quiz_app
import ui_common
from listening import ListeningItem
from listening_source import bundled_listening_item
from test_screen_lock_setting import code, root, with_text  # noqa: F401 - fixtures

REPORT = ("Báo cáo nội dung AI", "Report AI content")
OPEN_EMAIL = ("Mở email", "Open my email")
SAVE = ("Lưu báo cáo", "Save the report")
PRIVACY = ("Chính sách quyền riêng tư", "Privacy Policy")


@pytest.fixture
def opened(monkeypatch):
    links = []
    monkeypatch.setattr(os, "startfile", links.append, raising=False)
    return links


def press_next(window, labels):
    def press():
        found = with_text(window, *labels)
        if found:
            found[0].invoke()
            for child in list(window.winfo_children()):
                if isinstance(child, tk.Toplevel):
                    child.destroy()
        else:
            window.after(20, press)

    window.after(20, press)


def body_of(link):
    assert urlsplit(link).scheme == "mailto" and urlsplit(link).path == ai_notice.REPORT_ADDRESS
    return parse_qs(urlsplit(link).query)["body"][0]


def test_report_holds_the_text_and_nothing_personal(root):
    config.save_account("anna@example.org", "secret-token", user_id=512377)
    report = ai_notice.report_text("reading", "offensive", " my note ", "Bad text")
    config.clear_account()  # the token also lives outside the settings file
    for part in ("reading", "offensive", "my note", "Bad text", "nl"):
        assert part in report
    for part in ("anna", "secret-token", "512377", os.path.basename(config.data_dir())):
        assert part not in report


def test_a_long_report_is_not_cut_silently(root):
    link, whole = ai_notice.mail_link("ngắn & đủ\nhai dòng")
    assert whole and body_of(link) == "ngắn & đủ\r\nhai dòng"
    link, whole = ai_notice.mail_link("ế" * 2000)
    assert not whole and len(link) <= ai_notice._MAX_LINK and "Ctrl+V" in unquote(link)


def test_report_button_opens_the_learners_own_email(root, opened):
    ai_notice.add_row(root, ai_notice.READING, lambda: "Bad text")
    press_next(root, OPEN_EMAIL)
    with_text(root, *REPORT)[0].invoke()
    assert len(opened) == 1 and "Bad text" in body_of(opened[0])


def test_no_email_program_leaves_a_copy(root, monkeypatch):
    def fail(_link):
        raise OSError

    said = []
    monkeypatch.setattr(os, "startfile", fail, raising=False)
    assert ai_notice.send(root, "the report", said.append) is False
    assert root.clipboard_get() == "the report" and ai_notice.REPORT_ADDRESS in said[0]


def test_locked_page_keeps_the_report_for_settings(root, opened):
    guard = ui_common.ScreenGuard(root, enabled=True)
    assert guard.locks_the_user()
    ai_notice.add_row(root, ai_notice.READING, lambda: "Bad text")
    press_next(root, SAVE)
    with_text(root, *REPORT)[0].invoke()
    assert opened == [] and guard.locks_the_user() and guard._suspend_depth == 0
    assert len(ai_notice.saved_reports()) == 1

    page = tk.Frame(root)
    ai_notice.add_settings(page)
    with_text(page, "Mở email cho báo cáo đầu", "Open email for the first one")[0].invoke()
    assert "Bad text" in body_of(opened[0])
    assert ai_notice.saved_reports()  # opening an email is not sending it
    with_text(page, "Xóa báo cáo đó", "Remove that one")[0].invoke()
    assert ai_notice.saved_reports() == []


def test_a_damaged_file_of_saved_reports_is_empty(root):
    with open(ai_notice._saved_path(), "w", encoding="utf-8") as handle:
        handle.write("{broken")
    assert ai_notice.saved_reports() == []
    ai_notice.save_for_later("one")
    assert ai_notice.saved_reports() == ["one"]


def test_settings_link_the_privacy_policy(root, opened):
    home = home_app.FreeHome(root)
    home._open_settings()
    with_text(home._settings_dialog, *PRIVACY)[0].invoke()
    assert opened == ["https://langstudyguard.com/privacy"]
    home._close_settings()


def test_sign_in_page_links_the_privacy_policy(root, opened):
    import setup_wizard

    setup_wizard._form(root, lambda: None)
    with_text(root, *PRIVACY)[0].invoke()
    assert opened == [ai_notice.PRIVACY_URL]


@pytest.mark.parametrize("by_ai", [True, False])
def test_listening_labels_only_ai_exercises(root, by_ai):
    item = bundled_listening_item("nl", native_code=config.native_code())
    if by_ai:
        item = ListeningItem(text="Hidden words", question="Wat?", answer="x", meaning="m")
    page = SimpleNamespace(
        session=SimpleNamespace(item=item, answered=False), language_code="nl"
    )
    assert listening_app.ListeningApp._written_by_ai(page) is by_ai
    if by_ai:
        assert listening_app.ListeningApp._ai_text(page) == "Wat?"  # not a hint
        page.session.answered = True
        assert "Hidden words" in listening_app.ListeningApp._ai_text(page)


def test_sentence_feedback_is_labelled(root, monkeypatch):
    reported = []
    monkeypatch.setattr(ai_notice, "open_report", lambda _p, what, text: reported.append((what, text)))
    page = SimpleNamespace(container=root, _grade_sentence=lambda: None, _leave_practice=lambda: None)
    view = quiz_app.VocabQuizApp._build_practice_view(page)
    assert not page._ai_row.winfo_manager()
    page.practice_mode = "free"
    page.grade_button.configure(state="disabled")
    quiz_app.VocabQuizApp._on_sentence_graded(page, {
        "is_correct_usage": False, "score": 0.4, "feedback_vi": "Feedback",
        "corrected_sentence": "Fixed", "suggested_sentence": "",
    })
    assert page._ai_row.winfo_manager()
    with_text(view, *REPORT)[0].invoke()
    assert reported[0][0] == ai_notice.SENTENCE
    assert "Feedback" in reported[0][1] and "Fixed" in reported[0][1]
