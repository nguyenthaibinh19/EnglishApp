"""Final security, concurrency, activation-gate, and safe-rollback tests for PR #50.

Covers:
- F1: Credential lifecycle atomicity in account_store.login() under deterministic concurrency
  (password change, password reset, account deactivation, plus normal PBKDF2 and scrypt logins).
- F2: Safe post-public rollback in deploy_lemmatize_update.sh:
  service stop before inspection, fail-closed refusal of pre-Public-Beta downgrade after
  activation (and removal of unsafe --keep-account-store), safe Public-Beta-to-Public-Beta
  rollback verifying actual backed-up gpt-6-luna model, and real Linux (Ubuntu WSL)
  root-vs-daemon enforcement.
- F3: Fail-closed PUBLIC_REGISTRATION_ENABLED default (blocking /api/register, /api/verify-email
  including previously pending registrations, and /api/resend-verification while preserving login,
  password recovery, Sync, and AI), plus OTP delivery-failure / quota-exhaustion reconciliation
  preserving previously usable recovery/registration codes without account-existence leakage.
- Desktop v1.6.1 session_still_valid() 0-quota probe, authenticated rate limits, and
  additive v1 -> v2 schema compatibility.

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
    # A virtual environment is a link: its target would not have the packages.
    text = str(path if path == Path(sys.executable) else path.resolve())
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
    monkeypatch.setenv("PUBLIC_REGISTRATION_ENABLED", "1")
    monkeypatch.setenv("AI_QUOTA_DIR", str(tmp_path))
    monkeypatch.setenv("LEMMATIZE_QUOTA_DIR", str(tmp_path))
    monkeypatch.setenv("AUTH_LIMITS_DIR", str(tmp_path))
    monkeypatch.delenv("AI_EMERGENCY_DISABLE", raising=False)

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
# F1: Deterministic credential lifecycle atomicity in account_store.login()
# ============================================================================


def _run_paused_login_race(
    monkeypatch,
    folder: str,
    login_ident: str,
    old_password: str,
    concurrent_mutation,
) -> tuple[str | None, Exception | None]:
    """Pause login() deterministically right after _verify_password succeeds,
    execute concurrent_mutation() to completion, then let login() resume."""
    real_verify = account_store._verify_password
    paused_after_verify = threading.Event()
    resume_login = threading.Event()
    login_thread_id = {"tid": None}

    def wrapped_verify(password: str, salt: str, expected_hash: str) -> bool:
        ok = real_verify(password, salt, expected_hash)
        if ok and threading.get_ident() == login_thread_id["tid"]:
            paused_after_verify.set()
            assert resume_login.wait(timeout=5.0), "Timed out waiting to resume login"
        return ok

    monkeypatch.setattr(account_store, "_verify_password", wrapped_verify)

    outcome: dict[str, object] = {"token": None, "error": None}

    def _do_login():
        login_thread_id["tid"] = threading.get_ident()
        try:
            outcome["token"] = account_store.login(login_ident, old_password, folder=folder)
        except Exception as exc:
            outcome["error"] = exc

    t = threading.Thread(target=_do_login)
    t.start()
    assert paused_after_verify.wait(timeout=5.0), "login() did not reach _verify_password"
    try:
        concurrent_mutation()
    finally:
        resume_login.set()
    t.join(timeout=5.0)
    assert not t.is_alive()
    return outcome["token"], outcome["error"]


def test_f1_login_race_during_password_change_reset_and_deactivation(tmp_path, monkeypatch):
    monkeypatch.setenv("OTP_HMAC_SECRET", "r" * 48)
    folder = str(tmp_path / "f1_races")
    os.makedirs(folder, exist_ok=True)

    # 1. Seed a verified scrypt user + a legacy PBKDF2 user
    _create_legacy_v1_accounts_db(Path(folder) / account_store.DB_FILE)
    tx = account_store.start_registration(
        "race-user@example.com", "OldPassword12345", folder=folder, age_confirmed_18_plus=True)
    _, scrypt_user = account_store.verify_registration(
        "race-user@example.com", tx["tx_id"], tx["code"], folder=folder
    )
    uid = int(scrypt_user["id"])

    # Normal unchanged PBKDF2 and scrypt logins succeed
    t_pbkdf2 = account_store.login("pilot_legacy", "legacy-pw-123", folder=folder)
    assert account_store.user_for_token(t_pbkdf2, folder=folder)["id"] == 42
    t_scrypt = account_store.login("race-user@example.com", "OldPassword12345", folder=folder)
    assert account_store.user_for_token(t_scrypt, folder=folder)["id"] == uid

    # Race A: Login paused during concurrent change_password() -> MUST fail, no stale session!
    holder = {"new_token": ""}

    def _mutate_change_password():
        holder["new_token"] = account_store.change_password(
            uid, "OldPassword12345", "ChangedPassword999", folder=folder
        )

    tok_a, err_a = _run_paused_login_race(
        monkeypatch, folder, "race-user@example.com", "OldPassword12345", _mutate_change_password
    )
    assert tok_a is None and isinstance(err_a, ValueError)
    # Only the new token issued by change_password exists for this user
    assert account_store.user_for_token(holder["new_token"], folder=folder)["id"] == uid
    assert account_store.user_for_token(t_scrypt, folder=folder) is None

    # Race B: Login paused during concurrent confirm_password_reset() -> MUST fail, 0 sessions!
    reset_tx = account_store.request_password_reset("race-user@example.com", folder=folder)
    assert reset_tx is not None

    def _mutate_password_reset():
        account_store.confirm_password_reset(
            "race-user@example.com", reset_tx["code"], "ResetPassword77777", folder=folder
        )

    tok_b, err_b = _run_paused_login_race(
        monkeypatch, folder, "race-user@example.com", "ChangedPassword999", _mutate_password_reset
    )
    assert tok_b is None and isinstance(err_b, ValueError)
    # Confirm zero active sessions exist after password reset
    conn = sqlite3.connect(os.path.join(folder, account_store.DB_FILE))
    try:
        cnt = conn.execute("SELECT COUNT(*) FROM sessions WHERE user_id = ?", (uid,)).fetchone()[0]
    finally:
        conn.close()
    assert cnt == 0
    # New reset password logs in normally
    t_after_reset = account_store.login("race-user@example.com", "ResetPassword77777", folder=folder)
    assert account_store.user_for_token(t_after_reset, folder=folder)["id"] == uid

    # Race C: Login paused during concurrent set_active(False) -> MUST fail, 0 sessions!
    def _mutate_deactivate():
        account_store.set_active("race-user@example.com", False, folder=folder)

    tok_c, err_c = _run_paused_login_race(
        monkeypatch, folder, "race-user@example.com", "ResetPassword77777", _mutate_deactivate
    )
    assert tok_c is None and isinstance(err_c, ValueError)
    conn = sqlite3.connect(os.path.join(folder, account_store.DB_FILE))
    try:
        cnt = conn.execute("SELECT COUNT(*) FROM sessions WHERE user_id = ?", (uid,)).fetchone()[0]
    finally:
        conn.close()
    assert cnt == 0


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

    st, reg = _post(
        f"{base}/api/register",
        {"email": "probe-user@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
    )
    assert st == 200
    otp = _extract_otp(mailer.messages[-1])
    st, ver = _post(
        f"{base}/api/verify-email",
        {"email": "probe-user@example.com", "tx_id": reg["tx_id"], "code": otp},
    )
    assert st == 200
    token = ver["token"]

    import config

    monkeypatch.setenv("LG_APP_ENVIRONMENT", "development")
    monkeypatch.setattr(config, "ACCOUNT_SERVER_URL", base)
    monkeypatch.setattr(config, "SETTINGS_FILE", str(isolated_beta_server["tmp_path"] / "settings.json"))
    active_token = {"value": token}
    monkeypatch.setattr(config, "account_token", lambda: active_token["value"])
    monkeypatch.setattr(config, "clear_account", lambda: active_token.__setitem__("value", ""))

    # 5 probes > max_combined_global_day=2 -> all True, 0 quota consumed
    for _ in range(5):
        assert account_client.session_still_valid() is True

    if ai_db.exists():
        conn = sqlite3.connect(str(ai_db))
        try:
            cnt = conn.execute("SELECT COUNT(*) FROM ai_usage_events").fetchone()[0]
        finally:
            conn.close()
        assert cnt == 0

    monkeypatch.setattr(account_server, "_grade", lambda p: {"ok": True, "score": 9})
    st, body = _post(
        f"{base}/api/grade",
        {"word": "huis", "sentence": "Ik woon in een huis."},
        token=token,
    )
    assert st == 200 and body["score"] == 9

    st, _ = _post(f"{base}/api/logout", {}, token=token)
    assert st == 200
    assert account_client.session_still_valid() is False


# ============================================================================
# F3: Fail-closed PUBLIC_REGISTRATION_ENABLED default + blocking /api/verify-email
# ============================================================================


def test_f3_public_registration_defaults_disabled_and_blocks_all_creation_paths(
    isolated_beta_server, monkeypatch
):
    base = isolated_beta_server["base"]
    mailer = isolated_beta_server["mailer"]
    accounts_dir = isolated_beta_server["accounts_dir"]

    # Seed legacy PBKDF2 user + an already-registered scrypt user + a PENDING (unverified) tx
    _create_legacy_v1_accounts_db(accounts_dir / account_store.DB_FILE)
    st, reg_done = _post(
        f"{base}/api/register",
        {"email": "already-joined@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
    )
    assert st == 200
    st, _ = _post(
        f"{base}/api/verify-email",
        {
            "email": "already-joined@example.com",
            "tx_id": reg_done["tx_id"],
            "code": _extract_otp(mailer.messages[-1]),
        },
    )
    assert st == 200

    # Create a pending registration BEFORE disabling registration
    st, reg_pending = _post(
        f"{base}/api/register",
        {"email": "pending-before-pause@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
    )
    assert st == 200
    pending_otp = _extract_otp(mailer.messages[-1])
    sent_before_pause = len(mailer.messages)

    # Unset, empty, 0, false, and ANY invalid value MUST fail closed across ALL 3 signup endpoints
    for bad_val in (None, "", "0", "false", "no", "off", "yes", "enabled", "2", "invalid"):
        if bad_val is None:
            monkeypatch.delenv("PUBLIC_REGISTRATION_ENABLED", raising=False)
        else:
            monkeypatch.setenv("PUBLIC_REGISTRATION_ENABLED", bad_val)

        assert (
            _post(
                f"{base}/api/register",
                {"email": "newcomer@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
            )[0]
            == 503
        )
        assert (
            _post(
                f"{base}/api/resend-verification",
                {"email": "pending-before-pause@example.com", "tx_id": reg_pending["tx_id"]},
            )[0]
            == 503
        )
        # Previously pending registration OTP verification MUST ALSO be blocked!
        assert (
            _post(
                f"{base}/api/verify-email",
                {
                    "email": "pending-before-pause@example.com",
                    "tx_id": reg_pending["tx_id"],
                    "code": pending_otp,
                },
            )[0]
            == 503
        )

    assert len(mailer.messages) == sent_before_pause
    # Confirm pending-before-pause was NEVER created in users
    conn = sqlite3.connect(str(accounts_dir / account_store.DB_FILE))
    try:
        row = conn.execute(
            "SELECT id FROM users WHERE email = 'pending-before-pause@example.com'"
        ).fetchone()
    finally:
        conn.close()
    assert row is None

    # While disabled (unset), existing PBKDF2 & scrypt login, password recovery, Sync, and AI stay online!
    monkeypatch.delenv("PUBLIC_REGISTRATION_ENABLED", raising=False)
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

    monkeypatch.setattr(account_server, "_grade", lambda _p: {"ok": True, "score": 8})
    st, ai_res = _post(
        f"{base}/api/grade",
        {"word": "huis", "sentence": "Dit is een huis."},
        token=scr_login["token"],
    )
    assert st == 200 and ai_res["score"] == 8

    monkeypatch.setenv("STUDY_SYNC_ENABLED", "1")
    monkeypatch.setenv("STUDY_SYNC_DIR", str(isolated_beta_server["tmp_path"]))
    st, _ = _post(f"{base}/api/sync/vocabulary/changes", {}, token=scr_login["token"])
    assert st == 200

    st, _ = _post(
        f"{base}/api/password-reset/request",
        {"email": "already-joined@example.com"},
    )
    assert st == 200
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
# F3: OTP delivery failure & quota exhaustion consistency (no silent invalidation, no oracle)
# ============================================================================


def test_f3_otp_delivery_failure_and_quota_exhaustion_preserve_prior_codes_and_no_oracle(
    isolated_beta_server, monkeypatch
):
    base = isolated_beta_server["base"]
    mailer = isolated_beta_server["mailer"]

    # Register & verify a user first
    st, reg = _post(
        f"{base}/api/register",
        {"email": "recover-safe@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.10"},
    )
    assert st == 200
    st, _ = _post(
        f"{base}/api/verify-email",
        {
            "email": "recover-safe@example.com",
            "tx_id": reg["tx_id"],
            "code": _extract_otp(mailer.messages[-1]),
        },
        headers={"X-Real-IP": "198.51.100.10"},
    )
    assert st == 200

    # --- Case 1: Recovery delivery failure does NOT invalidate prior usable recovery code
    #     AND returns identical response for existing vs non-existing email ---
    st, _ = _post(
        f"{base}/api/password-reset/request",
        {"email": "recover-safe@example.com"},
        headers={"X-Real-IP": "198.51.100.11"},
    )
    assert st == 200
    valid_reset_otp = _extract_otp(mailer.messages[-1])

    class _FailingSender(email_sender.EmailSender):
        def send(self, message: email_sender.EmailMessage) -> None:
            raise email_sender.EmailDeliveryError("Simulated Resend outage")

    monkeypatch.setattr(account_server, "_EMAIL_SENDER_OVERRIDE", _FailingSender())

    st_exist, body_exist = _post(
        f"{base}/api/password-reset/request",
        {"email": "recover-safe@example.com"},
        headers={"X-Real-IP": "198.51.100.12"},
    )
    st_missing, body_missing = _post(
        f"{base}/api/password-reset/request",
        {"email": "does-not-exist@example.com"},
        headers={"X-Real-IP": "198.51.100.13"},
    )
    assert st_exist == st_missing == 200
    assert body_exist == body_missing

    # Registration delivery failure also returns identical 200 shape for new vs existing email
    st_reg_new, body_reg_new = _post(
        f"{base}/api/register",
        {"email": "brand-new-outage@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.14"},
    )
    st_reg_dup, body_reg_dup = _post(
        f"{base}/api/register",
        {"email": "recover-safe@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.15"},
    )
    assert st_reg_new == st_reg_dup == 200
    assert set(body_reg_new.keys()) == set(body_reg_dup.keys())
    assert body_reg_new["message"] == body_reg_dup["message"]

    # CRITICAL: Prior recovery OTP MUST STILL WORK after failed resend/reset delivery!
    st_conf, body_conf = _post(
        f"{base}/api/password-reset/confirm",
        {
            "email": "recover-safe@example.com",
            "code": valid_reset_otp,
            "new_password": "RecoveredStillWorks123",
        },
        headers={"X-Real-IP": "198.51.100.16"},
    )
    assert st_conf == 200 and body_conf["ok"] is True

    # --- Case 2: Recovery email quota exhaustion returns uniform 429 BEFORE account lookup
    #     AND preserves the previously delivered recovery code ---
    monkeypatch.setattr(account_server, "_EMAIL_SENDER_OVERRIDE", mailer)
    monkeypatch.setattr(
        account_server,
        "_AUTH_ABUSE_GUARD",
        auth_limits.PersistentAuthAbuseGuard(
            db_path=str(isolated_beta_server["tmp_path"] / "tight_email_oracle.db"),
            email_daily_limit_register=1,
            email_daily_limit_recovery=1,
        ),
    )

    # Consume the 1 recovery email slot -> receive otp_before_cap
    st, _ = _post(
        f"{base}/api/password-reset/request",
        {"email": "recover-safe@example.com"},
        headers={"X-Real-IP": "198.51.100.20"},
    )
    assert st == 200
    otp_before_cap = _extract_otp(mailer.messages[-1])

    # Now recovery quota is exhausted -> BOTH existing and non-existing emails get uniform 429!
    st_q_exist, body_q_exist = _post(
        f"{base}/api/password-reset/request",
        {"email": "recover-safe@example.com"},
        headers={"X-Real-IP": "198.51.100.21"},
    )
    st_q_missing, body_q_missing = _post(
        f"{base}/api/password-reset/request",
        {"email": "never-existed@example.com"},
        headers={"X-Real-IP": "198.51.100.22"},
    )
    assert st_q_exist == st_q_missing == 429
    assert body_q_exist == body_q_missing

    # And otp_before_cap STILL WORKS (not silently invalidated by quota-exhausted request)!
    st_ok2, _ = _post(
        f"{base}/api/password-reset/confirm",
        {
            "email": "recover-safe@example.com",
            "code": otp_before_cap,
            "new_password": "RecoveredAfterCap999",
        },
        headers={"X-Real-IP": "198.51.100.23"},
    )
    assert st_ok2 == 200

    # --- Case 3: Registration resend delivery failure preserves previously delivered signup OTP,
    #     and exhausted register quota returns uniform 429 for new & existing emails ---
    st, reg_resend = _post(
        f"{base}/api/register",
        {"email": "resend-preserve@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.30"},
    )
    assert st == 200
    signup_otp1 = _extract_otp(mailer.messages[-1])

    # Register quota (cap=1) is now exhausted -> BOTH new and existing emails get uniform 429!
    st_rq1, b_rq1 = _post(
        f"{base}/api/register",
        {"email": "another-new@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.31"},
    )
    st_rq2, b_rq2 = _post(
        f"{base}/api/register",
        {"email": "recover-safe@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.32"},
    )
    assert st_rq1 == st_rq2 == 429
    assert b_rq1 == b_rq2

    # Allow resend quota + bypass cooldown, then inject delivery failure on resend -> signup_otp1 MUST stay valid!
    monkeypatch.setattr(
        account_server,
        "_AUTH_ABUSE_GUARD",
        auth_limits.PersistentAuthAbuseGuard(
            db_path=str(isolated_beta_server["tmp_path"] / "resend_fail.db"),
            email_daily_limit_register=10,
            email_daily_limit_recovery=10,
        ),
    )
    conn = sqlite3.connect(str(isolated_beta_server["accounts_dir"] / account_store.DB_FILE))
    try:
        conn.execute(
            "UPDATE pending_registrations SET resend_available_at = 0 WHERE tx_id = ?",
            (reg_resend["tx_id"],),
        )
        conn.commit()
    finally:
        conn.close()

    monkeypatch.setattr(account_server, "_EMAIL_SENDER_OVERRIDE", _FailingSender())
    st_rs, _ = _post(
        f"{base}/api/resend-verification",
        {"email": "resend-preserve@example.com", "tx_id": reg_resend["tx_id"]},
        headers={"X-Real-IP": "198.51.100.33"},
    )
    assert st_rs == 200

    # Original signup_otp1 MUST still verify cleanly!
    st_ver, body_ver = _post(
        f"{base}/api/verify-email",
        {
            "email": "resend-preserve@example.com",
            "tx_id": reg_resend["tx_id"],
            "code": signup_otp1,
        },
        headers={"X-Real-IP": "198.51.100.34"},
    )
    assert st_ver == 200 and body_ver["email"] == "resend-preserve@example.com"


# ============================================================================
# 4. Authenticated /api/password and /api/account/data-request rate limits
# ============================================================================


def test_authenticated_password_change_and_data_request_rate_limits(isolated_beta_server):
    base = isolated_beta_server["base"]
    mailer = isolated_beta_server["mailer"]

    st, reg = _post(
        f"{base}/api/register",
        {"email": "ratelimit-auth@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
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

    for _ in range(10):
        st, _ = _post(
            f"{base}/api/password",
            {"current_password": "wrong-password", "new_password": "NewValidPassword999"},
            token=token,
        )
        assert st == 400
    st, _ = _post(
        f"{base}/api/password",
        {"current_password": "wrong-password", "new_password": "NewValidPassword999"},
        token=token,
    )
    assert st == 429

    for _ in range(5):
        st, body = _post(
            f"{base}/api/account/data-request",
            {"request_type": "access"},
            token=token,
        )
        assert st == 200 and body["ok"] is True
    st, _ = _post(
        f"{base}/api/account/data-request",
        {"request_type": "access"},
        token=token,
    )
    assert st == 429


# ============================================================================
# 5. Additive DB migration + legacy/scrypt compatibility matrix
# ============================================================================


def test_additive_v2_migration_and_scrypt_compatibility_matrix(tmp_path, monkeypatch):
    monkeypatch.setenv("OTP_HMAC_SECRET", "m" * 48)
    folder = tmp_path / "compat"
    folder.mkdir()
    db_file = folder / account_store.DB_FILE
    legacy_uid, legacy_token = _create_legacy_v1_accounts_db(db_file)

    tx = account_store.start_registration(
        "scrypt-user@example.com", "ScryptPass123", folder=str(folder), age_confirmed_18_plus=True
    )
    scrypt_token, scrypt_user = account_store.verify_registration(
        "scrypt-user@example.com", tx["tx_id"], tx["code"], folder=str(folder)
    )
    assert scrypt_user["id"] != legacy_uid

    legacy_store_src = _read_git_blob_or_fallback("6a16d6e799932bedb4718c48fdd1553badf151da:app/account_store.py")
    assert legacy_store_src is not None
    legacy_store_path = tmp_path / "legacy_account_store.py"
    legacy_store_path.write_text(legacy_store_src, encoding="utf-8")

    spec = importlib.util.spec_from_file_location("legacy_account_store", legacy_store_path)
    legacy_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy_mod)

    # Pre-PR #50 account_store reads migrated v2 DB for legacy PBKDF2 users,
    # but CANNOT verify scrypt users (proving why post-activation downgrade must fail closed).
    u42 = legacy_mod.user_for_token(legacy_token, folder=str(folder))
    assert u42 is not None and u42["id"] == legacy_uid
    with pytest.raises(ValueError):
        legacy_mod.login("scrypt-user@example.com", "ScryptPass123", folder=str(folder))

    # Public Beta account_store serves both PBKDF2 and scrypt users & preserves user_ids
    assert account_store.user_for_token(legacy_token, folder=str(folder))["id"] == legacy_uid
    assert account_store.user_for_token(scrypt_token, folder=str(folder))["id"] == scrypt_user["id"]


# ============================================================================
# F2: Safe post-public rollback (synthetic + real Ubuntu WSL Linux kernel)
# ============================================================================


def _build_pre_pr50_vps(root: Path, *, env_model: str = "gpt-6-luna") -> dict[str, Path]:
    app_live = root / "app_live"
    app_live.mkdir(parents=True, exist_ok=True)

    for rel in (
        "sync_store.py",
        "listening.py",
        "listening_content.py",
        "reading_schema.py",
        "text_utils.py",
        "vocab_identity.py",
        "vocabulary_model.py",
    ):
        shutil.copyfile(APP_DIR / rel, app_live / rel)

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
        dst = app_live / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        blob = _read_git_blob_or_fallback(f"6a16d6e799932bedb4718c48fdd1553badf151da:app/{rel}")
        assert blob is not None, f"Missing 6a16d6e799932bedb4718c48fdd1553badf151da:app/{rel}"
        dst.write_text(blob, encoding="utf-8")

    for added in ("ai_quota.py", "auth_limits.py", "email_sender.py"):
        assert not (app_live / added).exists()

    _create_legacy_v1_accounts_db(app_live / "accounts.db", wal_mode=True)
    sync_db = app_live / "study_sync.db"
    sync_db.write_bytes(b"LIVE_STUDY_SYNC_DB_MUST_NEVER_BE_DISCARDED")

    env_file = app_live / ".env"
    env_file.write_text(
        f"OPENAI_API_KEY=sk-synthetic-public-beta-never-leak\n"
        f"OPENAI_MODEL={env_model}\n"
        f"STUDY_SYNC_ENABLED=1\n"
        f"PUBLIC_REGISTRATION_ENABLED=0\n"
        f"OTP_HMAC_SECRET=0123456789abcdef0123456789abcdef0123456789abcdef\n",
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


def test_f2_synthetic_rollback_blocks_unsafe_post_public_downgrade_and_allows_safe_beta_rollback(
    tmp_path,
):
    bash = _find_bash()
    paths = _build_pre_pr50_vps(tmp_path, env_model="gpt-6-luna")
    caddy_before = paths["caddy"].read_bytes()

    env = os.environ.copy()
    env["TEST_PYTHON"] = _to_posix(Path(sys.executable))

    # 1. Deploy --public-beta (production already runs gpt-6-luna; no --set-model needed)
    res = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--public-beta",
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
    assert "POST_DEPLOY_OK: mode=public-beta skip_caddy=1" in res.stdout
    assert "ARCHIVED_ACCOUNTS_DB accounts-pre-migration.db" in res.stdout
    assert paths["caddy"].read_bytes() == caddy_before

    bdir_initial = list(paths["backups"].iterdir())[0]
    assert (bdir_initial / "accounts-pre-migration.db").is_file()

    # 2. Pre-activation rollback (PUBLIC_REGISTRATION_ENABLED=0, 0 scrypt/beta rows):
    #    stops service before inspecting and succeeds cleanly.
    res_pre = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--rollback",
            _to_posix(bdir_initial),
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert res_pre.returncode == 0, res_pre.stdout + "\nSTDERR:\n" + res_pre.stderr
    assert "STOPPED_SERVICE_FOR_INSPECTION" in res_pre.stdout
    assert "ROLLBACK_COMPLETE" in res_pre.stdout
    assert not (paths["app_live"] / "ai_quota.py").exists()

    # 3. Re-deploy --public-beta, then ACTIVATE via PUBLIC_REGISTRATION_ENABLED=1 -> rollback MUST FAIL CLOSED!
    res2 = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--public-beta",
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert res2.returncode == 0, res2.stdout + "\nSTDERR:\n" + res2.stderr
    bdir_second = sorted(paths["backups"].iterdir())[-1]

    paths["env"].write_text(
        paths["env"].read_text(encoding="utf-8").replace(
            "PUBLIC_REGISTRATION_ENABLED=0", "PUBLIC_REGISTRATION_ENABLED=1"
        ),
        encoding="utf-8",
    )
    res_blk_env = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--rollback",
            _to_posix(bdir_second),
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert res_blk_env.returncode != 0
    assert "STOPPED_SERVICE_FOR_INSPECTION" in res_blk_env.stdout
    assert "ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE" in res_blk_env.stdout
    assert "reg_enabled=1" in res_blk_env.stdout
    assert "RESTARTED_SERVICE_AFTER_BLOCKED_ROLLBACK" in res_blk_env.stdout
    assert (paths["app_live"] / "ai_quota.py").is_file()

    # 4. Even after pausing PUBLIC_REGISTRATION_ENABLED=0 (and even with scrypt users OR empty DB),
    #    the durable activation marker latched in step 3 keeps pre-Beta downgrade permanently blocked!
    paths["env"].write_text(
        paths["env"].read_text(encoding="utf-8").replace(
            "PUBLIC_REGISTRATION_ENABLED=1", "PUBLIC_REGISTRATION_ENABLED=0"
        ),
        encoding="utf-8",
    )
    conn = sqlite3.connect(str(paths["accounts_db"]))
    try:
        conn.execute(
            "INSERT INTO users (id, username, password_hash, salt, active, created_at) "
            "VALUES (43, 'beta@example.com', 'scrypt$16384$8$1$deadbeef$cafebabe', 'deadbeef', 1, '2026-12-21 15:00:00')"
        )
        conn.commit()
    finally:
        conn.close()

    res_blk_scrypt = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--rollback",
            _to_posix(bdir_second),
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert res_blk_scrypt.returncode != 0
    assert "ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE" in res_blk_scrypt.stdout
    assert "durable Public Beta activation marker present" in res_blk_scrypt.stdout
    assert (paths["app_live"] / "ai_quota.py").is_file()
    assert (paths["app_live"] / "auth_limits.py").is_file()

    res_removed_flag = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--rollback",
            _to_posix(bdir_second),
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
    assert res_removed_flag.returncode != 0
    assert "ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE" in res_removed_flag.stdout

    # 5. Safe Public-Beta-to-Public-Beta deploy + rollback (backup preserves ai_quota, auth_limits,
    #    scrypt account_store, guarded account_server, and actual backed-up gpt-6-luna model) SUCCEEDS!
    res_pb2 = subprocess.run(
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
    assert res_pb2.returncode == 0, res_pb2.stdout + "\nSTDERR:\n" + res_pb2.stderr
    bdir_pb_safe = sorted(paths["backups"].iterdir())[-1]

    res_pb_rb = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--rollback",
            _to_posix(bdir_pb_safe),
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert res_pb_rb.returncode == 0, res_pb_rb.stdout + "\nSTDERR:\n" + res_pb_rb.stderr
    assert "ROLLBACK_COMPLETE" in res_pb_rb.stdout
    assert "EFFECTIVE_MODEL_OK model=gpt-6-luna" in res_pb_rb.stdout
    assert (paths["app_live"] / "ai_quota.py").is_file()
    assert (paths["app_live"] / "auth_limits.py").is_file()
    assert paths["sync_db"].read_bytes() == b"LIVE_STUDY_SYNC_DB_MUST_NEVER_BE_DISCARDED"


def test_f2_real_linux_public_beta_deploy_privilege_and_safe_rollback(tmp_path):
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
        blob = _read_git_blob_or_fallback(f"6a16d6e799932bedb4718c48fdd1553badf151da:app/{rel}")
        assert blob is not None, f"Missing 6a16d6e799932bedb4718c48fdd1553badf151da:app/{rel}"
        dst = legacy_stage / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(blob, encoding="utf-8", newline="\n")

    repo_wsl = _to_wsl_path(ROOT)
    legacy_wsl = _to_wsl_path(legacy_stage)
    script_wsl = _to_wsl_path(DEPLOY_SCRIPT)
    linux_script = f"""set -euo pipefail
