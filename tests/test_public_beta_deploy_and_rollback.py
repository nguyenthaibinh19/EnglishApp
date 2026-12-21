"""Deployment readiness, desktop v1.6.1 compatibility, and scrypt-safe rollback tests for PR #50.

Covers:
1. Bounded --public-beta file closure & zero new third-party pip dependencies.
2. Desktop v1.6.1 session_still_valid() empty /api/grade probe consumes zero AI quota
   while still detecting revoked sessions (401).
3. PUBLIC_REGISTRATION_ENABLED=0 non-destructive signup pause preserving PBKDF2 & scrypt users.
4. Auth rate limits on /api/password and /api/account/data-request.
5. Additive v1 -> v2 schema migration & scrypt rollback compatibility matrix.
6. Synthetic --public-beta deploy (WAL-safe accounts-pre-migration.db snapshot, Caddy isolation)
   and fail-closed ROLLBACK_BLOCKED_SCRYPT_ACCOUNTS + --keep-account-store recovery.
7. Real Linux (Ubuntu WSL) root-vs-unprivileged privilege boundary & scrypt rollback verification.

Never touches live VPS, real Resend/Brevo/OpenAI APIs, or production databases.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

import account_client
import account_server
import account_store
import ai_quota
import auth_limits
import email_sender

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "app"
DEPLOY_SCRIPT = ROOT / "deploy" / "hetzner" / "deploy_lemmatize_update.sh"
SETUP_SCRIPT = ROOT / "deploy" / "hetzner" / "setup.sh"


def _find_bash() -> str:
    for cand in (
        r"C:\Program Files\Git\bin\bash.exe",
        shutil.which("bash") or "",
    ):
        if cand and Path(cand).is_file():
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


def _to_wsl_path(path: Path) -> str:
    text = str(path.resolve())
    if len(text) >= 2 and text[1] == ":":
        drive = text[0].lower()
        rest = text[2:].replace("\\", "/")
        return f"/mnt/{drive}{rest}"
    return text.replace("\\", "/")


def _parse_bash_array(script_path: Path, name: str) -> list[str]:
    text = script_path.read_text(encoding="utf-8")
    match = re.search(rf"(?m)^{re.escape(name)}=\((.*?)\)", text, re.S)
    assert match, f"{name}=(...) missing in {script_path}"
    return re.findall(r"[A-Za-z0-9_./-]+\.py", match.group(1))


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _post(url: str, payload: dict, *, token: str = "", headers: dict | None = None):
    data = json.dumps(payload).encode("utf-8")
    req_headers = {"Content-Type": "application/json"}
    if token:
        req_headers["Authorization"] = f"Bearer {token}"
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, method="POST", headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        return err.code, json.loads(raw) if raw else {}


def _extract_otp(message: email_sender.EmailMessage) -> str:
    match = re.search(r"\b([0-9]{6})\b", message.text)
    assert match, f"No 6-digit OTP found in email text: {message.text!r}"
    return match.group(1)


def _create_legacy_v1_accounts_db(db_file: Path, *, wal_mode: bool = False) -> tuple[int, str]:
    """Create an exact pre-PR #50 v1 accounts.db with a PBKDF2 user (id=42) and active session."""
    salt = "0123456789abcdef0123456789abcdef"
    legacy_hash = hashlib.pbkdf2_hmac(
        "sha256", b"legacy-pw-123", salt.encode("utf-8"), 200_000
    ).hex()
    conn = sqlite3.connect(str(db_file))
    if wal_mode:
        conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            expires_at INTEGER NOT NULL
        )"""
    )
    conn.execute(
        "INSERT INTO users (id, username, password_hash, salt, active, created_at) "
        "VALUES (42, 'pilot_legacy', ?, ?, 1, '2026-11-01 00:00:00')",
        (legacy_hash, salt),
    )
    legacy_token = "legacy-active-session-token-42"
    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, 42, ?)",
        (legacy_token, int(time.time()) + 3600),
    )
    conn.commit()
    conn.close()
    return 42, legacy_token


def _read_git_blob_or_fallback(ref_path: str) -> str | None:
    res = subprocess.run(
        ["git", "-C", str(ROOT), "show", ref_path],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if res.returncode == 0 and res.stdout.strip():
        return res.stdout
    return None


@pytest.fixture
def isolated_beta_server(tmp_path, monkeypatch):
    monkeypatch.setenv("OTP_HMAC_SECRET", "s" * 48)
    monkeypatch.setenv("AI_QUOTA_DIR", str(tmp_path))
    monkeypatch.setenv("LEMMATIZE_QUOTA_DIR", str(tmp_path))
    monkeypatch.setenv("AUTH_LIMITS_DIR", str(tmp_path))
    monkeypatch.delenv("AI_EMERGENCY_DISABLE", raising=False)
    monkeypatch.delenv("PUBLIC_REGISTRATION_ENABLED", raising=False)

    accounts_dir = tmp_path / "accounts"
    accounts_dir.mkdir(parents=True, exist_ok=True)
    orig_db_path = account_store.db_path
    monkeypatch.setattr(
        account_store,
        "db_path",
        lambda folder=None: os.path.join(folder or str(accounts_dir), account_store.DB_FILE),
    )

    mailer = email_sender.MemoryEmailSender()
    monkeypatch.setattr(account_server, "_EMAIL_SENDER_OVERRIDE", mailer)
    ai_db = tmp_path / "ai_quota.db"
    monkeypatch.setattr(
        account_server,
        "_AI_QUOTA_GUARD",
        ai_quota.PersistentAIQuotaGuard(
            db_path=str(ai_db),
            max_combined_global_day=2,
            max_combined_concurrent=2,
        ),
    )
    monkeypatch.setattr(
        account_server,
        "_AUTH_ABUSE_GUARD",
        auth_limits.PersistentAuthAbuseGuard(
            db_path=str(tmp_path / "auth_limits.db"),
            email_daily_limit_register=10,
            email_daily_limit_recovery=5,
        ),
    )
    account_server._reset_all_guards(clear_db=True)

    port = _free_port()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), account_server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield {
            "base": f"http://127.0.0.1:{port}",
            "accounts_dir": accounts_dir,
            "tmp_path": tmp_path,
            "mailer": mailer,
            "ai_db": ai_db,
        }
    finally:
        httpd.shutdown()
        httpd.server_close()
        monkeypatch.setattr(account_store, "db_path", orig_db_path)


# ============================================================================
# 1. Manifest closure & zero new third-party dependencies
# ============================================================================


def test_public_beta_manifest_closure_lf_endings_and_stdlib_only():
    raw = DEPLOY_SCRIPT.read_bytes()
    assert raw.count(b"\r\n") == 0, "deploy_lemmatize_update.sh must use LF endings"

    pb_files = _parse_bash_array(DEPLOY_SCRIPT, "PUBLIC_BETA_FILES")
    pb_peers = _parse_bash_array(DEPLOY_SCRIPT, "PUBLIC_BETA_REQUIRED_PEERS")
    setup_files = set(_parse_bash_array(SETUP_SCRIPT, "FILES"))

    expected_pb_files = [
        "account_server.py",
        "account_store.py",
        "ai_quota.py",
        "ai_teacher.py",
        "app_environment.py",
        "auth_limits.py",
        "config.py",
        "email_sender.py",
        "languages.py",
        "lemmatize_quota.py",
        "sync_http.py",
        "ai/__init__.py",
        "ai/base.py",
        "ai/service.py",
        "ai/openai_provider.py",
    ]
    assert pb_files == expected_pb_files
    assert len(pb_peers) == 7
    assert set(pb_files).isdisjoint(set(pb_peers))
    for rel in pb_files:
        assert (APP_DIR / rel).is_file(), f"Missing app/{rel}"
        assert rel in setup_files, f"Missing {rel} in deploy/hetzner/setup.sh"

    # New PR #50 server modules must stay 100% Python stdlib (no new pip packages on VPS).
    for mod_name in ("ai_quota.py", "auth_limits.py", "email_sender.py"):
        src = (APP_DIR / mod_name).read_text(encoding="utf-8")
        assert "import requests" not in src
        assert "import httpx" not in src
        assert "import bcrypt" not in src


# ============================================================================
# 2. Desktop v1.6.1 session_still_valid() empty /api/grade probe
# ============================================================================


def test_desktop_v161_session_probe_consumes_zero_ai_quota_and_respects_revocation(
    isolated_beta_server, monkeypatch
):
    base = isolated_beta_server["base"]
    mailer = isolated_beta_server["mailer"]
    ai_db = isolated_beta_server["ai_db"]

    # Register & verify a new scrypt user
    st, reg = _post(
        f"{base}/api/register",
        {"email": "probe-user@example.com", "password": "ValidPassword123"},
    )
    assert st == 200
    otp = _extract_otp(mailer.messages[-1])
    st, ver = _post(
        f"{base}/api/verify-email",
        {"email": "probe-user@example.com", "tx_id": reg["tx_id"], "code": otp},
    )
    assert st == 200
    token = ver["token"]

    # Point Desktop v1.6.1 account_client at our local server
    import config

    monkeypatch.setenv("LG_APP_ENVIRONMENT", "development")
    monkeypatch.setattr(config, "ACCOUNT_SERVER_URL", base)
    monkeypatch.setattr(config, "SETTINGS_FILE", str(isolated_beta_server["tmp_path"] / "settings.json"))
    active_token = {"value": token}
    monkeypatch.setattr(config, "account_token", lambda: active_token["value"])
    monkeypatch.setattr(config, "clear_account", lambda: active_token.__setitem__("value", ""))

    # Probe 5 times (exceeds max_combined_global_day=2!) — must return True AND consume 0 quota!
    for _ in range(5):
        assert account_client.session_still_valid() is True

    if ai_db.exists():
        conn = sqlite3.connect(str(ai_db))
        try:
            cnt = conn.execute("SELECT COUNT(*) FROM ai_usage_events").fetchone()[0]
        finally:
            conn.close()
        assert cnt == 0, f"Empty /api/grade session probe burned {cnt} AI quota event(s)"

    # Real /api/grade call with word+sentence still works and consumes quota normally
    monkeypatch.setattr(account_server, "_grade", lambda p: {"ok": True, "score": 9})
    st, body = _post(
        f"{base}/api/grade",
        {"word": "huis", "sentence": "Ik woon in een huis."},
        token=token,
    )
    assert st == 200 and body["score"] == 9

    # After logout, Desktop v1.6.1 session_still_valid() sees 401 -> False
    st, _ = _post(f"{base}/api/logout", {}, token=token)
    assert st == 200
    assert account_client.session_still_valid() is False


# ============================================================================
# 3. PUBLIC_REGISTRATION_ENABLED=0 non-destructive pause switch
# ============================================================================


def test_public_registration_pause_switch_preserves_pbkdf2_and_scrypt_users(
    isolated_beta_server, monkeypatch
):
    base = isolated_beta_server["base"]
    mailer = isolated_beta_server["mailer"]
    accounts_dir = isolated_beta_server["accounts_dir"]

    # Seed legacy PBKDF2 user + register a new scrypt user BEFORE pausing signups
    _create_legacy_v1_accounts_db(accounts_dir / account_store.DB_FILE)
    st, reg = _post(
        f"{base}/api/register",
        {"email": "already-joined@example.com", "password": "ValidPassword123"},
    )
    assert st == 200
    otp = _extract_otp(mailer.messages[-1])
    st, ver = _post(
        f"{base}/api/verify-email",
        {"email": "already-joined@example.com", "tx_id": reg["tx_id"], "code": otp},
    )
    assert st == 200
    sent_before_pause = len(mailer.messages)

    # Pause new public signups without rolling back code
    monkeypatch.setenv("PUBLIC_REGISTRATION_ENABLED", "0")

    st, body = _post(
        f"{base}/api/register",
        {"email": "newcomer@example.com", "password": "ValidPassword123"},
    )
    assert st == 503
    assert "paused" in body["error"].lower()

    st, body = _post(
        f"{base}/api/resend-verification",
        {"email": "newcomer@example.com", "tx_id": "abc"},
    )
    assert st == 503
    assert len(mailer.messages) == sent_before_pause

    # Existing legacy PBKDF2 user AND existing scrypt user still log in cleanly
    st, leg_login = _post(
        f"{base}/api/login",
        {"username": "pilot_legacy", "password": "legacy-pw-123"},
    )
    assert st == 200 and leg_login["user_id"] == 42

    st, scr_login = _post(
        f"{base}/api/login",
        {"username": "already-joined@example.com", "password": "ValidPassword123"},
    )
    assert st == 200 and scr_login["email"] == "already-joined@example.com"

    # Password recovery remains available during signup pause
    st, reset_req = _post(
        f"{base}/api/password-reset/request",
        {"email": "already-joined@example.com"},
    )
    assert st == 200
    assert len(mailer.messages) == sent_before_pause + 1
    reset_otp = _extract_otp(mailer.messages[-1])
    st, reset_conf = _post(
        f"{base}/api/password-reset/confirm",
        {
            "email": "already-joined@example.com",
            "code": reset_otp,
            "new_password": "UpdatedPassword456",
        },
    )
    assert st == 200 and reset_conf["ok"] is True


# ============================================================================
# 4. Authenticated /api/password and /api/account/data-request rate limits
# ============================================================================


def test_authenticated_password_change_and_data_request_rate_limits(isolated_beta_server):
    base = isolated_beta_server["base"]
    mailer = isolated_beta_server["mailer"]

    st, reg = _post(
        f"{base}/api/register",
        {"email": "ratelimit-auth@example.com", "password": "ValidPassword123"},
    )
    assert st == 200
    st, ver = _post(
        f"{base}/api/verify-email",
        {
            "email": "ratelimit-auth@example.com",
            "tx_id": reg["tx_id"],
            "code": _extract_otp(mailer.messages[-1]),
        },
    )
    assert st == 200
    token = ver["token"]

    # 10 failed current_password attempts -> 11th returns 429
    for _ in range(10):
        st, _ = _post(
            f"{base}/api/password",
            {"current_password": "wrong-password", "new_password": "NewValidPassword999"},
            token=token,
        )
        assert st == 400
    st, body = _post(
        f"{base}/api/password",
        {"current_password": "wrong-password", "new_password": "NewValidPassword999"},
        token=token,
    )
    assert st == 429

    # 5 data requests -> 6th returns 429
    for _ in range(5):
        st, body = _post(
            f"{base}/api/account/data-request",
            {"request_type": "access"},
            token=token,
        )
        assert st == 200 and body["ok"] is True
    st, body = _post(
        f"{base}/api/account/data-request",
        {"request_type": "access"},
        token=token,
    )
    assert st == 429


# ============================================================================
# 5. Additive DB migration + legacy/scrypt rollback compatibility matrix
# ============================================================================


def test_additive_v2_migration_and_scrypt_rollback_compatibility_matrix(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("OTP_HMAC_SECRET", "m" * 48)
    folder = tmp_path / "compat"
    folder.mkdir()
    db_file = folder / account_store.DB_FILE
    legacy_uid, legacy_token = _create_legacy_v1_accounts_db(db_file)

    # Migrate DB to schema v2 and register a new scrypt user (user_id=43)
    tx = account_store.start_registration(
        "scrypt-user@example.com", "ScryptPass123", folder=str(folder)
    )
    scrypt_token, scrypt_user = account_store.verify_registration(
        "scrypt-user@example.com", tx["tx_id"], tx["code"], folder=str(folder)
    )
    assert scrypt_user["id"] != legacy_uid

    # Load pre-PR #50 canonical main account_store.py dynamically from git if available
    legacy_store_src = _read_git_blob_or_fallback("origin/main:app/account_store.py")
    assert legacy_store_src is not None, "origin/main:app/account_store.py should exist in git"
    legacy_store_path = tmp_path / "legacy_account_store.py"
    legacy_store_path.write_text(legacy_store_src, encoding="utf-8")

    spec = importlib.util.spec_from_file_location("legacy_account_store", legacy_store_path)
    legacy_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy_mod)

    # (A) Legacy PBKDF2-only account_store CAN still read migrated v2 DB for legacy PBKDF2 users
    #     and active sessions (scrypt_count == 0 rollback path)...
    u42 = legacy_mod.user_for_token(legacy_token, folder=str(folder))
    assert u42 is not None and u42["id"] == legacy_uid
    relogin_token = legacy_mod.login("pilot_legacy", "legacy-pw-123", folder=str(folder))
    assert legacy_mod.user_for_token(relogin_token, folder=str(folder))["id"] == legacy_uid

    # (B) ...but legacy account_store CANNOT verify a scrypt user's password! (Proves why guard is required!)
    with pytest.raises(ValueError):
        legacy_mod.login("scrypt-user@example.com", "ScryptPass123", folder=str(folder))

    # (C) Keeping PR #50 account_store.py preserves BOTH legacy PBKDF2 and new scrypt logins
    #     as well as stable user_ids and all active sessions!
    assert account_store.user_for_token(legacy_token, folder=str(folder))["id"] == legacy_uid
    assert account_store.user_for_token(scrypt_token, folder=str(folder))["id"] == scrypt_user["id"]
    t_leg = account_store.login("pilot_legacy", "legacy-pw-123", folder=str(folder))
    t_scr = account_store.login("scrypt-user@example.com", "ScryptPass123", folder=str(folder))
    assert account_store.user_for_token(t_leg, folder=str(folder))["id"] == legacy_uid
    assert account_store.user_for_token(t_scr, folder=str(folder))["id"] == scrypt_user["id"]


# ============================================================================
# 6. Synthetic --public-beta deploy, WAL-safe snapshot & scrypt rollback guard
# ============================================================================


def _build_pre_pr50_vps(root: Path) -> dict[str, Path]:
    app_live = root / "app_live"
    app_live.mkdir(parents=True, exist_ok=True)

    # Copy all required peers from current app/
    peers = (
        "sync_store.py",
        "listening.py",
        "listening_content.py",
        "reading_schema.py",
        "text_utils.py",
        "vocab_identity.py",
        "vocabulary_model.py",
    )
    for rel in peers:
        shutil.copyfile(APP_DIR / rel, app_live / rel)

    # Seed realistic pre-PR #50 files (from origin/main when available, else faithful legacy stubs)
    legacy_account_store = _read_git_blob_or_fallback("origin/main:app/account_store.py")
    assert legacy_account_store is not None
    (app_live / "account_store.py").write_text(legacy_account_store, encoding="utf-8")

    legacy_sync_http = _read_git_blob_or_fallback("origin/main:app/sync_http.py")
    assert legacy_sync_http is not None
    (app_live / "sync_http.py").write_text(legacy_sync_http, encoding="utf-8")

    legacy_account_server = _read_git_blob_or_fallback("origin/main:app/account_server.py")
    assert legacy_account_server is not None
    (app_live / "account_server.py").write_text(legacy_account_server, encoding="utf-8")

    for rel in (
        "ai_teacher.py",
        "app_environment.py",
        "config.py",
        "languages.py",
        "lemmatize_quota.py",
        "ai/__init__.py",
        "ai/base.py",
        "ai/service.py",
        "ai/openai_provider.py",
    ):
        dst = app_live / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        blob = _read_git_blob_or_fallback(f"origin/main:app/{rel}")
        if blob is not None:
            dst.write_text(blob, encoding="utf-8")
        else:
            shutil.copyfile(APP_DIR / rel, dst)

    # Confirm PR #50 newly-added modules are absent before deploy
    for added in ("ai_quota.py", "auth_limits.py", "email_sender.py"):
        assert not (app_live / added).exists()

    # Create WAL-mode v1 accounts.db + study_sync.db + .env + custom website Caddyfile
    _create_legacy_v1_accounts_db(app_live / "accounts.db", wal_mode=True)
    sync_db = app_live / "study_sync.db"
    sync_db.write_bytes(b"LIVE_STUDY_SYNC_DB_MUST_NEVER_BE_DISCARDED")

    env_file = app_live / ".env"
    env_file.write_text(
        "OPENAI_API_KEY=sk-synthetic-public-beta-never-leak\n"
        "OPENAI_MODEL=gpt-4o-mini\n"
        "STUDY_SYNC_ENABLED=1\n"
        "OTP_HMAC_SECRET=0123456789abcdef0123456789abcdef0123456789abcdef\n",
        encoding="utf-8",
    )
    caddy = root / "Caddyfile"
    caddy.write_text(
        "langstudyguard.com {\n\t# LIVE WEBSITE ROUTING MUST REMAIN BYTE-FOR-BYTE IDENTICAL\n"
        "\treverse_proxy /api/* 127.0.0.1:8765 {\n\t\theader_up X-Real-IP {remote_host}\n\t}\n}\n",
        encoding="utf-8",
    )
    return {
        "root": root,
        "app_live": app_live,
        "backups": root / "backups",
        "caddy": caddy,
        "env": env_file,
        "accounts_db": app_live / "accounts.db",
        "sync_db": sync_db,
    }


def test_synthetic_public_beta_deploy_snapshot_and_scrypt_rollback_guard(tmp_path):
    bash = _find_bash()
    paths = _build_pre_pr50_vps(tmp_path)
    caddy_before = paths["caddy"].read_bytes()

    env = os.environ.copy()
    env["TEST_PYTHON"] = _to_posix(Path(sys.executable))

    # 1. Deploy --public-beta --set-model gpt-6-luna
    res = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--public-beta",
            "--set-model",
            "gpt-6-luna",
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert res.returncode == 0, res.stdout + "\nSTDERR:\n" + res.stderr
    assert "PREFLIGHT_CADDY_SKIPPED" in res.stdout
    assert "STAGED_IMPORT_OK" in res.stdout
    assert "ARCHIVED_ACCOUNTS_DB accounts-pre-migration.db" in res.stdout
    assert "LIVE_IMPORT_OK" in res.stdout
    assert "EFFECTIVE_MODEL_OK model=gpt-6-luna reasoning_effort=none" in res.stdout
    assert "POST_DEPLOY_OK: mode=public-beta skip_caddy=1" in res.stdout
    assert "sk-synthetic-public-beta-never-leak" not in res.stdout

    # Website Caddyfile untouched byte-for-byte
    assert paths["caddy"].read_bytes() == caddy_before
    assert paths["sync_db"].read_bytes() == b"LIVE_STUDY_SYNC_DB_MUST_NEVER_BE_DISCARDED"
    for added in ("ai_quota.py", "auth_limits.py", "email_sender.py"):
        assert (paths["app_live"] / added).is_file()

    # Check backup dir contains WAL-safe accounts-pre-migration.db snapshot (NOT in manifest.txt!)
    bdirs = list(paths["backups"].iterdir())
    assert len(bdirs) == 1
    bdir = bdirs[0]
    manifest = (bdir / "manifest.txt").read_text(encoding="utf-8")
    assert "accounts-pre-migration.db" not in manifest
    assert "REPLACED account_store.py" in manifest
    assert "ADDED ai_quota.py" in manifest
    assert "ADDED auth_limits.py" in manifest
    assert "ADDED email_sender.py" in manifest
    assert "REPLACED_ENV .env" in manifest
    assert "REPLACED_CADDY" not in manifest

    snap = bdir / "accounts-pre-migration.db"
    assert snap.is_file()
    conn = sqlite3.connect(str(snap))
    try:
        rows = conn.execute("SELECT id, username FROM users").fetchall()
    finally:
        conn.close()
    assert rows == [(42, "pilot_legacy")]

    # 2. Simulate a post-deploy public signup creating a scrypt user in live accounts.db
    conn = sqlite3.connect(str(paths["accounts_db"]))
    try:
        conn.execute(
            "INSERT INTO users (id, username, password_hash, salt, active, created_at) "
            "VALUES (43, 'beta@example.com', 'scrypt$16384$8$1$deadbeef$cafebabe', 'deadbeef', 1, '2026-12-21 15:00:00')"
        )
        conn.commit()
    finally:
        conn.close()

    # 3. Ordinary rollback WITHOUT --keep-account-store MUST FAIL CLOSED before mutating any file!
    res_blocked = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--rollback",
            _to_posix(bdir),
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert res_blocked.returncode != 0
    assert "ROLLBACK_BLOCKED_SCRYPT_ACCOUNTS" in res_blocked.stdout
    # Live files untouched on blocked rollback
    assert (paths["app_live"] / "ai_quota.py").is_file()
    assert "scrypt$" in (paths["app_live"] / "account_store.py").read_text(encoding="utf-8")

    # 4. Rollback WITH --keep-account-store succeeds, restores other files + .env, keeps scrypt account_store.py,
    #    and NEVER overwrites live accounts.db or study_sync.db!
    res_keep = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--rollback",
            _to_posix(bdir),
            "--keep-account-store",
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert res_keep.returncode == 0, res_keep.stdout + "\nSTDERR:\n" + res_keep.stderr
    assert "KEPT_SCRYPT_ACCOUNT_STORE count=1" in res_keep.stdout
    assert "SKIPPED_RESTORE account_store.py" in res_keep.stdout
    assert "ROLLBACK_COMPLETE" in res_keep.stdout
    assert "EFFECTIVE_MODEL_OK model=gpt-4o-mini" in res_keep.stdout

    # Added PR #50 modules removed, scrypt-capable account_store.py preserved, both users & sync DB intact!
    for added in ("ai_quota.py", "auth_limits.py", "email_sender.py"):
        assert not (paths["app_live"] / added).exists()
    assert "scrypt$" in (paths["app_live"] / "account_store.py").read_text(encoding="utf-8")
    assert paths["sync_db"].read_bytes() == b"LIVE_STUDY_SYNC_DB_MUST_NEVER_BE_DISCARDED"
    assert paths["caddy"].read_bytes() == caddy_before

    conn = sqlite3.connect(str(paths["accounts_db"]))
    try:
        live_users = conn.execute("SELECT id, username FROM users ORDER BY id").fetchall()
    finally:
        conn.close()
    assert live_users == [(42, "pilot_legacy"), (43, "beta@example.com")]


# ============================================================================
# 7. Real Linux (Ubuntu WSL) root-vs-daemon privilege boundary for --public-beta
# ============================================================================


def test_real_linux_public_beta_deploy_privilege_and_scrypt_rollback(tmp_path):
    wsl = shutil.which("wsl.exe") or shutil.which("wsl")
    if not wsl:
        pytest.skip("WSL not available on this host")
    probe = subprocess.run(
        [wsl, "-d", "Ubuntu", "-u", "root", "--", "id", "-u"],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if probe.returncode != 0 or probe.stdout.strip() != "0":
        pytest.skip("Ubuntu WSL root environment not available")

    # Pre-stage pre-PR #50 origin/main files on the host so WSL never has to parse
    # a Windows-style linked git worktree pointer (.git -> D:/EnglishApp/.git/worktrees/...).
    legacy_stage = tmp_path / "legacy_main_app"
    legacy_stage.mkdir(parents=True, exist_ok=True)
    for rel in (
        "account_store.py",
        "sync_http.py",
        "account_server.py",
        "ai_teacher.py",
        "app_environment.py",
        "config.py",
        "languages.py",
        "lemmatize_quota.py",
        "ai/__init__.py",
        "ai/base.py",
        "ai/service.py",
        "ai/openai_provider.py",
    ):
        blob = _read_git_blob_or_fallback(f"origin/main:app/{rel}")
        assert blob is not None, f"Missing origin/main:app/{rel}"
        dst = legacy_stage / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(blob, encoding="utf-8", newline="\n")

    repo_wsl = _to_wsl_path(ROOT)
    legacy_wsl = _to_wsl_path(legacy_stage)
    script_wsl = _to_wsl_path(DEPLOY_SCRIPT)
    linux_script = f"""set -euo pipefail
