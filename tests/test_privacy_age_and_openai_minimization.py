"""Regression tests for APP_PUBLIC_BETA_FINAL_PRIVACY_AND_AGE_CLOSURE.

Covers:
1. Explicit server-side 18+ age declaration enforcement (HTTP + store + DB migration):
   - Missing, False, non-boolean, numeric, or string values fail closed (HTTP 400 / ValueError)
     without consuming rate-limit/email quotas or creating DB rows.
   - Unsolicited DOB / identity-document fields are rejected (data minimization).
   - Unattested pending_registrations rows cannot bypass 18+ check during verify_registration().
   - Valid age_confirmed_18_plus=True persists attestation + timestamp and upgrades existing
     pre-18+ v2 DBs cleanly without disrupting legacy PBKDF2 accounts or Desktop v1.6.1 login.
2. All 5 AI operations (/api/grade, /api/reading, /api/listening, /api/enrich, /api/lemmatize):
   - Personal account identifiers (user_id, username, email), passwords, OTPs, and Bearer tokens
     never leak into OpenAI chat completions payloads, even if extra fields are sent in JSON.
   - Explicit store=False sent on official OpenAI endpoints (gpt-6-luna and gpt-4o-mini).
   - store parameter omitted on custom third-party OPENAI_BASE_URL to preserve compatibility.
3. Optional learning analytics remain disabled and Cloud Sync is unaffected.

Offline/mocked only: zero live OpenAI/Resend/VPS calls, zero production DB touches.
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
import types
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
import config
import email_sender
import lemmatize_quota
from ai.openai_provider import OpenAIProvider
from ai.service import AIService, set_service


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
def privacy_server(tmp_path, monkeypatch):
    monkeypatch.setenv("OTP_HMAC_SECRET", "p" * 48)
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
    monkeypatch.setattr(
        account_server,
        "_AI_QUOTA_GUARD",
        ai_quota.PersistentAIQuotaGuard(
            db_path=str(tmp_path / "ai_quota.db"),
            max_combined_global_day=50,
            max_combined_concurrent=4,
        ),
    )
    monkeypatch.setattr(
        account_server,
        "_AUTH_ABUSE_GUARD",
        auth_limits.PersistentAuthAbuseGuard(
            db_path=str(tmp_path / "auth_limits.db"),
            email_daily_limit_register=20,
            email_daily_limit_recovery=10,
        ),
    )
    monkeypatch.setattr(
        account_server,
        "_LEMMATIZE_GUARD",
        lemmatize_quota.PersistentLemmatizeGuard(
            db_path=str(tmp_path / "lemmatize_quota.db"),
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
        }
    finally:
        httpd.shutdown()
        httpd.server_close()
        monkeypatch.setattr(account_store, "db_path", orig_db_path)


# ============================================================================
# 1. Explicit 18+ server-side registration enforcement & data minimization
# ============================================================================


def test_registration_enforces_strict_18_plus_and_rejects_dob_or_id_docs(privacy_server):
    base = privacy_server["base"]
    mailer = privacy_server["mailer"]
    accounts_dir = privacy_server["accounts_dir"]

    # Missing, False, non-boolean, numeric, or string values MUST fail closed (HTTP 400)
    bad_payloads = [
        {"email": "age1@example.com", "password": "ValidPassword123"},
        {"email": "age1@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": False},
        {"email": "age1@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": None},
        {"email": "age1@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": 1},
        {"email": "age1@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": "true"},
        {"email": "age1@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": 18},
        {"email": "age1@example.com", "password": "ValidPassword123", "age_confirmed_18_plus": "18+"},
    ]
    for payload in bad_payloads:
        st, body = _post(
            f"{base}/api/register",
            payload,
            headers={"X-Real-IP": "198.51.100.10"},
        )
        assert st == 400, f"Expected 400 for {payload}, got {st} {body}"
        assert "18" in body.get("error", "")

    # Unsolicited DOB or identity-document fields MUST be rejected even with age_confirmed_18_plus=True
    for pii_field, pii_val in (
        ("date_of_birth", "2000-01-01"),
        ("dob", "2000-01-01"),
        ("birth_date", "2000-01-01"),
        ("id_document", "AB123456"),
        ("passport", "P999999"),
    ):
        st, body = _post(
            f"{base}/api/register",
            {
                "email": "age1@example.com",
                "password": "ValidPassword123",
                "age_confirmed_18_plus": True,
                pii_field: pii_val,
            },
            headers={"X-Real-IP": "198.51.100.10"},
        )
        assert st == 400, f"Expected 400 for {pii_field}, got {st} {body}"
        assert "date of birth" in body.get("error", "").lower()

    # None of the invalid attempts sent emails or consumed rate limits for age1@example.com
    assert len(mailer.messages) == 0

    # Valid explicit boolean True succeeds cleanly
    st, reg = _post(
        f"{base}/api/register",
        {
            "email": "age1@example.com",
            "password": "ValidPassword123",
            "age_confirmed_18_plus": True,
        },
        headers={"X-Real-IP": "198.51.100.10"},
    )
    assert st == 200
    assert len(mailer.messages) == 1
    otp = _extract_otp(mailer.messages[-1])

    st, ver = _post(
        f"{base}/api/verify-email",
        {"email": "age1@example.com", "tx_id": reg["tx_id"], "code": otp},
        headers={"X-Real-IP": "198.51.100.10"},
    )
    assert st == 200
    assert ver["age_confirmed_18_plus"] is True
    assert bool(ver["age_confirmed_at"])

    # Session and login responses preserve Desktop v1.6.1 fields + expose 18+ attestation
    st_s, sess = _post(f"{base}/api/session", {}, token=ver["token"])
    assert st_s == 200
    assert sess["age_confirmed_18_plus"] is True
    assert sess["age_confirmed_at"] == ver["age_confirmed_at"]

    st_l, log = _post(
        f"{base}/api/login",
        {"username": "age1@example.com", "password": "ValidPassword123"},
    )
    assert st_l == 200
    assert int(log["user_id"]) == int(ver["user_id"])
    assert log["username"] == "age1@example.com"
    assert log["age_confirmed_18_plus"] is True

    # Verify DB schema stores ONLY boolean attestation + timestamp (no DOB/ID columns)
    conn = sqlite3.connect(str(accounts_dir / account_store.DB_FILE))
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    finally:
        conn.close()
    assert "age_confirmed_18_plus" in cols
    assert "age_confirmed_at" in cols
    assert cols.isdisjoint({"date_of_birth", "dob", "birth_date", "id_document", "passport"})


def test_store_layer_blocks_unattested_registration_and_migrates_pre_18_v2_db(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("OTP_HMAC_SECRET", "q" * 48)
    folder = str(tmp_path / "age_store")
    os.makedirs(folder, exist_ok=True)
    db_file = os.path.join(folder, account_store.DB_FILE)

    # Simulate an existing pre-18+ schema v2 DB with a legacy PBKDF2 user and an unattested pending row
    salt = "0123456789abcdef0123456789abcdef"
    legacy_hash = hashlib.pbkdf2_hmac(
        "sha256", b"legacy-pw-999", salt.encode("utf-8"), 200_000
    ).hex()
    conn = sqlite3.connect(db_file)
    conn.execute(
        """CREATE TABLE users (
            id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL, salt TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL,
            email TEXT NOT NULL DEFAULT '', email_verified INTEGER NOT NULL DEFAULT 0,
            plan_tier TEXT NOT NULL DEFAULT 'beta_pilot',
            ai_enabled INTEGER NOT NULL DEFAULT 1, sync_enabled INTEGER NOT NULL DEFAULT 1,
            research_opt_in INTEGER NOT NULL DEFAULT 0,
            research_opt_in_updated_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT ''
        )"""
    )
    conn.execute(
        "CREATE TABLE sessions (token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at INTEGER NOT NULL)"
    )
    conn.execute(
        """CREATE TABLE pending_registrations (
            tx_id TEXT PRIMARY KEY, email TEXT NOT NULL, password_hash TEXT NOT NULL,
            salt TEXT NOT NULL, research_opt_in INTEGER NOT NULL DEFAULT 0,
            code_hash TEXT NOT NULL, code_salt TEXT NOT NULL, expires_at INTEGER NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 5,
            resend_available_at INTEGER NOT NULL, consumed_at INTEGER, created_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        "INSERT INTO users (id, username, password_hash, salt, active, created_at) "
        "VALUES (7, 'legacy_pilot', ?, ?, 1, '2026-10-01 00:00:00')",
        (legacy_hash, salt),
    )
    code_salt = "fedcba9876543210fedcba9876543210"
    code_hash = account_store._hash_otp(
        "123456",
        purpose="register",
        email="legacy-pending@example.com",
        tx_id="tx-unattested",
        code_salt=code_salt,
        secret=b"q" * 48,
    )
    conn.execute(
        "INSERT INTO pending_registrations VALUES "
        "('tx-unattested', 'legacy-pending@example.com', 'scrypt$16384$8$1$aa$bb', 'aa', 0, ?, ?, ?, 0, 5, 0, NULL, '2026-12-21 00:00:00')",
        (code_hash, code_salt, int(time.time()) + 600),
    )
    conn.commit()
    conn.close()

    # 1. Direct store calls without explicit age_confirmed_18_plus=True fail closed
    with pytest.raises(ValueError, match="18"):
        account_store.start_registration("direct@example.com", "ValidPassword123", folder=folder)
    with pytest.raises(ValueError, match="18"):
        account_store.stage_registration(
            "direct@example.com", "ValidPassword123", age_confirmed_18_plus=False, folder=folder
        )

    # 2. Unattested pre-existing pending row (age_confirmed_18_plus=0) CANNOT activate on verify_registration
    with pytest.raises(ValueError, match="18"):
        account_store.verify_registration(
            "legacy-pending@example.com", "tx-unattested", "123456", folder=folder
        )

    # 3. Existing legacy PBKDF2 user still authenticates seamlessly with stable id=7
    tok = account_store.login("legacy_pilot", "legacy-pw-999", folder=folder)
    usr = account_store.user_for_token(tok, folder=folder)
    assert usr["id"] == 7 and usr["age_confirmed_18_plus"] is False