WORK="$(mktemp -d /run/lg-pubbeta-f2-XXXXXX)"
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

# Production already runs gpt-6-luna; PUBLIC_REGISTRATION_ENABLED starts disabled (0)
cat > "${{APP_OK}}/.env" <<'EOF'
OPENAI_API_KEY=sk-linux-pubbeta-secret-never-leak-99999
OPENAI_MODEL=gpt-6-luna
STUDY_SYNC_ENABLED=1
PUBLIC_REGISTRATION_ENABLED=0
OTP_HMAC_SECRET=0123456789abcdef0123456789abcdef0123456789abcdef
EOF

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

# 1. Symlink attack on accounts.db during backup-sqlite and inspect-public-beta-state MUST fail closed
APP_SYM="${{WORK}}/app_sym"
mkdir -p "${{APP_SYM}}"
chown daemon:daemon "${{APP_SYM}}"
su -s /bin/bash daemon -c "ln -s '${{SENTINEL}}' '${{APP_SYM}}/accounts.db'"
if safe_app_fs backup-sqlite "${{APP_SYM}}" "accounts.db" "${{WORK}}/should_not_exist.db" 2>/dev/null; then
  echo "FAIL: backup-sqlite followed symlink accounts.db" >&2; exit 1
fi
if safe_app_fs inspect-public-beta-state "${{APP_SYM}}" "0" 2>/dev/null; then
  echo "FAIL: inspect-public-beta-state followed symlink accounts.db" >&2; exit 1
