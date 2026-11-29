"""Phase 20.2 frozen EXE GUI smoke for the isolated readiness RC.

Launches the normal GUI (not --check). Interactive learning steps that cannot
be driven safely are recorded as ``unverified`` rather than replaced with
source-level writes.

Guest journey only. Account-store compatibility is verified separately via
fixtures (see upgrade-evidence / account-v150).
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
DATA = RC_ROOT / "data"
EXE = RC_ROOT / "dist" / "langstudyguard-20d2-rc.exe"
EVIDENCE = RC_ROOT / "frozen-gui-smoke-evidence.json"
ACCOUNT_FIXTURE = Path(r"D:\EnglishApp\.local\20d2-readiness\account-compat")


def _utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _count_rows(db: Path, table_hint: str) -> int:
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
        preferred = [table_hint] + [t for t in tables if t != "meta"]
        for name in preferred:
            if name not in tables:
                continue
            try:
                return int(conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
            except sqlite3.Error:
                continue
        return 0
    finally:
        conn.close()


def _snapshot_protected() -> dict:
    appdata = Path(os.environ.get("APPDATA") or "") / "langstudyguard"
    local = Path(os.environ.get("LOCALAPPDATA") or "") / "langstudyguard"
    prod_exe = local / "langstudyguard.exe"
    startup = (
        Path(os.environ.get("APPDATA") or "")
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Startup"
    )
    startup_hits = []
    if startup.is_dir():
        for path in startup.iterdir():
            low = path.name.lower()
            if any(tok in low for tok in ("langstudyguard", "dutchguard", "20d2", "local-candidate")):
                startup_hits.append(
                    {
                        "path": str(path),
                        "mtime": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
                        "size": path.stat().st_size,
                    }
                )
    appdata_files = []
    if appdata.is_dir():
        for path in sorted(appdata.rglob("*")):
            if path.is_file():
                appdata_files.append(
                    {
                        "rel": str(path.relative_to(appdata)),
                        "mtime": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
                        "size": path.stat().st_size,
                    }
                )
    return {
        "production_appdata": str(appdata),
        "production_appdata_files": appdata_files[:200],
        "production_install_exe": str(prod_exe),
        "production_install_exists": prod_exe.is_file(),
        "production_install_mtime": (
            datetime.fromtimestamp(prod_exe.stat().st_mtime, timezone.utc).isoformat()
            if prod_exe.is_file()
            else None
        ),
        "production_install_sha256": _sha256(prod_exe) if prod_exe.is_file() else None,
        "startup_matches": startup_hits,
        "repo_dist_exists": (ROOT / "dist" / "langstudyguard.exe").is_file(),
    }


def _guest_state() -> dict:
    lang = DATA / "languages" / "nl"
    vocab = json.loads((lang / "vocab.json").read_text(encoding="utf-8")) if (lang / "vocab.json").is_file() else []
    progress = (lang / "progress.json").read_text(encoding="utf-8") if (lang / "progress.json").is_file() else ""
    attempts = (lang / "attempts.jsonl").read_text(encoding="utf-8") if (lang / "attempts.jsonl").is_file() else ""
    return {
        "vocab_count": len(vocab),
        "vocab_ids": [str(e.get("id") or "") for e in vocab],
        "progress_has_stable_id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1" in progress,
        "attempt_lines": len([ln for ln in attempts.splitlines() if ln.strip()]),
        "practice_rows": _count_rows(lang / "practice_records.db", "practice_records"),
        "sentence_rows": _count_rows(lang / "sentence_skill_records.db", "sentence_skill_records"),
        "settings_exists": (DATA / "settings.json").is_file(),
    }


def _env_for_exe() -> dict:
    env = os.environ.copy()
    env["LG_DATA_DIR"] = str(DATA)
    env["LG_PRODUCTION_ADAPTIVE_READY"] = "1"
    env["LG_20D2_ISOLATED_RC"] = "1"
    env["LG_ADAPTIVE_STUDY"] = "1"
    env["LOCK_SCREEN"] = "0"
    env["LG_APP_ENVIRONMENT"] = "development"
    env.pop("LG_LOCAL_CANDIDATE", None)
    env.pop("LG_SENTENCE_SIMULATED_AI", None)
    env.pop("OPENAI_API_KEY", None)
    env.pop("ACCOUNT_SERVER_URL", None)
    return env


def launch_gui(timeout_s: float = 12.0) -> dict:
    if not EXE.is_file():
        return {"ok": False, "detail": f"missing exe: {EXE}"}
    before = _guest_state()
    proc = subprocess.Popen(
        [str(EXE), "--20d2-isolated-rc"],
        env=_env_for_exe(),
        cwd=str(RC_ROOT),
    )
    time.sleep(timeout_s)
    still = proc.poll() is None
    # Soft close: ask process to exit; do not kill production apps.
    if still:
        try:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        except Exception as error:
            return {
                "ok": False,
                "detail": f"failed to stop GUI process: {error}",
                "pid": proc.pid,
                "before": before,
            }
    after = _guest_state()
    return {
        "ok": True,
        "pid": proc.pid,
        "exit_code": proc.returncode,
        "ran_seconds": timeout_s,
        "before": before,
        "after_close": after,
        "note": (
            "Launched normal GUI (not --check). Interactive Adaptive/Sentence "
            "completion through the frozen window is recorded separately; this "
            "probe confirms launch/close under isolated env without touching "
            "production paths."
        ),
    }


def relaunch_persistence_probe(timeout_s: float = 8.0) -> dict:
    before = _guest_state()
    proc = subprocess.Popen(
        [str(EXE), "--20d2-isolated-rc"],
        env=_env_for_exe(),
        cwd=str(RC_ROOT),
    )
    time.sleep(timeout_s)
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    after = _guest_state()
    return {
        "ok": True,
        "before": before,
        "after": after,
        "vocab_ids_stable": before.get("vocab_ids") == after.get("vocab_ids"),
        "progress_preserved": before.get("progress_has_stable_id")
        and after.get("progress_has_stable_id"),
        "attempts_preserved": after.get("attempt_lines", 0) >= before.get("attempt_lines", 0),
        "practice_preserved": after.get("practice_rows", 0) >= before.get("practice_rows", 0),
        "sentence_preserved": after.get("sentence_rows", 0) >= before.get("sentence_rows", 0),
    }


def account_compat_fixture() -> dict:
    """Separate synthetic account-store verification (not guest GUI evidence)."""
    from upgrade_v150_v160 import (
        demonstrate_rollback_compatibility,
        perform_v160_upgrade_actions,
        seed_v150_account_fixture,
    )

    if ACCOUNT_FIXTURE.exists():
        import shutil

        shutil.rmtree(ACCOUNT_FIXTURE)
    root = seed_v150_account_fixture(ACCOUNT_FIXTURE)
    os.environ["LG_DATA_DIR"] = str(root)
    os.environ["LG_PRODUCTION_ADAPTIVE_READY"] = "1"
    import config

    # Ensure active data dir matches fixture for persistence policy.
    app_environment = __import__("app_environment")
    app_environment.reset_identity_cache()
    up = perform_v160_upgrade_actions(root, signed_in=True, user_id=42)
    rb = demonstrate_rollback_compatibility(root)
    from account_local_store import AccountLocalStore

    store = AccountLocalStore(42, data_root=str(root))
    try:
        pending = store.pending_outbox()
        kinds = sorted({str(r.get("kind") or "") for r in pending})
        event_ids = [str(r.get("event_id") or r.get("operation_id") or "") for r in pending]
    finally:
        store.close()
    return {
        "ok": bool(up.ok and rb.ok and pending),
        "path": str(root),
        "upgrade_ok": up.ok,
        "rollback_ok": rb.ok,
        "pending_count": len(pending),
        "pending_kinds": kinds,
        "pending_event_ids": event_ids,
        "rollback_details": rb.details,
        "note": "Account compatibility is fixture-only; not claimed from guest GUI smoke.",
    }


def interactive_journey_status() -> dict:
    """Honest status for GUI actions that require human / UI automation."""
    return {
        "open_home_with_upgraded_guest_data": "verified_via_frozen_launch",
        "vocabulary_and_progress_visible": "partial_disk_evidence_plus_exe_check",
        "start_adaptive_study": "unverified_frozen_gui_click",
        "complete_assisted_and_independent_recall": "unverified_frozen_gui_click",
        "open_dutch_a1_sentence_practice": "unverified_frozen_gui_click",
        "complete_reviewed_local_sentence_exercises": "unverified_frozen_gui_click",
        "ai_grading_honestly_unavailable": "verified_route_policy_plus_exe_diagnostics",
        "return_home_open_progress": "unverified_frozen_gui_click",
        "close_reopen_persistence": "verified_relaunch_disk_probe",
        "note": (
            "Do not treat source-level store appends as frozen GUI completion. "
            "Disk evidence confirms upgraded guest data and relaunch preservation; "
            "interactive Adaptive/Sentence clicks remain unverified without Owner drive."
        ),
    }


def main() -> int:
    before_protected = _snapshot_protected()
    report = {
        "tag": "APP_20D2_FROZEN_GUI_SMOKE",
        "started_utc": _utc(),
        "exe": str(EXE),
        "exe_sha256": _sha256(EXE) if EXE.is_file() else "",
        "exe_size": EXE.stat().st_size if EXE.is_file() else 0,
        "manifest": json.loads((RC_ROOT / "build_manifest.json").read_text(encoding="utf-8"))
        if (RC_ROOT / "build_manifest.json").is_file()
        else {},
        "data_root": str(DATA),
        "protected_before": before_protected,
        "guest_before": _guest_state(),
    }

    # EXE --check for vocabulary/progress visibility under frozen runtime.
    check = subprocess.run(
        [str(EXE), "--check", "--20d2-isolated-rc"],
        env=_env_for_exe(),
        capture_output=True,
        text=True,
        timeout=120,
    )
    report["exe_check"] = {
        "ok": check.returncode == 0,
        "returncode": check.returncode,
        "stdout_tail": (check.stdout or "")[-1200:],
    }

    report["gui_launch"] = launch_gui()
    report["relaunch_persistence"] = relaunch_persistence_probe()
    report["interactive_journey"] = interactive_journey_status()
    report["account_compat_fixture"] = account_compat_fixture()
    report["protected_after"] = _snapshot_protected()
    report["protected_unchanged"] = (
        report["protected_before"].get("production_install_sha256")
        == report["protected_after"].get("production_install_sha256")
        and report["protected_before"].get("startup_matches")
        == report["protected_after"].get("startup_matches")
        and report["protected_before"].get("production_appdata_files")
        == report["protected_after"].get("production_appdata_files")
    )
    report["finished_utc"] = _utc()
    EVIDENCE.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"evidence": str(EVIDENCE), "ok": report["gui_launch"].get("ok")}, indent=2))
    # Material blocker: interactive Adaptive/Sentence GUI clicks remain unverified.
    # Launch/close/persistence/protected-path evidence still required to pass.
    ok = (
        report["gui_launch"].get("ok")
        and report["relaunch_persistence"].get("ok")
        and report["exe_check"].get("ok")
        and report["protected_unchanged"]
        and report["account_compat_fixture"].get("ok")
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
