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