# ============================================================================
# 2. All 5 AI operations: zero PII leakage + store=False on official OpenAI
# ============================================================================


def test_all_five_ai_routes_send_store_false_and_zero_account_pii_to_openai(
    privacy_server, monkeypatch
):
    base = privacy_server["base"]
    mailer = privacy_server["mailer"]

    # Register & verify a user with distinct sensitive sentinel strings
    sentinel_email = "pii-sentinel-user@example.com"
    sentinel_password = "SuperSecretPasswordSentinel999!"
    st, reg = _post(
        f"{base}/api/register",
        {
            "email": sentinel_email,
            "password": sentinel_password,
            "age_confirmed_18_plus": True,
        },
        headers={"X-Real-IP": "198.51.100.80"},
    )
    assert st == 200
    sentinel_otp = _extract_otp(mailer.messages[-1])
    st, ver = _post(
        f"{base}/api/verify-email",
        {"email": sentinel_email, "tx_id": reg["tx_id"], "code": sentinel_otp},
        headers={"X-Real-IP": "198.51.100.80"},
    )
    assert st == 200
    sentinel_token = ver["token"]
    sentinel_uid = str(ver["user_id"])

    # Wire real OpenAIProvider with a recording stub OpenAI client
    recorded_calls: list[dict] = []

    def _fake_create(**kwargs):
        recorded_calls.append(dict(kwargs))
        user_msg = kwargs["messages"][1]["content"]
        if "Câu của học viên:" in user_msg:
            content = json.dumps(
                {
                    "is_correct_usage": True,
                    "score": 0.9,
                    "feedback_vi": "Good sentence.",
                    "corrected_sentence": "Ik koop een fiets.",
                    "suggested_sentence": "Ik heb een nieuwe fiets.",
                }
            )
        elif "Danh sách" in user_msg:
            content = json.dumps(
                {
                    "title": "De fiets",
                    "level": "A2",
                    "passage": "Ik heb een fiets.\n\nIk ga naar huis.",
                    "translation_vi": "I have a bike. I go home.",
                    "glossary": [{"word": "fiets", "vi": "bike"}],
                    "question_groups": [
                        {
                            "type": "multiple_choice_single",
                            "instructions": "Choose A-D",
                            "questions": [
                                {
                                    "number": 1,
                                    "prompt": "Wat heb ik?",
                                    "options": [
                                        {"key": "A", "text": "een fiets"},
                                        {"key": "B", "text": "een auto"},
                                        {"key": "C", "text": "een trein"},
                                        {"key": "D", "text": "een boot"},
                                    ],
                                    "answer": "A",
                                    "explanation_vi": "Text says fiets.",
                                }
                            ],
                        }
                    ],
                }
            )
        elif '"targets"' in user_msg:
            content = json.dumps(
                {
                    "text": "Ik fiets vandaag naar het werk.",
                    "question": "Waar gaat de spreker heen?",
                    "answer": "naar het werk",
                    "alternatives": ["het werk"],
                    "meaning": "I cycle to work today.",
                }
            )
        elif "part_of_speech=" in user_msg:
            content = json.dumps(
                {
                    "part_of_speech": "noun",
                    "forms": {"plural": "fietsen"},
                    "examples": [{"text": "De fiets is nieuw.", "meaning": "The bike is new."}],
                }
            )
        else:
            content = json.dumps(
                {
                    "lemma": "de fiets",
                    "meaning": "bicycle",
                    "part_of_speech": "noun",
                    "note": "plural of fiets",
                }
            )
        msg = types.SimpleNamespace(content=content, refusal=None)
        choice = types.SimpleNamespace(message=msg, finish_reason="stop")
        usage = types.SimpleNamespace(
            prompt_tokens=100,
            completion_tokens=40,
            total_tokens=140,
            completion_tokens_details=types.SimpleNamespace(reasoning_tokens=0),
        )
        return types.SimpleNamespace(choices=[choice], model="gpt-6-luna", usage=usage)

    provider = OpenAIProvider(api_key="sk-test-synthetic-000000000000", model="gpt-6-luna")
    provider._client = types.SimpleNamespace(
        chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=_fake_create))
    )
    monkeypatch.setattr(config, "OPENAI_BASE_URL", None)
    monkeypatch.setattr(config, "OPENAI_MODEL", "gpt-6-luna")
    monkeypatch.setattr(config, "OPENAI_REASONING_EFFORT", "")
    set_service(AIService(provider=provider))
    try:
        # Send poisoned extra PII fields on ALL 5 AI endpoints to confirm server strips everything
        poison = {
            "email": sentinel_email,
            "username": sentinel_email,
            "user_id": sentinel_uid,
            "password": sentinel_password,
            "otp": sentinel_otp,
        }
        requests_by_route = [
            (
                "/api/grade",
                {
                    "word": "fiets",
                    "sentence": "Ik koop een fiets.",
                    "meaning": "bicycle",
                    "language": "nl",
                    "native": "en",
                    "level": "A2",
                    **poison,
                },
            ),
            (
                "/api/reading",
                {
                    "words": [{"word": "fiets", "vi": "bicycle"}],
                    "language": "nl",
                    "native": "en",
                    "level": "A2",
                    "passage_words": 80,
                    **poison,
                },
            ),
            (
                "/api/listening",
                {
                    "words": [{"word": "fiets", "meaning": "bicycle"}],
                    "language": "nl",
                    "native": "en",
                    "level": "A2",
                    **poison,
                },
            ),
            (
                "/api/enrich",
                {
                    "word": "fiets",
                    "meaning": "bicycle",
                    "language": "nl",
                    "native": "en",
                    **poison,
                },
            ),
            (
                "/api/lemmatize",
                {
                    "word": "fietsen",
                    "sentence": "Ik zie twee fietsen.",
                    "language": "nl",
                    "native": "en",
                    **poison,
                },
            ),
        ]

        for route, payload in requests_by_route:
            st, body = _post(f"{base}{route}", payload, token=sentinel_token)
            assert st == 200, f"{route} failed: {st} {body}"

        assert len(recorded_calls) == 5
        forbidden_substrings = (
            sentinel_email,
            sentinel_password,
            sentinel_token,
            sentinel_otp,
            "sk-test-synthetic",
        )
        for idx, call in enumerate(recorded_calls):
            assert call.get("store") is False, f"Call {idx} missing store=False: {call}"
            assert "user" not in call, f"Call {idx} must not send OpenAI user identifier"
            assert "metadata" not in call, f"Call {idx} must not send metadata"
            assert call.get("model") == "gpt-6-luna"
            assert call.get("reasoning_effort") == "none"
            assert "temperature" not in call
            serialized = json.dumps(call, ensure_ascii=False)
            for secret in forbidden_substrings:
                assert secret not in serialized, f"Leaked {secret!r} in OpenAI call {idx}"
    finally:
        set_service(None)


