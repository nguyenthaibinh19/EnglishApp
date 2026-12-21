# Free Public Beta — Account Registration, AI Quotas, HTTP API Contract & Rollback Readiness

> Canonical `.ai/` specification and Website Agent API contract for PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50) (**`TECH LEAD CODE ACCEPTED`**, **MERGED** into canonical `main` at `e4e59162ea4e83551c68f677f05375c93cc8ba27`; approved impl `e4d9ec26d222edaa1f042a75d09947a0a91318ea`, approved review HEAD `d7d8200560aee3fe8ee8fbe06d8027b1f647d35e`).
> Accepted cross-repo website dependency: `langstudyguard-web` at **`f6dea3081333f9e07fa3c6698217687a6ce1a5c8`**.
> Full background design notes also live in [docs/PUBLIC-BETA-ACCOUNT-AND-QUOTA.md](../../docs/PUBLIC-BETA-ACCOUNT-AND-QUOTA.md).
> Operational startup, private smoke, activation, pause & recovery runbook: [PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md](../procedures/PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md).

## 1. Status & Ownership

- **Status:** **`TECH LEAD CODE ACCEPTED`** (`APP_PUBLIC_BETA_CODE_REVIEW_ACCEPTED`) — **PR #50 MERGED into canonical `main` (`e4e59162ea4e83551c68f677f05375c93cc8ba27`)**; **FEATURE FREEZE active. Production deployment: NOT STARTED. Live verification: PENDING. Public registration: NOT OPEN.**
- **Ownership:** EnglishApp owns backend (`app/account_server.py`, `app/account_store.py`, `app/ai_quota.py`, `app/auth_limits.py`, `app/email_sender.py`, `app/sync_http.py`, `deploy/hetzner/*`) and Desktop `v1.6.1` compatibility. `langstudyguard-web` (accepted at **`f6dea3081333f9e07fa3c6698217687a6ce1a5c8`**) consumes the exact HTTP API contract in Section 3 below.
- **Desktop `v1.6.1` rebuild required?** **NO.** Verified against actual `app/account_client.py` (`v1.6.1`):
  - `POST /api/login` returns `{"token", "user_id", "username", ...}` (preserving `user_id` + `username` + `token`).
  - `POST /api/session` returns `{"user_id", "username", ...}` and `401` on revoked sessions.
  - `account_client.session_still_valid()` probes `POST /api/grade` with an empty payload `{}` + token; `account_server.py` rejects empty `word`+`sentence` probes with HTTP `400` **before** acquiring `_AI_QUOTA_GUARD`, so Desktop `v1.6.1` session checks consume **0 AI quota** while still returning HTTP `401` (`SessionExpired`) on logout or password reset.
  - Email-registered users log into Desktop `v1.6.1` using their email in the existing `username` field (`account_store.login` matches `LOWER(username)` or verified `LOWER(email)`).

## 2. Final Security & Activation Closure Controls (`e4d9ec26d222`)

1. **F1 — Credential lifecycle atomicity (`app/account_store.py::login`, TECH LEAD ACCEPTED):** After CPU-bound password verification, `login()` acquires `BEGIN IMMEDIATE` and revalidates `active == 1` plus the exact `(password_hash, salt)` snapshot (constant-time `hmac.compare_digest`) before inserting into `sessions`.
2. **F2 + Durable Activation Marker (`deploy/hetzner/deploy_lemmatize_update.sh`):**
   - Removed unsafe `--keep-account-store` partial downgrade.
   - Adds durable root-owned activation marker `/var/backups/language-guard-admin/public-beta-activated.marker` (`root:root`, `0600` inside `0700` admin root), established explicitly via `--record-public-beta-activation --reason <private-live-smoke|public-activation>` BEFORE the first authorized activation and auto-latched whenever active Public Beta state is observed. Survives pause, restart, and empty DBs; never removed by ordinary rollback; permanently blocks all pre-Public-Beta downgrades (`ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE`) while preserving safe forward recovery and compatible Beta-to-Beta rollback verifying the actual backed-up `OPENAI_MODEL` (`gpt-6-luna`).
   - When the marker is absent, stops `language-guard.service` **before** running `safe_app_fs inspect-public-beta-state` (`O_NOFOLLOW`), preventing concurrent credential write races.
3. **F3 + Uniform Resend Confidentiality (`app/account_server.py`, `app/account_store.py`, `app/auth_limits.py`):**
   - `PUBLIC_REGISTRATION_ENABLED` defaults to disabled (fail closed on unset/empty/`0`/invalid; blocks `/api/register`, `/api/verify-email` including pending txs, and `/api/resend-verification` with `503` while preserving login, password recovery, Sync, and AI).
   - `/api/resend-verification` returns the exact byte-for-byte identical `200 {"ok": true, "resend_after": 60, "message": "..."}` response across real-in-cooldown, dummy (existing email), expired, unknown, and consumed transactions while genuinely enforcing the 60s server-side email cooldown (0 emails sent, 0 email quota consumed, valid OTP preserved).
   - Daily email quota is checked before account lookup (`auth_limits.check_email_quota`, uniform `429`); staged OTP persistence preserves prior usable recovery/signup codes on delivery failure with uniform privacy-preserving `200` responses.
