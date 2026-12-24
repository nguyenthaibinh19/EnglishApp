"""The Microsoft Store app next to the direct app of the same Windows user (ADR-031).

The two never run together. At its first start the Store app offers to copy study data from
the direct app. The files of the direct app are only read.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import tkinter as tk
from tkinter import messagebox

import brand
import config
import distribution
import languages
import single_instance

# Only these are ever copied. No account, token, device id, unsent change, emergency code or
# consent is in them. A database comes with its journal, which it may need to repair itself.
STUDY_FILES = ("vocab.json", "progress.json")
HISTORY_FILE = "attempts.jsonl"
DATABASES = ("practice_records.db", "sentence_skill_records.db")
STAGING = "copy.partial"

_direct_place = None


def take_direct_place(system=None) -> bool:
    """Hold the name of the direct app while this app runs. False: the direct app is open.

    A direct app that starts later then finds its place taken, and does not open a second
    study window or lock.
    """
    global _direct_place
    system = system or single_instance.WindowsSystem()
    try:
        mutex = system.mutex(single_instance.object_name(distribution.direct_data_root()))
        if system.wait([mutex], 0) is None:
            return False
    except OSError:
        return False
    _direct_place = mutex
    return True


def start() -> bool:
    """Call before any study data is made. False: this start has to end."""
    if not distribution.is_store():
        return True
    while not take_direct_place():
        if "--lock" in sys.argv:
            return False  # both start with Windows: the direct app is already there
        if not _ask(
            messagebox.askretrycancel,
            "Bản LangStudyGuard tải từ trang web đang mở. Hãy đóng bản đó trước "
            "(kể cả ở biểu tượng cáo góc màn hình), rồi bấm Thử lại.",
            "The LangStudyGuard from the website is open. Close that one first "
            "(also behind the fox icon in the corner of the screen), then press Retry.",
        ):
            return False
    return _offer_copy()


def _offer_copy() -> bool:
    source, target = distribution.direct_data_root(), config.data_dir()
    if os.path.lexists(os.path.join(target, "languages")) or not study_files(source, True):
        return True
    unsent, history_sent = account_facts(source)
    vi = (
        "Máy này đã có LangStudyGuard tải từ trang web. "
        "Chép từ vựng và tiến độ học từ bản đó sang bản này?\n\n"
        "Có: chép sang. Dữ liệu cũ giữ nguyên.\n"
        "Không: bắt đầu từ đầu. App sẽ không hỏi lại.\n"
        "Hủy: đóng app và hỏi lại lần sau.\n\n"
        "Tài khoản, mã thoát khẩn cấp và các lựa chọn khóa màn hình không được chép."
    )
    en = (
        "This PC already has the LangStudyGuard from the website. "
        "Copy its words and study progress into this app?\n\n"
        "Yes: copy them. The old data stays as it is.\n"
        "No: start fresh. The app will not ask again.\n"
        "Cancel: close the app and ask next time.\n\n"
        "Your sign-in, emergency code and screen lock choices are not copied."
    )
    if history_sent and set(study_files(source, True)) != set(study_files(source, False)):
        vi += (
            "\n\nLịch sử các câu đã trả lời ở lại bản cũ, vì có thể tài khoản đã có. "
            "Câu nào chưa gửi lên tài khoản cũng ở lại đó."
        )
        en += (
            "\n\nYour answer history stays in the old app, because your account may already "
            "have it. Answers that were never sent to your account stay there too."
        )
    if unsent:
        vi += (
            "\n\nBản cũ có thể còn thay đổi chưa gửi lên tài khoản. "
            "Hãy mở bản cũ khi có mạng trước khi gỡ nó."
        )
        en += (
            "\n\nThe old app may still hold changes that are not in your account yet. "
            "Open it once while online before you remove it."
        )
    answer = _ask(messagebox.askyesnocancel, vi, en)
    if answer is None:
        return False
    while answer:
        try:
            copy_study_data(source, target, with_history=not history_sent)
            config.reload()
            return True
        except OSError:
            if not _ask(
                messagebox.askretrycancel,
                "Chưa chép được. Dữ liệu cũ vẫn nguyên vẹn. Thử lại?",
                "The copy did not work. The old data is unchanged. Try again?",
            ):
                return False
    return True


def _ask(question, vi: str, en: str):
    # At the first start nobody has chosen a language yet.
    text = config.ui(vi, en) if config.native_chosen() else f"{vi}\n\n———\n\n{en}"
    root = tk.Tk()
    try:
        root.withdraw()
        return question(brand.NAME, text, parent=root)
    finally:
        root.destroy()


# ---------- the copy ----------


def study_files(source: str, with_history: bool) -> list[str]:
    names = list(STUDY_FILES) + ([HISTORY_FILE] if with_history else [])
    names += [base + end for base in DATABASES for end in ("", "-journal", "-wal")]
    return [
        path
        for code in languages.codes()
        for name in names
        if os.path.isfile(os.path.join(source, path := os.path.join("languages", code, name)))
    ]


def copy_study_data(source: str, target: str, *, with_history: bool) -> None:
    """All or nothing: ``languages`` appears complete, by one rename, as the last step."""
    staging = os.path.join(target, STAGING)
    if os.path.lexists(staging):
        shutil.rmtree(staging)  # an earlier try that did not finish
    for name in study_files(source, with_history):
        original, copy = os.path.join(source, name), os.path.join(staging, name)
        os.makedirs(os.path.dirname(copy), exist_ok=True)
        before = _digest(original)
        shutil.copyfile(original, copy)
        if not before == _digest(copy) == _digest(original):
            raise OSError(f"{name} changed while it was copied")
    choices = _study_choices(source)
    if choices:
        with config.edit_settings() as payload:
            payload.update(choices)
    os.rename(os.path.join(staging, "languages"), os.path.join(target, "languages"))
    os.rmdir(staging)


def _digest(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _study_choices(source: str) -> dict:
    """What to study, in which language. Never a consent or anything about an account."""
    try:
        with open(os.path.join(source, "settings.json"), encoding="utf-8") as handle:
            old = json.load(handle)
    except (OSError, ValueError):
        return {}
    if not isinstance(old, dict):
        return {}
    known, choices = set(languages.codes()), {}
    if old.get("native") in ("vi", "en"):
        choices["native"] = old["native"]
    if old.get("language") in known:
        choices["language"] = old["language"]
    studied = old.get("study_languages")
    if isinstance(studied, list):
        studied = [code for code in studied if isinstance(code, str) and code in known]
        if studied:
            choices["study_languages"] = studied
    activities = old.get("activities")
    if isinstance(activities, dict):
        ids = [activity["id"] for activity in config.OPTIONAL_ACTIVITIES]
        choices["activities"] = {
            name: activities[name] for name in ids if isinstance(activities.get(name), bool)
        }
    return choices


def account_facts(source: str) -> tuple[bool, bool]:
    """``(unsent changes, answer history already sent)`` of the accounts in the direct app.

    History that an account already has must not come along: this app has a new ledger, so
    sending it again would count every answer twice. When in doubt both are True.
    """
    unsent = sent = False
    root = os.path.join(source, "accounts")
    try:
        users = os.listdir(root)
    except FileNotFoundError:
        return False, False
    except OSError:
        return True, True
    for user in users:
        database = os.path.join(root, user, "account_study.db")
        if not os.path.isfile(database):
            continue
        # Opening a database can change it, so look at a copy.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            copy = os.path.join(folder, "look.db")
            connection = None
            try:
                for end in ("", "-journal", "-wal"):
                    if os.path.isfile(database + end):
                        shutil.copyfile(database + end, copy + end)
                connection = sqlite3.connect(copy)
                unsent |= _any(connection, "SELECT 1 FROM outbox WHERE state IN ('pending', 'conflict')")
                sent |= _any(connection, "SELECT 1 FROM legacy_import_ledger")
            except (OSError, sqlite3.Error):
                return True, True
            finally:
                if connection is not None:
                    connection.close()
    return unsent, sent


def _any(connection, query: str) -> bool:
    return connection.execute(query + " LIMIT 1").fetchone() is not None
