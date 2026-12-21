# Public Beta Backend Startup, Private Smoke, Activation, Pause & Recovery Procedure

> Status: `DEVELOPER-TESTED / PENDING TECH LEAD REVIEW` (PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50), branch `feature/web-account-registration-permissions`, impl `444b5a64252b71aabdcd29dd1ddc18ece562d0f1`).
> Accepted cross-repo website dependency: `langstudyguard-web` at **`f6dea308`**.
> Live production note: Hetzner production **already runs `OPENAI_MODEL=gpt-6-luna`** (OpenAI SDK `3.20.0`). Do **not** assume rollback reverts to `gpt-4o-mini`; always verify the actual backed-up `OPENAI_MODEL`.
> **A documented procedure does not authorize execution.** Production deployment requires Tech Lead approval, merge into canonical `main`, and explicit Owner SSH execution.

## 1. Scope & Preserved Infrastructure

Deploying `--public-beta` updates **only** the bounded 15-file backend Python closure in `/opt/language-guard`:

- **Updated 15-file closure (`PUBLIC_BETA_FILES`):**
  `account_server.py`, `account_store.py`, `ai_quota.py`, `ai_teacher.py`, `app_environment.py`, `auth_limits.py`, `config.py`, `email_sender.py`, `languages.py`, `lemmatize_quota.py`, `sync_http.py`, `ai/__init__.py`, `ai/base.py`, `ai/service.py`, `ai/openai_provider.py`.
- **Untouched 7-file peer modules:** `sync_store.py`, `listening.py`, `listening_content.py`, `reading_schema.py`, `text_utils.py`, `vocab_identity.py`, `vocabulary_model.py`.
- **Zero new pip dependencies:** All new PR #50 modules (`ai_quota.py`, `auth_limits.py`, `email_sender.py`) use Python stdlib only. Keep production OpenAI SDK (`3.20.0`) untouched.
- **Preserved byte-for-byte / untouched:**
  - `/etc/caddy/Caddyfile` and live `langstudyguard.com` website routing (`--public-beta` enforces `SKIP_CADDY=1`).
  - Existing Brevo operational notification scripts/timers, `/var/backups/language-guard`, `language-guard-accounts-backup.timer`, `language-guard-sync-backup.timer`, `language-guard-sync-verify.timer`, `language-guard-health-report.timer`, and `/opt/language-guard-offbox`.
  - Live `accounts.db` (migrated additively & idempotently to schema v2 on first use), `study_sync.db`, `STUDY_SYNC_ENABLED`, and existing `OPENAI_MODEL=gpt-6-luna`.
  - Desktop `v1.6.1` executable (no rebuild required).

## 2. Stage 1 — Pre-Deploy Startup Preparation & Dark Deploy (Signup DISABLED)

