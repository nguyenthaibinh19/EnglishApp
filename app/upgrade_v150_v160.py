"""v1.5.0 → v1.6.0 upgrade/rollback design helpers (synthetic fixtures only).

Does not touch installed EXE, real emergency credentials, or production AppData.
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# New local files introduced by Adaptive / sentence skill work.
NEW_LOCAL_FILES = (
    "practice_records.db",
    "sentence_skill_records.db",
)

# Existing v1.5.0-format artifacts that must survive upgrade.
LEGACY_LOCAL_FILES = (
    "settings.json",
    "vocab.json",
    "progress.json",
    "attempts.jsonl",
)


@dataclass
class UpgradeProbeResult:
    ok: bool
    preserved: list[str] = field(default_factory=list)
    new_files_present: list[str] = field(default_factory=list)
    rollback_ignorable: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def seed_v150_guest_fixture(root: Path, *, language: str = "nl") -> Path:
    """Create a synthetic v1.5.0-shaped guest tree under an isolated root."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    settings = {
        "native": "vi",
        "study_languages": [language],
        "language": language,
        "ui_language": "en",
        "reading_enabled": False,
        "listening_enabled": False,
        "environment": "development",
        # Device-local voice preference shape (not synced).
        "listening_voice_tokens": {language: "synthetic-voice-token"},
    }
    (root / "settings.json").write_text(
        json.dumps(settings, indent=2), encoding="utf-8"
    )
    lang = root / "languages" / language
    lang.mkdir(parents=True, exist_ok=True)
    vocab = [
        {
            "id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1",
            "word": "huis",
            "meaning": "house",
            "alternatives": [],
            "examples": [],
        },
        {
            "id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa2",
            "word": "boek",
            "meaning": "book",
            "alternatives": [],
            "examples": [],
        },
    ]
    (lang / "vocab.json").write_text(
        json.dumps(vocab, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (lang / "progress.json").write_text(
        json.dumps({"words": {}}, indent=2), encoding="utf-8"
    )
    (lang / "attempts.jsonl").write_text("", encoding="utf-8")
    # Pending sync placeholder for account-shaped trees (guest has none).
    return root


def seed_v150_account_fixture(root: Path, *, user_id: int = 42) -> Path:
    """Synthetic account-shaped tree with local account_study placeholder."""
    root = seed_v150_guest_fixture(root)
    settings = json.loads((root / "settings.json").read_text(encoding="utf-8"))
    settings["account_username"] = "synthetic_owner"
    settings["account_user_id"] = int(user_id)
    # Token placeholder — never a real credential.
    settings["account_token"] = ""
    (root / "settings.json").write_text(
        json.dumps(settings, indent=2), encoding="utf-8"
    )
    accounts = root / "accounts" / str(user_id)
    accounts.mkdir(parents=True, exist_ok=True)
    # Empty placeholder file representing schema presence without real DB bytes.
    (accounts / "account_study.db").write_bytes(b"")
    (accounts / "pending_sync_events.jsonl").write_text(
        json.dumps({"type": "synthetic_pending", "revision": 1}) + "\n",
        encoding="utf-8",
    )
    return root


def simulate_non_destructive_upgrade(root: Path, *, language: str = "nl") -> UpgradeProbeResult:
    """Add new v1.6.0 local files beside legacy artifacts without rewriting them."""
    root = Path(root)
    lang = root / "languages" / language
    before = {
        name: (lang / name).read_bytes() if (lang / name).is_file() else None
        for name in ("vocab.json", "progress.json", "attempts.jsonl")
    }
    settings_before = (root / "settings.json").read_text(encoding="utf-8")

    # Touch new files (empty sqlite headers not required for the probe).
    (lang / "practice_records.db").write_bytes(b"")
    (lang / "sentence_skill_records.db").write_bytes(b"")

    preserved = []
    for name, prior in before.items():
        now = (lang / name).read_bytes() if (lang / name).is_file() else None
        if prior == now:
            preserved.append(name)
    if (root / "settings.json").read_text(encoding="utf-8") == settings_before:
        preserved.append("settings.json")

    new_present = [
        name
        for name in NEW_LOCAL_FILES
        if (lang / name).is_file()
    ]
    return UpgradeProbeResult(
        ok=len(preserved) == 4 and len(new_present) == 2,
        preserved=preserved,
        new_files_present=new_present,
        rollback_ignorable=list(NEW_LOCAL_FILES),
        notes=[
            "v1.5.0 reader can ignore practice_records.db and sentence_skill_records.db.",
            "Rollback leaves new files in place as inert extras; legacy vocab/progress/attempts unchanged.",
            "Emergency credential configuration is not modified by this probe.",
        ],
    )


def demonstrate_rollback_compatibility(root: Path, *, language: str = "nl") -> UpgradeProbeResult:
    """Show that removing awareness of new files still leaves legacy data readable."""
    root = Path(root)
    lang = root / "languages" / language
    readable = []
    for name in LEGACY_LOCAL_FILES:
        if name == "settings.json":
            path = root / name
        else:
            path = lang / name
        if path.is_file():
            # Force a read to prove non-destructive survival.
            path.read_bytes()
            readable.append(name)
    ignorable = [
        name for name in NEW_LOCAL_FILES if (lang / name).is_file()
    ]
    return UpgradeProbeResult(
        ok=set(readable) >= {"settings.json", "vocab.json", "progress.json", "attempts.jsonl"},
        preserved=readable,
        new_files_present=ignorable,
        rollback_ignorable=ignorable,
        notes=["Previous version can open guest vocabulary without understanding new DBs."],
    )