WORK="$(mktemp -d /run/lg-pubbeta-test-XXXXXX)"
BG_PID=""
cleanup() {{
  if [[ -n "${{BG_PID}}" ]]; then
    kill "${{BG_PID}}" 2>/dev/null || true
    wait "${{BG_PID}}" 2>/dev/null || true
  fi
  rm -rf "${{WORK}}"
}}
trap cleanup EXIT

chmod 0755 "${{WORK}}"
SENTINEL="${{WORK}}/root-sentinel.txt"
printf 'ROOT_ONLY_UNTAMPERED\\n' > "${{SENTINEL}}"
chown root:root "${{SENTINEL}}"
chmod 0600 "${{SENTINEL}}"
SENTINEL_SHA="$(sha256sum "${{SENTINEL}}" | awk '{{print $1}}')"

APP_OK="${{WORK}}/app_live"
mkdir -p "${{APP_OK}}/venv/bin" "${{APP_OK}}/ai"
for peer in sync_store.py listening.py listening_content.py reading_schema.py text_utils.py vocab_identity.py vocabulary_model.py; do
  cp "{repo_wsl}/app/${{peer}}" "${{APP_OK}}/${{peer}}"
done
for rel in account_store.py sync_http.py account_server.py ai_teacher.py app_environment.py config.py languages.py lemmatize_quota.py ai/__init__.py ai/base.py ai/service.py ai/openai_provider.py; do
  cp "{legacy_wsl}/${{rel}}" "${{APP_OK}}/${{rel}}"
