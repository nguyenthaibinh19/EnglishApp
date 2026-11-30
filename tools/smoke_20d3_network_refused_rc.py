"""Phase 20.3A network-refused production RC smoke (not a live connected smoke).

Exercises --check launch, protected-path before/after, and records what the
frozen GUI cannot automate. Never touches installed v1.5.0 or production AppData.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

RC_ROOT = Path(r"D:\EnglishApp\.local\20d3-release")
DATA = RC_ROOT / "data"
EXE = RC_ROOT / "dist" / "langstudyguard-rc.exe"
EVIDENCE = RC_ROOT / "network-refused-smoke-evidence.json"
MANIFEST = RC_ROOT / "build_manifest.json"


def _utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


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
            if any(
                tok in low
                for tok in ("langstudyguard", "dutchguard", "20d3", "20d2", "local-candidate")
            ):
                startup_hits.append(
                    {
                        "name": path.name,
                        "mtime": datetime.fromtimestamp(
                            path.stat().st_mtime, timezone.utc
                        ).isoformat(),
                        "size": path.stat().st_size,
                    }
                )
    appdata_marker = {
        "exists": appdata.is_dir(),
        "file_count": 0,
        "newest_mtime": None,
    }
    if appdata.is_dir():
        files = [p for p in appdata.rglob("*") if p.is_file()]
        appdata_marker["file_count"] = len(files)
        if files:
            newest = max(files, key=lambda p: p.stat().st_mtime)
            appdata_marker["newest_mtime"] = datetime.fromtimestamp(
                newest.stat().st_mtime, timezone.utc
            ).isoformat()
            appdata_marker["newest_rel"] = str(newest.relative_to(appdata))
    return {
        "production_appdata": str(appdata),
        "production_appdata_meta": appdata_marker,
        "production_exe": str(prod_exe),
        "production_exe_exists": prod_exe.is_file(),
        "production_exe_sha256": _sha256(prod_exe) if prod_exe.is_file() else None,
        "startup_hits": startup_hits,
    }


def main() -> int:
    if RC_ROOT.name.lower() != "20d3-release":
        print(f"REFUSED: RC_ROOT basename must be 20d3-release, got {RC_ROOT.name}", file=sys.stderr)
        return 2
    if not EXE.is_file():
        print(f"MISSING EXE: {EXE}", file=sys.stderr)
        print("Do not create data roots before the authorized EXE layout exists.", file=sys.stderr)
        return 2
    # Create data only after EXE/layout validation.
    DATA.mkdir(parents=True, exist_ok=True)

    before = _snapshot_protected()
    env = os.environ.copy()
    env["LG_AUTHORIZED_RC_ROOT"] = str(RC_ROOT)
    env["LG_DATA_DIR"] = str(DATA)
    env["LG_RC_SMOKE"] = "1"
    env["LG_20D3_NETWORK_REFUSED"] = "1"
    # Clear synthetic readiness / isolated markers / non-frozen test seam.
    for key in (
        "LG_PRODUCTION_ADAPTIVE_READY",
        "LG_20D2_ISOLATED_RC",
        "LG_LOCAL_CANDIDATE",
        "LG_LOCKED_ADAPTIVE_READY",
        "LG_TEST_RC_ANCHOR",
    ):
        env.pop(key, None)

    check = subprocess.run(
        [str(EXE), "--check", "--rc-smoke"],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    # Brief GUI launch for process start evidence (not interactive completion).
    # A process remaining alive is NOT successful initialization by itself.
    gui = subprocess.Popen(
        [str(EXE), "--rc-smoke"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(8)
    still_running = gui.poll() is None
    gui_exit = None if still_running else gui.poll()
    if still_running:
        gui.terminate()
        try:
            gui.wait(timeout=15)
        except subprocess.TimeoutExpired:
            gui.kill()

    after = _snapshot_protected()
    manifest = {}
    if MANIFEST.is_file():
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    check_ok = check.returncode == 0
    # Distinguish diagnostics vs initialization vs refusal vs mere process life.
    outcome = {
        "diagnostics_check_ok": check_ok,
        "process_still_running_after_8s": still_running,
        "gui_exit_code_if_exited": gui_exit,
        "successful_initialization_claimed": False,
        "activation_refusal_or_error_dialog": "manual_owner_observe",
        "actual_gui_interaction": "manual_owner",
        "note": (
            "Process-still-running is not successful initialization. "
            "Owner must distinguish Home load vs activation refusal dialog."
        ),
    }

    evidence = {
        "tag": "APP_20D3A_NETWORK_REFUSED_SMOKE",
        "recorded_at": _utc(),
        "note": (
            "Network-refused trial only. NOT a successful live production-connected smoke."
        ),
        "authorized_rc_root": str(RC_ROOT),
        "exe": str(EXE),
        "exe_sha256": _sha256(EXE),
        "exe_size": EXE.stat().st_size,
        "data_root": str(DATA),
        "manifest": manifest,
        "check_exit_code": check.returncode,
        "check_stdout_tail": (check.stdout or "")[-2000:],
        "check_stderr_tail": (check.stderr or "")[-2000:],
        "gui_brief_launch_running_after_8s": still_running,
        "outcome_classification": outcome,
        "protected_before": before,
        "protected_after": after,
        "protected_unchanged": before == after,
        "frozen_gui_verification": {
            "home_and_vocabulary": "manual_owner",
            "unlocked_adaptive_completion": "manual_owner",
            "optional_nl_a1_sentence_practice": "manual_owner",
            "progress_and_persisted_history": "manual_owner",
            "restart_and_identity_isolation": "manual_owner",
            "legacy_locked_route_retained": "source_verified_locked_refuses_adaptive",
            "automation_limit": (
                "Computer-use / secondary-monitor automation not treated as "
                "frozen GUI completion for Adaptive/Sentence clicks."
            ),
        },
        "owner_manual_checklist": [
            "Launch via tools\\launch_20d3_network_refused_rc.bat",
            "Confirm Home and existing vocabulary load under isolated 20d3 data",
            "Complete unlocked Adaptive Vocabulary once (unlocked only)",
            "Optional: Dutch A1 Sentence Practice (ungraded open writing OK)",
            "Confirm Progress / practice history after restart",
            "Confirm locked ScreenGuard still uses legacy VocabQuizApp (no Adaptive bypass)",
            "Confirm production AppData / installed EXE / Startup unchanged",
        ],
        "production_connected_procedure": str(
            ROOT / "tools" / "launch_20d3_production_connected_rc.bat.example"
        ),
    }
    EVIDENCE.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": check.returncode == 0, "evidence": str(EVIDENCE)}, indent=2))
    return 0 if check.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
