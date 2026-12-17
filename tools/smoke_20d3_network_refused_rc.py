"""Phase 20.3 network-refused production RC smoke tooling.

Phase 20.3B R4:
- Full diagnostics identity reconciliation (schema/nonce/freshness/revision/mode/roots).
- No-follow protected-path manifest; hash failures ⇒ incomplete.
- No data-directory creation before complete activation authorization.
Historical Phase 20.3A/R2/R3 evidence filenames preserved (distinct R4 output).
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

RC_ROOT = Path(r"D:\EnglishApp\.local\20d3-release")
DATA = RC_ROOT / "data"
EXE = RC_ROOT / "dist" / "langstudyguard-rc.exe"
EVIDENCE = RC_ROOT / "network-refused-smoke-evidence-preflight-r4.json"
MANIFEST = RC_ROOT / "build_manifest.json"
DIAGNOSTICS_EVIDENCE_NAME = "diagnostics_evidence.json"
DIAGNOSTICS_SCHEMA = "langstudyguard.diagnostics_evidence.v1"
# Freshness window for diagnostics recorded_at relative to this invocation.
_DIAG_FRESHNESS_SLACK_SEC = 300


def _utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_utc(value: str) -> datetime | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        return datetime.fromisoformat(raw).astimezone(timezone.utc)
    except ValueError:
        return None


def _path_equal(left: str, right: str) -> bool:
    a = os.path.normcase(os.path.abspath(str(left or "")).rstrip("\\/"))
    b = os.path.normcase(os.path.abspath(str(right or "")).rstrip("\\/"))
    return bool(a) and a == b


def _sha256_file(path: Path) -> str | None:
    try:
        if not path.is_file():
            return None
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def _entry_type(path: Path) -> str:
    try:
        if path.is_symlink():
            return "symlink"
    except OSError:
        return "unreadable"
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            kernel = ctypes.windll.kernel32
            kernel.GetFileAttributesW.restype = wintypes.DWORD
            kernel.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
            attrs = int(kernel.GetFileAttributesW(str(path)))
            if attrs == 0xFFFFFFFF:
                return "unreadable"
            if attrs & 0x400:
                return "reparse"
            if attrs & 0x10:
                return "directory"
            return "file"
        except Exception:
            return "unreadable"
    try:
        if path.is_dir():
            return "directory"
        if path.is_file():
            return "file"
    except OSError:
        return "unreadable"
    return "other"


def _snapshot_protected() -> dict:
    """Bounded no-follow protected-path manifest.

    Incomplete/unreadable/reparse/hash-failure ⇒ not proof of unchanged.
    Never traverses symlink/junction/reparse redirects.
    """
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
    entries: list[dict] = []
    complete = True

    def add_path(path: Path, rel: str) -> str:
        nonlocal complete
        try:
            et = _entry_type(path)
            if et in ("symlink", "reparse", "unreadable"):
                entries.append(
                    {
                        "rel": rel,
                        "type": et,
                        "size": None,
                        "sha256": None,
                        "mtime_ns": None,
                    }
                )
                # Unsafe or uninspectable protected entries make the manifest incomplete.
                complete = False
                return et
            st = path.lstat()
            digest = _sha256_file(path) if et == "file" else None
            item = {
                "rel": rel,
                "type": et,
                "size": int(st.st_size) if et == "file" else None,
                "sha256": digest,
                "mtime_ns": int(getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9))),
            }
            if et == "file" and digest is None:
                complete = False
            entries.append(item)
            return et
        except OSError:
            complete = False
            entries.append(
                {
                    "rel": rel,
                    "type": "unreadable",
                    "size": None,
                    "sha256": None,
                    "mtime_ns": None,
                }
            )
            return "unreadable"

    if appdata.exists():
        root_type = add_path(appdata, ".")
        if root_type == "directory":
            stack = [appdata]
            while stack:
                current = stack.pop()
                try:
                    with os.scandir(current) as listed:
                        children = list(listed)
                except OSError:
                    complete = False
                    continue
                for entry in children:
                    path = Path(entry.path)
                    try:
                        rel = str(path.relative_to(appdata)).replace("\\", "/")
                    except ValueError:
                        complete = False
                        continue
                    et = add_path(path, rel)
                    if et in ("symlink", "reparse", "unreadable"):
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(path)
                    except OSError:
                        complete = False

    exe_exists = False
    exe_digest = None
    try:
        exe_exists = prod_exe.is_file()
    except OSError:
        complete = False
    if exe_exists:
        exe_digest = _sha256_file(prod_exe)
        if exe_digest is None:
            complete = False

    startup_hits = []
    if startup.is_dir():
        try:
            with os.scandir(startup) as listed:
                for entry in listed:
                    low = entry.name.lower()
                    if not any(
                        tok in low
                        for tok in (
                            "langstudyguard",
                            "dutchguard",
                            "20d3",
                            "20d2",
                            "local-candidate",
                        )
                    ):
                        continue
                    path = Path(entry.path)
                    et = _entry_type(path)
                    digest = None
                    size = None
                    if et == "file":
                        try:
                            size = path.stat().st_size
                        except OSError:
                            complete = False
                            et = "unreadable"
                        digest = _sha256_file(path)
                        if digest is None:
                            complete = False
                    elif et in ("symlink", "reparse", "unreadable"):
                        complete = False
                    startup_hits.append(
                        {
                            "name": entry.name,
                            "type": et,
                            "size": size,
                            "sha256": digest,
                        }
                    )
        except OSError:
            complete = False

    return {
        "complete": complete,
        "production_appdata": str(appdata),
        "entries": entries,
        "production_exe": str(prod_exe),
        "production_exe_exists": exe_exists,
        "production_exe_sha256": exe_digest,
        "startup_hits": startup_hits,
    }


def _looks_like_activation_refusal(stdout: str, stderr: str) -> bool:
    blob = f"{stdout or ''}\n{stderr or ''}".lower()
    needles = (
        "stopped before opening data",
        "activation refused",
        "activation",
        "refused",
        "conflicting runtime",
        "lg_authorized_rc_root",
        "independent rc anchor",
    )
    return any(n in blob for n in needles)


def _authorized_build_commit(manifest: dict) -> str:
    """Authorized build/source revision from env or Owner-placed build manifest.

    Never hardcodes a product SHA. Two evidence fields agreeing is insufficient
    unless the revision is authorized via this channel.
    """
    for key in ("LG_AUTHORIZED_BUILD_COMMIT", "LG_EXPECTED_DIAGNOSTICS_COMMIT"):
        raw = (os.environ.get(key) or "").strip()
        if raw:
            return raw
    return str((manifest or {}).get("commit_sha") or "").strip()


def validate_diagnostics_evidence(
    diag: dict | None,
    *,
    nonce: str,
    expected_anchor: str,
    expected_data_root: str,
    expected_commit_sha: str,
    invocation_started: datetime,
    check_returncode: int,
) -> tuple[bool, str]:
    """Fail-closed diagnostics identity contract for a successful --check."""
    if not isinstance(diag, dict):
        return False, "missing diagnostics evidence"
    if diag.get("schema") != DIAGNOSTICS_SCHEMA:
        return False, "unexpected diagnostics schema"
    if diag.get("status") != "ok":
        return False, f"diagnostics status not ok: {diag.get('status')!r}"
    if diag.get("diagnostics_completed") is not True:
        return False, "diagnostics_completed is not true"
    if str(diag.get("nonce") or "") != str(nonce):
        return False, "diagnostics nonce mismatch"
    if check_returncode != 0:
        return False, "check process status is not success"
    recorded = _parse_utc(str(diag.get("recorded_at") or ""))
    if recorded is None:
        return False, "diagnostics recorded_at missing or malformed"
    now = datetime.now(timezone.utc)
    earliest = invocation_started.timestamp() - _DIAG_FRESHNESS_SLACK_SEC
    latest = now.timestamp() + _DIAG_FRESHNESS_SLACK_SEC
    if not (earliest <= recorded.timestamp() <= latest):
        return False, "diagnostics recorded_at outside invocation freshness window"
    if not expected_commit_sha:
        return False, "authorized build commit unavailable"
    if str(diag.get("commit_sha") or "").strip() != expected_commit_sha:
        return False, "diagnostics commit_sha does not match authorized build revision"
    if str(diag.get("runtime_mode") or "") != "production_rc":
        return False, "diagnostics runtime_mode is not production_rc"
    if str(diag.get("build_channel") or "").strip().lower() != "production":
        return False, "diagnostics build_channel is not production"
    if str(diag.get("runtime_environment") or "").strip().lower() != "production":
        return False, "diagnostics runtime_environment is not production"
    if diag.get("rc_smoke") is not True:
        return False, "diagnostics rc_smoke is not true"
    if not _path_equal(str(diag.get("verified_rc_anchor") or ""), expected_anchor):
        return False, "diagnostics verified_rc_anchor mismatch"
    if not _path_equal(str(diag.get("resolved_data_root") or ""), expected_data_root):
        return False, "diagnostics resolved_data_root mismatch"
    return True, "ok"


def validate_layout_before_data_creation(
    rc_root: Path, exe: Path, data: Path | None = None
) -> tuple[bool, str]:
    """Full activation-relevant layout validation before any data mkdir."""
    from learning_runtime import (
        refuse_forbidden_release_ancestry,
        resolve_activation_path,
        validate_release_rc_data_root,
    )

    if rc_root.name.lower() != "20d3-release":
        return False, f"RC_ROOT basename must be 20d3-release, got {rc_root.name}"
    forbidden = refuse_forbidden_release_ancestry(str(rc_root))
    if forbidden:
        return False, forbidden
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
    data_path = data if data is not None else (rc_root / "data")
    ok_data, data_detail = resolve_activation_path(
        str(data_path), allow_missing_final=True, require_directory=True
    )
    if not ok_data:
        return False, f"DATA path invalid: {data_detail}"
    forbidden_data = refuse_forbidden_release_ancestry(str(data_path))
    if forbidden_data:
        return False, forbidden_data
    prev_data = os.environ.get("LG_DATA_DIR")
    prev_root = os.environ.get("LG_AUTHORIZED_RC_ROOT")
    prev_test = os.environ.get("LG_TEST_RC_ANCHOR")
    prev_refused = os.environ.get("LG_20D3_NETWORK_REFUSED")
    prev_smoke = os.environ.get("LG_RC_SMOKE")
    try:
        os.environ["LG_DATA_DIR"] = str(data_path)
        os.environ["LG_AUTHORIZED_RC_ROOT"] = str(rc_root)
        os.environ["LG_TEST_RC_ANCHOR"] = str(rc_root)
        os.environ["LG_RC_SMOKE"] = "1"
        os.environ.setdefault("LG_20D3_NETWORK_REFUSED", "1")
        ok_auth, auth_detail = validate_release_rc_data_root(str(data_path))
        if not ok_auth:
            return False, auth_detail
    finally:

        def _restore(key: str, previous: str | None) -> None:
            if previous is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = previous

        _restore("LG_DATA_DIR", prev_data)
        _restore("LG_AUTHORIZED_RC_ROOT", prev_root)
        _restore("LG_TEST_RC_ANCHOR", prev_test)
        _restore("LG_20D3_NETWORK_REFUSED", prev_refused)
        _restore("LG_RC_SMOKE", prev_smoke)
    return True, root_detail


def classify_smoke_success(
    *,
    check_ok: bool,
    protected_unchanged: bool,
    protected_complete: bool,
    activation_refusal: bool,
    still_running: bool,
    diagnostics_evidence_ok: bool,
) -> dict:
    successful_diagnostics = bool(
        check_ok
        and protected_unchanged
        and protected_complete
        and diagnostics_evidence_ok
        and not activation_refusal
    )
    return {
        "diagnostics_check_ok": check_ok,
        "protected_paths_unchanged": protected_unchanged,
        "protected_snapshot_complete": protected_complete,
        "diagnostics_evidence_ok": diagnostics_evidence_ok,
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
            "Activation refusal, protected-path mismatch/incomplete snapshot, "
            "and missing/stale/mismatched diagnostics evidence cannot count as success."
        ),
    }


def _load_diagnostics_evidence(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def main() -> int:
    invocation_started = datetime.now(timezone.utc)
    nonce = uuid.uuid4().hex
    os.environ["LG_DIAGNOSTICS_NONCE"] = nonce
    os.environ["LG_AUTHORIZED_RC_ROOT"] = str(RC_ROOT)
    os.environ["LG_DATA_DIR"] = str(DATA)
    os.environ["LG_RC_SMOKE"] = "1"
    os.environ["LG_20D3_NETWORK_REFUSED"] = "1"
    for key in (
        "LG_PRODUCTION_ADAPTIVE_READY",
        "LG_20D2_ISOLATED_RC",
        "LG_LOCAL_CANDIDATE",
        "LG_LOCKED_ADAPTIVE_READY",
        "LG_TEST_RC_ANCHOR",
    ):
        os.environ.pop(key, None)

    ok_layout, layout_detail = validate_layout_before_data_creation(RC_ROOT, EXE, DATA)
    if not ok_layout:
        print(f"REFUSED LAYOUT/AUTH: {layout_detail}", file=sys.stderr)
        print(
            "Do not create data roots before complete activation authorization.",
            file=sys.stderr,
        )
        return 2

    before = _snapshot_protected()
    if before.get("complete") is False:
        print("REFUSED: protected-path baseline snapshot incomplete.", file=sys.stderr)
        return 2

    env = os.environ.copy()
    env["LG_AUTHORIZED_RC_ROOT"] = str(RC_ROOT)
    env["LG_DATA_DIR"] = str(DATA)
    env["LG_RC_SMOKE"] = "1"
    env["LG_20D3_NETWORK_REFUSED"] = "1"
    env["LG_DIAGNOSTICS_NONCE"] = nonce
    for key in (
        "LG_PRODUCTION_ADAPTIVE_READY",
        "LG_20D2_ISOLATED_RC",
        "LG_LOCAL_CANDIDATE",
        "LG_LOCKED_ADAPTIVE_READY",
        "LG_TEST_RC_ANCHOR",
    ):
        env.pop(key, None)

    diag_path = DATA / DIAGNOSTICS_EVIDENCE_NAME
    if diag_path.exists():
        try:
            diag_path.unlink()
        except OSError:
            print("REFUSED: cannot clear stale diagnostics evidence.", file=sys.stderr)
            return 2

    check = subprocess.run(
        [str(EXE), "--check", "--rc-smoke"],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    # Capture and validate --check evidence BEFORE any GUI invocation can overwrite it.
    diag = _load_diagnostics_evidence(diag_path)
    manifest = {}
    if MANIFEST.is_file():
        try:
            manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            manifest = {}
    expected_commit = _authorized_build_commit(manifest)
    diagnostics_ok, diagnostics_detail = validate_diagnostics_evidence(
        diag,
        nonce=nonce,
        expected_anchor=str(RC_ROOT),
        expected_data_root=str(DATA),
        expected_commit_sha=expected_commit,
        invocation_started=invocation_started,
        check_returncode=check.returncode,
    )
    if expected_commit and str(manifest.get("commit_sha") or "").strip() != expected_commit:
        diagnostics_ok = False
        diagnostics_detail = "build manifest commit_sha does not match authorized revision"

    # Optional brief GUI launch — process-alive is not initialization.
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
    check_ok = check.returncode == 0
    activation_refusal = _looks_like_activation_refusal(
        check.stdout or "", check.stderr or ""
    )
    if diag and diag.get("status") == "refused":
        activation_refusal = True
    if not diagnostics_ok and "refused" in diagnostics_detail.lower():
        activation_refusal = True

    protected_complete = (before.get("complete", True) is not False) and (
        after.get("complete", True) is not False
    )
    # Identical incomplete manifests never establish unchanged proof.
    protected_unchanged = protected_complete and before == after
    diagnostics_evidence_ok = bool(diagnostics_ok) and not activation_refusal

    outcome = classify_smoke_success(
        check_ok=check_ok,
        protected_unchanged=protected_unchanged,
        protected_complete=protected_complete,
        activation_refusal=activation_refusal,
        still_running=still_running,
        diagnostics_evidence_ok=diagnostics_evidence_ok,
    )
    success = bool(outcome["successful_diagnostics"])

    evidence = {
        "tag": "APP_20D3B_NETWORK_REFUSED_SMOKE_PREFLIGHT_R4",
        "recorded_at": _utc(),
        "diagnostics_nonce": nonce,
        "diagnostics_validation": diagnostics_detail,
        "authorized_build_commit": expected_commit,
        "note": (
            "Network-refused tooling check only. NOT live production-connected smoke. "
            "Distinct evidence file — historical Phase 20.3A/R2/R3 JSON preserved."
        ),
        "authorized_rc_root": str(RC_ROOT),
        "layout_validation": layout_detail,
        "exe": str(EXE),
        "exe_sha256": _sha256_file(EXE),
        "data_root": str(DATA),
        "data_created_by_smoke": DATA.exists(),
        "manifest": manifest,
        "check_exit_code": check.returncode,
        "check_stdout_tail": (check.stdout or "")[-2000:],
        "check_stderr_tail": (check.stderr or "")[-2000:],
        "diagnostics_evidence": diag,
        "gui_brief_launch_running_after_8s": still_running,
        "gui_exit_code_if_exited": gui_exit,
        "outcome_classification": outcome,
        "protected_before": before,
        "protected_after": after,
        "protected_unchanged": protected_unchanged,
        "frozen_gui_verification": {
            "home_and_vocabulary": "manual_owner",
            "actual_gui_interaction": "manual_owner",
            "automation_limit": (
                "Process-alive is not initialization; GUI remains Owner-manual."
            ),
        },
    }
    EVIDENCE.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "ok": success,
                "protected_unchanged": protected_unchanged,
                "activation_refusal": activation_refusal,
                "diagnostics_evidence_ok": diagnostics_evidence_ok,
                "diagnostics_validation": diagnostics_detail,
                "evidence": str(EVIDENCE),
            },
            indent=2,
        )
    )
    if activation_refusal:
        print("FAIL: activation refusal is not successful diagnostics.", file=sys.stderr)
        return 1
    if not diagnostics_evidence_ok:
        print(
            f"FAIL: diagnostics evidence rejected: {diagnostics_detail}",
            file=sys.stderr,
        )
        return 1
    if not protected_unchanged or not protected_complete:
        print("FAIL: protected paths changed or snapshot incomplete.", file=sys.stderr)
        return 1
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
