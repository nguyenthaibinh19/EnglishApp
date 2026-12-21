# Public Beta Backend Deployment & Owner Live Verification Procedure

> Status: `DEVELOPER-TESTED / PENDING TECH LEAD REVIEW` (PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50), branch `feature/web-account-registration-permissions`, impl `7a6103353d6895e85d2689ce193f014294446779`).
> **A documented procedure does not authorize execution.** Production deployment requires Tech Lead review, PR merge into canonical `main`, and explicit Owner SSH execution.

## 1. Scope & Preserved Infrastructure

Deploying `--public-beta` updates **only** the bounded 15-file backend Python closure in `/opt/language-guard` (and optionally `OPENAI_MODEL` in `/opt/language-guard/.env` when `--set-model gpt-6-luna` is passed):

- **Updated 15-file closure (`PUBLIC_BETA_FILES`):**
  `account_server.py`, `account_store.py`, `ai_quota.py`, `ai_teacher.py`, `app_environment.py`, `auth_limits.py`, `config.py`, `email_sender.py`, `languages.py`, `lemmatize_quota.py`, `sync_http.py`, `ai/__init__.py`, `ai/base.py`, `ai/service.py`, `ai/openai_provider.py`.
- **Untouched 7-file peer modules:** `sync_store.py`, `listening.py`, `listening_content.py`, `reading_schema.py`, `text_utils.py`, `vocab_identity.py`, `vocabulary_model.py`.
- **Zero new pip dependencies:** All new PR #50 modules (`ai_quota.py`, `auth_limits.py`, `email_sender.py`) use Python stdlib only. Do **not** upgrade production OpenAI SDK (`3.20.0`).
- **Preserved byte-for-byte / untouched:**
  - `/etc/caddy/Caddyfile` and live `langstudyguard.com` website routing (`--public-beta` enforces `SKIP_CADDY=1`).
  - Existing Brevo operational notification scripts/timers, `/var/backups/language-guard`, `language-guard-accounts-backup.timer`, `language-guard-sync-backup.timer`, `language-guard-sync-verify.timer`, `language-guard-health-report.timer`, and `/opt/language-guard-offbox`.
  - Live `accounts.db` (migrated additively & idempotently to schema v2 on first use), `study_sync.db`, and `STUDY_SYNC_ENABLED`.
  - Desktop `v1.6.1` executable (no rebuild needed).

## 2. Pre-Deploy Prerequisites (Owner SSH on Hetzner VPS)

1. **Verify clean canonical `main` checkout** after PR #50 is approved and merged:
   ```bash
   git fetch origin && git checkout main && git pull --ff-only origin main
   ```
2. **Verify Caddy forwards real client IP without overwriting website routing:**
   Inspect `/etc/caddy/Caddyfile` (read-only first: `sudo grep -n -C 5 '127.0.0.1:8765' /etc/caddy/Caddyfile`). Confirm the existing `/api/*` `reverse_proxy 127.0.0.1:8765` block includes:
   ```caddy
   header_up X-Real-IP {remote_host}
   ```
   If absent, add ONLY that single line inside the existing `/api/*` proxy block, validate with `sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile`, and reload with `sudo systemctl reload caddy`. Do **not** overwrite `/etc/caddy/Caddyfile` with the repo template.
