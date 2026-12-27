"""What learners read: plain sync states, plain dates, readable settings."""

from __future__ import annotations

from datetime import date

import pytest

import account_session
import config
import friendly_time


@pytest.fixture(params=["vi", "en"])
def native(request, monkeypatch):
    monkeypatch.setattr(config, "native_code", lambda: request.param)
    return request.param


STATES = ("Synced", "Partial", "Pending", "Offline", "Conflict", "Guest / Disabled", "Unavailable", "???", "")


def test_only_synced_claims_the_account_has_the_data(native):
    saved = account_session.friendly_sync("Synced").sentence
    for state in STATES[1:]:
        view = account_session.friendly_sync(state)
        assert view.short and view.sentence
        assert view.sentence != saved
        assert view.short != account_session.friendly_sync("Synced").short


def test_sync_copy_has_no_internal_words(native):
    for state in STATES:
        view = account_session.friendly_sync(state)
        text = f"{view.short} {view.sentence}".lower()
        for word in ("client", "server", "máy chủ", "cloud sync", "production", "guest", "local"):
            assert word not in text


def test_account_name_hides_the_numeric_id(monkeypatch):
    monkeypatch.setattr(config, "_read_settings", lambda: {"account_username": "ada"})
    monkeypatch.setattr(config, "account_user_id", lambda: 7)
    monkeypatch.setattr(account_session, "is_signed_in", lambda: True)
    assert account_session.account_display_name() == "ada"


def test_support_details_keep_the_facts_support_needs(monkeypatch):
    import support_info

    monkeypatch.setattr(config, "_read_settings", lambda: {"account_username": "ada"})
    monkeypatch.setattr(config, "account_user_id", lambda: 7)
    monkeypatch.setattr(account_session, "is_signed_in", lambda: True)
    monkeypatch.setattr(account_session, "describe_cloud_sync", lambda: ("Pending", "waiting"))
    text = support_info.support_info_text()
    assert "ada (id 7)" in text
    assert "Cloud Sync status: Pending" in text
    assert "Runtime environment:" in text
    assert "token" not in text.lower()


def test_friendly_days(native):
    today = date(2026, 12, 23)
    names = [
        friendly_time.friendly_iso_day(value, today=today)
        for value in ("2026-12-23", "2026-12-22", "2026-12-24", "2026-12-19", "2025-12-19")
    ]
    if native == "vi":
        assert names == ["Hôm nay", "Hôm qua", "Ngày mai", "Thứ Bảy 19/12", "19/12/2025"]
    else:
        assert names == ["Today", "Yesterday", "Tomorrow", "Sat 19 Dec", "19 Dec 2025"]
    assert friendly_time.friendly_iso_day("t") == "t"
    assert friendly_time.friendly_moment("t") == ""


def test_preferences_are_described_without_json(native):
    from prefs_conflict_app import describe_preferences

    text = describe_preferences(
        {
            "study_languages": ["nl", "zz"],
            "native": "vi",
            "reading_level": "A2",
            "activities": {"reading": True, "listening": False},
        }
    )
    assert config.language_name("nl") in text
    assert "A2" in text
    for raw in ("{", "study_languages", "zz", "True"):
        assert raw not in text
    assert describe_preferences({})
