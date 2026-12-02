"""Phase 20.3A network-refused production RC smoke (not a live connected smoke).

Exercises --check launch, protected-path before/after, and records what the
frozen GUI cannot automate. Never touches installed v1.5.0 or production AppData.

Phase 20.3B R2: strict path validation before any data-directory creation;
protected-path mismatch and activation refusal cannot report success; process
alive alone is not initialization. Writes distinct preflight-R2 evidence so
historical Phase 20.3A evidence remains untouched.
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
# Distinct from historical Phase 20.3A network-refused-smoke-evidence.json
EVIDENCE = RC_ROOT / "network-refused-smoke-evidence-preflight-r2.json"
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


def _looks_like_activation_refusal(stdout: str, stderr: str) -> bool:
    blob = f"{stdout or ''}\n{stderr or ''}".lower()
    needles = (
        "stopped before opening data",
        "activation",
        "refused",
        "conflicting runtime",
        "lg_authorized_rc_root",
        "independent rc anchor",
    )
    return any(n in blob for n in needles)


def validate_layout_before_data_creation(
    rc_root: Path, exe: Path
) -> tuple[bool, str]:
    """Strict path inspection before mkdir. Basename/EXE exists alone is insufficient."""
    from learning_runtime import resolve_activation_path

    if rc_root.name.lower() != "20d3-release":
        return False, f"RC_ROOT basename must be 20d3-release, got {rc_root.name}"
    ok_root, root_detail = resolve_activation_path(
        str(rc_root), allow_missing_final=False, require_directory=True
    )
    if not ok_root:
        return False, f"RC_ROOT invalid: {root_detail}"
    ok_exe, exe_detail = resolve_activation_path(
        str(exe), allow_missing_final=False, require_directory=False
    )
    if not ok_exe:
        return False, f"EXE path invalid: {exe_detail}"
    if not Path(exe_detail).is_file():
        return False, f"EXE is not a file: {exe_detail}"
    dist = Path(exe_detail).parent
    if dist.name.lower() != "dist":
        return False, f"EXE must live under .../20d3-release/dist/ (got {dist})"
    if dist.parent.resolve() != Path(root_detail).resolve():
        return False, "EXE layout does not match validated RC_ROOT"
    return True, root_detail


def classify_smoke_success(
    *,
    check_ok: bool,
    protected_unchanged: bool,
    activation_refusal: bool,
    still_running: bool,
) -> dict:
    """Process-alive and activation refusal never count as successful diagnostics."""
    successful_diagnostics = bool(
        check_ok and protected_unchanged and not activation_refusal
    )
    return {
        "diagnostics_check_ok": check_ok,
        "protected_paths_unchanged": protected_unchanged,
        "activation_refusal_detected": activation_refusal,
        "process_still_running_after_8s": still_running,
        "successful_diagnostics": successful_diagnostics,
        "successful_initialization_claimed": False,
        "activation_refusal_or_error_dialog": (
            "detected_in_check_output" if activation_refusal else "manual_owner_observe"
        ),
        "actual_gui_interaction": "manual_owner",
        "note": (
            "Process-still-running is not successful initialization. "
            "Activation refusal and protected-path mismatch cannot count as success. "
            "Owner must distinguish Home load vs activation refusal dialog."
        ),
    }


def main() -> int:
    ok_layout, layout_detail = validate_layout_before_data_creation(RC_ROOT, EXE)
    if not ok_layout:
        print(f"REFUSED LAYOUT: {layout_detail}", file=sys.stderr)
        print(
            "Do not create data roots before the authorized EXE layout validates.",
            file=sys.stderr,
        )
        return 2

    # Create data only after strict ROOT/EXE validation.
    DATA.mkdir(parents=True, exist_ok=True)

    before = _snapshot_protected()
    env = os.environ.copy()
    env["LG_AUTHORIZED_RC_ROOT"] = str(RC_ROOT)
    env["LG_DATA_DIR"] = str(DATA)
    env["LG_RC_SMOKE"] = "1"
    env["LG_20D3_NETWORK_REFUSED"] = "1"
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
    protected_unchanged = before == after
    activation_refusal = (not check_ok) and _looks_like_activation_refusal(
        check.stdout or "", check.stderr or ""
    )
    outcome = classify_smoke_success(
        check_ok=check_ok,
        protected_unchanged=protected_unchanged,
        activation_refusal=activation_refusal,
        still_running=still_running,
    )
    success = bool(outcome["successful_diagnostics"])

    evidence = {
        "tag": "APP_20D3B_NETWORK_REFUSED_SMOKE_PREFLIGHT_R2",
        "recorded_at": _utc(),
        "note": (
            "Network-refused trial / tooling check only. "
            "NOT a successful live production-connected smoke. "
            "Distinct evidence file — historical Phase 20.3A JSON preserved."
        ),
        "authorized_rc_root": str(RC_ROOT),
        "layout_validation": layout_detail,
        "exe": str(EXE),
        "exe_sha256": _sha256(EXE),
        "exe_size": EXE.stat().st_size,
        "data_root": str(DATA),
        "manifest": manifest,
        "check_exit_code": check.returncode,
        "check_stdout_tail": (check.stdout or "")[-2000:],
        "check_stderr_tail": (check.stderr or "")[-2000:],
        "gui_brief_launch_running_after_8s": still_running,
        "gui_exit_code_if_exited": gui_exit,
        "outcome_classification": outcome,
        "protected_before": before,
        "protected_after": after,
        "protected_unchanged": protected_unchanged,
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
    print(
        json.dumps(
            {
                "ok": success,
                "protected_unchanged": protected_unchanged,
                "activation_refusal": activation_refusal,
                "evidence": str(EVIDENCE),
            },
            indent=2,
        )
    )
    if not protected_unchanged:
        print("FAIL: protected paths changed during smoke.", file=sys.stderr)
        return 1
    if activation_refusal:
        print("FAIL: activation refusal is not successful diagnostics.", file=sys.stderr)
        return 1
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
