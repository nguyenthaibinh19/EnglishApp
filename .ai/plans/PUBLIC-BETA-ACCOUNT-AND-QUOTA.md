# Free Public Beta — Account Registration, AI Quotas, HTTP API Contract & Rollback Readiness

> Canonical `.ai/` specification and Website Agent API contract for PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50) (`feature/web-account-registration-permissions`, base canonical `main` `6a16d6e799932bedb4718c48fdd1553badf151da`, hardened implementation `7a6103353d6895e85d2689ce193f014294446779`).
> Full background design notes also live in [docs/PUBLIC-BETA-ACCOUNT-AND-QUOTA.md](../../docs/PUBLIC-BETA-ACCOUNT-AND-QUOTA.md).
> Operational deployment & live verification runbook: [PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md](../procedures/PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md).

## 1. Status & Ownership

- **Status:** `DEVELOPER-TESTED / PENDING TECH LEAD REVIEW` (`APP_PUBLIC_BETA_BACKEND_DEPLOY_READINESS_READY_FOR_REVIEW`). **NOT merged, NOT deployed to production VPS.**
- **Ownership:** EnglishApp owns backend (`app/account_server.py`, `app/account_store.py`, `app/ai_quota.py`, `app/auth_limits.py`, `app/email_sender.py`, `app/sync_http.py`, `deploy/hetzner/*`) and Desktop `v1.6.1` compatibility. `langstudyguard-web` consumes the exact HTTP API contract in Section 3 below.
- **Desktop `v1.6.1` rebuild required?** **NO.** Verified against actual `app/account_client.py` (`v1.6.1`):
  - `POST /api/login` returns `{"token", "user_id", "username", ...}` (preserving `user_id` + `username` + `token`).
  - `POST /api/session` returns `{"user_id", "username", ...}` and `401` on revoked sessions.
  - `account_client.session_still_valid()` probes `POST /api/grade` with an empty payload `{}` + token; `account_server.py` (`7a6103353d6895`) rejects empty `word`+`sentence` probes with HTTP `400` **before** acquiring `_AI_QUOTA_GUARD`, so Desktop `v1.6.1` session checks consume **0 AI quota** while still returning HTTP `401` (`SessionExpired`) on logout or password reset.
  - Email-registered users log into Desktop `v1.6.1` using their email in the existing `username` field (`account_store.login` matches `LOWER(username)` or verified `LOWER(email)`).

## 2. Hardened Takeover Findings & Controls (vs baseline `d63740ce`)

1. **Desktop `v1.6.1` AI-quota leak closed server-side:** Empty `POST /api/grade` session probes return `400` before `_AI_QUOTA_GUARD.try_acquire(...)` (zero quota consumed; `401` preserved for invalid/revoked tokens).
2. **Non-destructive signup pause (`PUBLIC_REGISTRATION_ENABLED`):** Default `1`. Setting `PUBLIC_REGISTRATION_ENABLED=0` pauses `/api/register` and `/api/resend-verification` (`503`) while keeping `/api/login`, `/api/session`, `/api/password-reset/*`, Cloud Sync, AI, and both legacy PBKDF2 and new `scrypt` users 100% operational without rolling back code.
3. **Auth abuse limits on authenticated sensitive routes:** Added `change_pw_uid` (`10 / 15 min`) on `POST /api/password` and `data_req_uid` (`5 / 24 h`) on `POST /api/account/data-request`.
4. **Complete 15-file deployment closure & zero new pip dependencies:** Fixed `deploy_lemmatize_update.sh` `FILES` and added `--public-beta` (15 Python files, `SKIP_CADDY=1`, 7 untouched peers, zero third-party packages beyond existing `openai` + `python-dotenv`).
5. **WAL-safe pre-migration snapshot & `scrypt` rollback guard:** `--public-beta` snapshots live `accounts.db` via drop-privilege `sqlite3.Connection.backup()` (`O_NOFOLLOW`, rejecting symlink DB/WAL/SHM) to root-only `0600` `${BACKUP_DIR}/accounts-pre-migration.db` (disaster archive ONLY, never in `manifest.txt`, never restored by ordinary `--rollback`). Ordinary rollback NEVER touches `accounts.db` or `study_sync.db` and FAILS CLOSED (`ROLLBACK_BLOCKED_SCRYPT_ACCOUNTS`) if live `accounts.db` has `scrypt$` users and the backup `account_store.py` lacks `scrypt$` support — requiring explicit `--keep-account-store` so `scrypt` users are never silently locked out.

## 3. Exact HTTP API Contract for Website Agent (`langstudyguard-web`)

### Common Conventions