1. **Pull clean canonical `main`** (only after PR #50 is Tech Lead approved and merged):
   ```bash
   git fetch origin && git checkout main && git pull --ff-only origin main
   ```
2. **Verify and configure Caddy `X-Real-IP` forwarding at the actual Caddy boundary (BEFORE enabling signup):**
   - Inspect live `/etc/caddy/Caddyfile` read-only (`sudo grep -n -C 8 '127.0.0.1:8765' /etc/caddy/Caddyfile`).
   - Confirm the live `/api/*` `reverse_proxy 127.0.0.1:8765` block includes `header_up X-Real-IP {remote_host}` (unconditionally overwriting any client-supplied `X-Real-IP`).
   - If absent, add ONLY that single line inside the existing `/api/*` proxy block, validate with `sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile`, and reload with `sudo systemctl reload caddy`. Do **not** overwrite `/etc/caddy/Caddyfile` with the repo template.
3. **Configure `/opt/language-guard/.env` (mode `0600`, `guard:guard`) with signup FAIL-CLOSED (`0`):**
   - Keep `PUBLIC_REGISTRATION_ENABLED=0` (or omit — missing/invalid values fail closed to disabled).
   - Generate `OTP_HMAC_SECRET` (`python3 -c "import secrets; print(secrets.token_hex(32))"`).
   - Configure Resend EU (`eu-west-1`, verified `notify.langstudyguard.com`):
     - `EMAIL_PROVIDER=resend`
     - `RESEND_API_KEY=<live Resend sending-only API key>`
     - `EMAIL_FROM=LangStudyGuard <noreply@notify.langstudyguard.com>`
     - `EMAIL_REPLY_TO=mrbin12192003@gmail.com`
   - Keep conservative safeguards: `AI_GLOBAL_DAILY_LIMIT=600`, `EMAIL_DAILY_LIMIT_REGISTER=60`, `EMAIL_DAILY_LIMIT_RECOVERY=30`, `TRUSTED_PROXY_IPS=127.0.0.1,::1`, `AI_EMERGENCY_DISABLE=0`.
   - Confirm existing `OPENAI_API_KEY`, `OPENAI_MODEL=gpt-6-luna`, `STUDY_SYNC_ENABLED`, and Brevo ops settings remain untouched.
4. **Execute bounded dark deploy (signup still disabled):**
   ```bash
   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --public-beta
   ```
   *(Since production already runs `gpt-6-luna`, omit `--set-model` unless changing models. Record the printed `backup=/var/backups/language-guard-admin/updates/<backup-id>` path.)*
5. **Verify dark-deploy baseline (signup closed, existing services healthy):**
   - Confirm `POST https://langstudyguard.com/api/register`, `/api/verify-email`, and `/api/resend-verification` all return HTTP `503` (`"Public registration is currently disabled."`).
   - Confirm an existing legacy pilot account logs in cleanly on Desktop `v1.6.1`, `session_still_valid()` consumes 0 rows in `ai_quota.db`, Cloud Sync works, and all 5 AI endpoints respond `200` on `gpt-6-luna`.
   - **Verify trusted client IP forwarding at the actual Caddy boundary:** From an external IP, send a benign unauthenticated request with a spoofed header (`-H 'X-Forwarded-For: 1.2.3.4' -H 'X-Real-IP: 5.6.7.8'`) and verify via bounded rate-limit / `auth_limits.db` (or Caddy access logs) that the backend saw the real client IP via Caddy's `header_up X-Real-IP {remote_host}` and did **not** accept the spoofed IP. Do **not** proceed to activation until this passes.

## 3. Stage 2 — Owner-Authorized Private Live Smoke (Before Public Activation)

Before opening registration to the public (and coordinating with `langstudyguard-web` **`f6dea308`**), execute a bounded private live smoke using a dedicated Owner test email (never modifying real learner accounts):

1. **Temporarily enable registration for the short Owner smoke window:** set `PUBLIC_REGISTRATION_ENABLED=1` in `/opt/language-guard/.env` and run `sudo systemctl restart language-guard.service`.
2. **Run all 6 live verification checks:**

| # | Check | Verification Steps | Expected Pass Criteria |
|---|-------|--------------------|------------------------|
| 1 | **Real Resend OTP delivery** | `POST /api/register` with Owner test email + password (`>=10` chars). | HTTP `200` (`tx_id`); real email arrives from `LangStudyGuard <noreply@notify.langstudyguard.com>` (`reply-to: mrbin12192003@gmail.com`), 6-digit OTP, DKIM/SPF PASS, zero tracking links, Resend EU log confirmed. |
| 2 | **Registration, verification & pause check** | (a) Verify wrong OTP (`400`) then valid OTP (`200`); (b) repeat `/api/register` on same email → identical `200` privacy-preserving shape, zero email sent; (c) start a 2nd throwaway pending tx, set `PUBLIC_REGISTRATION_ENABLED=0` + restart, confirm `/api/verify-email` for that pending tx returns `503` and creates no user. | Verified test account gets `email_verified: true`, `plan_tier: "beta_pilot"`, `ai_enabled: true`, `sync_enabled: true`; paused gate blocks all 3 signup paths including pending OTP verification. |
| 3 | **Same account on Website (`f6dea308`) + Desktop `v1.6.1`** | Log in with the newly registered email + password on `langstudyguard.com` (`f6dea308`) AND in installed Desktop `v1.6.1`. | Exact same `user_id` on both; Desktop `session_still_valid()` succeeds with **0 rows** added to `ai_quota.db`; legacy PBKDF2 account still logs in cleanly. |
| 4 | **Password reset & session revocation** | Request `/api/password-reset/request` (confirmed working even while `PUBLIC_REGISTRATION_ENABLED=0`) → confirm `/api/password-reset/confirm` with new password. Test old Web + old Desktop `v1.6.1` tokens. | Both old tokens immediately return `401`; new password logs in cleanly on both Website and Desktop `v1.6.1`. |
| 5 | **Cloud Sync & all 5 AI features** | With the test account, sync a test word and exercise `/api/grade`, `/api/reading`, `/api/listening`, `/api/enrich`, and `/api/lemmatize` (Reading `AI refine`). | Cloud Sync round-trips cleanly (`study_sync.db` separate from `accounts.db`); all 5 AI endpoints return valid `200` on `gpt-6-luna` (`reasoning_effort=none`). |
| 6 | **Rate limits, AI kill switch & Brevo ops** | (a) Confirm `X-Real-IP` cannot be spoofed across Caddy boundary; (b) trigger bounded rate limit (`429`) on a throwaway key; (c) test `AI_EMERGENCY_DISABLE=1` briefly (`503` on AI while `/api/session` stays `200`, then reset to `0` and restart); (d) confirm OpenAI monthly billing cap in OpenAI Dashboard and check `systemctl list-timers 'language-guard*'`. | `429` rate limits, `503` kill switch, OpenAI billing cap, Brevo ops alerts, `/etc/caddy/Caddyfile` website routing, and all backup/health timers remain healthy and untouched. |

## 4. Stage 3 — Explicit Public Activation Gate

Only after **all 6 Stage 2 smoke checks** and the **Caddy `X-Real-IP` verification** pass and the Owner authorizes public opening:
1. Set `PUBLIC_REGISTRATION_ENABLED=1` in `/opt/language-guard/.env` and restart `language-guard.service`.
2. Confirm `/api/register` returns `200` and website (`f6dea308`) signup flow is live.
3. Record the live deployment & verification checkpoint in `.ai/current_state.md` and `.ai/agent_playbook/ACTIVE_HANDOFF.md`, then run Personal AI Brain sync (`sync-brain.cmd`).

## 5. Stage 4 — Pause, Emergency Controls & Safe Recovery / Rollback Policy

**CRITICAL INVARIANT:** Once Public Beta has been activated (`PUBLIC_REGISTRATION_ENABLED=1` or any `scrypt$` user / email-verified user / `pending_registrations` / `password_reset_codes` / `data_requests` row exists), **downgrading to a pre-Public-Beta backend is FORBIDDEN and fails closed (`ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE`)** because doing so would strip `ai_quota.py`, `auth_limits.py`, and/or `scrypt` authentication. The removed `--keep-account-store` flag is also rejected fail-closed.

1. **Pause new public signups immediately (non-destructive, preferred incident control):**
   - Set `PUBLIC_REGISTRATION_ENABLED=0` in `/opt/language-guard/.env` and run `sudo systemctl restart language-guard.service`.
   - Immediately blocks `/api/register`, `/api/verify-email` (including previously pending registrations), and `/api/resend-verification` (`503`) while keeping existing PBKDF2 and `scrypt` logins, password recovery, Cloud Sync, and AI 100% online.
2. **Stop AI spending immediately (non-destructive kill switch):**
   - Set `AI_EMERGENCY_DISABLE=1` in `/opt/language-guard/.env` and restart `language-guard.service`. All 5 AI routes fail closed (`503`) while auth and Cloud Sync stay online.
3. **Pre-activation rollback ONLY (before any public activation / before any Public Beta accounts or OTPs exist):**
   ```bash
   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback /var/backups/language-guard-admin/updates/<backup-id>
   ```
   The script stops `language-guard.service` **before** inspecting `accounts.db` and `.env` (eliminating any write race), verifies `ACTIVE=0`, restores the backed-up files and verifies the **actual** backed-up `OPENAI_MODEL` (e.g. `gpt-6-luna`), and leaves live `accounts.db` and `study_sync.db` untouched. If `ACTIVE=1`, it refuses with `ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE` and cleanly restarts `language-guard.service` without mutating any file.
4. **Post-activation recovery (forward recovery or Public-Beta-to-Public-Beta rollback):**
   - Prefer deploying a targeted forward fix with `--public-beta` while keeping `PUBLIC_REGISTRATION_ENABLED=0` and/or `AI_EMERGENCY_DISABLE=1` as needed.
   - Rolling back between two Public Beta builds (where the backup preserves `ai_quota.py`, `auth_limits.py`, `scrypt$` `account_store.py`, and guarded `account_server.py`) IS permitted and preserves `user_id`s, accounts, `study_sync.db`, authentication protections, bounded AI spending, and the actual backed-up `OPENAI_MODEL`.
   - `accounts-pre-migration.db` (`root:root`, `0600`, excluded from `manifest.txt`) is strictly a disaster-recovery archive for catastrophic SQLite corruption, never for ordinary rollback.