def test_openai_store_false_on_official_endpoints_and_omitted_on_custom_third_party_base_url():
    # Official OpenAI endpoints (default None and api.openai.com) explicitly pass store=False
    p_luna = OpenAIProvider(model="gpt-6-luna", base_url=None)
    kw_luna = p_luna._build_chat_kwargs("sys", "usr", max_tokens=160)
    assert kw_luna["store"] is False
    assert kw_luna["reasoning_effort"] == "none"
    assert kw_luna["max_completion_tokens"] == 160
    assert "temperature" not in kw_luna

    p_legacy = OpenAIProvider(model="gpt-4o-mini", base_url="https://api.openai.com/v1")
    kw_legacy = p_legacy._build_chat_kwargs("sys", "usr", temperature=0.2, max_tokens=160)
    assert kw_legacy["store"] is False
    assert kw_legacy["temperature"] == 0.2

    # Custom third-party OpenAI-compatible proxy omits store to avoid unknown-parameter errors
    p_custom = OpenAIProvider(model="llama3", base_url="http://127.0.0.1:11434/v1")
    kw_custom = p_custom._build_chat_kwargs("sys", "usr", temperature=0.2, max_tokens=160)
    assert "store" not in kw_custom
    assert kw_custom["max_tokens"] == 160


# ============================================================================
# 3. Optional analytics disabled & Cloud Sync unaffected
# ============================================================================