- **Base URL:** `https://langstudyguard.com` (reverse-proxied by Caddy to `127.0.0.1:8765`).
- **Headers:**
  - Request: `Content-Type: application/json`; authenticated endpoints accept `Authorization: Bearer <token>` (preferred; **required** for `/api/sync/*`; body `"token"` fallback works on non-sync routes for Desktop compatibility).
  - Proxy IP forwarding: Backend trusts `X-Real-IP` / `X-Forwarded-For` **only** when the direct peer socket is in `TRUSTED_PROXY_IPS` (default `127.0.0.1,::1`). Caddy must set `header_up X-Real-IP {remote_host}`.
  - Response: `Content-Type: application/json; charset=utf-8` and `Cache-Control: no-store` on **every** response.
- **Body size limits & read timeout:**
  - Auth & account-management routes: max **4,096 bytes**, 15s read deadline (`408` on timeout, `400` on invalid/oversized/non-object JSON).
  - `/api/lemmatize`: max **8,192 bytes**.
  - Other AI routes (`/api/grade`, `/api/reading`, `/api/listening`, `/api/enrich`): max **80,000 bytes**.
- **Error shape:** `{"error": "<safe non-sensitive message>"}` (plus `"retry_after": <int seconds>` on OTP cooldown `429`). Never returns stack traces, DB paths, tokens, or provider keys.
- **Session payload (`SessionObject`):**
  ```json
  {
    "user_id": 43,
    "username": "learner@example.com",
    "email": "learner@example.com",
    "email_verified": true,
    "plan_tier": "beta_pilot",
    "ai_enabled": true,
    "sync_enabled": true,
    "research_opt_in": false,
    "research_opt_in_updated_at": "",
    "created_at": "2026-12-21 14:00:00"
  }
  ```
  *(Legacy email-less pilot accounts have `"email": ""`, `"email_verified": false`, `"plan_tier": "beta_pilot"`, `"ai_enabled": true`, `"sync_enabled": true`.)*

### Unauthenticated Auth Endpoints

| Route | Method | Request JSON | Success (`200`) | Error Codes & Limits |
|-------|--------|--------------|-----------------|----------------------|
| `/` | `GET` | — | `{"ok": true, "message": "..."}` | — |
| `/api/register` | `POST` | `{"email": str, "password": str (>=10 chars), "lang"?: "en"\|"vi", "research_opt_in"?: bool (default false)}` | `{"ok": true, "tx_id": str, "expires_in": 900, "resend_after": 60, "message": "..."}` *(privacy-preserving identical shape whether email is new or already registered; creates NO row in `users` until OTP verified)* | `400` invalid email/password/boolean; `429` (`5/h` per IP, `3/h` per email, or `EMAIL_DAILY_LIMIT_REGISTER` cap); `503` paused (`PUBLIC_REGISTRATION_ENABLED=0`), email sender disabled, `OTP_HMAC_SECRET` missing, or Resend delivery failure |
| `/api/verify-email` | `POST` | `{"email": str, "tx_id": str, "code": "6-digit OTP"}` | `{"token": str, ...SessionObject}` *(creates `users` row with `scrypt` hash, `email_verified=1`, `plan_tier="beta_pilot"`, `ai_enabled=1`, `sync_enabled=1`, and issues 30-day session token)* | `400` invalid/expired/consumed/max-attempt OTP or email taken; `429` (`15/15m` per IP, `10/15m` per email); `503` missing `OTP_HMAC_SECRET` |
| `/api/resend-verification` | `POST` | `{"email": str, "tx_id": str, "lang"?: "en"\|"vi"}` | `{"ok": true, "resend_after": 60, "message": "..."}` *(privacy-preserving shape; rotates OTP & invalidates previous code)* | `400` invalid email; `429` (`5/h` per IP, `3/h` per email, 60s cooldown with `retry_after`, or register daily email cap); `503` paused (`PUBLIC_REGISTRATION_ENABLED=0`), sender disabled, or delivery failure |
| `/api/login` | `POST` | `{"username" or "email": str, "password": str}` | `{"token": str, ...SessionObject}` *(accepts legacy username OR verified email; verifies both `scrypt$` and legacy PBKDF2 hashes)* | `400` invalid credentials or inactive account; `429` (`40/15m` per IP, `25/15m` per identifier, `10/15m` failed-password lockout per identifier) |
| `/api/password-reset/request` | `POST` | `{"email": str, "lang"?: "en"\|"vi"}` | `{"ok": true, "expires_in": 900, "message": "..."}` *(privacy-preserving; only sends for active `email_verified=1` accounts; uses dedicated `EMAIL_DAILY_LIMIT_RECOVERY` budget isolated from signups; stays active even when `PUBLIC_REGISTRATION_ENABLED=0`)* | `400` invalid email; `429` (`5/h` per IP, `3/h` per email, 60s cooldown with `retry_after`, or recovery daily email cap); `503` sender disabled / missing `OTP_HMAC_SECRET` / delivery failure |
| `/api/password-reset/confirm` | `POST` | `{"email": str, "code": "6-digit OTP", "new_password": str (>=10 chars)}` | `{"ok": true}` *(updates password to `scrypt$`, consumes reset codes, and **revokes ALL active sessions** across web & desktop)* | `400` invalid/expired OTP or weak password; `429` (`15/15m` per IP, `10/15m` per email); `503` missing `OTP_HMAC_SECRET` |