done

cat > "${{APP_OK}}/dotenv.py" <<'EOF'
import os
def dotenv_values(path=".env"):
    out = {{}}
    if not os.path.isfile(path):
        return out
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.removeprefix("export ").strip()] = v.strip()
    return out
def load_dotenv(path=".env", override=False):
    for k, v in dotenv_values(path).items():
        if override or k not in os.environ:
            os.environ[k] = v
    return True
EOF

/usr/bin/python3 - "${{APP_OK}}/accounts.db" <<'PY'
import hashlib, sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
conn.execute("PRAGMA journal_mode=WAL")
conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, salt TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL)")
conn.execute("CREATE TABLE sessions (token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at INTEGER NOT NULL)")
h = hashlib.pbkdf2_hmac("sha256", b"legacy-pw", b"0123456789abcdef", 200000).hex()
conn.execute("INSERT INTO users VALUES (42, 'pilot_linux', ?, '0123456789abcdef', 1, '2026-11-01 00:00:00')", (h,))
conn.commit()
conn.close()
PY

cat > "${{APP_OK}}/.env" <<'EOF'
OPENAI_API_KEY=sk-linux-pubbeta-secret-never-leak-99999
OPENAI_MODEL=gpt-4o-mini
STUDY_SYNC_ENABLED=1
OTP_HMAC_SECRET=0123456789abcdef0123456789abcdef0123456789abcdef
EOF