fi
[[ ! -e "${{WORK}}/should_not_exist.db" ]]
[[ "$(sha256sum "${{SENTINEL}}" | awk '{{print $1}}')" == "${{SENTINEL_SHA}}" ]]
echo "PASS_LINUX_SQLITE_SYMLINK_BLOCKED"

# 2. Deploy --public-beta on a production-equivalent gpt-6-luna host
env -i PATH=/usr/bin:/bin OPENAI_API_KEY=sk-linux-pubbeta-secret-never-leak-99999 \
  /usr/bin/python3 -c "import time; time.sleep(60)" account_server.py serve &
BG_PID="$!"
sleep 0.2

CADDYFILE_PATH="${{WORK}}/Caddyfile_live"
printf 'LIVE_WEBSITE_CADDY_BYTE_FOR_BYTE\\n' > "${{CADDYFILE_PATH}}"
CADDY_SHA="$(sha256sum "${{CADDYFILE_PATH}}" | awk '{{print $1}}')"

DEPLOY_OUT="$(STUB_MAIN_PID="${{BG_PID}}" STUB_WD="${{APP_OK}}" main --public-beta 2>&1)" || {{ echo "DEPLOY_FAILED:"; echo "${{DEPLOY_OUT}}"; exit 1; }}
echo "${{DEPLOY_OUT}}" | grep -q "POST_DEPLOY_OK: mode=public-beta skip_caddy=1"
echo "${{DEPLOY_OUT}}" | grep -q "ARCHIVED_ACCOUNTS_DB accounts-pre-migration.db"
! echo "${{DEPLOY_OUT}}" | grep -q "sk-linux-pubbeta-secret-never-leak-99999"
[[ "$(sha256sum "${{CADDYFILE_PATH}}" | awk '{{print $1}}')" == "${{CADDY_SHA}}" ]]
! grep -q "Environment" "${{SYSCTL_LOG}}"