### Authenticated Account, Consent & Data-Request Endpoints (`Authorization: Bearer <token>`)

All return `401 {"error": "Hãy đăng nhập lại."}` if token is missing, expired, or revoked.

| Route | Method | Request JSON | Success (`200`) | Error Codes & Limits |
|-------|--------|--------------|-----------------|----------------------|
| `/api/session` | `POST` | `{}` | `SessionObject` | `401` |
| `/api/logout` | `POST` | `{}` | `{"ok": true}` *(revokes current session token immediately)* | `401` |
| `/api/password` | `POST` | `{"current_password": str, "new_password": str (>=10 chars)}` | `{"ok": true, "token": "<new replacement token>"}` *(re-hashes to `scrypt$`, revokes all other sessions, returns fresh token)* | `400` wrong current password or weak new password; `401`; `429` (`10/15m` per `user_id`) |
| `/api/preferences/consent` | `POST` | `{"research_opt_in": bool}` | `{"ok": true, "research_opt_in": bool, "research_opt_in_updated_at": str}` | `400` non-boolean; `401` |
| `/api/account/data-request` | `POST` | `{"request_type": "access" \| "deletion"}` | `{"ok": true, "request_id": int, "request_type": str, "status": "received", "created_at": str, "contact": "mrbin12192003@gmail.com"}` | `400` invalid `request_type`; `401`; `429` (`5/24h` per `user_id`) |

### Authenticated AI & Sync Entitlement Contracts

- **AI routes (`/api/grade`, `/api/reading`, `/api/listening`, `/api/enrich`, `/api/lemmatize`):**
  - Require valid Bearer session (`401`) and `user.ai_enabled == True` (`403` otherwise).
  - Enforced by shared persistent `ai_quota.db` (`AI_GLOBAL_DAILY_LIMIT=600`, per-route daily/minute/concurrency caps, fail-closed `503` on DB error or `AI_EMERGENCY_DISABLE=1`, `429` on quota exceeded). `/api/lemmatize` additionally enforces `lemmatize_quota.db`.
  - Empty `POST /api/grade` (`{}`) returns `400` before quota acquisition (Desktop `v1.6.1` `session_still_valid()` compatibility).
- **Cloud Sync routes (`/api/sync/*`):**
  - Require `STUDY_SYNC_ENABLED=1` (`404` when off), **strict** `Authorization: Bearer <token>` (`401`; no body-token fallback), and `user.sync_enabled == True` (`403` otherwise).

## 4. Test Evidence (`7a6103353d6895e85d2689ce193f014294446779`)

- `CRLF_COUNT=0` on `deploy/hetzner/deploy_lemmatize_update.sh`; `bash -n` exit `0` on both Git Bash and Ubuntu WSL Linux Bash.
- Focused 13-file regression suite: **`333 passed / 0 skipped / 0 failed`** (`0 warnings`):
  - `tests/test_public_beta_deploy_and_rollback.py`: **`7 passed`** (manifest closure & stdlib-only check, Desktop `v1.6.1` `session_still_valid()` zero-quota probe + revocation, `PUBLIC_REGISTRATION_ENABLED=0` pause, `/api/password` + `/api/account/data-request` rate limits, additive v1→v2 migration & PBKDF2/`scrypt` rollback matrix, synthetic `--public-beta` deploy + WAL-safe snapshot + `ROLLBACK_BLOCKED_SCRYPT_ACCOUNTS` + `--keep-account-store`, and real Ubuntu WSL Linux `root` vs `daemon` privilege/symlink/rollback test).
  - `tests/test_web_account_registration.py`: **`11 passed`**.
  - `tests/test_vps_lemmatize_deploy_preflight.py`: **`12 passed`** (including 2 real Ubuntu WSL Linux kernel `root` vs `daemon` P1/P2 suites).
  - `tests/test_hetzner_package.py` (`1`), `tests/test_login_api_compatibility.py` (`9`), `tests/test_sync_api.py` (`17`), `tests/test_openai_gpt6_luna_migration.py` (`20`), `tests/test_ai_service.py` (`1`), `tests/test_openai_reading_meaning.py` (`2`), `tests/test_listening_ai.py` (`13`), `tests/test_vocabulary_ai_enrichment.py` (`13`), `tests/test_reading_lemmatization.py` (`175`), `tests/test_c_app_ai_001_consumer_conformance.py` (`52`).