# Trojanized daemon-owned venv: fails loudly if EVER executed as root
cat > "${{APP_OK}}/venv/bin/python" <<'EOF'
#!/bin/bash
if [[ "$(id -u)" -eq 0 ]]; then
  echo "ROOT_EXECUTION_COMPROMISED" >&2
  exit 99
fi
exec /usr/bin/python3 "$@"
EOF
chmod 0755 "${{APP_OK}}/venv/bin/python"
chown -R daemon:daemon "${{APP_OK}}"
chmod 0600 "${{APP_OK}}/.env"

STUB_BIN="${{WORK}}/sbin"
SYSCTL_LOG="${{WORK}}/systemctl_args.log"
mkdir -p "${{STUB_BIN}}"
cat > "${{STUB_BIN}}/systemctl" <<EOF
#!/bin/bash
echo "\\$*" >> "${{SYSCTL_LOG}}"
if [[ "\\$1" == "show" ]]; then
  if [[ "\\$*" == *"Environment"* ]]; then
    echo "P2_VIOLATION_ENVIRONMENT_REQUESTED" >&2
    exit 98
  fi
  echo "ActiveState=active"
  echo "SubState=running"
  echo "MainPID=\\${{STUB_MAIN_PID}}"
  echo "WorkingDirectory=\\${{STUB_WD}}"
  exit 0