BDIR_PRE="$(find "${{BACKUP_ROOT}}" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
[[ "$(stat -c '%U:%G:%a' "${{BDIR_PRE}}/accounts-pre-migration.db")" == "root:root:600" ]]
if su -s /bin/bash daemon -c "cat '${{BDIR_PRE}}/accounts-pre-migration.db'" >/dev/null 2>&1; then
  echo "FAIL: daemon read root-only accounts-pre-migration.db" >&2; exit 1
fi
echo "PASS_LINUX_PUBLIC_BETA_DEPLOY_OK"

# 3. Insert scrypt user as daemon -> rollback to pre-Public-Beta MUST stop service, fail closed,
#    restart service cleanly, and leave ai_quota.py / auth_limits.py / account_store.py intact!
su -s /bin/bash daemon -c "/usr/bin/python3 - '${{APP_OK}}/accounts.db'" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
c.execute("INSERT INTO users VALUES (43, 'web@example.com', 'scrypt$16384$8$1$aa$bb', 'aa', 1, '2026-12-21 15:00:00')")
c.commit()
c.close()
PY

: > "${{SYSCTL_LOG}}"
BLOCK_OUT="$(STUB_MAIN_PID="${{BG_PID}}" STUB_WD="${{APP_OK}}" restore_from_backup "${{BDIR_PRE}}" 2>&1 || true)"
echo "${{BLOCK_OUT}}" | grep -q "STOPPED_SERVICE_FOR_INSPECTION"
echo "${{BLOCK_OUT}}" | grep -q "ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE"
echo "${{BLOCK_OUT}}" | grep -q "RESTARTED_SERVICE_AFTER_BLOCKED_ROLLBACK"
grep -Fxq "stop language-guard.service" "${{SYSCTL_LOG}}"
grep -Fxq "start language-guard.service" "${{SYSCTL_LOG}}"
[[ -f "${{APP_OK}}/ai_quota.py" && -f "${{APP_OK}}/auth_limits.py" ]]
echo "PASS_LINUX_UNSAFE_DOWNGRADE_BLOCKED_AND_SERVICE_RESTARTED"

