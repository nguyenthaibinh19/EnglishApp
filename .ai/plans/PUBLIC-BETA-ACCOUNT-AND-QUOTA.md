# Free Public Beta — Account Registration, AI Quotas, HTTP API Contract & Rollback Readiness

> Canonical `.ai/` specification and Website Agent API contract for Free Public Beta:
> - **Current state (2026-12-23, Owner-confirmed, not checked by an agent):** the Free Public Beta is live and public registration is **OPEN** (`PUBLIC_REGISTRATION_ENABLED=1`, `CADDY_SIGNUP_GATE_REMOVED`, `FREE_PUBLIC_BETA_LIVE`). Statements below that signup is closed, the gate is in place or the smoke is not started describe 2026-12-22.
> - **Deployed versions now:** [deployment_state.md](../deployment_state.md) (backend PR #55 since 2026-12-22).
> - **Superseded, production earlier on 2026-12-22:** PR [#51](https://github.com/nguyenthaibinh19/EnglishApp/pull/51) was **DEPLOYED** on production at canonical `main` `7994dc59f4670c6636bc13382e2fa5bbfdfa3365` (dark deployment by the Owner, 2026-12-22; previous production PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50) at `1bab9a279188065e33fb214b66cf3f9296d47e64`) with verified Public Beta accounts, durable activation marker, Resend credentials & `OTP_HMAC_SECRET`, existing website routing, `OPENAI_MODEL=gpt-6-luna`, and **`PUBLIC_REGISTRATION_ENABLED=0`** (public signup CLOSED).
> - **PR [#51](https://github.com/nguyenthaibinh19/EnglishApp/pull/51) (Merged / Deployed dark):** Branch `feat/public-beta-privacy-and-age-closure` (impl `5a5e8742eca8abe8b81088790a5a2d6cc55436e3`, accepted impl `14078cade23d9c1749014d3d0b7bb0b5a066ea65`, `TECH LEAD ACCEPTED`, merged on canonical `main` at `f90176cadc05`) adds server-side **18+** registration attestation, OpenAI `store=False`, monotonic non-reusable `user_id` allocation + full cross-DB GDPR erasure helper (`erase_account_records()` / `erased_user_ids`), and Beta-to-Beta upgrade/rollback verification.
> - **Coordinated website dependency:** `langstudyguard-web` must ship its coordinated **18+** update sending `"age_confirmed_18_plus": true` on `POST /api/register` and updating visible eligibility copy to **18+** before public opening.
> Full background design notes also live in [docs/PUBLIC-BETA-ACCOUNT-AND-QUOTA.md](../../docs/PUBLIC-BETA-ACCOUNT-AND-QUOTA.md).
> Operational Beta-to-Beta upgrade, private smoke, activation, pause, GDPR & recovery runbook: [PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md](../procedures/PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md).

## 1. Status & Ownership

- **Production vs Review State:**
  - **Deployed production baseline when this contract was accepted (superseded by PR #55):** PR #51 (`7994dc59f4670c6636bc13382e2fa5bbfdfa3365`, 2026-12-22, Owner-provided evidence in [current_state.md](../current_state.md)); previous PR #50 (`1bab9a279188065e33fb214b66cf3f9296d47e64`); `PUBLIC_REGISTRATION_ENABLED=0`, `gpt-6-luna`, verified Public Beta accounts, durable activation marker present.
  - **PR #51 acceptance:** **`TECH LEAD CODE ACCEPTED`** at review HEAD `333c6da2ac52bcb853bf29f13db9164514802a9c` (impl `14078cade23d9c1749014d3d0b7bb0b5a066ea65`), merge commit `f90176cadc05f693d65ce927205c2f834ace40a9`. FEATURE FREEZE active. **PR #51 upgrade: COMPLETED. Public registration: OPEN since 2026-12-23 (Owner-confirmed); it was CLOSED on 2026-12-22.**
- **Owner Privacy & Compliance Decisions (2026-12-21):**
  - Free Public Beta registration restricted to users aged **18+** (replacing prior 16+ proposal), enforced server-side via explicit boolean attestation without collecting date of birth or identity documents.
  - Hetzner, Resend, and OpenAI DPAs executed and reviewed on 2026-12-21 (no signed DPA files, residential addresses, Organization IDs, or secrets committed to Git).
  - OpenAI API data sharing disabled across all three categories; `OpenAIProvider` additionally sends `store=False` on official OpenAI endpoints across all 5 AI operations (distinct from OpenAI's DPA/API abuse-monitoring retention).
  - **GDPR documentation (accepted 2026-12-22; D1 and D2 Owner-approved without independent legal review; D5, D6 and D7 decided by the Owner, operational checks outstanding; D3, D4 and D8 open):** [register, legitimate-interest assessments and transfer checklist](PUBLIC-BETA-GDPR-REGISTER-AND-ASSESSMENTS.md); [requests, breaches, measured retention and archive removal](../procedures/GDPR_OPERATIONS.md). An obtained DPA is not a completed transfer-impact assessment, and Resend's `eu-west-1` is only a sending region: Resend stores this data in the US.
  - Optional learning analytics remain **disabled** (zero collection endpoints or telemetry senders; `users.research_opt_in` is a preference flag only). Existing Cloud Sync is unaffected.
- **Ownership:** EnglishApp owns backend (`app/account_server.py`, `app/account_store.py`, `app/ai_quota.py`, `app/auth_limits.py`, `app/email_sender.py`, `app/sync_http.py`, `app/ai/openai_provider.py`, `deploy/hetzner/*`) and Desktop `v1.6.1` compatibility. `langstudyguard-web` consumes the exact HTTP API contract in Section 3 below.
- **Desktop `v1.6.1` rebuild required?** **NO.** Verified against actual `app/account_client.py` (`v1.6.1`):
  - `POST /api/login` returns `{"token", "user_id", "username", ...}` (preserving `user_id` + `username` + `token`).
  - `POST /api/session` returns `{"user_id", "username", ...}` and `401` on revoked sessions.
  - `account_client.session_still_valid()` probes `POST /api/grade` with an empty payload `{}` + token; `account_server.py` rejects empty `word`+`sentence` probes with HTTP `400` **before** acquiring `_AI_QUOTA_GUARD`, so Desktop `v1.6.1` session checks consume **0 AI quota** while still returning HTTP `401` (`SessionExpired`) on logout or password reset.
  - Email-registered users log into Desktop `v1.6.1` using their email in the existing `username` field (`account_store.login` matches `LOWER(username)` or verified `LOWER(email)`).

## 2. Privacy, Age, Identity Non-Reuse & Security Controls (`5a5e8742eca8`)

1. **18+ Explicit Age Declaration & Data Minimization (`app/account_server.py`, `app/account_store.py`):**
   - `POST /api/register` requires strict JSON boolean `"age_confirmed_18_plus": true` (missing, `false`, `null`, `1`, `"true"`, `18`, etc. fail closed with HTTP `400` before rate-limit/email-quota consumption).
   - Unsolicited DOB or identity-document fields (`date_of_birth`, `dob`, `birth_date`, `birthdate`, `id_document`, `identity_document`, `passport`, `national_id`) fail closed with HTTP `400`.
   - Enforced at both HTTP and store layers (`validate_age_confirmation`, `pending_registrations.age_confirmed_18_plus`, checked again inside `verify_registration()`). Persists ONLY boolean `users.age_confirmed_18_plus` + UTC `users.age_confirmed_at` via additive idempotent schema migration (existing legacy accounts stay untouched at `age_confirmed_18_plus = 0` and keep logging in seamlessly).
2. **Account Identity Non-Reuse & Safe GDPR Erasure (`app/account_store.py`):**
   - `users.id` allocation is strictly monotonic and non-reusable via `schema_meta['last_allocated_user_id']`, atomic `_allocate_next_user_id()` inside `BEGIN IMMEDIATE` (`add_user()` and `verify_registration()`), and SQLite triggers `trg_users_preserve_hwm_after_delete` / `trg_users_preserve_hwm_after_insert` (preserving the high-water mark even across raw manual SQL `DELETE FROM users`). Preserves all existing `user_id`s, legacy accounts, and Desktop `v1.6.1` without table rebuilds.
   - Pseudonymous `erased_user_ids (user_id INTEGER PRIMARY KEY, erased_at TEXT NOT NULL)` ledger + `account_store.erase_account_records()` clean all records across `accounts.db` (`users`, `sessions`, `password_reset_codes`, `pending_registrations`, `data_requests`) and companion DBs (`study_sync.db` including `sync_meta` `user_preferences_v1:<uid>`, `ai_quota.db`, `lemmatize_quota.db`, and hashed `auth_limits.db` buckets) while guaranteeing disaster backup restores can re-apply the ledger and never resurrect erased user data.
   - **Recovery closure (`d2b88f5b6038`):** account creation requires an ID reserved in the same transaction (`trg_users_require_reserved_id`, still binding after a rollback to PR #50); the allocation high-water mark and erased IDs also live in `accounts.identity-ledger.json` outside `accounts.db`; `reconcile_after_restore()` makes a restored snapshot safe or refuses; `erase_account_records()` is retryable and reports `complete`. HTTP contract is unchanged: if the ledger is not trustworthy, `/api/verify-email` returns the existing `503`. `14078cade23d` adds three refusals: creating an account when companion data contradicts the ledger, erasing without a trustworthy ledger, and reporting a restored `auth_limits.db` as clean before that is proven.
3. **OpenAI Data Minimization & `store=False` (`app/ai/openai_provider.py`):**
   - Verified across all 5 AI operations (`/api/grade`, `/api/reading`, `/api/listening`, `/api/enrich`, `/api/lemmatize`): zero account identifiers (`user_id`, `username`, `email`), passwords, OTPs, Bearer tokens, or OpenAI `user`/`metadata` parameters are ever sent to OpenAI.
   - `OpenAIProvider._build_chat_kwargs()` explicitly sets `store=False` on official OpenAI endpoints (`base_url=None` or `*.openai.com`, covering `gpt-6-luna` and legacy models), while omitting `store` on custom third-party `OPENAI_BASE_URL` endpoints to preserve compatibility.
4. **F1–F3 Controls Retained from Deployed PR #50 (`1bab9a279188`):** Atomic `login()` in `BEGIN IMMEDIATE`; durable root-owned activation marker `/var/backups/language-guard-admin/public-beta-activated.marker`; fail-closed `PUBLIC_REGISTRATION_ENABLED` default (`0`); uniform `/api/resend-verification` HTTP `200` across all 5 transaction states; staged OTP delivery preserving prior usable codes; Desktop `v1.6.1` empty `/api/grade` zero-quota probe; 15-file stdlib-only `--public-beta` closure (`SKIP_CADDY=1`); verified server-side `AI_GLOBAL_DAILY_LIMIT=600` + `AI_EMERGENCY_DISABLE=1` kill switch.

## 3. Exact HTTP API Contract for Website Agent (`langstudyguard-web`)

### Common Conventions

- **Base URL:** `https://langstudyguard.com` (reverse-proxied by Caddy to `127.0.0.1:8765`).
- **Headers:**
  - Request: `Content-Type: application/json`; authenticated endpoints accept `Authorization: Bearer <token>` (preferred; **required** for `/api/sync/*`; body `"token"` fallback works on non-sync routes for Desktop compatibility).
  - Proxy IP forwarding: Backend trusts `X-Real-IP` / `X-Forwarded-For` **only** when the direct peer socket is in `TRUSTED_PROXY_IPS` (default `127.0.0.1,::1`). Live Caddy sets `header_up X-Real-IP {remote_host}`.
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
    "age_confirmed_18_plus": true,
    "age_confirmed_at": "2026-12-21 14:00:00",
    "created_at": "2026-12-21 14:00:00"
  }
  ```
  *(Legacy email-less pilot accounts and pre-PR-#51 accounts have `"age_confirmed_18_plus": false`, `"age_confirmed_at": ""` and continue logging in cleanly without disruption.)*

### Unauthenticated Auth Endpoints

| Route | Method | Request JSON | Success (`200`) | Error Codes & Limits |
|-------|--------|--------------|-----------------|----------------------|
| `/` | `GET` | — | `{"ok": true, "message": "..."}` | — |
| `/api/register` | `POST` | `{"email": str, "password": str (>=10 chars), "age_confirmed_18_plus": true (REQUIRED strict bool), "lang"?: "en"\|"vi", "research_opt_in"?: bool (default false)}` *(MUST NOT send DOB or identity-document fields)* | `{"ok": true, "tx_id": str, "expires_in": 900, "resend_after": 60, "message": "..."}` *(identical shape for new email, existing email, or transient delivery failure; activates staged pending row ONLY after delivery succeeds)* | `400` missing/false/non-bool `age_confirmed_18_plus` (`"You must confirm that you are at least 18 years old to register."`), unsolicited DOB/ID field (`"Do not submit date of birth or identity documents."`), or invalid email/password/boolean; `429` (`5/h` IP, `3/h` email, or uniform pre-lookup `EMAIL_DAILY_LIMIT_REGISTER` cap); `503` disabled by default (`PUBLIC_REGISTRATION_ENABLED` unset/`0`/invalid), sender disabled, or `OTP_HMAC_SECRET` missing |
| `/api/verify-email` | `POST` | `{"email": str, "tx_id": str, "code": "6-digit OTP"}` | `{"token": str, ...SessionObject}` *(allocates strictly monotonic non-reusable `user_id`, creates `users` row with `scrypt` hash, `email_verified=1`, `plan_tier="beta_pilot"`, `ai_enabled=1`, `sync_enabled=1`, issues 30-day session)* | `400` invalid/expired/consumed/max-attempt OTP or conflict; `429` (`15/15m` IP, `10/15m` email); `503` **disabled/paused (`PUBLIC_REGISTRATION_ENABLED` not `1`/`true`, blocking previously pending txs too)** or missing `OTP_HMAC_SECRET` |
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
| `/api/account/data-request` | `POST` | `{"request_type": "access" \| "deletion"}` | `{"ok": true, "request_id": int, "request_type": str, "status": "received", "created_at": str, "contact": "privacy@langstudyguard.com"}` (the earlier address until the [contact migration](BACKEND-ZOHO-CONTACT-MIGRATION.md) is deployed) | `400`; `401`; `429` (`5/24h` per `user_id`) |
| `/api/grade`, `/api/reading`, `/api/listening`, `/api/enrich`, `/api/lemmatize` | `POST` | Existing AI payloads | Existing AI JSON (served by `gpt-6-luna`, `store=False` on official OpenAI) | `400` (empty `/api/grade` `{}` returns `400` with 0 quota); `401`; `403` (`ai_enabled=0`); `429` (`ai_quota.db` / `lemmatize_quota.db`); `503` (`AI_EMERGENCY_DISABLE=1` / DB error) |
| `/api/sync/*` | `POST` | Existing Sync payloads (strict `Authorization: Bearer`) | Existing Sync JSON | `401`; `403` (`sync_enabled=0`); `404` (`STUDY_SYNC_ENABLED != 1`) |

## 4. Test Evidence

**Independent QA PASS:** Independent Codex QA on `333c6da2ac52` (reported by Tech Lead, 2026-12-22): **378/378** mandatory regression tests + **11/11** independent boundary probes = **`389 passed / 0 failed / 0 skipped`**; native Windows Python 3.13.13, real Ubuntu 26.04.1 LTS WSL2 privilege-boundary tests (no stand-in `wsl`, no modified product tests), F1 rollback and R1–R3 recovery boundaries, Git Bash + Ubuntu Bash syntax, LF endings. Evidence is kept offline in `D:\EnglishApp\qa-evidence\PR51_FINAL_INDEPENDENT`. This closes the Windows/WSL gap of the developer runs. Not covered by that QA: live VPS and released Desktop EXE (since covered by the Owner-provided production evidence, 2026-12-22), real provider/email delivery and the coordinated website release (**still UNVERIFIED**).

**R1–R3 closure `14078cade23d9c1749014d3d0b7bb0b5a066ea65`:** 14-file suite **`378 passed / 0 skipped / 0 failed`** on `14078cade23d` (365 earlier + 13 new; Ubuntu 24.04 container, Python 3.12.3, SQLite 3.45.1, synthetic data; same `wsl` stand-in and `guard` test-user adaptations as `d2b88f5b6038`). Not covered by this run: Windows/WSL, Desktop EXE, live VPS.

**Recovery closure `d2b88f5b603866fd4680b25d19b189107ce84661`:** Test evidence (`d2b88f5b6038`, Ubuntu 24.04 container, Python 3.12.3, SQLite 3.45.1, synthetic data only): 14-file suite **`365 passed / 0 skipped / 0 failed`** (previous 344 tests unmodified + 21 new). The three real root-vs-daemon suites ran natively as root through a local `wsl` stand-in (not on WSL itself); two rollback fixtures that assume Windows needed their temp folders handed to a `guard` user. **UNVERIFIED:** Windows/WSL run of this commit, and anything on the live VPS.

**Earlier checkpoint `5a5e8742eca8abe8b81088790a5a2d6cc55436e3`:**

- `CRLF_COUNT=0` on `deploy/hetzner/deploy_lemmatize_update.sh`; `bash -n` exit `0` on both Git Bash and Ubuntu WSL Linux Bash.
- Linux SQLite (`3.46.1` on Ubuntu WSL) verified `trg_users_preserve_hwm_after_delete` + `_allocate_next_user_id()`: `uid1=1 uid2=2 REUSED=False`.
- Focused 14-file regression suite: **`344 passed / 0 skipped / 0 failed`** (`0 warnings`):
  - `tests/test_privacy_age_and_openai_minimization.py`: **`7 passed`** (strict 18+ boolean enforcement, DOB/ID field rejection, store-layer & unattested pending-tx rejection, pre-18+ v2 DB additive migration, all 5 AI endpoints verified for `store=False` + zero account PII/token/OTP leakage, `store` omitted on custom third-party `OPENAI_BASE_URL`, analytics `404`, Cloud Sync unaffected, Desktop `v1.6.1` `session_still_valid()` compatible, **F1** monotonic non-reusable `user_id` across raw SQL delete + cross-account sync isolation + full `erase_account_records()` across all 5 DBs + disaster backup non-resurrection, **F2** synthetic already-activated PR #50 `1bab9a279188` → PR #51 `--public-beta` upgrade & compatible Beta-to-Beta `--rollback` preserving accounts/sync/secrets/Caddy/marker/`gpt-6-luna`).
  - `tests/test_public_beta_deploy_and_rollback.py`: **`11 passed`** (F1–F3 + real Ubuntu WSL `root` vs `daemon` suite).
  - `tests/test_web_account_registration.py`: **`11 passed`**.
  - `tests/test_vps_lemmatize_deploy_preflight.py`: **`12 passed`** (incl. 2 real Ubuntu WSL `root` vs `daemon` P1/P2 suites).
  - `tests/test_hetzner_package.py` (`1`), `tests/test_login_api_compatibility.py` (`9`), `tests/test_sync_api.py` (`17`), `tests/test_openai_gpt6_luna_migration.py` (`20`), `tests/test_ai_service.py` (`1`), `tests/test_openai_reading_meaning.py` (`2`), `tests/test_listening_ai.py` (`13`), `tests/test_vocabulary_ai_enrichment.py` (`13`), `tests/test_reading_lemmatization.py` (`175`), `tests/test_c_app_ai_001_consumer_conformance.py` (`52`).
