"""EXPERIMENT (v1.8.0 MSIX spike)."""
import json
import os

import pytest

import distribution
import store_migration


@pytest.mark.parametrize("says,family,expected", [
    ("direct", "", "direct"),
    ("store", "LangStudyGuard.Spike_abc", "store"),
    ("store", "", None),
    ("direct", "LangStudyGuard.Spike_abc", None),
    ("store", "Someone.Else_abc", None),
])
def test_build_and_windows_must_agree(says, family, expected):
    if expected:
        assert distribution.decide(says, family) == expected
    else:
        with pytest.raises(distribution.DistributionMismatch):
            distribution.decide(says, family)


def _direct(root):
    for name, text in {
        "languages/nl/vocab.json": "[1]", "languages/nl/attempts.jsonl": "{}\n",
        "languages/nl/cache/x.db": "cache", "accounts/7/account_study.db": "SECRET",
        "emergency_credential.dat": "SECRET", "settings.json": json.dumps(
            {"native": "vi", "account_token": "SECRET", "screen_lock": True,
             "fox_reminder": {"enabled": True}, "study_languages": ["nl"]}),
    }.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def _files(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_copy_takes_only_the_list(tmp_path):
    source, target = tmp_path / "direct", tmp_path / "store" / "langstudyguard"
    target.parent.mkdir()
    _direct(source)
    before = _files(source)
    store_migration.copy(str(source), str(target))
    assert _files(source) == before
    copied = _files(target)
    assert set(copied) == {os.path.join("languages", "nl", "vocab.json"),
                           os.path.join("languages", "nl", "attempts.jsonl"), "settings.json"}
    assert json.loads(copied["settings.json"]) == {"native": "vi", "study_languages": ["nl"]}
    assert not any(b"SECRET" in data for data in copied.values())


def test_a_stopped_copy_leaves_nothing_and_can_be_retried(tmp_path):
    source, target = tmp_path / "direct", tmp_path / "store" / "langstudyguard"
    target.parent.mkdir()
    _direct(source)

    def stop(_name):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        store_migration.copy(str(source), str(target), after_file=stop)
    assert not target.exists()
    store_migration.copy(str(source), str(target))
    assert target.is_dir()
    with pytest.raises(FileExistsError):
        store_migration.copy(str(source), str(target))