# 4. Verify durable root-owned activation marker was latched, is root:root:600 unreadable by daemon,
#    and STILL blocks pre-Beta downgrade even after pausing .env AND wiping accounts.db completely empty!
MARKER="${{WORK}}/admin-backups/public-beta-activated.marker"
[[ -f "${{MARKER}}" ]]
[[ "$(stat -c '%U:%G:%a' "${{MARKER}}")" == "root:root:600" ]]
if su -s /bin/bash daemon -c "cat '${{MARKER}}'" >/dev/null 2>&1; then
  echo "FAIL: daemon read root-only activation marker" >&2; exit 1
fi
if su -s /bin/bash daemon -c "rm -f '${{MARKER}}'" >/dev/null 2>&1; then
  echo "FAIL: daemon removed root-only activation marker" >&2; exit 1
fi
su -s /bin/bash daemon -c "/usr/bin/python3 - '${{APP_OK}}/accounts.db'" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
c.execute("DELETE FROM users")
c.commit()
c.close()
PY
BLOCK_EMPTY_OUT="$(STUB_MAIN_PID="${{BG_PID}}" STUB_WD="${{APP_OK}}" restore_from_backup "${{BDIR_PRE}}" 2>&1 || true)"
echo "${{BLOCK_EMPTY_OUT}}" | grep -q "ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE"
echo "${{BLOCK_EMPTY_OUT}}" | grep -q "durable Public Beta activation marker present"
[[ -f "${{APP_OK}}/ai_quota.py" && -f "${{APP_OK}}/auth_limits.py" ]]
echo "PASS_LINUX_MARKER_BLOCKS_EVEN_EMPTY_DB"

