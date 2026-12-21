"""Synthetic preflight, compatibility, and rollback tests for deploy_lemmatize_update.sh.

Exercises the exact Hetzner VPS /api/lemmatize update script against a synthetic
legacy server layout matching the observed live preflight (missing
``app_environment.py`` and ``lemmatize_quota.py``) without contacting any live VPS
or modifying production paths.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DEPLOY_SCRIPT = ROOT / "deploy" / "hetzner" / "deploy_lemmatize_update.sh"
SETUP_SCRIPT = ROOT / "deploy" / "hetzner" / "setup.sh"
APP_DIR = ROOT / "app"

MATCHED_PEERS = (
    "account_store.py",
    "sync_http.py",
    "sync_store.py",
    "listening.py",
    "listening_content.py",
    "reading_schema.py",
    "text_utils.py",
    "vocab_identity.py",
    "vocabulary_model.py",
)

LEGACY_REPLACED_FILES = (
    "account_server.py",
    "ai_teacher.py",
    "config.py",
    "languages.py",
    "ai/__init__.py",
    "ai/base.py",
    "ai/service.py",
    "ai/openai_provider.py",
)

NEWLY_ADDED_FILES = (
    "app_environment.py",
    "lemmatize_quota.py",
)


def _find_bash() -> str:
    for cand in (
        r"C:\Program Files\Git\bin\bash.exe",
        shutil.which("bash") or "",
    ):
        if cand and Path(cand).is_file():
            # Avoid broken WindowsApps WSL stub when Git Bash is available.
            if "WindowsApps" in cand and Path(r"C:\Program Files\Git\bin\bash.exe").is_file():
                continue
            return cand
    pytest.skip("bash executable not available")


def _to_posix(path: Path) -> str:
    text = str(path.resolve())
    if len(text) >= 2 and text[1] == ":":
        drive = text[0].lower()
        rest = text[2:].replace("\\", "/")
        return f"/{drive}{rest}"
    return text.replace("\\", "/")


def _parse_bash_array(script_path: Path, name: str) -> list[str]:
    text = script_path.read_text(encoding="utf-8")
    match = re.search(rf"(?m)^{re.escape(name)}=\((.*?)\)", text, re.S)
    assert match, f"{name}=(...) missing in {script_path}"
    return re.findall(r"[A-Za-z0-9_./-]+\.py", match.group(1))


def _build_synthetic_legacy_vps(root: Path) -> dict[str, Path]:
    """Create a synthetic legacy VPS tree matching the observed live preflight:
    - matched peer modules present
    - legacy versions of replaced files present
    - app_environment.py and lemmatize_quota.py ABSENT
    - .env, accounts.db, study_sync.db, Caddyfile present with sentinel contents
    """
    app_live = root / "app_live"
    app_live.mkdir(parents=True, exist_ok=True)
    for peer in MATCHED_PEERS:
        dst = app_live / peer
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(APP_DIR / peer, dst)

    for rel in LEGACY_REPLACED_FILES:
        dst = app_live / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(f"# LEGACY_SENTINEL {rel}\n", encoding="utf-8")

    # Confirm missing-module condition from live preflight
    for added in NEWLY_ADDED_FILES:
        assert not (app_live / added).exists()

    env_file = app_live / ".env"
    env_file.write_text("OPENAI_API_KEY=sk-synthetic-never-touched\nSTUDY_SYNC_ENABLED=1\n", encoding="utf-8")
    accounts_db = app_live / "accounts.db"
    accounts_db.write_bytes(b"LEGACY_ACCOUNTS_DB_SENTINEL")
    sync_db = app_live / "study_sync.db"
    sync_db.write_bytes(b"LEGACY_SYNC_DB_SENTINEL")
    caddy = root / "Caddyfile"
    caddy.write_text("langstudyguard.com {\n\treverse_proxy 127.0.0.1:8765\n}\n", encoding="utf-8")

    return {
        "root": root,
        "app_live": app_live,
        "backups": root / "backups",
        "caddy": caddy,
        "env": env_file,
        "accounts_db": accounts_db,
        "sync_db": sync_db,
    }


def _assert_sentinels_preserved(paths: dict[str, Path]) -> None:
    assert paths["env"].read_text(encoding="utf-8") == "OPENAI_API_KEY=sk-synthetic-never-touched\nSTUDY_SYNC_ENABLED=1\n"
    assert paths["accounts_db"].read_bytes() == b"LEGACY_ACCOUNTS_DB_SENTINEL"
    assert paths["sync_db"].read_bytes() == b"LEGACY_SYNC_DB_SENTINEL"


def _assert_legacy_tree_intact(paths: dict[str, Path]) -> None:
    app_live = paths["app_live"]
    for rel in LEGACY_REPLACED_FILES:
        assert (app_live / rel).read_text(encoding="utf-8") == f"# LEGACY_SENTINEL {rel}\n"
    for added in NEWLY_ADDED_FILES:
        assert not (app_live / added).exists(), f"Newly added file should not remain: {added}"
    assert paths["caddy"].read_text(encoding="utf-8") == "langstudyguard.com {\n\treverse_proxy 127.0.0.1:8765\n}\n"
    _assert_sentinels_preserved(paths)


def test_deploy_manifest_closure_lf_endings_and_bash_syntax():
    raw = DEPLOY_SCRIPT.read_bytes()
    assert raw.count(b"\r\n") == 0, "deploy_lemmatize_update.sh must use LF line endings"

    deploy_files = _parse_bash_array(DEPLOY_SCRIPT, "FILES")
    setup_files = set(_parse_bash_array(SETUP_SCRIPT, "FILES"))

    assert "app_environment.py" in deploy_files
    assert "lemmatize_quota.py" in deploy_files
    for rel in deploy_files:
        assert (APP_DIR / rel).is_file(), f"Missing in app/: {rel}"
        assert rel in setup_files, f"Missing in setup.sh FILES: {rel}"

    bash = _find_bash()
    res = subprocess.run(
        [bash, "-n", _to_posix(DEPLOY_SCRIPT)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert res.returncode == 0, res.stderr


def test_missing_app_environment_reproduces_blocker_and_complete_closure_fixes_it(tmp_path):
    """Reproduce observed missing app_environment.py failure and prove corrected closure imports cleanly."""
    deploy_files = _parse_bash_array(DEPLOY_SCRIPT, "FILES")

    # 1. Without app_environment.py -> fails with ModuleNotFoundError
    broken = tmp_path / "broken_vps"
    broken.mkdir()
    for peer in MATCHED_PEERS:
        shutil.copyfile(APP_DIR / peer, broken / peer)
    for rel in deploy_files:
        if rel == "app_environment.py":
            continue
        dst = broken / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(APP_DIR / rel, dst)

    env = os.environ.copy()
    env.pop("STUDY_SYNC_ENABLED", None)
    env.pop("STUDY_SYNC_DIR", None)
    env["PYTHONPATH"] = str(broken)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    fail_res = subprocess.run(
        [sys.executable, "-c", "import account_server"],
        cwd=str(broken),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert fail_res.returncode != 0
    assert "app_environment" in fail_res.stderr

    # 2. With complete deploy_files closure -> imports cleanly and creates zero DBs
    fixed = tmp_path / "fixed_vps"
    fixed.mkdir()
    for peer in MATCHED_PEERS:
        shutil.copyfile(APP_DIR / peer, fixed / peer)
    for rel in deploy_files:
        dst = fixed / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(APP_DIR / rel, dst)

    env["PYTHONPATH"] = str(fixed)
    ok_res = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import pathlib, account_server, app_environment, lemmatize_quota\n"
                "assert callable(account_server._lemmatize)\n"
                "assert callable(account_server._grade)\n"
                "assert callable(account_server._reading)\n"
                "assert callable(account_server._listening)\n"
                "assert callable(account_server._enrich)\n"
                "assert list(pathlib.Path('.').rglob('study_sync.db')) == []\n"
                "assert list(pathlib.Path('.').rglob('lemmatize_quota.db')) == []\n"
                "print('CLOSURE_OK')\n"
            ),
        ],
        cwd=str(fixed),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert ok_res.returncode == 0, ok_res.stderr
    assert "CLOSURE_OK" in ok_res.stdout


def test_deploy_script_staging_success_manual_rollback_and_auto_rollback(tmp_path):
    """Execute the real deploy_lemmatize_update.sh against a synthetic legacy layout."""
    bash = _find_bash()
    env = os.environ.copy()
    env["TEST_PYTHON"] = _to_posix(Path(sys.executable))

    # 0. Safety check: --synthetic-test-root refuses production paths
    refused = subprocess.run(
        [bash, _to_posix(DEPLOY_SCRIPT), "--synthetic-test-root", "/opt/language-guard"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert refused.returncode != 0
    assert "Refusing unsafe" in refused.stdout

    # 1. Pre-modification Caddy validation failure -> leaves live tree 100% untouched
    paths_caddy_fail = _build_synthetic_legacy_vps(tmp_path / "case_caddy_fail")
    r_caddy = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths_caddy_fail["root"]),
            "--inject-failure",
            "caddy_validate",
            "langstudyguard.com",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_caddy.returncode != 0
    _assert_legacy_tree_intact(paths_caddy_fail)
    assert not paths_caddy_fail["backups"].exists()

    # 2. Automatic rollback on copy, restart, and health-check failures
    for stage in ("copy", "restart", "health"):
        paths_fail = _build_synthetic_legacy_vps(tmp_path / f"case_fail_{stage}")
        r_fail = subprocess.run(
            [
                bash,
                _to_posix(DEPLOY_SCRIPT),
                "--synthetic-test-root",
                _to_posix(paths_fail["root"]),
                "--inject-failure",
                stage,
                "langstudyguard.com",
            ],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert r_fail.returncode != 0
        assert "ROLLBACK_COMPLETE" in r_fail.stdout, r_fail.stdout + r_fail.stderr
        _assert_legacy_tree_intact(paths_fail)

    # 3. Happy-path staged deploy followed by tested manual --rollback
    paths_ok = _build_synthetic_legacy_vps(tmp_path / "case_ok")
    r_ok = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths_ok["root"]),
            "langstudyguard.com",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_ok.returncode == 0, r_ok.stdout + r_ok.stderr
    assert "PREFLIGHT_CADDY_OK" in r_ok.stdout
    assert "STAGED_IMPORT_OK" in r_ok.stdout
    assert "LIVE_IMPORT_OK" in r_ok.stdout
    assert "POST_DEPLOY_OK" in r_ok.stdout
    assert (paths_ok["app_live"] / "app_environment.py").is_file()
    assert (paths_ok["app_live"] / "lemmatize_quota.py").is_file()
    assert "read_body 15s" in paths_ok["caddy"].read_text(encoding="utf-8")
    _assert_sentinels_preserved(paths_ok)

    # Inspect backup manifest covers BOTH REPLACED and ADDED entries
    backup_dirs = list(paths_ok["backups"].iterdir())
    assert len(backup_dirs) == 1
    manifest_text = (backup_dirs[0] / "manifest.txt").read_text(encoding="utf-8")
    assert "REPLACED account_server.py" in manifest_text
    assert "REPLACED config.py" in manifest_text
    assert "ADDED app_environment.py" in manifest_text
    assert "ADDED lemmatize_quota.py" in manifest_text

    # Run manual --rollback and verify exact restoration (including deletion of ADDED files)
    r_rb = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths_ok["root"]),
            "--rollback",
            _to_posix(backup_dirs[0]),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_rb.returncode == 0, r_rb.stdout + r_rb.stderr
    assert "ROLLBACK_COMPLETE" in r_rb.stdout
    _assert_legacy_tree_intact(paths_ok)


def test_upgraded_server_preserves_existing_production_api_compatibility(monkeypatch, tmp_path):
    """Verify GET / and all existing + new authenticated POST routes on the updated Handler."""
    import account_server
    import account_store
    import ai_teacher

    monkeypatch.setenv("LEMMATIZE_QUOTA_DIR", str(tmp_path))
    monkeypatch.delenv("STUDY_SYNC_ENABLED", raising=False)
    account_server._reset_lemmatize_guard()

    accounts_dir = tmp_path / "accounts"
    accounts_dir.mkdir(parents=True, exist_ok=True)
    account_store.add_user("compat", "StrongPass123!", folder=str(accounts_dir))

    orig_login = account_store.login
    orig_user = account_store.user_for_token
    monkeypatch.setattr(account_store, "login", lambda u, p: orig_login(u, p, folder=str(accounts_dir)))
    monkeypatch.setattr(account_store, "user_for_token", lambda t: orig_user(t, folder=str(accounts_dir)))
    monkeypatch.setattr(ai_teacher, "check_sentence", lambda *a, **k: {"is_correct_usage": True, "score": 1.0, "feedback_vi": "ok", "corrected_sentence": "ok", "suggested_sentence": "ok"})
    monkeypatch.setattr(ai_teacher, "enrich_vocabulary", lambda *a, **k: {"part_of_speech": "noun"})
    monkeypatch.setattr(ai_teacher, "lemmatize_word", lambda *a, **k: {"lemma": "gaan", "meaning": "đi", "part_of_speech": "verb", "note": ""})

    server = ThreadingHTTPServer(("127.0.0.1", 0), account_server.Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"

    def _req(method: str, path: str, body=None, token: str = "") -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(base + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    try:
        # 1. Health GET /
        st, body = _req("GET", "/")
        assert st == 200 and body.get("ok") is True

        # 2. Login -> returns token + user_id + username
        st, login_body = _req("POST", "/api/login", {"username": "compat", "password": "StrongPass123!"})
        assert st == 200 and login_body["token"] and login_body["user_id"] >= 1
        token = login_body["token"]

        # 3. Session
        st, sess = _req("POST", "/api/session", {}, token=token)
        assert st == 200 and sess["username"] == "compat"

        # 4. Existing AI routes (/api/grade, /api/enrich) + new /api/lemmatize
        st, _ = _req("POST", "/api/grade", {"word": "fiets", "sentence": "Ik heb een fiets.", "meaning": "xe đạp", "language": "nl", "native": "vi"}, token=token)
        assert st == 200
        st, _ = _req("POST", "/api/enrich", {"word": "fiets", "meaning": "xe đạp", "language": "nl", "native": "vi"}, token=token)
        assert st == 200
        st, lem = _req("POST", "/api/lemmatize", {"word": "ging", "sentence": "Hij ging weg.", "language": "nl", "native": "vi"}, token=token)
        assert st == 200 and lem["lemma"] == "gaan"

        # 5. Unauthenticated probes return 401 across all routes
        for route in ("/api/session", "/api/grade", "/api/reading", "/api/listening", "/api/enrich", "/api/lemmatize"):
            st, _ = _req("POST", route, {"word": "huis", "language": "nl", "native": "vi"})
            assert st == 401

        # 6. Sync route with STUDY_SYNC_ENABLED unset returns 404 and does NOT create study_sync.db
        st, _ = _req("POST", "/api/sync/vocabulary/changes", {}, token=token)
        assert st == 404
    finally:
        account_server._reset_lemmatize_guard()
        server.shutdown()
        server.server_close()


def test_rollback_rejects_missing_backup_invalid_manifest_and_restart_or_health_failures(tmp_path):
    """Regression for false ROLLBACK_COMPLETE on missing backup, bad manifest, or restart/health fail."""
    bash = _find_bash()
    env = os.environ.copy()
    env["TEST_PYTHON"] = _to_posix(Path(sys.executable))

    # Every curl call in deploy_lemmatize_update.sh must carry bounded connect & max-time flags.
    script_text = DEPLOY_SCRIPT.read_text(encoding="utf-8")
    curl_lines = [line.strip() for line in script_text.splitlines() if "curl " in line and not line.strip().startswith("#")]
    assert curl_lines, "Expected curl health-check invocations in deploy script"
    for line in curl_lines:
        assert "--connect-timeout" in line, f"Missing --connect-timeout on: {line}"
        assert "--max-time" in line, f"Missing --max-time on: {line}"

    # Run a valid deploy first so we have a real backup directory and upgraded live tree.
    paths = _build_synthetic_legacy_vps(tmp_path / "rb_base")
    r_ok = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths["root"]),
            "langstudyguard.com",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_ok.returncode == 0, r_ok.stdout + r_ok.stderr
    backup_dir = next(paths["backups"].iterdir())
    assert "REPLACED_CADDY Caddyfile" in (backup_dir / "manifest.txt").read_text(encoding="utf-8")

    # Snapshot upgraded config.py & account_server.py to prove pre-validation aborts BEFORE any write.
    upgraded_server_bytes = (paths["app_live"] / "account_server.py").read_bytes()
    upgraded_config_bytes = (paths["app_live"] / "config.py").read_bytes()

    # 1. Missing backup file for a REPLACED entry -> MUST fail non-zero, NEVER print ROLLBACK_COMPLETE,
    #    and MUST NOT partially restore earlier entries (all-or-nothing pre-validation).
    bad_missing = tmp_path / "bak_missing_file"
    shutil.copytree(backup_dir, bad_missing)
    (bad_missing / "files" / "config.py").unlink()
    r_miss = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths["root"]),
            "--rollback",
            _to_posix(bad_missing),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_miss.returncode != 0
    assert "ROLLBACK_COMPLETE" not in r_miss.stdout
    assert "ROLLBACK_FAILED" in r_miss.stdout
    assert "Missing backup file" in r_miss.stdout
    # Live files remained untouched because pre-validation rejected before restoring anything
    assert (paths["app_live"] / "account_server.py").read_bytes() == upgraded_server_bytes
    assert (paths["app_live"] / "config.py").read_bytes() == upgraded_config_bytes
    assert (paths["app_live"] / "app_environment.py").is_file()

    # 2. Missing backup Caddyfile when REPLACED_CADDY is declared -> rejected before restoring anything
    bad_caddy = tmp_path / "bak_missing_caddy"
    shutil.copytree(backup_dir, bad_caddy)
    (bad_caddy / "Caddyfile").unlink()
    r_bc = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths["root"]),
            "--rollback",
            _to_posix(bad_caddy),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_bc.returncode != 0
    assert "ROLLBACK_COMPLETE" not in r_bc.stdout
    assert "Missing backup Caddyfile" in r_bc.stdout

    # 3. Invalid manifest entries (traversal, absolute path, unknown action, empty) -> rejected cleanly
    for label, bad_manifest in (
        ("traversal", "REPLACED ../escape.py\n"),
        ("absolute", "REPLACED /etc/passwd.py\n"),
        ("added_traversal", "ADDED ../evil.py\n"),
        ("unknown_action", "DELETE config.py\n"),
        ("empty", "\n"),
    ):
        bad_dir = tmp_path / f"bak_bad_{label}"
        bad_dir.mkdir()
        (bad_dir / "manifest.txt").write_text(bad_manifest, encoding="utf-8")
        r_bad = subprocess.run(
            [
                bash,
                _to_posix(DEPLOY_SCRIPT),
                "--synthetic-test-root",
                _to_posix(paths["root"]),
                "--rollback",
                _to_posix(bad_dir),
            ],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert r_bad.returncode != 0, f"Expected failure for {label}"
        assert "ROLLBACK_COMPLETE" not in r_bad.stdout, f"False ROLLBACK_COMPLETE for {label}"
        assert (paths["app_live"] / "account_server.py").read_bytes() == upgraded_server_bytes

    # 4. Failed rollback service restart -> MUST fail non-zero and NEVER print ROLLBACK_COMPLETE
    r_restart_fail = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths["root"]),
            "--inject-failure",
            "rollback_restart",
            "--rollback",
            _to_posix(backup_dir),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_restart_fail.returncode != 0
    assert "ROLLBACK_COMPLETE" not in r_restart_fail.stdout
    assert "ROLLBACK_FAILED" in r_restart_fail.stdout

    # 5. Failed rollback backend health check -> MUST fail non-zero and NEVER print ROLLBACK_COMPLETE
    r_health_fail = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths["root"]),
            "--inject-failure",
            "rollback_health",
            "--rollback",
            _to_posix(backup_dir),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_health_fail.returncode != 0
    assert "ROLLBACK_COMPLETE" not in r_health_fail.stdout
    assert "ROLLBACK_FAILED" in r_health_fail.stdout

    # 6. Clean rollback with healthy restart & backend verification -> ROLLBACK_COMPLETE + exit 0
    r_good_rb = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths["root"]),
            "--rollback",
            _to_posix(backup_dir),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_good_rb.returncode == 0, r_good_rb.stdout + r_good_rb.stderr
    assert "ROLLBACK_COMPLETE" in r_good_rb.stdout
    _assert_legacy_tree_intact(paths)


def test_production_branch_test_mode_0_errexit_suppressed_failures_propagate(tmp_path):
    """Exercise actual TEST_MODE=0 production branches with mocked systemctl/curl/caddy/chown/install
    inside conditional (if ! / OR-list) contexts where Bash suppresses errexit."""
    bash = _find_bash()
    stub_bin = tmp_path / "stub_bin"
    stub_bin.mkdir()

    def _write_stub(name: str, body: str) -> None:
        p = stub_bin / name
        p.write_text("#!/bin/bash\n" + body + "\n", encoding="utf-8", newline="\n")
        p.chmod(0o755)

    # Mocked system binaries controlled by env vars (no live system calls!)
    _write_stub(
        "systemctl",
        (
            'cmd="$1"; svc="${2:-}"; svc3="${3:-}"\n'
            'if [[ "${cmd}" == "restart" && "${svc}" == "language-guard.service" ]]; then exit "${STUB_LG_RESTART_RC:-0}"; fi\n'
            'if [[ "${cmd}" == "reload" && "${svc}" == "caddy" ]]; then exit "${STUB_CADDY_RELOAD_RC:-0}"; fi\n'
            'if [[ "${cmd}" == "restart" && "${svc}" == "caddy" ]]; then exit "${STUB_CADDY_RESTART_RC:-0}"; fi\n'
            'if [[ "${cmd}" == "is-active" && "${svc3}" == "language-guard.service" ]]; then exit "${STUB_LG_ACTIVE_RC:-0}"; fi\n'
            'if [[ "${cmd}" == "is-active" && "${svc3}" == "caddy.service" ]]; then exit "${STUB_CADDY_ACTIVE_RC:-0}"; fi\n'
            'exit 0'
        ),
    )
    _write_stub(
        "curl",
        'exit "${STUB_CURL_RC:-0}"',
    )
    _write_stub(
        "caddy",
        'exit "${STUB_CADDY_VALIDATE_RC:-0}"',
    )
    _write_stub("chown", 'exit "${STUB_CHOWN_RC:-0}"')
    _write_stub("chmod", "exit 0")
    _write_stub("sleep", "exit 0")
    _write_stub(
        "install",
        'if [[ "${STUB_INSTALL_RC:-0}" -ne 0 ]]; then exit "${STUB_INSTALL_RC}"; fi\n'
        'cp "${@: -2}"',
    )

    script_posix = _to_posix(DEPLOY_SCRIPT)
    stub_posix = _to_posix(stub_bin)

    def _run_prod_snippet(snippet: str, extra_env: dict[str, str]) -> subprocess.CompletedProcess:
        env = os.environ.copy()
        env.update(extra_env)
        cmd = (
            f'set -euo pipefail\n'
            f'export PATH="{stub_posix}:$PATH"\n'
            f'source "{script_posix}"\n'
            f'TEST_MODE=0\n'
            f'{snippet}\n'
        )
        return subprocess.run(
            [bash, "-c", cmd],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    # 1. Reproduced bug #1: language-guard restart fails while caddy reload succeeds
    #    inside `if ! restart_services` (errexit suppressed) -> MUST return non-zero!
    r1 = _run_prod_snippet(
        'if ! restart_services "rollback"; then echo "PROPAGATED_FAIL"; else echo "FALSE_OK"; fi',
        {"STUB_LG_RESTART_RC": "1", "STUB_CADDY_RELOAD_RC": "0"},
    )
    assert r1.returncode == 0
    assert "PROPAGATED_FAIL" in r1.stdout
    assert "FALSE_OK" not in r1.stdout

    # 2. Both caddy reload and caddy restart fail -> MUST propagate failure
    r2 = _run_prod_snippet(
        'if ! restart_services "rollback"; then echo "PROPAGATED_FAIL"; else echo "FALSE_OK"; fi',
        {"STUB_LG_RESTART_RC": "0", "STUB_CADDY_RELOAD_RC": "1", "STUB_CADDY_RESTART_RC": "1"},
    )
    assert "PROPAGATED_FAIL" in r2.stdout
    assert "FALSE_OK" not in r2.stdout

    # 3. Reproduced bug #2: check_rollback_health with failing systemctl is-active AND failing curl
    #    inside `if ! check_rollback_health` -> MUST propagate failure!
    for fail_env in (
        {"STUB_LG_ACTIVE_RC": "3", "STUB_CADDY_ACTIVE_RC": "0", "STUB_CURL_RC": "0"},
        {"STUB_LG_ACTIVE_RC": "0", "STUB_CADDY_ACTIVE_RC": "3", "STUB_CURL_RC": "0"},
        {"STUB_LG_ACTIVE_RC": "0", "STUB_CADDY_ACTIVE_RC": "0", "STUB_CURL_RC": "7"},
        {"STUB_LG_ACTIVE_RC": "3", "STUB_CADDY_ACTIVE_RC": "3", "STUB_CURL_RC": "7"},
    ):
        r3 = _run_prod_snippet(
            'if ! check_rollback_health; then echo "HEALTH_FAIL"; else echo "FALSE_HEALTH_OK"; fi',
            fail_env,
        )
        assert "HEALTH_FAIL" in r3.stdout, f"Failed for {fail_env}: {r3.stdout}"
        assert "FALSE_HEALTH_OK" not in r3.stdout

    # 4. Full restore_from_backup under TEST_MODE=0 in OR-list context (same as EXIT trap):
    #    prepare a valid backup + upgraded tree in tmp_path
    paths = _build_synthetic_legacy_vps(tmp_path / "prod_rb")
    env_prep = os.environ.copy()
    env_prep["TEST_PYTHON"] = _to_posix(Path(sys.executable))
    prep = subprocess.run(
        [
            bash,
            script_posix,
            "--synthetic-test-root",
            _to_posix(paths["root"]),
            "langstudyguard.com",
        ],
        env=env_prep,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert prep.returncode == 0, prep.stdout + prep.stderr
    bdir = next(paths["backups"].iterdir())
    app_posix = _to_posix(paths["app_live"])
    caddy_posix = _to_posix(paths["caddy"])
    bdir_posix = _to_posix(bdir)

    # 4a. language-guard restart fails (caddy reload ok) inside OR-list -> ROLLBACK_FAILED, never ROLLBACK_COMPLETE
    r4a = _run_prod_snippet(
        f'APP_DIR="{app_posix}"; CADDYFILE_PATH="{caddy_posix}"; '
        f'restore_from_backup "{bdir_posix}" || echo "OR_LIST_CAUGHT"',
        {"STUB_LG_RESTART_RC": "1", "STUB_CADDY_RELOAD_RC": "0"},
    )
    assert "OR_LIST_CAUGHT" in r4a.stdout
    assert "ROLLBACK_FAILED: service restart failed" in r4a.stdout, r4a.stdout + r4a.stderr
    assert "ROLLBACK_COMPLETE" not in r4a.stdout

    # 4b. curl fails during rollback health inside OR-list -> ROLLBACK_FAILED, never ROLLBACK_COMPLETE
    r4b = _run_prod_snippet(
        f'APP_DIR="{app_posix}"; CADDYFILE_PATH="{caddy_posix}"; '
        f'restore_from_backup "{bdir_posix}" || echo "OR_LIST_CAUGHT"',
        {"STUB_CURL_RC": "28"},
    )
    assert "OR_LIST_CAUGHT" in r4b.stdout
    assert "ROLLBACK_FAILED: backend health verification failed" in r4b.stdout, r4b.stdout + r4b.stderr
    assert "ROLLBACK_COMPLETE" not in r4b.stdout

    # 4c. caddy validate fails during Caddyfile restore inside OR-list -> ROLLBACK_FAILED
    r4c = _run_prod_snippet(
        f'APP_DIR="{app_posix}"; CADDYFILE_PATH="{caddy_posix}"; '
        f'restore_from_backup "{bdir_posix}" || echo "OR_LIST_CAUGHT"',
        {"STUB_CADDY_VALIDATE_RC": "1"},
    )
    assert "OR_LIST_CAUGHT" in r4c.stdout
    assert "ROLLBACK_FAILED: backup Caddyfile invalid" in r4c.stdout, r4c.stdout + r4c.stderr
    assert "ROLLBACK_COMPLETE" not in r4c.stdout

    # 4d. All mocked commands succeed under TEST_MODE=0 -> ROLLBACK_COMPLETE and legacy tree restored!
    r4d = _run_prod_snippet(
        f'APP_DIR="{app_posix}"; CADDYFILE_PATH="{caddy_posix}"; '
        f'restore_from_backup "{bdir_posix}"',
        {},
    )
    assert r4d.returncode == 0, r4d.stdout + r4d.stderr
    assert "ROLLBACK_COMPLETE" in r4d.stdout
    _assert_legacy_tree_intact(paths)


def _install_runnable_legacy_ai_stubs(paths: dict[str, Path]) -> None:
    """Make legacy config.py and ai/openai_provider.py runnable so rollback can verify
    the real legacy python-dotenv + OpenAIProvider._model_name() resolution."""
    app_live = paths["app_live"]
    (app_live / "config.py").write_text(
        "import os\n"
        "from dotenv import load_dotenv\n"
        "load_dotenv()\n"
        "OPENAI_MODEL = 'gpt-4o-mini'\n"
        "def reload():\n"
        "    global OPENAI_MODEL\n"
        "    load_dotenv()\n"
        "    OPENAI_MODEL = (os.getenv('OPENAI_MODEL') or 'gpt-4o-mini').strip()\n"
        "reload()\n",
        encoding="utf-8",
        newline="\n",
    )
    (app_live / "ai" / "openai_provider.py").write_text(
        "import config\n"
        "class OpenAIProvider:\n"
        "    def _model_name(self):\n"
        "        return config.OPENAI_MODEL or 'gpt-4o-mini'\n",
        encoding="utf-8",
        newline="\n",
    )


def test_deploy_set_model_and_config_rollback_preserves_secrets(tmp_path):
    """Verify --set-model updates OPENAI_MODEL with .env backup and rolls back cleanly."""
    bash = _find_bash()
    env = os.environ.copy()
    env["TEST_PYTHON"] = _to_posix(Path(sys.executable))

    # 1. Unsafe model value rejected before touching anything
    paths_bad = _build_synthetic_legacy_vps(tmp_path / "bad_model")
    orig_env_bytes = (paths_bad["app_live"] / ".env").read_bytes()
    r_bad = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths_bad["root"]),
            "--set-model",
            "gpt-6-luna; rm -rf /",
            "langstudyguard.com",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_bad.returncode != 0
    assert (paths_bad["app_live"] / ".env").read_bytes() == orig_env_bytes

    # 2. Failed deploy with --set-model gpt-6-luna -> automatic rollback restores OPENAI_MODEL=gpt-4o-mini
    paths_auto = _build_synthetic_legacy_vps(tmp_path / "auto_env_rb")
    _install_runnable_legacy_ai_stubs(paths_auto)
    (paths_auto["app_live"] / ".env").write_text(
        "OPENAI_API_KEY=sk-sentinel-keep-me-unchanged\nOPENAI_MODEL=gpt-4o-mini\nSTUDY_SYNC_ENABLED=0\n",
        encoding="utf-8",
        newline="\n",
    )
    orig_auto_env = (paths_auto["app_live"] / ".env").read_bytes()
    r_auto = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths_auto["root"]),
            "--set-model",
            "gpt-6-luna",
            "--inject-failure",
            "health",
            "langstudyguard.com",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_auto.returncode != 0
    assert "ROLLBACK_COMPLETE" in r_auto.stdout
    assert "RESTORED .env" in r_auto.stdout
    assert (paths_auto["app_live"] / ".env").read_bytes() == orig_auto_env
    assert "sk-sentinel-keep-me-unchanged" not in r_auto.stdout + r_auto.stderr

    # 3. Successful deploy with --set-model gpt-6-luna -> updates only OPENAI_MODEL, preserves key,
    #    records REPLACED_ENV .env, rejects missing .env backup on rollback, and manual --rollback restores .env
    paths_ok = _build_synthetic_legacy_vps(tmp_path / "ok_env_rb")
    _install_runnable_legacy_ai_stubs(paths_ok)
    (paths_ok["app_live"] / ".env").write_text(
        "OPENAI_API_KEY=sk-sentinel-keep-me-unchanged\nOPENAI_MODEL=gpt-4o-mini\nSTUDY_SYNC_ENABLED=0\n",
        encoding="utf-8",
        newline="\n",
    )
    orig_ok_env = (paths_ok["app_live"] / ".env").read_bytes()
    r_ok = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths_ok["root"]),
            "--set-model",
            "gpt-6-luna",
            "langstudyguard.com",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_ok.returncode == 0, r_ok.stdout + r_ok.stderr
    assert "UPDATED_ENV_MODEL gpt-6-luna" in r_ok.stdout
    assert "sk-sentinel-keep-me-unchanged" not in r_ok.stdout + r_ok.stderr
    updated_env = (paths_ok["app_live"] / ".env").read_text(encoding="utf-8")
    assert "OPENAI_MODEL=gpt-6-luna\n" in updated_env
    assert "OPENAI_MODEL=gpt-4o-mini" not in updated_env
    assert "OPENAI_API_KEY=sk-sentinel-keep-me-unchanged\n" in updated_env
    assert "STUDY_SYNC_ENABLED=0\n" in updated_env

    bdir = next(paths_ok["backups"].iterdir())
    assert "REPLACED_ENV .env" in (bdir / "manifest.txt").read_text(encoding="utf-8")
    assert (bdir / ".env").read_bytes() == orig_ok_env

    # Missing backup .env must fail pre-validation before restoring anything
    broken_bdir = tmp_path / "broken_env_bak"
    shutil.copytree(bdir, broken_bdir)
    (broken_bdir / ".env").unlink()
    r_missing = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths_ok["root"]),
            "--rollback",
            _to_posix(broken_bdir),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_missing.returncode != 0
    assert "ROLLBACK_COMPLETE" not in r_missing.stdout
    assert "OPENAI_MODEL=gpt-6-luna" in (paths_ok["app_live"] / ".env").read_text(encoding="utf-8")

    # Manual --rollback restores .env back to OPENAI_MODEL=gpt-4o-mini and restores legacy tree
    r_rb = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths_ok["root"]),
            "--rollback",
            _to_posix(bdir),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_rb.returncode == 0, r_rb.stdout + r_rb.stderr
    assert "RESTORED .env" in r_rb.stdout
    assert "ROLLBACK_COMPLETE" in r_rb.stdout
    assert (paths_ok["app_live"] / ".env").read_bytes() == orig_ok_env


def test_f1_ai_only_mode_isolates_caddy_and_website_and_scopes_rollback(tmp_path):
    """F1: --ai-only updates ONLY the minimal provider/config closure and OPENAI_MODEL,
    preserving Caddyfile (website routing), account_server.py, and peer modules byte-for-byte."""
    bash = _find_bash()
    env = os.environ.copy()
    env["TEST_PYTHON"] = _to_posix(Path(sys.executable))

    paths = _build_synthetic_legacy_vps(tmp_path / "ai_only")
    _install_runnable_legacy_ai_stubs(paths)
    custom_website_caddy = (
        "langstudyguard.com {\n"
        "  root * /var/www/langstudyguard-site\n"
        "  handle /api/* { reverse_proxy 127.0.0.1:8765 }\n"
        "  handle { file_server }\n"
        "}\n"
    )
    paths["caddy"].write_text(custom_website_caddy, encoding="utf-8", newline="\n")
    (paths["app_live"] / ".env").write_text(
        "OPENAI_API_KEY=sk-sentinel-keep-me-unchanged\nexport OPENAI_MODEL=gpt-4o-mini\nSTUDY_SYNC_ENABLED=0\n",
        encoding="utf-8",
        newline="\n",
    )
    orig_caddy_bytes = paths["caddy"].read_bytes()
    orig_account_server_bytes = (paths["app_live"] / "account_server.py").read_bytes()
    orig_ai_teacher_bytes = (paths["app_live"] / "ai_teacher.py").read_bytes()
    orig_service_bytes = (paths["app_live"] / "ai" / "service.py").read_bytes()
    orig_env_bytes = (paths["app_live"] / ".env").read_bytes()

    # Run --ai-only --set-model gpt-6-luna (no domain arg required when Caddy is skipped)
    r_ok = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths["root"]),
            "--ai-only",
            "--set-model",
            "gpt-6-luna",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_ok.returncode == 0, r_ok.stdout + r_ok.stderr
    assert "PREFLIGHT_CADDY_SKIPPED" in r_ok.stdout
    assert "STAGED_IMPORT_OK" in r_ok.stdout
    assert "LIVE_IMPORT_OK" in r_ok.stdout
    assert "UPDATED_ENV_MODEL gpt-6-luna" in r_ok.stdout
    assert "EFFECTIVE_MODEL_OK model=gpt-6-luna reasoning_effort=none" in r_ok.stdout
    assert "POST_DEPLOY_OK: mode=ai-only skip_caddy=1" in r_ok.stdout
    assert "sk-sentinel-keep-me-unchanged" not in r_ok.stdout + r_ok.stderr

    # Caddyfile, website routing, account_server.py, ai_teacher.py, ai/service.py untouched byte-for-byte
    assert paths["caddy"].read_bytes() == orig_caddy_bytes
    assert (paths["app_live"] / "account_server.py").read_bytes() == orig_account_server_bytes
    assert (paths["app_live"] / "ai_teacher.py").read_bytes() == orig_ai_teacher_bytes
    assert (paths["app_live"] / "ai" / "service.py").read_bytes() == orig_service_bytes
    assert not (paths["app_live"] / "lemmatize_quota.py").exists()
    assert (paths["app_live"] / "app_environment.py").is_file()

    # Manifest is scoped ONLY to the 5 AI-only files + .env (ZERO REPLACED_CADDY)
    backup_dirs = list(paths["backups"].iterdir())
    assert len(backup_dirs) == 1
    manifest = (backup_dirs[0] / "manifest.txt").read_text(encoding="utf-8")
    assert "REPLACED_CADDY" not in manifest
    assert "account_server.py" not in manifest
    assert "REPLACED ai/openai_provider.py" in manifest
    assert "ADDED app_environment.py" in manifest
    assert "REPLACED_ENV .env" in manifest

    # Second run in the same second creates a distinct unique backup dir (mktemp -d)
    r_second = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths["root"]),
            "--ai-only",
            "--set-model",
            "gpt-6-luna",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_second.returncode == 0, r_second.stdout + r_second.stderr
    assert len(list(paths["backups"].iterdir())) == 2

    # Rollback to first backup restores original 5 AI files + .env (export OPENAI_MODEL=gpt-4o-mini)
    # and verifies effective runtime model returns to gpt-4o-mini without touching Caddyfile
    r_rb = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths["root"]),
            "--rollback",
            _to_posix(backup_dirs[0]),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_rb.returncode == 0, r_rb.stdout + r_rb.stderr
    assert "RESTORED Caddyfile" not in r_rb.stdout
    assert "RESTORED .env" in r_rb.stdout
    assert "EFFECTIVE_MODEL_OK model=gpt-4o-mini" in r_rb.stdout
    assert "ROLLBACK_COMPLETE" in r_rb.stdout
    assert paths["caddy"].read_bytes() == orig_caddy_bytes
    assert (paths["app_live"] / ".env").read_bytes() == orig_env_bytes
    assert not (paths["app_live"] / "app_environment.py").exists()


def test_f2_ambiguous_env_settings_precedence_and_test_mode_0_runtime_model_checks(tmp_path):
    """F2: reject ambiguous/conflicting .env OPENAI_MODEL declarations before mutation,
    catch settings.json and systemd Environment= precedence overrides, and verify TEST_MODE=0
    production paths with mocked systemctl/su/curl/chown/chmod/caddy."""
    bash = _find_bash()
    env = os.environ.copy()
    env["TEST_PYTHON"] = _to_posix(Path(sys.executable))

    # 1. Reproduced F2 bug: duplicate/conflicting OPENAI_MODEL + export OPENAI_MODEL in .env
    #    MUST fail closed BEFORE mutating .env or any live file.
    paths_dup = _build_synthetic_legacy_vps(tmp_path / "dup_env")
    (paths_dup["app_live"] / ".env").write_text(
        "OPENAI_API_KEY=sk-sentinel-keep\nOPENAI_MODEL=gpt-4o-mini\nexport OPENAI_MODEL=gpt-4o-mini\n",
        encoding="utf-8",
        newline="\n",
    )
    orig_dup_env = (paths_dup["app_live"] / ".env").read_bytes()
    orig_dup_provider = (paths_dup["app_live"] / "ai" / "openai_provider.py").read_bytes()
    r_dup = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths_dup["root"]),
            "--ai-only",
            "--set-model",
            "gpt-6-luna",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_dup.returncode != 0
    assert "ENV_VALIDATION_FAILED" in r_dup.stdout + r_dup.stderr
    assert (paths_dup["app_live"] / ".env").read_bytes() == orig_dup_env
    assert (paths_dup["app_live"] / "ai" / "openai_provider.py").read_bytes() == orig_dup_provider
    assert not paths_dup["backups"].exists() or list(paths_dup["backups"].iterdir()) == []

    # 2. settings.json precedence override (settings.json forces gpt-4o-mini while .env has gpt-6-luna):
    #    verify_effective_runtime_model MUST detect the mismatch and trigger automatic rollback.
    paths_set = _build_synthetic_legacy_vps(tmp_path / "settings_override")
    _install_runnable_legacy_ai_stubs(paths_set)
    (paths_set["app_live"] / ".env").write_text(
        "OPENAI_API_KEY=sk-sentinel-keep\nOPENAI_MODEL=gpt-4o-mini\n",
        encoding="utf-8",
        newline="\n",
    )
    orig_set_env = (paths_set["app_live"] / ".env").read_bytes()
    data_dir = tmp_path / "override_data_dir"
    data_dir.mkdir()
    (data_dir / "settings.json").write_text(
        json.dumps({"openai_model": "gpt-4o-mini"}), encoding="utf-8"
    )
    env_override = env.copy()
    env_override["LG_DATA_DIR"] = str(data_dir)
    r_set = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths_set["root"]),
            "--ai-only",
            "--set-model",
            "gpt-6-luna",
        ],
        env=env_override,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r_set.returncode != 0
    assert "EFFECTIVE_MODEL_FAILED" in r_set.stdout + r_set.stderr
    assert "ROLLBACK_COMPLETE" in r_set.stdout
    assert (paths_set["app_live"] / ".env").read_bytes() == orig_set_env

    # 3. TEST_MODE=0 production-path command stubs for systemd Environment= precedence,
    #    scoped --ai-only rollback (NEVER touches caddy), and .env chown failure propagation.
    stub_bin = tmp_path / "stub_bin_f2"
    stub_bin.mkdir()
    caddy_log = tmp_path / "caddy_calls.log"

    def _write_stub(name: str, body: str) -> None:
        p = stub_bin / name
        p.write_text("#!/bin/bash\n" + body + "\n", encoding="utf-8", newline="\n")
        p.chmod(0o755)

    caddy_log_posix = _to_posix(caddy_log)
    _write_stub(
        "systemctl",
        (
            'if [[ "$*" == *"caddy"* ]]; then echo "$*" >> "' + caddy_log_posix + '"; fi\n'
            'if [[ "$1" == "show" ]]; then\n'
            '  if [[ "${STUB_SHOW_RC:-0}" -ne 0 ]]; then exit "${STUB_SHOW_RC}"; fi\n'
            '  echo "${STUB_SYSTEMD_ENV:-ACCOUNT_BIND=127.0.0.1 ACCOUNT_PORT=8765}"\n'
            '  exit 0\n'
            'fi\n'
            'if [[ "$1" == "restart" && "$2" == "language-guard.service" ]]; then exit "${STUB_LG_RESTART_RC:-0}"; fi\n'
            'if [[ "$1" == "is-active" ]]; then exit "${STUB_ACTIVE_RC:-0}"; fi\n'
            'exit 0'
        ),
    )
    _write_stub("curl", 'exit "${STUB_CURL_RC:-0}"')
    _write_stub("caddy", f'echo "caddy $*" >> "{caddy_log_posix}"; exit 0')
    _write_stub("chown", 'exit "${STUB_CHOWN_RC:-0}"')
    _write_stub("chmod", "exit 0")
    _write_stub("sleep", "exit 0")
    _write_stub(
        "su",
        # su -s /bin/bash guard -c "<cmd>" -> execute <cmd> locally to exercise TEST_MODE=0 su branch
        'while [[ $# -gt 0 && "$1" != "-c" ]]; do shift; done\n'
        'shift\n'
        'exec /bin/bash -c "$1"',
    )

    # Prepare a real --ai-only upgraded tree + backup first
    paths_p0 = _build_synthetic_legacy_vps(tmp_path / "prod0_f2")
    _install_runnable_legacy_ai_stubs(paths_p0)
    (paths_p0["app_live"] / ".env").write_text(
        "OPENAI_API_KEY=sk-sentinel-keep\nOPENAI_MODEL=gpt-4o-mini\n",
        encoding="utf-8",
        newline="\n",
    )
    prep = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(paths_p0["root"]),
            "--ai-only",
            "--set-model",
            "gpt-6-luna",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert prep.returncode == 0, prep.stdout + prep.stderr
    bdir = next(paths_p0["backups"].iterdir())

    script_posix = _to_posix(DEPLOY_SCRIPT)
    stub_posix = _to_posix(stub_bin)
    py_posix = _to_posix(Path(sys.executable))
    app_posix = _to_posix(paths_p0["app_live"])
    caddy_posix = _to_posix(paths_p0["caddy"])
    bdir_posix = _to_posix(bdir)

    def _run_t0(snippet: str, extra_env: dict[str, str]) -> subprocess.CompletedProcess:
        e = os.environ.copy()
        e.update(extra_env)
        cmd = (
            f'set -euo pipefail\n'
            f'export PATH="{stub_posix}:$PATH"\n'
            f'source "{script_posix}"\n'
            f'TEST_MODE=0\n'
            f'PY_BIN="{py_posix}"\n'
            f'APP_DIR="{app_posix}"\n'
            f'CADDYFILE_PATH="{caddy_posix}"\n'
            f'{snippet}\n'
        )
        return subprocess.run(
            [bash, "-c", cmd], env=e, capture_output=True, text=True, timeout=30, check=False
        )

    # 3a. systemd Environment= overrides OPENAI_MODEL=gpt-4o-mini -> verify_effective_runtime_model FAILS CLOSED
    r3a = _run_t0(
        'if ! verify_effective_runtime_model "gpt-6-luna"; then echo "SYSTEMD_OVERRIDE_CAUGHT"; else echo "FALSE_OK"; fi',
        {"STUB_SYSTEMD_ENV": "ACCOUNT_BIND=127.0.0.1 OPENAI_MODEL=gpt-4o-mini"},
    )
    assert "SYSTEMD_OVERRIDE_CAUGHT" in r3a.stdout, r3a.stdout + r3a.stderr
    assert "systemd Environment overrides" in r3a.stdout
    assert "FALSE_OK" not in r3a.stdout

    # 3b. Clean systemd Environment -> TEST_MODE=0 verify_effective_runtime_model resolves gpt-6-luna via su + python
    r3b = _run_t0('verify_effective_runtime_model "gpt-6-luna"', {})
    assert r3b.returncode == 0, r3b.stdout + r3b.stderr
    assert "EFFECTIVE_MODEL_OK model=gpt-6-luna reasoning_effort=none" in r3b.stdout

    # 3c. TEST_MODE=0 rollback with failing chown on .env in OR-list context -> MUST fail closed
    r3c = _run_t0(
        f'restore_from_backup "{bdir_posix}" || echo "OR_LIST_CAUGHT"',
        {"STUB_CHOWN_RC": "1"},
    )
    assert "OR_LIST_CAUGHT" in r3c.stdout
    assert "ROLLBACK_COMPLETE" not in r3c.stdout

    # 3d. TEST_MODE=0 clean --ai-only rollback -> restores .env + 5 AI files, verifies gpt-4o-mini,
    #     and NEVER invokes caddy or systemctl *caddy*
    if caddy_log.exists():
        caddy_log.unlink()
    r3d = _run_t0(f'restore_from_backup "{bdir_posix}"', {})
    assert r3d.returncode == 0, r3d.stdout + r3d.stderr
    assert "ROLLBACK_COMPLETE" in r3d.stdout
    assert "EFFECTIVE_MODEL_OK model=gpt-4o-mini" in r3d.stdout
    assert not caddy_log.exists(), f"Caddy must not be touched by --ai-only rollback: {caddy_log.read_text()}"