fi
exit 0
EOF
cat > "${{STUB_BIN}}/curl" <<'EOF'
#!/bin/bash
if [[ "$*" == *"-w"* ]]; then
  printf '401'
fi
exit 0
EOF
chmod 0755 "${{STUB_BIN}}/systemctl" "${{STUB_BIN}}/curl"
export PATH="${{STUB_BIN}}:$PATH"

source "{script_wsl}"
SRC="{repo_wsl}"
TEST_MODE=0
APP_USER="daemon"
SYSTEM_PY_BIN="/usr/bin/python3"
BACKUP_ROOT="${{WORK}}/admin-backups/updates"
LEGACY_GUARD_BACKUP_DIR="${{WORK}}/legacy-guard-backups"
APP_DIR="${{APP_OK}}"
PY_BIN="${{APP_OK}}/venv/bin/python"

# 1. Symlink attack on accounts.db during backup-sqlite and count-scrypt-users MUST fail closed
APP_SYM="${{WORK}}/app_sym"
mkdir -p "${{APP_SYM}}"
chown daemon:daemon "${{APP_SYM}}"
su -s /bin/bash daemon -c "ln -s '${{SENTINEL}}' '${{APP_SYM}}/accounts.db'"
if safe_app_fs backup-sqlite "${{APP_SYM}}" "accounts.db" "${{WORK}}/should_not_exist.db" 2>/dev/null; then
  echo "FAIL: backup-sqlite followed symlink accounts.db" >&2; exit 1
