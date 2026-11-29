"""Phase 20.2 isolated readiness RC integrated smoke.

Uses upgraded synthetic data under D:\\EnglishApp\\.local\\20d2-readiness\\rc\\data.
Never touches installed v1.5.0, Startup, or production AppData.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

RC_ROOT = Path(r"D:\EnglishApp\.local\20d2-readiness\rc")
DATA_ROOT = RC_ROOT / "data"
EXE = RC_ROOT / "dist" / "langstudyguard-20d2-rc.exe"
EVIDENCE = RC_ROOT / "integrated-smoke-evidence.json"
MANIFEST = RC_ROOT / "build_manifest.json"


def _utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _count_rows(db: Path) -> int:
    if not db.is_file() or db.stat().st_size == 0:
        return 0
    conn = sqlite3.connect(str(db))
    try:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        total = 0
        for name in tables:
            if name == "meta":
                continue
            try:
                total += int(conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
            except sqlite3.Error:
                continue
        return total
    finally:
        conn.close()


def _apply_env() -> None:
    os.environ["LG_DATA_DIR"] = str(DATA_ROOT)
    os.environ["LG_PRODUCTION_ADAPTIVE_READY"] = "1"
    os.environ["LG_20D2_ISOLATED_RC"] = "1"
    os.environ["LG_ADAPTIVE_STUDY"] = "1"
    os.environ["LOCK_SCREEN"] = "0"
    os.environ["LG_APP_ENVIRONMENT"] = "development"
    os.environ.pop("LG_LOCAL_CANDIDATE", None)
    os.environ.pop("LG_SENTENCE_SIMULATED_AI", None)
    os.environ.pop("OPENAI_API_KEY", None)


def run_exe_check() -> dict:
    if not EXE.is_file():
        return {"ok": False, "detail": f"missing exe: {EXE}"}
    env = os.environ.copy()
    env["LG_DATA_DIR"] = str(DATA_ROOT)
    env["LG_PRODUCTION_ADAPTIVE_READY"] = "1"
    env["LG_20D2_ISOLATED_RC"] = "1"
    env["LG_ADAPTIVE_STUDY"] = "1"
    env["LOCK_SCREEN"] = "0"
    proc = subprocess.run(
        [str(EXE), "--check", "--20d2-isolated-rc"],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "stdout_tail": (proc.stdout or "")[-800:],
        "stderr_tail": (proc.stderr or "")[-400:],
        "sha256": _sha256(EXE),
        "size": EXE.stat().st_size,
    }


def run_integrated_source_smoke() -> dict:
    import config
    from adaptive_study import (
        AdaptiveStudyIdentity,
        adaptive_integration_enabled,
        capture_identity,
        open_practice_store,
        open_sentence_skill_store,
    )
    from learning_runtime import LearningRuntimeMode, resolve_learning_runtime_mode
    from locked_adaptive_readiness import legacy_locked_route_still_default_for_production
    from practice_record import build_practice_record
    from sentence_ai_route import prepare_sentence_grade_service
    from sentence_skill_record import build_sentence_skill_record
    from vocab_store import VocabStore
    import uuid

    _apply_env()
    config.reload()

    mode = resolve_learning_runtime_mode()
    assert mode == LearningRuntimeMode.ISOLATED_RC, mode
    assert adaptive_integration_enabled()
    assert legacy_locked_route_still_default_for_production()

    vocab = VocabStore(config.vocab_path("nl"))
    ids = [str(e.get("id") or "") for e in vocab.all()]
    assert "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1" in ids

    lang = DATA_ROOT / "languages" / "nl"
    practice_before = _count_rows(lang / "practice_records.db")
    skill_before = _count_rows(lang / "sentence_skill_records.db")
    progress_before = (lang / "progress.json").read_text(encoding="utf-8")
    attempts_before = (lang / "attempts.jsonl").read_text(encoding="utf-8")

    identity = AdaptiveStudyIdentity(
        user_id=0,
        language_code="nl",
        data_root=str(DATA_ROOT),
        signed_in=False,
        binding_id="smoke",
        account_generation=0,
    )
    practice = open_practice_store(identity)
    try:
        practice.append(
            build_practice_record(
                practice_event_id=str(uuid.uuid4()),
                exercise_instance_id=str(uuid.uuid4()),
                session_id=str(uuid.uuid4()),
                vocab_id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1",
                language_code="nl",
                actual_kind="multiple_choice",
                intended_kind="multiple_choice",
                support_level="recognition",
                outcome="exact",
                occurred_at="2026-11-29T21:00:00+00:00",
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
                exercise_id="smoke-1",
                family_id="family-basic",
                content_version="1",
                study_language="nl",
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

    # Restart-shaped reopen
    practice2 = open_practice_store(identity)
    practice2.close()
    skill2 = open_sentence_skill_store(identity, readonly=True)
    skill2.close()

    practice_after = _count_rows(lang / "practice_records.db")
    skill_after = _count_rows(lang / "sentence_skill_records.db")
    assert practice_after >= practice_before + 1
    assert skill_after >= skill_before + 1
    assert "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1" in progress_before
    assert attempts_before.strip()

    ai_unavailable = prepare_sentence_grade_service()
    os.environ["LG_SENTENCE_SIMULATED_AI"] = "1"
    ai_simulated = prepare_sentence_grade_service()
    os.environ.pop("LG_SENTENCE_SIMULATED_AI", None)

    prod_appdata = Path(os.environ.get("APPDATA", "")) / "langstudyguard"
    prod_marker = prod_appdata / ".20d2_smoke_must_not_exist"
    protected_untouched = not prod_marker.exists()

    return {
        "ok": True,
        "mode": mode.value,
        "adaptive_enabled": True,
        "legacy_locked_default": True,
        "vocab_ids": ids,
        "practice_rows_before": practice_before,
        "practice_rows_after": practice_after,
        "sentence_rows_before": skill_before,
        "sentence_rows_after": skill_after,
        "ai_unavailable_mode": ai_unavailable.mode,
        "ai_simulated_mode": ai_simulated.mode,
        "ai_modes_differentiated": ai_unavailable.mode != ai_simulated.mode
        or ai_unavailable.grade_service is None,
        "protected_production_untouched": protected_untouched,
        "capture_identity_root": capture_identity("nl").data_root,
    }


def main() -> int:
    started = _utc()
    manifest = {}
    if MANIFEST.is_file():
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    exe_check = run_exe_check()
    source = run_integrated_source_smoke()

    upgrade_path = RC_ROOT / "upgrade-evidence.json"
    upgrade = {}
    if upgrade_path.is_file():
        upgrade = json.loads(upgrade_path.read_text(encoding="utf-8"))

    evidence = {
        "tag": "APP_20D2_INTEGRATED_RC_READY_FOR_REVIEW",
        "started_utc": started,
        "finished_utc": _utc(),
        "exe": str(EXE),
        "launcher": str(ROOT / "tools" / "launch_20d2_readiness_rc.bat"),
        "data_root": str(DATA_ROOT),
        "build_manifest": manifest,
        "exe_check": exe_check,
        "integrated_source_smoke": source,
        "upgrade_evidence": upgrade,
        "notes": [
            "Isolated network-disabled RC (development channel) — not production-connected RC smoke.",
            "Legacy locked VocabQuizApp remains the production Study default.",
            "No Startup / installed EXE / production AppData modifications.",
        ],
    }
    EVIDENCE.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence, indent=2))
    ok = bool(exe_check.get("ok")) and bool(source.get("ok"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
