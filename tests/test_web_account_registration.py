"""Focused tests for Free Public Beta account registration, security, quotas, and compatibility.

Covers F1-F5 requirements using synthetic local SQLite stores and MemoryEmailSender only.
Never sends real emails, never touches production databases, never calls live OpenAI APIs.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import account_server
import account_store
import ai_quota
import ai_teacher
import auth_limits
import email_sender
import sync_http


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


@pytest.fixture
def beta_server(tmp_path, monkeypatch):
    """Isolated local account server with synthetic DBs and MemoryEmailSender."""
    monkeypatch.setenv("OTP_HMAC_SECRET", "s" * 48)
    monkeypatch.setenv("PUBLIC_REGISTRATION_ENABLED", "1")
    monkeypatch.setenv("AI_QUOTA_DIR", str(tmp_path))
    monkeypatch.setenv("LEMMATIZE_QUOTA_DIR", str(tmp_path))
    monkeypatch.setenv("AUTH_LIMITS_DIR", str(tmp_path))
    monkeypatch.delenv("AI_EMERGENCY_DISABLE", raising=False)
    monkeypatch.delenv("STUDY_SYNC_ENABLED", raising=False)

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
    monkeypatch.setattr(
        account_server,
        "_AI_QUOTA_GUARD",
        ai_quota.PersistentAIQuotaGuard(
            db_path=str(tmp_path / "ai_quota.db"),
            max_combined_global_day=20,
            max_combined_concurrent=4,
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
            "accounts_dir": str(accounts_dir),
            "tmp_path": tmp_path,
            "mailer": mailer,
        }
    finally:
        httpd.shutdown()
        httpd.server_close()
        monkeypatch.setattr(account_store, "db_path", orig_db_path)


# ============================================================================
# F3: Additive, idempotent, concurrent legacy schema migration
# ============================================================================

def test_f3_legacy_v1_migration_preserves_users_sessions_and_does_not_falsely_verify(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("OTP_HMAC_SECRET", "k" * 40)
    folder = str(tmp_path / "legacy")
    os.makedirs(folder, exist_ok=True)
    db_file = os.path.join(folder, account_store.DB_FILE)

    # Create exact legacy v1 schema with PBKDF2 password hash and active session.
    salt = "0123456789abcdef0123456789abcdef"
    legacy_hash = hashlib.pbkdf2_hmac(
        "sha256", b"legacy-pw", salt.encode("utf-8"), 200_000
    ).hex()
    conn = sqlite3.connect(db_file)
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
        "VALUES (42, 'pilot_alice', ?, ?, 1, '2026-11-01 00:00:00')",
        (legacy_hash, salt),
    )
    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, 42, ?)",
        ("legacy-token-abc", int(time.time()) + 3600),
    )
    conn.commit()
    conn.close()

    # Concurrent migration calls must all succeed cleanly.
    errors = []

    def _open():
        try:
            c = account_store.connect(folder)
            c.close()
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=_open) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors

    # Legacy session and stable user_id 42 are preserved; email_verified stays FALSE!
    user = account_store.user_for_token("legacy-token-abc", folder=folder)
    assert user is not None
    assert user["id"] == 42
    assert user["username"] == "pilot_alice"
    assert user["email"] == ""
    assert user["email_verified"] is False
    assert user["ai_enabled"] is True
    assert user["sync_enabled"] is True
    assert user["plan_tier"] == "beta_pilot"

    # Legacy PBKDF2 password still logs in without requiring reset.
    new_token = account_store.login("pilot_alice", "legacy-pw", folder=folder)
    assert new_token
    u2 = account_store.user_for_token(new_token, folder=folder)
    assert u2["id"] == 42


# ============================================================================
# F1: Anti-pre-hijacking, OTP security, collisions, concurrency, scrypt
# ============================================================================

def test_f1_anti_pre_hijacking_activates_only_verified_transaction_and_password(beta_server):
    base = beta_server["base"]
    mailer = beta_server["mailer"]

    # Attacker tries to pre-register victim's email with attacker's password.
    s_att, b_att = _post(
        f"{base}/api/register",
        {"email": "victim@example.com", "password": "attacker-password-123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.10"},
    )
    assert s_att == 200
    tx_att = b_att["tx_id"]
    code_att = _extract_otp(mailer.messages[-1])

    # Victim legitimately registers the same email with victim's own password.
    s_vic, b_vic = _post(
        f"{base}/api/register",
        {
            "email": "victim@example.com",
            "password": "victim-secret-passphrase",
            "research_opt_in": False, "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.20"},
    )
    assert s_vic == 200
    tx_vic = b_vic["tx_id"]
    assert tx_vic != tx_att
    code_vic = _extract_otp(mailer.messages[-1])

    # Cross-tx binding: victim's OTP cannot verify attacker's tx.
    s_cross, _ = _post(
        f"{base}/api/verify-email",
        {"email": "victim@example.com", "tx_id": tx_att, "code": code_vic},
        headers={"X-Real-IP": "198.51.100.20"},
    )
    assert s_cross == 400

    # Plaintext OTPs are never stored in accounts.db.
    db_file = os.path.join(beta_server["accounts_dir"], account_store.DB_FILE)
    conn = sqlite3.connect(db_file)
    rows = conn.execute("SELECT code_hash FROM pending_registrations").fetchall()
    conn.close()
    assert rows and all(code_vic not in r[0] and code_att not in r[0] for r in rows)

    # Victim verifies their own transaction -> account activates with victim's password.
    s_ok, b_ok = _post(
        f"{base}/api/verify-email",
        {"email": "victim@example.com", "tx_id": tx_vic, "code": code_vic},
        headers={"X-Real-IP": "198.51.100.20"},
    )
    assert s_ok == 200
    assert b_ok["token"]
    assert b_ok["email"] == "victim@example.com"
    assert b_ok["username"] == "victim@example.com"
    assert b_ok["email_verified"] is True
    assert b_ok["plan_tier"] == "beta_pilot"
    assert b_ok["ai_enabled"] is True
    assert b_ok["sync_enabled"] is True

    # Attacker's tx_att is now invalidated and cannot activate or overwrite anything.
    s_replay_att, _ = _post(
        f"{base}/api/verify-email",
        {"email": "victim@example.com", "tx_id": tx_att, "code": code_att},
        headers={"X-Real-IP": "198.51.100.10"},
    )
    assert s_replay_att == 400

    # Attacker's password MUST fail login; Victim's password succeeds (desktop v1.6.1 shape).
    s_bad_login, _ = _post(
        f"{base}/api/login",
        {"username": "victim@example.com", "password": "attacker-password-123"},
        headers={"X-Real-IP": "198.51.100.10"},
    )
    assert s_bad_login == 400

    s_good_login, b_good_login = _post(
        f"{base}/api/login",
        {"username": "victim@example.com", "password": "victim-secret-passphrase"},
        headers={"X-Real-IP": "198.51.100.20"},
    )
    assert s_good_login == 200
    assert int(b_good_login["user_id"]) == int(b_ok["user_id"])
    assert b_good_login["username"] == "victim@example.com"

    # Stored password uses modern scrypt prefix.
    conn = sqlite3.connect(db_file)
    pw_hash = conn.execute(
        "SELECT password_hash FROM users WHERE email = 'victim@example.com'"
    ).fetchone()[0]
    conn.close()
    assert pw_hash.startswith("scrypt$")


def test_f1_otp_attempts_expiry_single_use_and_resend_cooldown(tmp_path, monkeypatch):
    monkeypatch.setenv("OTP_HMAC_SECRET", "z" * 48)
    folder = str(tmp_path / "otp")
    t0 = 1_700_000_000.0
    tx = account_store.start_registration(
        "learner@example.com", "StrongPassphrase123", folder=folder, now=t0, age_confirmed_18_plus=True)
    assert tx["status"] == "pending"

    # Resend before 60s cooldown raises CooldownError.
    with pytest.raises(account_store.CooldownError) as exc_info:
        account_store.resend_registration_code(
            "learner@example.com", tx["tx_id"], folder=folder, now=t0 + 10
        )
    assert exc_info.value.retry_after == 50

    # After 60s cooldown, resend issues a fresh code and invalidates old code.
    old_code = tx["code"]
    resent = account_store.resend_registration_code(
        "learner@example.com", tx["tx_id"], folder=folder, now=t0 + 61
    )
    assert resent["status"] == "resent"
    new_code = resent["code"]
    if old_code != new_code:
        with pytest.raises(ValueError):
            account_store.verify_registration(
                "learner@example.com", tx["tx_id"], old_code, folder=folder, now=t0 + 62
            )

    # Expired code rejected.
    with pytest.raises(ValueError):
        account_store.verify_registration(
            "learner@example.com",
            tx["tx_id"],
            new_code,
            folder=folder,
            now=t0 + 61 + account_store.OTP_TTL_SECONDS + 1,
        )

    # Bounded attempt limit (max 5 failed attempts locks out even the right code).
    tx2 = account_store.start_registration(
        "locked@example.com", "StrongPassphrase123", folder=folder, now=t0, age_confirmed_18_plus=True)
    wrong = "000000" if tx2["code"] != "000000" else "999999"
    for _ in range(account_store.OTP_MAX_ATTEMPTS):
        with pytest.raises(ValueError):
            account_store.verify_registration(
                "locked@example.com", tx2["tx_id"], wrong, folder=folder, now=t0 + 5
            )
    with pytest.raises(ValueError):
        account_store.verify_registration(
            "locked@example.com", tx2["tx_id"], tx2["code"], folder=folder, now=t0 + 6
        )

    # Single-use replay rejected.
    token, user = account_store.verify_registration(
        "learner@example.com", tx["tx_id"], new_code, folder=folder, now=t0 + 65
    )
    assert token and user["email_verified"] is True
    with pytest.raises(ValueError):
        account_store.verify_registration(
            "learner@example.com", tx["tx_id"], new_code, folder=folder, now=t0 + 66
        )


def test_f1_concurrent_verification_race_and_legacy_username_collision(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("OTP_HMAC_SECRET", "m" * 48)
    folder = str(tmp_path / "race")

    # Legacy username colliding with an email address cannot be hijacked via registration.
    account_store.add_user("legacy@example.com", "oldpass", folder=folder)
    res = account_store.start_registration(
        "legacy@example.com", "NewStrongPass123", folder=folder, age_confirmed_18_plus=True)
    assert res["status"] == "exists"
    assert res["code"] == ""

    # Two concurrent verifications of two valid pending txs for the same new email:
    # exactly ONE must succeed.
    tx1 = account_store.start_registration(
        "race@example.com", "PasswordOne123", folder=folder, age_confirmed_18_plus=True)
    tx2 = account_store.start_registration(
        "race@example.com", "PasswordTwo123", folder=folder, age_confirmed_18_plus=True)
    barrier = threading.Barrier(2)
    results = []
    lock = threading.Lock()

    def _verify(tx_obj):
        barrier.wait()
        try:
            tok, usr = account_store.verify_registration(
                "race@example.com", tx_obj["tx_id"], tx_obj["code"], folder=folder
            )
            with lock:
                results.append(("ok", tok, usr["id"]))
        except ValueError as err:
            with lock:
                results.append(("err", str(err), None))

    t1 = threading.Thread(target=_verify, args=(tx1,))
    t2 = threading.Thread(target=_verify, args=(tx2,))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    oks = [r for r in results if r[0] == "ok"]
    errs = [r for r in results if r[0] == "err"]
    assert len(oks) == 1
    assert len(errs) == 1


def test_f1_fail_closed_without_otp_secret_or_email_provider(beta_server, monkeypatch):
    base = beta_server["base"]
    monkeypatch.delenv("OTP_HMAC_SECRET", raising=False)
    s, _ = _post(
        f"{base}/api/register",
        {"email": "nosecret@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "203.0.113.5"},
    )
    assert s == 503

    monkeypatch.setenv("OTP_HMAC_SECRET", "x" * 48)
    monkeypatch.setattr(
        account_server, "_EMAIL_SENDER_OVERRIDE", email_sender.DisabledEmailSender()
    )
    s2, _ = _post(
        f"{base}/api/register",
        {"email": "noemail@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "203.0.113.6"},
    )
    assert s2 == 503


def test_f1_logout_password_change_and_password_reset_revokes_sessions(beta_server):
    base = beta_server["base"]
    mailer = beta_server["mailer"]

    # Register & verify
    s, b = _post(
        f"{base}/api/register",
        {"email": "resetme@example.com", "password": "InitialPass1234", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.30"},
    )
    assert s == 200
    otp = _extract_otp(mailer.messages[-1])
    s, v = _post(
        f"{base}/api/verify-email",
        {"email": "resetme@example.com", "tx_id": b["tx_id"], "code": otp},
        headers={"X-Real-IP": "198.51.100.30"},
    )
    assert s == 200
    tok1 = v["token"]

    # Server-side logout revokes tok1
    s_out, _ = _post(f"{base}/api/logout", {}, token=tok1)
    assert s_out == 200
    s_sess, _ = _post(f"{base}/api/session", {}, token=tok1)
    assert s_sess == 401

    # Re-login, then change password -> old session revoked, new token works
    _, l1 = _post(
        f"{base}/api/login",
        {"username": "resetme@example.com", "password": "InitialPass1234"},
    )
    tok2 = l1["token"]
    s_chg, b_chg = _post(
        f"{base}/api/password",
        {
            "current_password": "InitialPass1234",
            "new_password": "ChangedPassphrase99",
        },
        token=tok2,
    )
    assert s_chg == 200
    tok3 = b_chg["token"]
    assert tok3 != tok2
    assert _post(f"{base}/api/session", {}, token=tok2)[0] == 401
    assert _post(f"{base}/api/session", {}, token=tok3)[0] == 200

    # Password reset via email OTP revokes tok3
    s_rr, _ = _post(
        f"{base}/api/password-reset/request",
        {"email": "resetme@example.com", "lang": "vi"},
        headers={"X-Real-IP": "198.51.100.30"},
    )
    assert s_rr == 200
    reset_otp = _extract_otp(mailer.messages[-1])
    assert mailer.messages[-1].purpose == "password_reset"

    s_rc, _ = _post(
        f"{base}/api/password-reset/confirm",
        {
            "email": "resetme@example.com",
            "code": reset_otp,
            "new_password": "RecoveredPassphrase77",
        },
        headers={"X-Real-IP": "198.51.100.30"},
    )
    assert s_rc == 200
    # Old session tok3 is revoked
    assert _post(f"{base}/api/session", {}, token=tok3)[0] == 401
    # Replay of used reset OTP fails
    assert (
        _post(
            f"{base}/api/password-reset/confirm",
            {
                "email": "resetme@example.com",
                "code": reset_otp,
                "new_password": "AnotherPassphrase88",
            },
            headers={"X-Real-IP": "198.51.100.30"},
        )[0]
        == 400
    )
    # New password works
    s_l2, _ = _post(
        f"{base}/api/login",
        {"username": "resetme@example.com", "password": "RecoveredPassphrase77"},
    )
    assert s_l2 == 200


# ============================================================================
# F2: All 5 AI routes quota, kill switch, trusted proxy IP, email capacity
# ============================================================================

def test_f2_shared_ai_quota_all_five_routes_and_kill_switch(beta_server, monkeypatch):
    base = beta_server["base"]
    account_store.add_user("aiuser", "AiUserPass123", folder=beta_server["accounts_dir"])
    token = account_store.login("aiuser", "AiUserPass123", folder=beta_server["accounts_dir"])

    # Stub all 5 AI route handlers so zero live OpenAI calls occur.
    monkeypatch.setattr(account_server, "_grade", lambda _p: {"ok": True, "route": "grade"})
    monkeypatch.setattr(account_server, "_reading", lambda _p: {"ok": True, "route": "reading"})
    monkeypatch.setattr(account_server, "_listening", lambda _p: {"ok": True, "route": "listening"})
    monkeypatch.setattr(account_server, "_enrich", lambda _p: {"ok": True, "route": "enrich"})
    monkeypatch.setattr(account_server, "_lemmatize", lambda _p: {"ok": True, "route": "lemmatize"})

    # Tight combined global cap = 5 across all 5 AI routes.
    guard = ai_quota.PersistentAIQuotaGuard(
        db_path=str(beta_server["tmp_path"] / "tight_ai.db"),
        max_combined_global_day=5,
        max_combined_concurrent=4,
    )
    monkeypatch.setattr(account_server, "_AI_QUOTA_GUARD", guard)

    routes = [
        "/api/grade",
        "/api/reading",
        "/api/listening",
        "/api/enrich",
        "/api/lemmatize",
    ]
    for route in routes:
        status, body = _post(f"{base}{route}", {"word": "huis"}, token=token)
        assert status == 200, f"{route} failed: {status} {body}"

    # 6th call across ANY route hits combined global daily cap (429) — survives restart too.
    guard_restarted = ai_quota.PersistentAIQuotaGuard(
        db_path=str(beta_server["tmp_path"] / "tight_ai.db"),
        max_combined_global_day=5,
        max_combined_concurrent=4,
    )
    monkeypatch.setattr(account_server, "_AI_QUOTA_GUARD", guard_restarted)
    s6, b6 = _post(f"{base}/api/grade", {"word": "huis"}, token=token)
    assert s6 == 429
    assert "error" in b6

    # Emergency AI shutdown immediately returns 503 on all 5 routes.
    monkeypatch.setenv("AI_EMERGENCY_DISABLE", "1")
    for route in routes:
        s_off, _ = _post(f"{base}{route}", {"word": "huis"}, token=token)
        assert s_off == 503

    # Disabled ai_enabled account permission returns 403 server-side.
    monkeypatch.delenv("AI_EMERGENCY_DISABLE", raising=False)
    account_store.set_account_permissions(
        "aiuser", ai_enabled=False, sync_enabled=False, folder=beta_server["accounts_dir"]
    )
    assert _post(f"{base}/api/grade", {"word": "huis"}, token=token)[0] == 403
    monkeypatch.setenv("STUDY_SYNC_ENABLED", "1")
    assert _post(f"{base}/api/sync/vocabulary/changes", {}, token=token)[0] == 403


def test_f2_trusted_proxy_ip_extraction_rejects_client_spoofing(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "127.0.0.1,::1")

    # Direct untrusted peer trying to spoof X-Real-IP / X-Forwarded-For -> ignored!
    ip = account_server._extract_client_ip(
        "203.0.113.77",
        {"X-Real-IP": "1.2.3.4", "X-Forwarded-For": "5.6.7.8"},
    )
    assert ip == "203.0.113.77"

    # Trusted loopback proxy (Caddy) with X-Real-IP -> trusted!
    ip_caddy = account_server._extract_client_ip(
        "127.0.0.1",
        {"X-Real-IP": "198.51.100.42", "X-Forwarded-For": "9.9.9.9, 198.51.100.42"},
    )
    assert ip_caddy == "198.51.100.42"

    # Trusted loopback proxy with X-Forwarded-For only -> picks rightmost non-trusted hop!
    ip_xff = account_server._extract_client_ip(
        "127.0.0.1",
        {"X-Forwarded-For": "spoofed.1.2.3, 198.51.100.88, 127.0.0.1"},
    )
    assert ip_xff == "198.51.100.88"


def test_f2_registration_burst_cannot_starve_password_recovery_email_capacity(
    beta_server, monkeypatch
):
    base = beta_server["base"]
    mailer = beta_server["mailer"]

    # Tight email cap: register=2/day, recovery=2/day (independent buckets!).
    monkeypatch.setattr(
        account_server,
        "_AUTH_ABUSE_GUARD",
        auth_limits.PersistentAuthAbuseGuard(
            db_path=str(beta_server["tmp_path"] / "segregated_email.db"),
            email_daily_limit_register=2,
            email_daily_limit_recovery=2,
        ),
    )

    # First create & verify a user (consumes 1 of 2 register emails).
    s, b = _post(
        f"{base}/api/register",
        {"email": "user1@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.1"},
    )
    assert s == 200
    otp = _extract_otp(mailer.messages[-1])
    assert (
        _post(
            f"{base}/api/verify-email",
            {"email": "user1@example.com", "tx_id": b["tx_id"], "code": otp},
            headers={"X-Real-IP": "198.51.100.1"},
        )[0]
        == 200
    )

    # Second registration consumes the 2nd (final) register email slot.
    assert (
        _post(
            f"{base}/api/register",
            {"email": "user2@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
            headers={"X-Real-IP": "198.51.100.2"},
        )[0]
        == 200
    )

    # Third registration is blocked with 429 (register email daily cap reached).
    assert (
        _post(
            f"{base}/api/register",
            {"email": "user3@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": True},
            headers={"X-Real-IP": "198.51.100.3"},
        )[0]
        == 429
    )

    # Password recovery STILL SUCCEEDS using its dedicated reserved bucket!
    s_rec, _ = _post(
        f"{base}/api/password-reset/request",
        {"email": "user1@example.com"},
        headers={"X-Real-IP": "198.51.100.1"},
    )
    assert s_rec == 200
    assert mailer.messages[-1].purpose == "password_reset"


# ============================================================================
# F4: Voluntary consent preference & GDPR data request recording
# ============================================================================

def test_f4_voluntary_consent_toggle_and_data_requests(beta_server):
    base = beta_server["base"]
    mailer = beta_server["mailer"]

    s, b = _post(
        f"{base}/api/register",
        {
            "email": "privacy@example.com",
            "password": "PrivacyPassphrase12",
            "research_opt_in": False, "age_confirmed_18_plus": True},
        headers={"X-Real-IP": "198.51.100.55"},
    )
    assert s == 200
    otp = _extract_otp(mailer.messages[-1])
    s, v = _post(
        f"{base}/api/verify-email",
        {"email": "privacy@example.com", "tx_id": b["tx_id"], "code": otp},
        headers={"X-Real-IP": "198.51.100.55"},
    )
    assert s == 200
    assert v["research_opt_in"] is False
    assert v["ai_enabled"] is True
    assert v["sync_enabled"] is True
    token = v["token"]

    # Opt in, then withdraw -> core features remain untouched.
    s_in, b_in = _post(
        f"{base}/api/preferences/consent", {"research_opt_in": True}, token=token
    )
    assert s_in == 200 and b_in["research_opt_in"] is True
    s_out, b_out = _post(
        f"{base}/api/preferences/consent", {"research_opt_in": False}, token=token
    )
    assert s_out == 200 and b_out["research_opt_in"] is False
    _, sess = _post(f"{base}/api/session", {}, token=token)
    assert sess["research_opt_in"] is False
    assert sess["ai_enabled"] is True
    assert sess["sync_enabled"] is True

    # Record GDPR access and deletion requests.
    s_acc, b_acc = _post(
        f"{base}/api/account/data-request", {"request_type": "access"}, token=token
    )
    assert s_acc == 200
    assert b_acc["request_type"] == "access"
    assert b_acc["contact"] == "privacy@langstudyguard.com"

    s_del, b_del = _post(
        f"{base}/api/account/data-request", {"request_type": "deletion"}, token=token
    )
    assert s_del == 200
    assert b_del["request_type"] == "deletion"

    # Invalid request type rejected.
    assert (
        _post(
            f"{base}/api/account/data-request", {"request_type": "invalid"}, token=token
        )[0]
        == 400
    )


def test_resend_sender_builds_verified_eu_sender_payload_without_network(monkeypatch):
    """Verify ResendEmailSender uses verified notify.langstudyguard.com sender and never leaks secrets."""
    captured = {}

    class _FakeResp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    def _fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["auth"] = req.get_header("Authorization")
        captured["payload"] = json.loads(req.data.decode("utf-8"))
        captured["timeout"] = timeout
        return _FakeResp()

    monkeypatch.setenv("EMAIL_PROVIDER", "resend")
    monkeypatch.setenv("RESEND_API_KEY", "synthetic_test_key_never_real")
    monkeypatch.delenv("EMAIL_FROM", raising=False)
    monkeypatch.delenv("EMAIL_REPLY_TO", raising=False)
    monkeypatch.setattr(email_sender.urllib.request, "urlopen", _fake_urlopen)

    sender = email_sender.build_sender_from_env()
    assert isinstance(sender, email_sender.ResendEmailSender)
    msg = email_sender.build_verification_email("learner@example.com", "123456", lang="en")
    sender.send(msg)

    assert captured["url"] == "https://api.resend.com/emails"
    assert captured["auth"] == "Bearer synthetic_test_key_never_real"
    assert captured["payload"]["from"] == "LangStudyGuard <noreply@notify.langstudyguard.com>"
    assert captured["payload"]["reply_to"] == "support@langstudyguard.com"
    assert captured["payload"]["to"] == ["learner@example.com"]