fi
if safe_app_fs count-scrypt-users "${{APP_SYM}}" 2>/dev/null; then
  echo "FAIL: count-scrypt-users followed symlink accounts.db" >&2; exit 1
fi
[[ ! -e "${{WORK}}/should_not_exist.db" ]]
[[ "$(sha256sum "${{SENTINEL}}" | awk '{{print $1}}')" == "${{SENTINEL_SHA}}" ]]
echo "PASS_LINUX_SQLITE_SYMLINK_BLOCKED"

# 2. Full end-to-end --public-beta --set-model gpt-6-luna under real root vs daemon
env -i PATH=/usr/bin:/bin OPENAI_API_KEY=sk-linux-pubbeta-secret-never-leak-99999 \
  /usr/bin/python3 -c "import time; time.sleep(60)" account_server.py serve &
BG_PID="$!"
sleep 0.2

CADDYFILE_PATH="${{WORK}}/Caddyfile_live"
printf 'LIVE_WEBSITE_CADDY_BYTE_FOR_BYTE\\n' > "${{CADDYFILE_PATH}}"
CADDY_SHA="$(sha256sum "${{CADDYFILE_PATH}}" | awk '{{print $1}}')"

DEPLOY_OUT="$(STUB_MAIN_PID="${{BG_PID}}" STUB_WD="${{APP_OK}}" main --public-beta --set-model gpt-6-luna 2>&1)" || {{ echo "DEPLOY_FAILED:"; echo "${{DEPLOY_OUT}}"; exit 1; }}
echo "${{DEPLOY_OUT}}" | grep -q "POST_DEPLOY_OK: mode=public-beta skip_caddy=1"
echo "${{DEPLOY_OUT}}" | grep -q "ARCHIVED_ACCOUNTS_DB accounts-pre-migration.db"
echo "${{DEPLOY_OUT}}" | grep -q "EFFECTIVE_MODEL_OK model=gpt-6-luna reasoning_effort=none"
! echo "${{DEPLOY_OUT}}" | grep -q "sk-linux-pubbeta-secret-never-leak-99999"
[[ "$(sha256sum "${{CADDYFILE_PATH}}" | awk '{{print $1}}')" == "${{CADDY_SHA}}" ]]
! grep -q "Environment" "${{SYSCTL_LOG}}"