# 5. Safe Public-Beta-to-Public-Beta deploy + rollback verifies actual backed-up gpt-6-luna model
#    AND preserves the durable activation marker!
DEPLOY2_OUT="$(STUB_MAIN_PID="${{BG_PID}}" STUB_WD="${{APP_OK}}" main --public-beta --set-model gpt-6-luna 2>&1)" || {{ echo "DEPLOY2_FAILED:"; echo "${{DEPLOY2_OUT}}"; exit 1; }}
BDIR_SAFE="$(find "${{BACKUP_ROOT}}" -mindepth 1 -maxdepth 1 -type d | sort | tail -n 1)"
[[ "${{BDIR_SAFE}}" != "${{BDIR_PRE}}" ]]
RB_OUT="$(STUB_MAIN_PID="${{BG_PID}}" STUB_WD="${{APP_OK}}" restore_from_backup "${{BDIR_SAFE}}" 2>&1)" || {{ echo "RB_FAILED:"; echo "${{RB_OUT}}"; exit 1; }}
echo "${{RB_OUT}}" | grep -q "ROLLBACK_COMPLETE"
echo "${{RB_OUT}}" | grep -q "EFFECTIVE_MODEL_OK model=gpt-6-luna"
[[ -f "${{APP_OK}}/ai_quota.py" && -f "${{APP_OK}}/auth_limits.py" ]]
[[ -f "${{MARKER}}" && "$(stat -c '%U:%G:%a' "${{MARKER}}")" == "root:root:600" ]]
[[ "$(stat -c '%U:%G:%a' "${{APP_OK}}/.env")" == "daemon:daemon:600" ]]
[[ "$(sha256sum "${{SENTINEL}}" | awk '{{print $1}}')" == "${{SENTINEL_SHA}}" ]]
echo "PASS_LINUX_SAFE_BETA_TO_BETA_ROLLBACK_OK"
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
        "PASS_LINUX_PUBLIC_BETA_DEPLOY_OK",
        "PASS_LINUX_UNSAFE_DOWNGRADE_BLOCKED_AND_SERVICE_RESTARTED",
        "PASS_LINUX_MARKER_BLOCKS_EVEN_EMPTY_DB",
        "PASS_LINUX_SAFE_BETA_TO_BETA_ROLLBACK_OK",
    ):
        assert marker in stdout, f"Missing {marker}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"


# ============================================================================
# Issue 1: Consistent /api/resend-verification across real/dummy/expired/unknown/consumed
# ============================================================================


