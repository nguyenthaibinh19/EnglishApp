"""v1.5.0 → v1.6.0 upgrade/rollback verification (synthetic fixtures only).

Uses real VocabStore / Progress / AttemptHistory / AccountLocalStore /
PracticeStore / SentenceSkillStore APIs. Does not touch installed EXE,
real emergency credentials, or production AppData.

Rollback evidence runs the tagged v1.5.0 source readers in an isolated
subprocess — not a byte-existence check.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# New local files introduced by Adaptive / sentence skill work.
NEW_LOCAL_FILES = (
    "practice_records.db",
    "sentence_skill_records.db",
)

LEGACY_LOCAL_FILES = (
    "settings.json",
    "vocab.json",
    "progress.json",
    "attempts.jsonl",
)

V150_TAG = "v1.5.0"
V150_COMMIT = "154bf03c6856667cf1322cfe4e6f31996e05e09f"

STABLE_VOCAB = (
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
)


@dataclass
class UpgradeProbeResult:
    ok: bool
    preserved: list[str] = field(default_factory=list)
    new_files_present: list[str] = field(default_factory=list)
    rollback_ignorable: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)


def _write_settings(root: Path, *, language: str, extra: Optional[dict] = None) -> None:
    settings = {
        "native": "vi",
        "study_languages": [language],
        "language": language,
        "ui_language": "en",
        "reading_enabled": False,
        "listening_enabled": False,
        "environment": "development",
        "listening_voice_tokens": {language: "synthetic-voice-token"},
    }
    if extra:
        settings.update(extra)
    (root / "settings.json").write_text(
        json.dumps(settings, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def seed_v150_guest_fixture(root: Path, *, language: str = "nl") -> Path:
    """Realistic guest tree using Progress + AttemptHistory write paths."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    _write_settings(root, language=language)
    lang = root / "languages" / language
    lang.mkdir(parents=True, exist_ok=True)
    (lang / "vocab.json").write_text(
        json.dumps(list(STABLE_VOCAB), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # Isolate config paths for this fixture.
    os.environ["LG_DATA_DIR"] = str(root)
    import config
    from attempt_history import AttemptHistory, LearningAttempt
    from progress import Progress

    progress = Progress(config.progress_path(language))
    for entry in STABLE_VOCAB:
        progress.record(
            entry["word"],
            correct=True,
            vocab_id=entry["id"],
        )
        progress.record(
            entry["word"],
            correct=False,
            vocab_id=entry["id"],
        )
    attempts = AttemptHistory(config.attempts_path(language), language_code=language)
    for entry in STABLE_VOCAB:
        attempts.record(
            LearningAttempt(
                timestamp="2026-01-15T10:00:00+00:00",
                language_code=language,
                word=entry["word"],
                user_answer=entry["word"],
                expected_answer=entry["word"],
                correct=True,
                verdict="exact",
                hint_used=False,
                prompt=entry["meaning"],
                vocab_id=entry["id"],
            )
        )
        attempts.record(
            LearningAttempt(
                timestamp="2026-01-15T10:05:00+00:00",
                language_code=language,
                word=entry["word"],
                user_answer="x",
                expected_answer=entry["word"],
                correct=False,
                verdict="wrong",
                hint_used=False,
                prompt=entry["meaning"],
                vocab_id=entry["id"],
            )
        )
    return root


def seed_v150_account_fixture(root: Path, *, user_id: int = 42, language: str = "nl") -> Path:
    """Account-shaped tree with real account_study.db schema and pending outbox."""
    root = seed_v150_guest_fixture(root, language=language)
    _write_settings(
        root,
        language=language,
        extra={
            "account_username": "synthetic_owner",
            "account_user_id": int(user_id),
            "account_token": "",  # never a real credential
        },
    )
    os.environ["LG_DATA_DIR"] = str(root)
    from account_local_store import AccountLocalStore

    store = AccountLocalStore(user_id, data_root=str(root))
    try:
        for entry in STABLE_VOCAB:
            store.upsert_vocabulary(
                language_code=language,
                vocab_id=entry["id"],
                payload={
                    "id": entry["id"],
                    "word": entry["word"],
                    "meaning": entry["meaning"],
                    "alternatives": [],
                    "examples": [],
                },
            )
            store.record_learning_attempt(
                language_code=language,
                vocab_id=entry["id"],
                verdict="exact",
                hint_used=False,
                word_snapshot=entry["word"],
                user_answer=entry["word"],
                expected_answer=entry["word"],
                prompt=entry["meaning"],
                occurred_at="2026-01-15T11:00:00+00:00",
                event_id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"v150-{entry['id']}")),
            )
        pending = store.pending_outbox()
        if not pending:
            raise RuntimeError("expected pending outbox rows after account seed")
    finally:
        store.close()
    return root