def test_optional_analytics_disabled_and_cloud_sync_unaffected(privacy_server, monkeypatch):
    base = privacy_server["base"]
    mailer = privacy_server["mailer"]
    monkeypatch.setenv("STUDY_SYNC_ENABLED", "1")
    monkeypatch.setenv("STUDY_SYNC_DIR", str(privacy_server["tmp_path"]))

    st, reg = _post(
        f"{base}/api/register",
        {
            "email": "sync-analytics@example.com",
            "password": "ValidPassword123",
            "age_confirmed_18_plus": True,
            "research_opt_in": False,
        },
        headers={"X-Real-IP": "198.51.100.90"},
    )
    assert st == 200
    st, ver = _post(
        f"{base}/api/verify-email",
        {
            "email": "sync-analytics@example.com",
            "tx_id": reg["tx_id"],
            "code": _extract_otp(mailer.messages[-1]),
        },
        headers={"X-Real-IP": "198.51.100.90"},
    )
    assert st == 200
    token = ver["token"]

    # No analytics ingestion endpoints exist (must return 404)
    for route in ("/api/analytics", "/api/telemetry", "/api/stats", "/api/learning-stats"):
        st_a, _ = _post(f"{base}{route}", {"event": "test"}, token=token)
        assert st_a == 404

    # Cloud Sync works identically with research_opt_in=False and research_opt_in=True
    put_payload = {
        "language_code": "nl",
        "vocab_id": "11111111-2222-4333-8444-555555555555",
        "expected_revision": 0,
        "operation_id": "op-privacy-sync-1",
        "payload": {
            "id": "11111111-2222-4333-8444-555555555555",
            "word": "de fiets",
            "meaning": "bicycle",
        },
    }
    st_put, body_put = _post(f"{base}/api/sync/vocabulary/put", put_payload, token=token)
    assert st_put == 200 and int(body_put["revision"]) == 1

    st_opt, _ = _post(f"{base}/api/preferences/consent", {"research_opt_in": True}, token=token)
    assert st_opt == 200

    st_chg, body_chg = _post(
        f"{base}/api/sync/vocabulary/changes", {"after_cursor": 0, "limit": 50}, token=token
    )
    assert st_chg == 200
    assert len(body_chg["changes"]) == 1
    assert body_chg["changes"][0]["vocab_id"] == "11111111-2222-4333-8444-555555555555"

    # Desktop v1.6.1 session_still_valid() remains 100% compatible
    monkeypatch.setenv("LG_APP_ENVIRONMENT", "development")
    monkeypatch.setattr(config, "ACCOUNT_SERVER_URL", base)
    monkeypatch.setattr(config, "SETTINGS_FILE", str(privacy_server["tmp_path"] / "settings.json"))
    monkeypatch.setattr(config, "account_token", lambda: token)
    assert account_client.session_still_valid() is True