def test_issue1_resend_responses_consistent_across_all_tx_states_and_cooldown(
    isolated_beta_server,
):
    base = isolated_beta_server["base"]
    mailer = isolated_beta_server["mailer"]
    accounts_dir = isolated_beta_server["accounts_dir"]

    # 1. Create an existing verified account
    st, r0 = _post(
        f"{base}/api/register",
        {"email": "existing-user@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.60"},
    )
    assert st == 200
    st, _ = _post(
        f"{base}/api/verify-email",
        {
            "email": "existing-user@example.com",
            "tx_id": r0["tx_id"],
            "code": _extract_otp(mailer.messages[-1]),
        },
        headers={"X-Real-IP": "198.51.100.60"},
    )
    assert st == 200

    # 2. Register existing email (dummy tx_id) AND new email (genuine tx_id)
    sent_before_dummy = len(mailer.messages)
    st_dum_reg, reg_dummy = _post(
        f"{base}/api/register",
        {"email": "existing-user@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.61"},
    )
    assert st_dum_reg == 200
    assert len(mailer.messages) == sent_before_dummy

    st_new_reg, reg_new = _post(
        f"{base}/api/register",
        {"email": "brand-new-resend@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.62"},
    )
    assert st_new_reg == 200
    assert len(mailer.messages) == sent_before_dummy + 1
    initial_otp = _extract_otp(mailer.messages[-1])

    # 3. Also create an expired pending transaction
    st_exp_reg, reg_exp = _post(
        f"{base}/api/register",
        {"email": "expired-tx@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.63"},
    )
    assert st_exp_reg == 200
    conn = sqlite3.connect(str(accounts_dir / account_store.DB_FILE))
    try:
        conn.execute(
            "UPDATE pending_registrations SET expires_at = 1, resend_available_at = 0 WHERE tx_id = ?",
            (reg_exp["tx_id"],),
        )
        conn.commit()
    finally:
        conn.close()

    sent_before_resends = len(mailer.messages)

    # 4. Immediate resend across ALL 4 states (real-in-cooldown, dummy, expired, unknown)
    #    MUST return exact identical HTTP 200 payload and send ZERO emails!
    st_real_cd, body_real_cd = _post(
        f"{base}/api/resend-verification",
        {"email": "brand-new-resend@example.com", "tx_id": reg_new["tx_id"]},
        headers={"X-Real-IP": "198.51.100.70"},
    )
    st_dummy, body_dummy = _post(
        f"{base}/api/resend-verification",
        {"email": "existing-user@example.com", "tx_id": reg_dummy["tx_id"]},
        headers={"X-Real-IP": "198.51.100.71"},
    )
    st_expired, body_expired = _post(
        f"{base}/api/resend-verification",
        {"email": "expired-tx@example.com", "tx_id": reg_exp["tx_id"]},
        headers={"X-Real-IP": "198.51.100.72"},
    )
    st_unknown, body_unknown = _post(
        f"{base}/api/resend-verification",
        {"email": "nobody@example.com", "tx_id": "unknown-tx-does-not-exist"},
        headers={"X-Real-IP": "198.51.100.73"},
    )

    assert st_real_cd == st_dummy == st_expired == st_unknown == 200
    assert body_real_cd == body_dummy == body_expired == body_unknown
    assert body_real_cd["ok"] is True
    assert body_real_cd["resend_after"] == account_store.RESEND_COOLDOWN_SECONDS
    # Server-side 60s cooldown was genuinely enforced (ZERO emails sent!)
    assert len(mailer.messages) == sent_before_resends

    # 5. Cooldown-suppressed resend did NOT invalidate initial_otp; verify succeeds -> tx becomes consumed!
    st_ver, _ = _post(
        f"{base}/api/verify-email",
        {
            "email": "brand-new-resend@example.com",
            "tx_id": reg_new["tx_id"],
            "code": initial_otp,
        },
        headers={"X-Real-IP": "198.51.100.74"},
    )
    assert st_ver == 200

    # Consumed tx resend ALSO returns exact same HTTP 200 body and sends 0 emails
    st_consumed, body_consumed = _post(
        f"{base}/api/resend-verification",
        {"email": "brand-new-resend@example.com", "tx_id": reg_new["tx_id"]},
        headers={"X-Real-IP": "198.51.100.75"},
    )
    assert st_consumed == 200
    assert body_consumed == body_real_cd
    assert len(mailer.messages) == sent_before_resends

    # 6. After 60s cooldown passes on an active pending tx, resend DOES deliver a fresh OTP
    st_r2, reg2 = _post(
        f"{base}/api/register",
        {"email": "after-cooldown@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.76"},
    )
    assert st_r2 == 200
    conn = sqlite3.connect(str(accounts_dir / account_store.DB_FILE))
    try:
        conn.execute(
            "UPDATE pending_registrations SET resend_available_at = 0 WHERE tx_id = ?",
            (reg2["tx_id"],),
        )
        conn.commit()
    finally:
        conn.close()
    sent_before_real = len(mailer.messages)
    st_after, body_after = _post(
        f"{base}/api/resend-verification",
        {"email": "after-cooldown@example.com", "tx_id": reg2["tx_id"]},
        headers={"X-Real-IP": "198.51.100.77"},
    )
    assert st_after == 200
    assert body_after == body_real_cd
    assert len(mailer.messages) == sent_before_real + 1
    fresh_otp = _extract_otp(mailer.messages[-1])
    st_v2, _ = _post(
        f"{base}/api/verify-email",
        {
            "email": "after-cooldown@example.com",
            "tx_id": reg2["tx_id"],
            "code": fresh_otp,
        },
        headers={"X-Real-IP": "198.51.100.77"},
    )
    assert st_v2 == 200


# ============================================================================
# Issue 2: Durable root-owned activation marker survives pause & empty DB
# ============================================================================