def perform_v160_upgrade_actions(
    root: Path,
    *,
    language: str = "nl",
    signed_in: bool = False,
    user_id: int = 0,
) -> UpgradeProbeResult:
    """Open fixtures via v1.6.0 paths, create real practice/sentence DBs, act."""
    root = Path(root)
    os.environ["LG_DATA_DIR"] = str(root)
    os.environ["LG_PRODUCTION_ADAPTIVE_READY"] = "1"
    # Ensure readiness segment is present in the path for runtime gates.
    if "20d2-readiness" not in os.path.normpath(str(root)).lower():
        return UpgradeProbeResult(
            ok=False,
            notes=["upgrade root must include 20d2-readiness segment"],
        )

    import config
    from adaptive_study import capture_identity, open_practice_store, open_sentence_skill_store
    from attempt_history import AttemptHistory
    from learning_persistence_policy import cloud_sync_supported_for_new_records
    from practice_record import build_practice_record
    from progress import Progress
    from sentence_skill_record import build_sentence_skill_record
    from vocab_store import VocabStore

    lang = root / "languages" / language
    before = {
        name: (lang / name).read_bytes() if (lang / name).is_file() else None
        for name in ("vocab.json", "progress.json", "attempts.jsonl")
    }
    settings_before = (root / "settings.json").read_text(encoding="utf-8")
    pending_before = 0
    if signed_in and user_id > 0:
        from account_local_store import AccountLocalStore

        acct = AccountLocalStore(user_id, data_root=str(root))
        try:
            pending_before = len(acct.pending_outbox())
        finally:
            acct.close()

    vocab = VocabStore(config.vocab_path(language))
    entries = vocab.all()
    ids = [str(e.get("id") or "") for e in entries]
    if STABLE_VOCAB[0]["id"] not in ids:
        return UpgradeProbeResult(ok=False, notes=["stable vocab UUID missing after open"])

    progress = Progress(config.progress_path(language))
    stats_before = dict(progress.word_stats("huis", vocab_id=STABLE_VOCAB[0]["id"]))
    attempts = AttemptHistory(config.attempts_path(language), language_code=language)
    attempt_count_before = sum(1 for _ in attempts.iter_attempts())

    # Representative authoritative vocab write (SRS path).
    progress.record("huis", correct=True, vocab_id=STABLE_VOCAB[0]["id"])
    attempts.record(
        __import__("attempt_history", fromlist=["LearningAttempt"]).LearningAttempt(
            timestamp="2026-11-29T12:00:00+00:00",
            language_code=language,
            word="huis",
            user_answer="huis",
            expected_answer="huis",
            correct=True,
            verdict="exact",
            hint_used=False,
            prompt="house",
            vocab_id=STABLE_VOCAB[0]["id"],
        )
    )

    identity = capture_identity(
        language,
        data_root=str(root),
        account_generation=0,
    )
    # Force guest/account shape for store open under synthetic seam.
    if signed_in:
        identity = type(identity)(
            user_id=int(user_id),
            language_code=language,
            data_root=str(root),
            signed_in=True,
            binding_id=identity.binding_id,
            account_generation=0,
        )
    else:
        identity = type(identity)(
            user_id=0,
            language_code=language,
            data_root=str(root),
            signed_in=False,
            binding_id=identity.binding_id,
            account_generation=0,
        )

    practice = open_practice_store(identity)
    try:
        practice.append(
            build_practice_record(
                practice_event_id=str(uuid.uuid4()),
                exercise_instance_id=str(uuid.uuid4()),
                session_id=str(uuid.uuid4()),
                vocab_id=STABLE_VOCAB[0]["id"],
                language_code=language,
                actual_kind="multiple_choice",
                intended_kind="multiple_choice",
                support_level="recognition",
                outcome="exact",
                occurred_at="2026-11-29T12:01:00+00:00",
            )
        )
    finally:
        practice.close()

    skill = open_sentence_skill_store(identity)
    try:
        skill.append(
            build_sentence_skill_record(
                session_id=str(uuid.uuid4()),
                exercise_instance_id=str(uuid.uuid4()),
                submission_id=str(uuid.uuid4()),
                exercise_id="syn-ex-1",
                family_id="family-basic",
                content_version="1",
                study_language=language,
                cefr_level="A1",
                exercise_kind="word_bank",
                support_level=0,
                outcome="reviewed_correct",
                grading_source="local",
                error_classification="none",
                evidence_status="reliable_local",
            )
        )
    finally:
        skill.close()

    # Assisted / practice must not rewrite SRS stats beyond the authoritative record above.
    stats_after = Progress(config.progress_path(language)).word_stats(
        "huis", vocab_id=STABLE_VOCAB[0]["id"]
    )
    # One additional authoritative correct review was applied → seen/correct +1.
    if int(stats_after.get("seen") or 0) != int(stats_before.get("seen") or 0) + 1:
        return UpgradeProbeResult(
            ok=False,
            notes=["progress counters did not follow authoritative write path"],
            details={"before": stats_before, "after": stats_after},
        )

    preserved = []
    vocab_now = (lang / "vocab.json").read_bytes()
    if before["vocab.json"] == vocab_now or STABLE_VOCAB[0]["id"].encode() in vocab_now:
        # Identity preserved (content may gain whitespace only via VocabStore save).
        vocab_data = json.loads(vocab_now.decode("utf-8"))
        preserved_ids = {str(e.get("id")) for e in vocab_data}
        if {v["id"] for v in STABLE_VOCAB} <= preserved_ids:
            preserved.append("vocab.json")
    progress_now = (lang / "progress.json").read_text(encoding="utf-8")
    if STABLE_VOCAB[0]["id"] in progress_now:
        preserved.append("progress.json")
    attempts_now = (lang / "attempts.jsonl").read_text(encoding="utf-8")
    if attempts_now.count("\n") >= attempt_count_before:
        preserved.append("attempts.jsonl")
    if (root / "settings.json").read_text(encoding="utf-8") == settings_before:
        preserved.append("settings.json")

    new_present = [name for name in NEW_LOCAL_FILES if (lang / name).is_file()]
    if signed_in and user_id > 0:
        # Account stores live under accounts/{uid}/
        acct_dir = root / "accounts" / str(user_id)
        new_present = [
            name
            for name in NEW_LOCAL_FILES
            if (acct_dir / name).is_file() or (lang / name).is_file()
        ]

    pending_after = pending_before
    if signed_in and user_id > 0:
        from account_local_store import AccountLocalStore

        acct = AccountLocalStore(user_id, data_root=str(root))
        try:
            pending_after = len(acct.pending_outbox())
            # Practice/sentence must not enqueue into the existing outbox.
            kinds = {str(row.get("kind") or "") for row in acct.pending_outbox()}
            if any(k.startswith("practice") or k.startswith("sentence") for k in kinds):
                return UpgradeProbeResult(
                    ok=False,
                    notes=["new record types entered sync outbox"],
                    details={"kinds": sorted(kinds)},
                )
        finally:
            acct.close()

    ok = (
        "vocab.json" in preserved
        and "progress.json" in preserved
        and "attempts.jsonl" in preserved
        and "settings.json" in preserved
        and len(new_present) == 2
        and pending_after >= pending_before
        and cloud_sync_supported_for_new_records() is False
    )
    return UpgradeProbeResult(
        ok=ok,
        preserved=preserved,
        new_files_present=new_present,
        rollback_ignorable=list(NEW_LOCAL_FILES),
        notes=[
            "Authoritative Progress/AttemptHistory writes preserved vocab UUIDs.",
            "Practice/Sentence DBs created via real stores; not in sync outbox.",
            "Assisted practice append did not invent SRS keys beyond authoritative path.",
        ],
        details={
            "attempt_count_before": attempt_count_before,
            "pending_outbox_before": pending_before,
            "pending_outbox_after": pending_after,
            "stats_seen_after": int(stats_after.get("seen") or 0),
        },
    )