# ============================================================================
# F1: Account identity non-reuse, full GDPR erasure, and backup non-resurrection
# ============================================================================


def test_f1_account_id_never_reused_full_erasure_and_cross_account_isolation(
    privacy_server, monkeypatch
):
    import shutil
    import sync_store

    base = privacy_server["base"]
    mailer = privacy_server["mailer"]
    accounts_dir = privacy_server["accounts_dir"]
    tmp_path = privacy_server["tmp_path"]
    monkeypatch.setenv("STUDY_SYNC_ENABLED", "1")
    monkeypatch.setenv("STUDY_SYNC_DIR", str(tmp_path))

    # --- Scenario 1: Raw SQL deletion of highest user_id NEVER allows ID reuse or cross-account leakage ---
    st, reg_a = _post(
        f"{base}/api/register",
        {
            "email": "user-a@example.com",
            "password": "ValidPassword123",
            "age_confirmed_18_plus": True,
        },
        headers={"X-Real-IP": "198.51.100.101"},
    )
    assert st == 200
    st, ver_a = _post(
        f"{base}/api/verify-email",
        {
            "email": "user-a@example.com",
            "tx_id": reg_a["tx_id"],
            "code": _extract_otp(mailer.messages[-1]),
        },
        headers={"X-Real-IP": "198.51.100.101"},
    )
    assert st == 200
    uid_a = int(ver_a["user_id"])
    tok_a = ver_a["token"]

    # User A stores synced vocabulary + preferences in study_sync.db
    st_put, _ = _post(
        f"{base}/api/sync/vocabulary/put",
        {
            "language_code": "nl",
            "vocab_id": "aaaaaaaa-1111-4111-8111-aaaaaaaaaaaa",
            "expected_revision": 0,
            "operation_id": "op-user-a-1",
            "payload": {
                "id": "aaaaaaaa-1111-4111-8111-aaaaaaaaaaaa",
                "word": "het geheim",
                "meaning": "user A private word",
            },
        },
        token=tok_a,
    )
    assert st_put == 200
    st_pref, _ = _post(
        f"{base}/api/sync/preferences/put",
        {"expected_revision": 0, "values": {"native": "vi"}},
        token=tok_a,
    )
    assert st_pref == 200

    # Simulate an incomplete raw SQL DELETE FROM users (leaving residual study_sync.db rows for uid_a)
    conn = sqlite3.connect(str(accounts_dir / account_store.DB_FILE))
    try:
        conn.execute("DELETE FROM users WHERE id = ?", (uid_a,))
        conn.commit()
    finally:
        conn.close()

    # Next registrant (User B) MUST get a strictly higher user_id (> uid_a) and see ZERO of User A's sync data!
    st, reg_b = _post(
        f"{base}/api/register",
        {
            "email": "user-b@example.com",
            "password": "ValidPassword456",
            "age_confirmed_18_plus": True,
        },
        headers={"X-Real-IP": "198.51.100.102"},
    )
    assert st == 200
    st, ver_b = _post(
        f"{base}/api/verify-email",
        {
            "email": "user-b@example.com",
            "tx_id": reg_b["tx_id"],
            "code": _extract_otp(mailer.messages[-1]),
        },
        headers={"X-Real-IP": "198.51.100.102"},
    )
    assert st == 200
    uid_b = int(ver_b["user_id"])
    tok_b = ver_b["token"]
    assert uid_b > uid_a, f"Deleted highest user_id {uid_a} was reused as {uid_b}!"

    st_chg_b, chg_b = _post(
        f"{base}/api/sync/vocabulary/changes", {"after_cursor": 0, "limit": 50}, token=tok_b
    )
    assert st_chg_b == 200 and chg_b["changes"] == []
    st_pref_b, pref_b = _post(f"{base}/api/sync/preferences/get", {}, token=tok_b)
    assert st_pref_b == 200 and pref_b["values"] == {}

    # --- Scenario 2: Full erase_account_records() across all DBs + backup non-resurrection ---
    st, reg_c = _post(
        f"{base}/api/register",
        {
            "email": "user-c@example.com",
            "password": "ValidPassword789",
            "age_confirmed_18_plus": True,
        },
        headers={"X-Real-IP": "198.51.100.103"},
    )
    assert st == 200
    st, ver_c = _post(
        f"{base}/api/verify-email",
        {
            "email": "user-c@example.com",
            "tx_id": reg_c["tx_id"],
            "code": _extract_otp(mailer.messages[-1]),
        },
        headers={"X-Real-IP": "198.51.100.103"},
    )
    assert st == 200
    uid_c = int(ver_c["user_id"])
    tok_c = ver_c["token"]
    assert uid_c > uid_b

    # Populate User C records across accounts.db, study_sync.db, ai_quota.db, lemmatize_quota.db, auth_limits.db
    assert _post(f"{base}/api/account/data-request", {"request_type": "deletion"}, token=tok_c)[0] == 200
    assert _post(
        f"{base}/api/password-reset/request",
        {"email": "user-c@example.com"},
        headers={"X-Real-IP": "198.51.100.103"},
    )[0] == 200
    assert _post(
        f"{base}/api/sync/vocabulary/put",
        {
            "language_code": "nl",
            "vocab_id": "cccccccc-3333-4333-8333-cccccccccccc",
            "expected_revision": 0,
            "operation_id": "op-user-c-1",
            "payload": {
                "id": "cccccccc-3333-4333-8333-cccccccccccc",
                "word": "de boom",
                "meaning": "tree",
            },
        },
        token=tok_c,
    )[0] == 200
    assert _post(
        f"{base}/api/sync/preferences/put",
        {"expected_revision": 0, "values": {"native": "en"}},
        token=tok_c,
    )[0] == 200
    monkeypatch.setattr(account_server, "_grade", lambda _p: {"ok": True})
    monkeypatch.setattr(account_server, "_lemmatize", lambda _p: {"lemma": "boom", "meaning": "tree", "part_of_speech": "noun", "note": ""})
    assert _post(f"{base}/api/grade", {"word": "boom", "sentence": "Een boom."}, token=tok_c)[0] == 200
    assert _post(
        f"{base}/api/lemmatize",
        {"word": "bomen", "sentence": "Twee bomen.", "language": "nl", "native": "en"},
        token=tok_c,
    )[0] == 200

    sync_db = tmp_path / "study_sync.db"
    ai_db = tmp_path / "ai_quota.db"
    lem_db = tmp_path / "lemmatize_quota.db"
    auth_db = tmp_path / "auth_limits.db"

    # Snapshot DBs BEFORE erasure (simulating an older rolling backup)
    pre_erasure_dir = tmp_path / "pre_erasure_backup"
    pre_erasure_dir.mkdir()
    shutil.copyfile(accounts_dir / account_store.DB_FILE, pre_erasure_dir / account_store.DB_FILE)
    shutil.copyfile(sync_db, pre_erasure_dir / "study_sync.db")

    summary = account_store.erase_account_records(
        uid_c,
        folder=str(accounts_dir),
        sync_db_path=str(sync_db),
        ai_quota_db_path=str(ai_db),
        lemmatize_quota_db_path=str(lem_db),
        auth_limits_db_path=str(auth_db),
    )
    assert summary["users"] == 1
    assert summary["sessions"] >= 1
    assert summary["password_reset_codes"] >= 1
    assert summary["data_requests"] >= 1
    assert summary["study_sync_rows"] >= 3
    assert summary["ai_quota_rows"] >= 1
    assert summary["lemmatize_quota_rows"] >= 1
    assert summary["auth_limits_rows"] >= 1
    assert uid_c in account_store.list_erased_user_ids(folder=str(accounts_dir))
    assert _post(f"{base}/api/session", {}, token=tok_c)[0] == 401

    # Confirm zero residual rows for uid_c across all databases
    for db_path, queries in (
        (
            accounts_dir / account_store.DB_FILE,
            (
                ("SELECT COUNT(*) FROM users WHERE id = ?", (uid_c,)),
                ("SELECT COUNT(*) FROM sessions WHERE user_id = ?", (uid_c,)),
                ("SELECT COUNT(*) FROM password_reset_codes WHERE user_id = ?", (uid_c,)),
                ("SELECT COUNT(*) FROM data_requests WHERE user_id = ?", (uid_c,)),
            ),
        ),
        (
            sync_db,
            (
                ("SELECT COUNT(*) FROM vocabulary_entities WHERE user_id = ?", (uid_c,)),
                ("SELECT COUNT(*) FROM vocabulary_changes WHERE user_id = ?", (uid_c,)),
                ("SELECT COUNT(*) FROM sync_meta WHERE key = ?", (f"user_preferences_v1:{uid_c}",)),
            ),
        ),
        (
            ai_db,
            (
                ("SELECT COUNT(*) FROM ai_window_hits WHERE user_id = ?", (uid_c,)),
                ("SELECT COUNT(*) FROM ai_daily_user_usage WHERE user_id = ?", (uid_c,)),
            ),
        ),
        (
            lem_db,
            (
                ("SELECT COUNT(*) FROM window_hits WHERE user_id = ?", (uid_c,)),
                ("SELECT COUNT(*) FROM daily_user_usage WHERE user_id = ?", (uid_c,)),
            ),
        ),
    ):
        c = sqlite3.connect(str(db_path))
        try:
            for sql, params in queries:
                assert c.execute(sql, params).fetchone()[0] == 0, f"Residual row in {db_path}: {sql}"
        finally:
            c.close()

    # Next registrant (User D) receives strictly higher ID > uid_c (NEVER uid_c!)
    st, reg_d = _post(
        f"{base}/api/register",
        {
            "email": "user-d@example.com",
            "password": "ValidPassword000",
            "age_confirmed_18_plus": True,
        },
        headers={"X-Real-IP": "198.51.100.104"},
    )
    assert st == 200
    st, ver_d = _post(
        f"{base}/api/verify-email",
        {
            "email": "user-d@example.com",
            "tx_id": reg_d["tx_id"],
            "code": _extract_otp(mailer.messages[-1]),
        },
        headers={"X-Real-IP": "198.51.100.104"},
    )
    assert st == 200
    assert int(ver_d["user_id"]) > uid_c

    # Backup recovery non-resurrection check: re-applying saved erasure ledger to restored backup
    # removes User C cleanly while preserving surviving User B!
    erased_ledger = account_store.list_erased_user_ids(folder=str(accounts_dir))
    restored_dir = tmp_path / "disaster_restored"
    restored_dir.mkdir()
    shutil.copyfile(pre_erasure_dir / account_store.DB_FILE, restored_dir / account_store.DB_FILE)
    restored_sync = restored_dir / "study_sync.db"
    shutil.copyfile(pre_erasure_dir / "study_sync.db", restored_sync)
    for erased_uid in erased_ledger:
        account_store.erase_account_records(
            erased_uid, folder=str(restored_dir), sync_db_path=str(restored_sync)
        )
    # User C is NOT resurrected; User B survives!
    rc = sqlite3.connect(str(restored_dir / account_store.DB_FILE))
    try:
        assert rc.execute("SELECT COUNT(*) FROM users WHERE id = ?", (uid_c,)).fetchone()[0] == 0
        assert rc.execute("SELECT COUNT(*) FROM users WHERE id = ?", (uid_b,)).fetchone()[0] == 1
    finally:
        rc.close()
    sc = sync_store.connect(str(restored_sync))
    try:
        assert sc.execute("SELECT COUNT(*) FROM vocabulary_entities WHERE user_id = ?", (uid_c,)).fetchone()[0] == 0
    finally:
        sc.close()