BDIR="$(find "${{BACKUP_ROOT}}" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
[[ "$(stat -c '%U:%G:%a' "${{BDIR}}")" == "root:root:700" ]]
[[ "$(stat -c '%U:%G:%a' "${{BDIR}}/.env")" == "root:root:600" ]]
[[ "$(stat -c '%U:%G:%a' "${{BDIR}}/accounts-pre-migration.db")" == "root:root:600" ]]
if su -s /bin/bash daemon -c "cat '${{BDIR}}/accounts-pre-migration.db'" >/dev/null 2>&1; then
  echo "FAIL: daemon read root-only accounts-pre-migration.db" >&2; exit 1
fi
echo "PASS_LINUX_PUBLIC_BETA_DEPLOY_AND_SNAPSHOT_OK"

# 3. Insert scrypt user as daemon -> rollback without --keep-account-store fails closed; with --keep-account-store succeeds
su -s /bin/bash daemon -c "/usr/bin/python3 - '${{APP_OK}}/accounts.db'" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
c.execute("INSERT INTO users VALUES (43, 'web@example.com', 'scrypt$16384$8$1$aa$bb', 'aa', 1, '2026-12-21 15:00:00')")
c.commit()
c.close()
PY

if STUB_MAIN_PID="${{BG_PID}}" STUB_WD="${{APP_OK}}" restore_from_backup "${{BDIR}}" 2>&1 | grep -q "ROLLBACK_COMPLETE"; then
  echo "FAIL: rollback succeeded without --keep-account-store despite scrypt user" >&2; exit 1