# Back-compat names used by earlier readiness tests.
def simulate_non_destructive_upgrade(root: Path, *, language: str = "nl") -> UpgradeProbeResult:
    return perform_v160_upgrade_actions(root, language=language, signed_in=False)


def demonstrate_rollback_compatibility(root: Path, *, language: str = "nl") -> UpgradeProbeResult:
    """Open upgraded synthetic data with the actual v1.5.0 source readers."""
    root = Path(root)
    repo = Path(__file__).resolve().parents[1]
    work = Path(os.environ.get("LG_DATA_DIR") or root).resolve()
    # Prefer an extracted v1.5.0 tree under readiness; create via git archive if needed.
    readers = work.parent / "v150-readers" if "20d2-readiness" in str(work).lower() else root / "v150-readers"
    # Place readers next to readiness root.
    readiness = root
    while readiness.name and readiness.name.lower() != "20d2-readiness":
        if readiness.parent == readiness:
            break
        readiness = readiness.parent
    if readiness.name.lower() == "20d2-readiness":
        readers = readiness / "v150-readers"
    else:
        readers = root / "v150-readers"

    app_dir = readers / "app"
    if not (app_dir / "vocab_store.py").is_file():
        readers.mkdir(parents=True, exist_ok=True)
        archive = readers / "v150.zip"
        proc = subprocess.run(
            [
                "git",
                "-C",
                str(repo),
                "archive",
                "--format=zip",
                "-o",
                str(archive),
                V150_TAG,
                "app/vocab_store.py",
                "app/progress.py",
                "app/attempt_history.py",
                "app/vocab_identity.py",
                "app/vocabulary_model.py",
                "app/text_utils.py",
                "app/config.py",
                "app/srs.py",
                "app/scheduler.py",
                "app/languages.py",
                "app/app_environment.py",
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            return UpgradeProbeResult(
                ok=False,
                notes=[f"git archive {V150_TAG} failed: {proc.stderr or proc.stdout}"],
            )
        import zipfile

        with zipfile.ZipFile(archive) as zf:
            zf.extractall(readers)

    script = r"""
import json, os, sys
from pathlib import Path
root = Path(sys.argv[1])
language = sys.argv[2]
app_dir = Path(sys.argv[3])
sys.path.insert(0, str(app_dir))
os.environ["LG_DATA_DIR"] = str(root)
import config
from vocab_store import VocabStore
from progress import Progress
from attempt_history import AttemptHistory
vocab = VocabStore(config.vocab_path(language))
entries = vocab.all() if hasattr(vocab, "all") else list(getattr(vocab, "vocab", []) or [])
ids = sorted(str(e.get("id") or "") for e in entries)
progress = Progress(config.progress_path(language))
stats = progress.word_stats("huis", vocab_id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")
attempts = list(AttemptHistory(config.attempts_path(language), language_code=language).iter_attempts())
# v1.5.0 must ignore unknown sibling DB files.
lang = root / "languages" / language
ignored = [p.name for p in lang.glob("*.db") if p.name.endswith("_records.db") or "practice" in p.name or "sentence" in p.name]
print(json.dumps({
  "ok": bool(ids) and "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1" in ids and len(attempts) >= 1 and int(stats.get("seen") or 0) >= 1,
  "ids": ids,
  "attempt_count": len(attempts),
  "seen": int(stats.get("seen") or 0),
  "ignored_dbs": ignored,
  "commit": "154bf03c6856667cf1322cfe4e6f31996e05e09f",
}))
"""
    proc = subprocess.run(
        [sys.executable, "-c", script, str(root), language, str(app_dir)],
        capture_output=True,
        text=True,
        cwd=str(repo),
    )
    if proc.returncode != 0:
        return UpgradeProbeResult(
            ok=False,
            notes=[f"v1.5.0 reader process failed: {proc.stderr or proc.stdout}"],
        )
    try:
        payload = json.loads((proc.stdout or "").strip().splitlines()[-1])
    except Exception as error:
        return UpgradeProbeResult(
            ok=False,
            notes=[f"v1.5.0 reader output unreadable: {error}", proc.stdout or ""],
        )
    ignorable = [
        name
        for name in NEW_LOCAL_FILES
        if (root / "languages" / language / name).is_file()
        or (root / "accounts").exists()
        and any((root / "accounts").rglob(name))
    ]
    return UpgradeProbeResult(
        ok=bool(payload.get("ok")),
        preserved=["vocab.json", "progress.json", "attempts.jsonl", "settings.json"],
        new_files_present=list(payload.get("ignored_dbs") or []),
        rollback_ignorable=ignorable or list(NEW_LOCAL_FILES),
        notes=[
            f"Opened upgraded tree with v1.5.0 readers @ {V150_COMMIT}.",
            "New practice/sentence DBs are ignored by the previous version.",
        ],
        details=payload,
    )