3. **Add Public Beta secrets & quota bounds to `/opt/language-guard/.env` (mode `0600`, owned by `guard:guard`):**
   - Generate a high-entropy secret (`>= 32` chars): `python3 -c "import secrets; print(secrets.token_hex(32))"` → set `OTP_HMAC_SECRET=<generated>`.
   - Set transactional email delivery (Resend EU `eu-west-1`, verified `notify.langstudyguard.com`):
     - `EMAIL_PROVIDER=resend`
     - `RESEND_API_KEY=<live Resend sending-only API key>`
     - `EMAIL_FROM=LangStudyGuard <noreply@notify.langstudyguard.com>`
     - `EMAIL_REPLY_TO=mrbin12192003@gmail.com`
   - Confirm conservative spending & abuse defaults (or leave unset to use code defaults):
     - `PUBLIC_REGISTRATION_ENABLED=1`
     - `AI_GLOBAL_DAILY_LIMIT=600` (and verify Owner's OpenAI account monthly hard billing cap in OpenAI Dashboard)
     - `EMAIL_DAILY_LIMIT_REGISTER=60`
     - `EMAIL_DAILY_LIMIT_RECOVERY=30`
     - `TRUSTED_PROXY_IPS=127.0.0.1,::1`
   - Do **not** touch existing `OPENAI_API_KEY`, `STUDY_SYNC_ENABLED`, or Brevo credentials.

## 3. Bounded Production Deployment Command

Run as `root` via `sudo` from the clean repo checkout:

```bash
sudo bash deploy/hetzner/deploy_lemmatize_update.sh --public-beta --set-model gpt-6-luna
```

What the script enforces automatically (reusing PR #49 P1 + P2 privilege boundaries):
- Never executes `guard`-owned `/opt/language-guard/venv/bin/python` as `root`; all root helpers run via `/usr/bin/python3 -I` (stdlib-only).
- Runs staged import verification on an isolated `.py` copy under `guard` BEFORE mutating `/opt/language-guard` (confirming `SCHEMA_VERSION == 2`, all 15 modules, `gpt-6-luna` kwargs, and zero DB files created on import).
- Creates root-only `0700` backup dir under `/var/backups/language-guard-admin/updates/<timestamp>-XXXXXX`, backs up replaced `.py` files, backs up `.env` (`0600`), and takes a WAL-safe online SQLite disaster snapshot of `accounts.db` into `accounts-pre-migration.db` (`0600`, excluded from `manifest.txt`).
- Writes all 15 files + updated `.env` under dropped `guard` privileges via `dir_fd + O_NOFOLLOW + lstat + atomic renameat` with SHA-256 verification.
- Restarts ONLY `language-guard.service` (does not touch `caddy.service`), verifies HTTP `200` on `/` and `401` on all 10 authenticated endpoints, and verifies effective runtime model `gpt-6-luna` (`reasoning_effort=none`) via `/proc/<MainPID>/environ` allowlisted non-secret keys (never calling `systemctl show -p Environment`).

Record the printed `backup=/var/backups/language-guard-admin/updates/<backup-id>` path immediately.

## 4. `scrypt`-Safe Pause & Rollback Decision Tree

**CRITICAL INVARIANT:** Never discard newly registered accounts, stable `user_id`s, or `study_sync.db` during ordinary rollback, and never downgrade `account_store.py` to PBKDF2-only when `scrypt` users exist.

1. **Need to stop new signups quickly (incident / email spam / abuse) WITHOUT breaking existing users?**
   - Set `PUBLIC_REGISTRATION_ENABLED=0` in `/opt/language-guard/.env` and run `sudo systemctl restart language-guard.service`.
   - `/api/register` and `/api/resend-verification` return `503`, while existing legacy PBKDF2 users, new `scrypt` users, `/api/login`, `/api/password-reset/*`, Cloud Sync, and AI remain 100% operational.
2. **Need to stop AI spending immediately?**
   - Set `AI_EMERGENCY_DISABLE=1` in `/opt/language-guard/.env` and restart `language-guard.service`. All 5 AI routes fail closed with `503` while auth and Cloud Sync stay online.
3. **Need to roll back backend code when NO `scrypt` users have registered yet (`scrypt_count == 0`):**
   ```bash
   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback /var/backups/language-guard-admin/updates/<backup-id>
   ```
   Restores all 15 files + `.env` (`gpt-4o-mini`), removes newly added files (`ai_quota.py`, `auth_limits.py`, `email_sender.py`), and leaves live `accounts.db` and `study_sync.db` untouched.
4. **Need to roll back backend code AFTER `scrypt` users have registered (`scrypt_count > 0`):**
   - Plain `--rollback <backup-id>` **fails closed** with `ROLLBACK_BLOCKED_SCRYPT_ACCOUNTS` before mutating any file.
   - To roll back `account_server.py`, `sync_http.py`, AI/model files, and `.env` while keeping `scrypt` + PBKDF2 logins intact:
     ```bash
     sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback /var/backups/language-guard-admin/updates/<backup-id> --keep-account-store
     ```
   - Live `accounts.db` (all legacy + new `scrypt` accounts & stable `user_id`s) and `study_sync.db` remain 100% intact. `accounts-pre-migration.db` is strictly for catastrophic DB corruption recovery, never ordinary code rollback.

## 5. Owner-Controlled Live Verification Checklist

Execute ONLY after deployment completes with `POST_DEPLOY_OK: mode=public-beta skip_caddy=1`, using a dedicated Owner test email (never modifying real learner accounts):

| # | Check | Verification Steps | Expected Pass Criteria |
|---|-------|--------------------|------------------------|
| 1 | **Real Resend OTP delivery** | Call `POST /api/register` with Owner test email + password (`>=10` chars). | HTTP `200` with `tx_id`; real email arrives from `LangStudyGuard <noreply@notify.langstudyguard.com>` (`reply-to: mrbin12192003@gmail.com`) with 6-digit OTP; DKIM/SPF PASS in mail headers; no tracking pixel or click-redirect wrapper; Resend EU dashboard logs delivery. |
| 2 | **Registration & verification** | Call `POST /api/verify-email` with wrong code once, then correct 6-digit OTP; repeat `POST /api/register` for same email. | Wrong code → `400`; correct OTP → `200` returning `token`, `user_id`, `email_verified: true`, `plan_tier: "beta_pilot"`, `ai_enabled: true`, `sync_enabled: true`; duplicate `/api/register` returns identical `200` privacy-preserving shape without sending email or leaking existence. |
| 3 | **Same account on Website + Desktop `v1.6.1`** | Log in with the newly registered email + password on `langstudyguard.com` AND in installed Desktop `v1.6.1`. | Both receive valid tokens with the **exact same `user_id`**; Desktop `session_still_valid()` succeeds and creates **0 rows** in `ai_quota.db`; legacy PBKDF2 pilot account also still logs in cleanly. |
| 4 | **Password reset & session revocation** | Request `/api/password-reset/request` → receive reset OTP → call `/api/password-reset/confirm` with a new password. Test old Website token and old Desktop `v1.6.1` token. | Reset succeeds (`200`); **both** old Website token (`/api/session`) and old Desktop `v1.6.1` token (`session_still_valid()`) immediately receive `401` and are revoked; new password logs in cleanly on both clients. |
| 5 | **Cloud Sync & all 5 AI features** | With the verified test account, sync a test vocabulary word (`/api/sync/*` or Desktop `v1.6.1` sync) and exercise `/api/grade`, `/api/reading`, `/api/listening`, `/api/enrich`, and `/api/lemmatize` (Reading `AI refine`). | Cloud Sync round-trips cleanly (`study_sync.db` isolated from `accounts.db`); all 5 AI endpoints return valid `200` responses served by `gpt-6-luna` (`reasoning_effort=none`) with bounded output tokens; Desktop `v1.6.1` Reading `AI refine` succeeds end-to-end. |
| 6 | **Rate limits, AI spending protection & Brevo ops** | (a) Verify `X-Real-IP` is logged/used (no spoofed `X-Forwarded-For` bypass); (b) trigger bounded rate limit on a throwaway test subject (`429`); (c) verify `ai_quota.db` & `auth_limits.db` recorded events and test `AI_EMERGENCY_DISABLE=1` briefly (confirm `503` on AI while `/api/session` stays `200`, then remove `AI_EMERGENCY_DISABLE` and restart); (d) check existing Brevo health-report timer & backup timers (`systemctl list-timers 'language-guard*'`). | Rate limits enforce `429`; kill switch enforces `503` fail-closed on AI while keeping auth/sync up; OpenAI monthly billing cap verified in OpenAI Dashboard; Brevo ops alerts, `/etc/caddy/Caddyfile` website routing, and all existing `language-guard*.timer` units remain active and untouched. |

After completing live verification, record the timestamped verification checkpoint in `.ai/current_state.md` and `.ai/agent_playbook/ACTIVE_HANDOFF.md`, then run Personal AI Brain sync (`sync-brain.cmd`).