fi
BLOCK_OUT="$(STUB_MAIN_PID="${{BG_PID}}" STUB_WD="${{APP_OK}}" restore_from_backup "${{BDIR}}" 2>&1 || true)"
echo "${{BLOCK_OUT}}" | grep -q "ROLLBACK_BLOCKED_SCRYPT_ACCOUNTS"
echo "PASS_LINUX_SCRYPT_ROLLBACK_BLOCKED"

KEEP_ACCOUNT_STORE=1
RB_OUT="$(STUB_MAIN_PID="${{BG_PID}}" STUB_WD="${{APP_OK}}" restore_from_backup "${{BDIR}}" 2>&1)" || {{ echo "RB_FAILED:"; echo "${{RB_OUT}}"; exit 1; }}
echo "${{RB_OUT}}" | grep -q "KEPT_SCRYPT_ACCOUNT_STORE count=1"
echo "${{RB_OUT}}" | grep -q "ROLLBACK_COMPLETE"
echo "${{RB_OUT}}" | grep -q "EFFECTIVE_MODEL_OK model=gpt-4o-mini"
[[ ! -e "${{APP_OK}}/ai_quota.py" ]]
grep -q 'scrypt\\$' "${{APP_OK}}/account_store.py"
[[ "$(stat -c '%U:%G:%a' "${{APP_OK}}/.env")" == "daemon:daemon:600" ]]
[[ "$(sha256sum "${{SENTINEL}}" | awk '{{print $1}}')" == "${{SENTINEL_SHA}}" ]]
echo "PASS_LINUX_SCRYPT_ROLLBACK_KEEP_STORE_OK"
"""
    res = subprocess.run(
        [wsl, "-d", "Ubuntu", "-u", "root", "--", "bash", "-s"],
        input=linux_script.replace("\r\n", "\n").encode("utf-8"),
        capture_output=True,
        timeout=120,
        check=False,
    )
    stdout = res.stdout.decode("utf-8", errors="replace")
    stderr = res.stderr.decode("utf-8", errors="replace")
    assert res.returncode == 0, stdout + "\nSTDERR:\n" + stderr
    for marker in (
        "PASS_LINUX_SQLITE_SYMLINK_BLOCKED",
        "PASS_LINUX_PUBLIC_BETA_DEPLOY_AND_SNAPSHOT_OK",
        "PASS_LINUX_SCRYPT_ROLLBACK_BLOCKED",
        "PASS_LINUX_SCRYPT_ROLLBACK_KEEP_STORE_OK",
    ):
        assert marker in stdout, f"Missing {marker}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