def test_issue2_durable_activation_marker_survives_pause_and_empty_db(tmp_path):
    bash = _find_bash()
    paths = _build_pre_pr50_vps(tmp_path, env_model="gpt-6-luna")
    env = os.environ.copy()
    env["TEST_PYTHON"] = _to_posix(Path(sys.executable))

    # 1. Deploy --public-beta (signup still disabled = 0, marker does not exist yet)
    r_dep = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--public-beta",
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert r_dep.returncode == 0, r_dep.stdout + r_dep.stderr
    bdir_pre = list(paths["backups"].iterdir())[0]
    marker_file = tmp_path / "admin" / "public-beta-activated.marker"
    assert not marker_file.exists()

    # 2. Record durable activation marker BEFORE first authorized activation (private live smoke)
    r_mark = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--record-public-beta-activation",
            "--reason",
            "private-live-smoke",
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    assert r_mark.returncode == 0, r_mark.stdout + r_mark.stderr
    assert "ACTIVATION_MARKER_RECORDED" in r_mark.stdout
    assert marker_file.is_file()
    marker_text = marker_file.read_text(encoding="utf-8")
    assert "reason=private-live-smoke" in marker_text

    # Re-running is idempotent and preserves original marker content
    r_mark2 = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--record-public-beta-activation",
            "--reason",
            "public-activation",
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    assert r_mark2.returncode == 0
    assert "ACTIVATION_MARKER_PRESENT" in r_mark2.stdout
    assert marker_file.read_text(encoding="utf-8") == marker_text

    # 3. Simulate pause (PUBLIC_REGISTRATION_ENABLED=0) AND completely empty accounts.db
    assert "PUBLIC_REGISTRATION_ENABLED=0" in paths["env"].read_text(encoding="utf-8")
    conn = sqlite3.connect(str(paths["accounts_db"]))
    try:
        conn.execute("DELETE FROM users")
        conn.execute("DELETE FROM sessions")
        conn.commit()
    finally:
        conn.close()

    # 4. Pre-Public-Beta downgrade MUST STILL BE BLOCKED even with paused .env & empty DB!
    r_blk = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--rollback",
            _to_posix(bdir_pre),
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert r_blk.returncode != 0
    assert "ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE" in r_blk.stdout
    assert "durable Public Beta activation marker present" in r_blk.stdout
    assert (paths["app_live"] / "ai_quota.py").is_file()
    assert (paths["app_live"] / "auth_limits.py").is_file()
    assert marker_file.is_file()

    # 5. Forward recovery (--public-beta) + compatible Beta-to-Beta rollback STILL SUCCEED
    #    and NEVER remove the durable activation marker!
    r_fwd = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--public-beta",
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert r_fwd.returncode == 0, r_fwd.stdout + r_fwd.stderr
    bdir_beta = sorted(paths["backups"].iterdir())[-1]

    r_beta_rb = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--rollback",
            _to_posix(bdir_beta),
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert r_beta_rb.returncode == 0, r_beta_rb.stdout + r_beta_rb.stderr
    assert "ROLLBACK_COMPLETE" in r_beta_rb.stdout
    assert marker_file.read_text(encoding="utf-8") == marker_text

    # Pre-Beta downgrade remains permanently blocked after Beta-to-Beta rollback too
    r_blk2 = subprocess.run(
        [
            bash,
            _to_posix(DEPLOY_SCRIPT),
            "--synthetic-test-root",
            _to_posix(tmp_path),
            "--rollback",
            _to_posix(bdir_pre),
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert r_blk2.returncode != 0
    assert "ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE" in r_blk2.stdout


# ============================================================================
# Recovery closure F1: rollback to the real PR #50 code cannot create accounts
# ============================================================================


def _load_store(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("upgraded_db_was_opened", [True, False])
def test_f1_rollback_to_pinned_pr50_blocks_creation_and_never_reuses_erased_ids(
    tmp_path, monkeypatch, upgraded_db_was_opened
):
    monkeypatch.setenv("OTP_HMAC_SECRET", "s" * 48)
    bash = _find_bash()
    paths = _build_pre_pr50_vps(tmp_path, env_model="gpt-6-luna")
    app_live = paths["app_live"]
    paths["sync_db"].unlink()  # Placeholder bytes; an unreadable sync store would block the upgrade.
    pinned = "1bab9a279188065e33fb214b66cf3f9296d47e64"
    for rel in _parse_bash_array(DEPLOY_SCRIPT, "PUBLIC_BETA_FILES"):
        blob = _read_git_blob_or_fallback(f"{pinned}:app/{rel}")
        if blob is None:
            assert not (APP_DIR / rel).read_text(encoding="utf-8").strip(), f"Missing {pinned}:app/{rel}"
            blob = ""
        (app_live / rel).parent.mkdir(parents=True, exist_ok=True)
        (app_live / rel).write_text(blob, encoding="utf-8", newline="\n")
    pr50_source = (app_live / "account_store.py").read_text(encoding="utf-8")

    # Real PR #50 production state: legacy account 42 plus a second account it created itself.
    pr50 = _load_store(app_live / "account_store.py", "pr50_live_store")
    pr50.add_user("pr50-user", "password-43", folder=str(app_live))

    env = {**os.environ, "TEST_PYTHON": _to_posix(Path(sys.executable))}

    def _script(*args: str):
        return subprocess.run(
            [bash, _to_posix(DEPLOY_SCRIPT), "--synthetic-test-root", _to_posix(tmp_path), *args],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )

    up = _script("--public-beta")
    assert up.returncode == 0, up.stdout + up.stderr
    expected_users = [(42, "pilot_legacy"), (43, "pr50-user")]
    highest_allocated = 43
    if upgraded_db_was_opened:
        account_store.add_user("erased-later", "password-44", folder=str(app_live))
        account_store.erase_account_records(44, folder=str(app_live))
        highest_allocated = 44

    def _live_users():
        conn = sqlite3.connect(str(paths["accounts_db"]))
        try:
            return conn.execute("SELECT id, username FROM users ORDER BY id").fetchall()
        finally:
            conn.close()

    assert _live_users() == expected_users
    rollback = _script("--rollback", _to_posix(list(paths["backups"].iterdir())[0]))
    assert rollback.returncode == 0, rollback.stdout + rollback.stderr
    assert "ACCOUNT_CREATION_GUARD_CHECKED" in rollback.stdout
    assert "ROLLBACK_COMPLETE" in rollback.stdout
    assert (app_live / "account_store.py").read_text(encoding="utf-8") == pr50_source

    # Restricted recovery mode, exercised through the restored PR #50 code itself.
    pr50 = _load_store(app_live / "account_store.py", "pr50_rolled_back_store")
    folder = str(app_live)
    with pytest.raises(ValueError):
        pr50.add_user("newcomer", "password-xx", folder=folder)
    tx = pr50.start_registration("newcomer@example.com", "ValidPassword123", folder=folder)
    with pytest.raises(ValueError):
        pr50.verify_registration("newcomer@example.com", tx["tx_id"], tx["code"], folder=folder)
    assert _live_users() == expected_users
    assert not hasattr(pr50, "erase_account_records")
    assert "DELETE FROM users" not in pr50_source
    # Existing accounts keep working: sign-in, sessions and password change.
    token = pr50.login("pr50-user", "password-43", folder=folder)
    assert pr50.user_for_token(token, folder=folder)["id"] == 43
    pr50.change_password(43, "password-43", "ChangedPassword43", folder=folder)

    # Forward recovery: creation resumes above every allocated ID, still behind the 18+ check.
    with pytest.raises(ValueError, match="18"):
        account_store.verify_registration(
            "newcomer@example.com", tx["tx_id"], tx["code"], folder=folder
        )
    account_store.add_user("newcomer", "password-xx", folder=folder)
    assert _live_users() == expected_users + [(highest_allocated + 1, "newcomer")]
    assert account_store.login("pr50-user", "ChangedPassword43", folder=folder)


def test_f1_rollback_stops_before_changing_files_when_guard_cannot_be_installed(tmp_path):
    bash = _find_bash()
    paths = _build_pre_pr50_vps(tmp_path, env_model="gpt-6-luna")
    app_live = paths["app_live"]
    pinned = "1bab9a279188065e33fb214b66cf3f9296d47e64"
    for rel in ("account_store.py", "account_server.py", "ai_quota.py", "auth_limits.py", "email_sender.py"):
        blob = _read_git_blob_or_fallback(f"{pinned}:app/{rel}")
        assert blob is not None
        (app_live / rel).write_text(blob, encoding="utf-8", newline="\n")
    env = {**os.environ, "TEST_PYTHON": _to_posix(Path(sys.executable))}
    base = [bash, _to_posix(DEPLOY_SCRIPT), "--synthetic-test-root", _to_posix(tmp_path)]
    up = subprocess.run(
        [*base, "--public-beta"], env=env, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=60, check=False,
    )
    assert up.returncode == 0, up.stdout + up.stderr
    upgraded = (app_live / "account_store.py").read_bytes()
    for suffix in ("-wal", "-shm"):
        Path(str(paths["accounts_db"]) + suffix).unlink(missing_ok=True)
    paths["accounts_db"].write_bytes(b"not a database" * 100)
    backup = list(paths["backups"].iterdir())[0]
    blocked = subprocess.run(
        [*base, "--rollback", _to_posix(backup)], env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=60, check=False,
    )
    assert blocked.returncode != 0
    assert "no files were changed" in blocked.stdout
    assert (app_live / "account_store.py").read_bytes() == upgraded