4. **Desktop & abuse hardening retained:** Empty `/api/grade` zero-quota probe guard; rate limits on `/api/password` (`10/15m`) and `/api/account/data-request` (`5/24h`); 15-file stdlib-only `--public-beta` closure (`SKIP_CADDY=1`, zero new pip packages, WAL-safe root-only `0600` `accounts-pre-migration.db`).

## 3. Exact HTTP API Contract for Website Agent (`langstudyguard-web` @ `f6dea3081333f9e07fa3c6698217687a6ce1a5c8`)

### Common Conventions

- **Base URL:** `https://langstudyguard.com` (reverse-proxied by Caddy to `127.0.0.1:8765`).
- **Headers:**
  - Request: `Content-Type: application/json`; authenticated endpoints accept `Authorization: Bearer <token>` (preferred; **required** for `/api/sync/*`; body `"token"` fallback works on non-sync routes for Desktop compatibility).
  - Proxy IP forwarding: Backend trusts `X-Real-IP` / `X-Forwarded-For` **only** when the direct peer socket is in `TRUSTED_PROXY_IPS` (default `127.0.0.1,::1`). Live Caddy must set `header_up X-Real-IP {remote_host}` and be verified at the actual Caddy boundary before enabling signup.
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

### Unauthenticated Auth Endpoints

| Route | Method | Request JSON | Success (`200`) | Error Codes & Limits |
|-------|--------|--------------|-----------------|----------------------|
| `/` | `GET` | — | `{"ok": true, "message": "..."}` | — |
| `/api/register` | `POST` | `{"email": str, "password": str (>=10 chars), "lang"?: "en"\|"vi", "research_opt_in"?: bool (default false)}` | `{"ok": true, "tx_id": str, "expires_in": 900, "resend_after": 60, "message": "..."}` *(identical shape for new email, existing email, or transient delivery failure; activates staged pending row ONLY after delivery succeeds)* | `400` invalid input; `429` (`5/h` IP, `3/h` email, or uniform pre-lookup `EMAIL_DAILY_LIMIT_REGISTER` cap); `503` disabled by default (`PUBLIC_REGISTRATION_ENABLED` unset/`0`/invalid), sender disabled, or `OTP_HMAC_SECRET` missing |
| `/api/verify-email` | `POST` | `{"email": str, "tx_id": str, "code": "6-digit OTP"}` | `{"token": str, ...SessionObject}` *(creates `users` row with `scrypt` hash, `email_verified=1`, `plan_tier="beta_pilot"`, `ai_enabled=1`, `sync_enabled=1`, issues 30-day session)* | `400` invalid/expired/consumed/max-attempt OTP or conflict; `429` (`15/15m` IP, `10/15m` email); `503` **disabled/paused (`PUBLIC_REGISTRATION_ENABLED` not `1`/`true`, blocking previously pending txs too)** or missing `OTP_HMAC_SECRET` |
| `/api/resend-verification` | `POST` | `{"email": str, "tx_id": str, "lang"?: "en"\|"vi"}` | `{"ok": true, "resend_after": 60, "message": "..."}` *(uniform `200` across real-in-cooldown, dummy, expired, unknown, and consumed txs — enforces actual 60s server-side email cooldown silently without sending duplicate emails or disclosing account existence; rotates OTP ONLY after delivery succeeds, preserving prior OTP on failure)* | `400` invalid email; `429` (`5/h` IP, `3/h` email, or uniform pre-lookup register daily email cap); `503` disabled/paused or sender disabled |
| `/api/login` | `POST` | `{"username" or "email": str, "password": str}` | `{"token": str, ...SessionObject}` *(accepts legacy username OR verified email; verifies `scrypt$` and legacy PBKDF2; atomically revalidates active + credential snapshot in `BEGIN IMMEDIATE` before inserting session; stays online when signup is disabled)* | `400` invalid credentials or inactive/superseded account; `429` (`40/15m` IP, `25/15m` identifier, `10/15m` failed-password lockout) |
| `/api/password-reset/request` | `POST` | `{"email": str, "lang"?: "en"\|"vi"}` | `{"ok": true, "expires_in": 900, "message": "..."}` *(stays online when signup is disabled; supersedes prior recovery code ONLY after delivery succeeds; delivery failure aborts staged row and returns identical `200` without invalidating prior code or leaking existence)* | `400` invalid email; `429` (`5/h` IP, `3/h` email, or uniform pre-lookup `EMAIL_DAILY_LIMIT_RECOVERY` cap); `503` sender disabled or missing `OTP_HMAC_SECRET` |
| `/api/password-reset/confirm` | `POST` | `{"email": str, "code": "6-digit OTP", "new_password": str (>=10 chars)}` | `{"ok": true}` *(updates password to `scrypt$`, consumes reset codes, **revokes ALL active sessions** across web & desktop; stays online when signup is disabled)* | `400` invalid/expired OTP or weak password; `429` (`15/15m` IP, `10/15m` email); `503` missing `OTP_HMAC_SECRET` |