# ============================================================================
# F2: Beta-to-Beta upgrade and compatible rollback on already-activated PR #50 fixture
# ============================================================================


def test_f2_beta_to_beta_upgrade_and_compatible_rollback_from_deployed_pr50(tmp_path):
    import shutil
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    deploy_script = root / "deploy" / "hetzner" / "deploy_lemmatize_update.sh"
    app_src = root / "app"
    bash = (
        r"C:\Program Files\Git\bin\bash.exe"
        if Path(r"C:\Program Files\Git\bin\bash.exe").is_file()
        else (shutil.which("bash") or "")
    )
    if not bash:
        pytest.skip("bash executable not available")

    def _to_posix(p: Path) -> str:
        s = str(p.resolve())
        if len(s) >= 2 and s[1] == ":":
            return f"/{s[0].lower()}{s[2:].replace(chr(92), '/')}"
        return s.replace("\\", "/")

    # Build a synthetic already-activated production VPS matching deployed PR #50 (1bab9a279188)
    pr50_ref = "1bab9a279188065e33fb214b66cf3f9296d47e64"
    app_live = tmp_path / "app_live"
    app_live.mkdir(parents=True, exist_ok=True)
    for rel in (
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
        "sync_store.py",
        "listening.py",
        "listening_content.py",
        "reading_schema.py",
        "text_utils.py",
        "vocab_identity.py",
        "vocabulary_model.py",
        "ai/__init__.py",
        "ai/base.py",
        "ai/service.py",
        "ai/openai_provider.py",
    ):
        res_blob = subprocess.run(
            ["git", "-C", str(root), "show", f"{pr50_ref}:app/{rel}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        dst = app_live / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if res_blob.returncode == 0 and res_blob.stdout:
            dst.write_text(res_blob.stdout, encoding="utf-8", newline="\n")
        else:
            shutil.copyfile(app_src / rel, dst)

    # Seed already-activated production state: verified scrypt + legacy PBKDF2 accounts,
    # existing .env (gpt-6-luna, PUBLIC_REGISTRATION_ENABLED=0, Resend & OTP secrets),
    # existing website Caddyfile, existing study_sync.db, and existing durable activation marker.
    accounts_db = app_live / "accounts.db"
    conn = sqlite3.connect(str(accounts_db))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """CREATE TABLE users (
            id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL, salt TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL,
            email TEXT NOT NULL DEFAULT '', email_verified INTEGER NOT NULL DEFAULT 0,
            plan_tier TEXT NOT NULL DEFAULT 'beta_pilot',
            ai_enabled INTEGER NOT NULL DEFAULT 1, sync_enabled INTEGER NOT NULL DEFAULT 1,
            research_opt_in INTEGER NOT NULL DEFAULT 0,
            research_opt_in_updated_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT ''
        )"""
    )
    conn.execute("CREATE TABLE sessions (token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at INTEGER NOT NULL)")
    conn.execute("CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.execute("INSERT INTO schema_meta VALUES ('schema_version', '2')")
    conn.execute(
        "INSERT INTO users VALUES (42, 'pilot_legacy', 'deadbeef', '0123456789abcdef', 1, '2026-11-01 00:00:00', '', 0, 'beta_pilot', 1, 1, 0, '', '')"
    )
    conn.execute(
        "INSERT INTO users VALUES (43, 'beta@example.com', 'scrypt$16384$8$1$aa$bb', 'aa', 1, '2026-12-21 17:00:00', 'beta@example.com', 1, 'beta_pilot', 1, 1, 0, '', '2026-12-21 17:00:00')"
    )
    conn.commit()
    conn.close()

    sync_db = app_live / "study_sync.db"
    sync_db.write_bytes(b"EXISTING_LIVE_STUDY_SYNC_DATA_PRESERVED")

    env_text = (
        "OPENAI_API_KEY=sk-existing-prod-secret-never-touch\n"
        "OPENAI_MODEL=gpt-6-luna\n"
        "STUDY_SYNC_ENABLED=1\n"
        "PUBLIC_REGISTRATION_ENABLED=0\n"
        "OTP_HMAC_SECRET=0123456789abcdef0123456789abcdef0123456789abcdef\n"
        "EMAIL_PROVIDER=resend\n"
        "RESEND_API_KEY=re_existing_secret_never_touch\n"
    )
    env_file = app_live / ".env"
    env_file.write_text(env_text, encoding="utf-8")

    caddy = tmp_path / "Caddyfile"
    caddy_bytes = b"langstudyguard.com {\n\treverse_proxy /api/* 127.0.0.1:8765 {\n\t\theader_up X-Real-IP {remote_host}\n\t}\n}\n"
    caddy.write_bytes(caddy_bytes)

    admin_dir = tmp_path / "admin"
    admin_dir.mkdir(parents=True, exist_ok=True)
    marker = admin_dir / "public-beta-activated.marker"
    marker_text = "activated_at=2026-12-21T16:40:00Z\nreason=private-live-smoke\nschema_version=2\n"
    marker.write_text(marker_text, encoding="utf-8")

    env = os.environ.copy()
    env["TEST_PYTHON"] = _to_posix(Path(sys.executable))

    # 1. Execute Beta-to-Beta upgrade (--public-beta, no --set-model since prod already runs gpt-6-luna)
    r_up = subprocess.run(
        [
            bash,
            _to_posix(deploy_script),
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
    assert r_up.returncode == 0, r_up.stdout + "\nSTDERR:\n" + r_up.stderr
    assert "POST_DEPLOY_OK: mode=public-beta skip_caddy=1" in r_up.stdout
    assert "ARCHIVED_ACCOUNTS_DB accounts-pre-migration.db" in r_up.stdout
    # Existing secrets, Caddyfile, activation marker, and study_sync.db preserved byte-for-byte
    assert env_file.read_text(encoding="utf-8") == env_text
    assert caddy.read_bytes() == caddy_bytes
    assert marker.read_text(encoding="utf-8") == marker_text
    assert sync_db.read_bytes() == b"EXISTING_LIVE_STUDY_SYNC_DATA_PRESERVED"
    assert "age_confirmed_18_plus" in (app_live / "account_store.py").read_text(encoding="utf-8")
    assert '"store"] = False' in (app_live / "ai" / "openai_provider.py").read_text(encoding="utf-8")

    # Simulate a new post-upgrade verified user (id=44) written to live accounts.db
    conn = sqlite3.connect(str(accounts_db))
    try:
        conn.execute(
            "INSERT INTO users VALUES (44, 'new-after-up@example.com', 'scrypt$16384$8$1$cc$dd', 'cc', 1, '2026-12-21 19:00:00', 'new-after-up@example.com', 1, 'beta_pilot', 1, 1, 0, '', '2026-12-21 19:00:00')"
        )
        conn.commit()
    finally:
        conn.close()

    # 2. Compatible Beta-to-Beta rollback back to PR #50 (1bab9a27) SUCCEEDS while preserving
    #    user 44, live accounts.db (NEVER restores accounts-pre-migration.db!), study_sync.db,
    #    ai_quota.py, auth_limits.py, .env, Caddyfile, and durable activation marker!
    bdir = list((tmp_path / "backups").iterdir())[0]
    assert "accounts-pre-migration.db" not in (bdir / "manifest.txt").read_text(encoding="utf-8")

    r_rb = subprocess.run(
        [
            bash,
            _to_posix(deploy_script),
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
    assert r_rb.returncode == 0, r_rb.stdout + "\nSTDERR:\n" + r_rb.stderr
    assert "ROLLBACK_COMPLETE" in r_rb.stdout
    assert (app_live / "ai_quota.py").is_file()
    assert (app_live / "auth_limits.py").is_file()
    assert env_file.read_text(encoding="utf-8") == env_text
    assert caddy.read_bytes() == caddy_bytes
    assert marker.read_text(encoding="utf-8") == marker_text
    assert sync_db.read_bytes() == b"EXISTING_LIVE_STUDY_SYNC_DATA_PRESERVED"

    conn = sqlite3.connect(str(accounts_db))
    try:
        live_ids = [r[0] for r in conn.execute("SELECT id FROM users ORDER BY id").fetchall()]
    finally:
        conn.close()
    assert live_ids == [42, 43, 44], f"Ordinary rollback discarded post-upgrade user! Got {live_ids}"
