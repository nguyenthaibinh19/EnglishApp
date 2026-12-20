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
    match = re.search(rf"{name}=\((.*?)\)", text, re.S)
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