### Authenticated Account, Consent, Data-Request, AI & Sync Endpoints (`Authorization: Bearer <token>`)

All return `401 {"error": "Hãy đăng nhập lại."}` if token is missing, expired, or revoked.

| Route | Method | Request JSON | Success (`200`) | Error Codes & Limits |
|-------|--------|--------------|-----------------|----------------------|
| `/api/session` | `POST` | `{}` | `SessionObject` | `401` |
| `/api/logout` | `POST` | `{}` | `{"ok": true}` | `401` |
| `/api/password` | `POST` | `{"current_password": str, "new_password": str (>=10 chars)}` | `{"ok": true, "token": "<new replacement token>"}` | `400`; `401`; `429` (`10/15m` per `user_id`) |
| `/api/preferences/consent` | `POST` | `{"research_opt_in": bool}` | `{"ok": true, "research_opt_in": bool, "research_opt_in_updated_at": str}` | `400`; `401` |
| `/api/account/data-request` | `POST` | `{"request_type": "access" \| "deletion"}` | `{"ok": true, "request_id": int, "request_type": str, "status": "received", "created_at": str, "contact": "mrbin12192003@gmail.com"}` | `400`; `401`; `429` (`5/24h` per `user_id`) |
| `/api/grade`, `/api/reading`, `/api/listening`, `/api/enrich`, `/api/lemmatize` | `POST` | Existing AI payloads | Existing AI JSON (served by `gpt-6-luna`) | `400` (empty `/api/grade` `{}` returns `400` with 0 quota); `401`; `403` (`ai_enabled=0`); `429` (`ai_quota.db` / `lemmatize_quota.db`); `503` (`AI_EMERGENCY_DISABLE=1` / DB error) |
| `/api/sync/*` | `POST` | Existing Sync payloads (strict `Authorization: Bearer`) | Existing Sync JSON | `401`; `403` (`sync_enabled=0`); `404` (`STUDY_SYNC_ENABLED != 1`) |

## 4. Test Evidence (`e4d9ec26d222edaa1f042a75d09947a0a91318ea`)

- `CRLF_COUNT=0` on `deploy/hetzner/deploy_lemmatize_update.sh`; `bash -n` exit `0` on both Git Bash and Ubuntu WSL Linux Bash.
- Focused 13-file regression suite: **`337 passed / 0 skipped / 0 failed`** (`0 warnings`):
  - `tests/test_public_beta_deploy_and_rollback.py`: **`11 passed`** (F1 deterministic paused-login races; F2 synthetic + real Ubuntu WSL `root` vs `daemon` service-stop inspection, durable `root:root:600` activation marker surviving pause & empty DB, `ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE`, removed `--keep-account-store`, compatible Beta-to-Beta rollback verifying actual `gpt-6-luna` backup model; F3 fail-closed `PUBLIC_REGISTRATION_ENABLED` default blocking `/api/register` + `/api/verify-email` pending txs + `/api/resend-verification`, uniform `/api/resend-verification` across real-in-cooldown/dummy/expired/unknown/consumed txs while enforcing actual 60s server cooldown, OTP delivery-failure & quota-exhaustion code preservation; Desktop `v1.6.1` zero-quota probe; `/api/password` + `/api/account/data-request` rate limits; v1→v2 compatibility matrix).
  - `tests/test_web_account_registration.py`: **`11 passed`**.
  - `tests/test_vps_lemmatize_deploy_preflight.py`: **`12 passed`** (incl. 2 real Ubuntu WSL `root` vs `daemon` P1/P2 suites and `TEST_MODE=0` real-SQLite errexit propagation).
  - `tests/test_hetzner_package.py` (`1`), `tests/test_login_api_compatibility.py` (`9`), `tests/test_sync_api.py` (`17`), `tests/test_openai_gpt6_luna_migration.py` (`20`), `tests/test_ai_service.py` (`1`), `tests/test_openai_reading_meaning.py` (`2`), `tests/test_listening_ai.py` (`13`), `tests/test_vocabulary_ai_enrichment.py` (`13`), `tests/test_reading_lemmatization.py` (`175`), `tests/test_c_app_ai_001_consumer_conformance.py` (`52`).
