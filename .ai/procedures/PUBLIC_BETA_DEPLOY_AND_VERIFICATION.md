# Public Beta Backend Upgrade, Private Smoke, Activation, Pause & Recovery Procedure

> Status:
> - **Live Production VPS (Deployed):** PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50) is **ALREADY DEPLOYED** on production at canonical `main` `1bab9a279188065e33fb214b66cf3f9296d47e64` with verified Public Beta accounts, durable root activation marker (`/var/backups/language-guard-admin/public-beta-activated.marker`), Resend credentials (`RESEND_API_KEY`, `EMAIL_PROVIDER=resend`), `OTP_HMAC_SECRET`, existing website routing (`/etc/caddy/Caddyfile`), `OPENAI_MODEL=gpt-6-luna` (OpenAI SDK `3.20.0`), and **`PUBLIC_REGISTRATION_ENABLED=0`** (public signup CLOSED).
> - **PR [#51](https://github.com/nguyenthaibinh19/EnglishApp/pull/51) (Merged / Undeployed):** Branch `feat/public-beta-privacy-and-age-closure` (impl `5a5e8742eca8abe8b81088790a5a2d6cc55436e3` + recovery closures `d2b88f5b603866fd4680b25d19b189107ce84661`, `14078cade23d9c1749014d3d0b7bb0b5a066ea65`, `TECH LEAD ACCEPTED` at review HEAD `333c6da2ac52bcb853bf29f13db9164514802a9c`, merge commit `f90176cadc05f693d65ce927205c2f834ace40a9`) adds server-side **18+** registration attestation (`"age_confirmed_18_plus": true`), OpenAI `store=False` on official endpoints, monotonic non-reusable `user_id` allocation + `erased_user_ids` ledger + `erase_account_records()` GDPR erasure helper, and Beta-to-Beta upgrade/recovery verification. **PR #51 production upgrade: NOT STARTED. PR #51 live verification: PENDING. Public registration: CLOSED.**
> - **Coordinated Website Dependency:** Before opening public registration after PR #51 deploys, `langstudyguard-web` must ship its coordinated **18+** update submitting `"age_confirmed_18_plus": true` on `POST /api/register` and updating visible eligibility copy to **18+**.
> - **Compliance Status (2026-12-21):** Hetzner, Resend, and OpenAI DPAs executed & reviewed by Owner (kept offline; never committed to Git); OpenAI API data sharing disabled across all three categories; `OpenAIProvider` explicitly sets `store=False` on official OpenAI endpoints (distinct from OpenAI's DPA/API abuse-monitoring retention — see Section 6).
> - **Authorization Rule:** A documented procedure does not authorize execution. PR #51 is approved and merged; the production upgrade still requires explicit Owner SSH execution (Section 2A).

## 1. Upgrade Scope & Preserved Production State (Public Beta → Public Beta)

Because production already runs PR #50 (`1bab9a279188065e33fb214b66cf3f9296d47e64`), deploying PR #51 is a **compatible Public-Beta-to-Public-Beta backend upgrade**, NOT a first-time deployment.

Running `--public-beta` updates **only** the bounded 15-file Python closure in `/opt/language-guard`:

- **Updated 15-file closure (`PUBLIC_BETA_FILES`):**
  `account_server.py`, `account_store.py`, `ai_quota.py`, `ai_teacher.py`, `app_environment.py`, `auth_limits.py`, `config.py`, `email_sender.py`, `languages.py`, `lemmatize_quota.py`, `sync_http.py`, `ai/__init__.py`, `ai/base.py`, `ai/service.py`, `ai/openai_provider.py`.
- **Untouched 7-file peer modules:** `sync_store.py`, `listening.py`, `listening_content.py`, `reading_schema.py`, `text_utils.py`, `vocab_identity.py`, `vocabulary_model.py`.
- **Zero new pip dependencies:** Python stdlib only. Production OpenAI SDK (`3.20.0`) remains untouched.
- **Preserved byte-for-byte / untouched during upgrade & compatible rollback:**
  - `/etc/caddy/Caddyfile` and live `langstudyguard.com` website routing (`--public-beta` enforces `SKIP_CADDY=1`).
  - Existing `/opt/language-guard/.env` secrets (`OPENAI_API_KEY`, `OPENAI_MODEL=gpt-6-luna`, `RESEND_API_KEY`, `OTP_HMAC_SECRET`, `EMAIL_PROVIDER=resend`, `EMAIL_FROM`, `EMAIL_REPLY_TO`, `PUBLIC_REGISTRATION_ENABLED=0`, `AI_GLOBAL_DAILY_LIMIT=600`, `STUDY_SYNC_ENABLED`, Brevo ops settings).
  - Live `accounts.db` (migrated additively & idempotently in place: adds `age_confirmed_18_plus`, `age_confirmed_at`, `erased_user_ids`, `last_allocated_user_id` high-water mark, and SQLite HWM triggers while preserving every existing legacy PBKDF2 and verified `scrypt$` account and `user_id`) and live `study_sync.db`.
  - Existing durable activation marker `/var/backups/language-guard-admin/public-beta-activated.marker` (`root:root`, `0600`).
  - Existing Brevo operational notification scripts/timers, `/var/backups/language-guard`, `language-guard-accounts-backup.timer`, `language-guard-sync-backup.timer`, `language-guard-sync-verify.timer`, `language-guard-health-report.timer`, and `/opt/language-guard-offbox`.
  - Desktop `v1.6.1` executable (no rebuild required).

## 2. Stage 1 — Pre-Upgrade Verification & Dark Upgrade (`PUBLIC_REGISTRATION_ENABLED=0`)

1. **Pull clean canonical `main` after PR #51 is approved & merged, and verify the exact merged commit SHA:**
   ```bash
   git fetch origin && git checkout main && git pull --ff-only origin main
   git rev-parse HEAD
   ```
   *(Verify `HEAD` matches the exact Tech Lead–approved PR #51 merge commit recorded in `.ai/current_state.md` before executing.)*
2. **Read-only pre-upgrade check on existing production state (do NOT rotate or overwrite existing secrets or Caddy):**
   - Verify `/var/backups/language-guard-admin/public-beta-activated.marker` exists (`root:root`, `0600`).
   - Verify `/etc/caddy/Caddyfile` still contains `header_up X-Real-IP {remote_host}` inside the `/api/*` `reverse_proxy 127.0.0.1:8765` block (`sudo grep -n -C 8 '127.0.0.1:8765' /etc/caddy/Caddyfile`). Do **not** overwrite `/etc/caddy/Caddyfile`.
   - Confirm `/opt/language-guard/.env` (mode `0600`, `guard:guard`) still has `PUBLIC_REGISTRATION_ENABLED=0`, `OPENAI_MODEL=gpt-6-luna`, `EMAIL_PROVIDER=resend`, `RESEND_API_KEY`, `OTP_HMAC_SECRET`, `AI_GLOBAL_DAILY_LIMIT=600`, `EMAIL_DAILY_LIMIT_REGISTER=60`, `EMAIL_DAILY_LIMIT_RECOVERY=30`, `TRUSTED_PROXY_IPS=127.0.0.1,::1`, and `AI_EMERGENCY_DISABLE=0`.
3. **Execute bounded Beta-to-Beta dark upgrade (signup stays disabled):**
   ```bash
   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --public-beta
   ```
   *(Omit `--set-model`; production already runs `gpt-6-luna`. Record the printed `backup=/var/backups/language-guard-admin/updates/<backup-id>` path for compatible Beta-to-Beta rollback if ever needed.)*
4. **Verify dark-upgrade baseline (signup still closed, existing accounts & services healthy):**
   - After the first sign-in, confirm `/opt/language-guard/accounts.identity-ledger.json` exists (`guard:guard`, `0600`) and `sudo journalctl -u language-guard.service` has no `account creation blocked` line. The first upgrade creates this file from the highest ID found in `accounts.db`, `study_sync.db`, `ai_quota.db` and `lemmatize_quota.db`; if one of them cannot be read, account creation stays blocked until it can.
   - Confirm `POST https://langstudyguard.com/api/register`, `/api/verify-email`, and `/api/resend-verification` all return HTTP `503` (`"Public registration is currently disabled."`).
   - Confirm existing verified Public Beta accounts (`scrypt$`) and legacy PBKDF2 accounts still log in cleanly with unchanged `user_id`s, Desktop `v1.6.1` `session_still_valid()` consumes **0 rows** in `ai_quota.db`, Cloud Sync operates unchanged, and all 5 AI endpoints respond `200` on `gpt-6-luna`.
   - Confirm Caddy `X-Real-IP` forwarding remains intact at the Caddy boundary (client-spoofed `X-Forwarded-For` / `X-Real-IP` headers are ignored).

## 2A. Pinned Owner SSH Procedure — PR #51 Dark Upgrade (NOT EXECUTED)

Owner-only. Run the blocks in order, in one SSH session (`bash`), and stop at the first unexpected result. Nothing here opens registration, edits `.env` or Caddy, or changes the model. Blocks A and B only read production (B also writes a root-only baseline folder); block C is the upgrade.

**Pins**
- Currently deployed: `1bab9a279188065e33fb214b66cf3f9296d47e64` (PR #50)
- PR #51 merge commit, which fixes the product code: `f90176cadc05f693d65ce927205c2f834ace40a9`
- Final canonical `main`: the documentation commit directly on top of it. A commit cannot contain its own SHA, so take it from the merge handoff report.

**A. Pin the source** (in a clean root- or admin-owned checkout on the VPS; never one that `guard` can write to)
```bash
cd <CLEAN_ENGLISHAPP_CHECKOUT>
OLD=1bab9a279188065e33fb214b66cf3f9296d47e64
PRODUCT=f90176cadc05f693d65ce927205c2f834ace40a9
TARGET=<FINAL_MAIN_SHA>
git fetch origin
[ "$(git rev-parse origin/main)" = "$TARGET" ] && echo MAIN_PIN_OK || echo "STOP: main is not the approved SHA"
git checkout --detach "$TARGET"
[ -z "$(git status --porcelain)" ] && echo TREE_CLEAN || echo "STOP: checkout is not clean"
git diff --quiet "$PRODUCT" "$TARGET" -- app tests deploy && echo PRODUCT_PIN_OK || echo "STOP: product code differs"
bash -n deploy/hetzner/deploy_lemmatize_update.sh && echo SYNTAX_OK
```

**B. Pre-upgrade checks and baseline** (no secret values are printed)
```bash
APP=/opt/language-guard
BASE=/var/backups/language-guard-admin/pr51-preupgrade
MARKER=/var/backups/language-guard-admin/public-beta-activated.marker
FILES="account_server.py account_store.py ai_quota.py ai_teacher.py app_environment.py auth_limits.py config.py email_sender.py languages.py lemmatize_quota.py sync_http.py ai/__init__.py ai/base.py ai/service.py ai/openai_provider.py"
for f in $FILES; do sudo cat "$APP/$f" | cmp -s - <(git show "$OLD:app/$f") || echo "STOP: $f is not the PR #50 version"; done; echo CODE_COMPARED
systemctl is-active language-guard.service caddy.service
sudo stat -c '%U:%G %a %n' "$MARKER" "$APP/.env"     # root:root 600, then guard:guard 600
sudo grep -E '^(PUBLIC_REGISTRATION_ENABLED|OPENAI_MODEL|EMAIL_PROVIDER|AI_GLOBAL_DAILY_LIMIT|AI_EMERGENCY_DISABLE|EMAIL_DAILY_LIMIT_REGISTER|EMAIL_DAILY_LIMIT_RECOVERY|TRUSTED_PROXY_IPS)=' "$APP/.env"
for k in OPENAI_API_KEY RESEND_API_KEY OTP_HMAC_SECRET; do sudo grep -qE "^$k=.+" "$APP/.env" && echo "$k present" || echo "STOP: $k missing"; done
sudo grep -n -C 8 '127.0.0.1:8765' /etc/caddy/Caddyfile     # must contain header_up X-Real-IP {remote_host}
systemctl list-timers 'language-guard*' --no-pager
df -h /var/backups /opt
sudo test -e "$APP/accounts.identity-ledger.json" && echo "STOP: a ledger already exists before PR #51"

db_state() { sudo -u guard /usr/bin/python3 -I - <<'PY'
import hashlib, sqlite3
db = sqlite3.connect("file:/opt/language-guard/accounts.db?mode=ro", uri=True)
ids = [row[0] for row in db.execute("SELECT id FROM users ORDER BY id")]
print("quick_check", db.execute("PRAGMA quick_check").fetchone()[0])
print("users", len(ids), "max_id", max(ids, default=0), "ids_sha256", hashlib.sha256(repr(ids).encode()).hexdigest())
PY
}
sudo install -d -o root -g root -m 0700 "$BASE"
sudo sha256sum /etc/caddy/Caddyfile "$APP/.env" "$MARKER" | sudo tee "$BASE/files.sha256" >/dev/null
db_state | sudo tee "$BASE/db.txt"
```
Continue only if there is no `STOP`, both services are `active`, `PUBLIC_REGISTRATION_ENABLED=0`, `OPENAI_MODEL=gpt-6-luna`, and `quick_check ok`.

**C. Dark upgrade, with the backup path captured**
```bash
set -o pipefail
sudo bash deploy/hetzner/deploy_lemmatize_update.sh --public-beta 2>&1 | sudo tee "$BASE/deploy.log"; echo "exit=$?"
BACKUP=$(sudo sed -n 's/^POST_DEPLOY_OK: .*backup=//p' "$BASE/deploy.log" | tail -1)
echo "$BACKUP" | sudo tee "$BASE/backup-path.txt"
sudo ls -la "$BACKUP" && sudo cat "$BACKUP/manifest.txt"
```
Do not add `--set-model`. Expect `exit=0`, `POST_DEPLOY_OK: mode=public-beta skip_caddy=1`, a non-empty path, 15 `REPLACED` lines and `accounts-pre-migration.db`. If the script fails after it starts copying, it rolls back by itself; keep `deploy.log`, stop and report. Do not run it again.

**D. Preserved state and closed registration**
```bash
sudo sha256sum -c "$BASE/files.sha256"               # Caddyfile, .env and marker all OK
db_state | sudo diff "$BASE/db.txt" - && echo ACCOUNTS_UNCHANGED
systemctl is-active language-guard.service caddy.service
systemctl list-timers 'language-guard*' --no-pager   # same timers as in B
for host in http://127.0.0.1:8765 https://langstudyguard.com; do for r in register verify-email resend-verification; do
  curl -s -o /dev/null -w "%{http_code} $host/api/$r\n" -X POST "$host/api/$r" -H 'Content-Type: application/json' -d '{}'
done; done                                           # all six must be 503
```

**E. Identity ledger.** The ledger is created the first time the new code opens `accounts.db`. Sign in once with an existing Owner account on the website or Desktop `v1.6.1`, then:
```bash
sudo stat -c '%U:%G %a %n' /opt/language-guard/accounts.identity-ledger.json     # guard:guard 600
sudo journalctl -u language-guard.service --since "1 hour ago" --no-pager | grep 'account creation blocked' && echo "STOP: ledger not trusted"
sudo -u guard /usr/bin/python3 -I - <<'PY'
import json, sqlite3
ledger = json.load(open("/opt/language-guard/accounts.identity-ledger.json", encoding="utf-8"))
db = sqlite3.connect("file:/opt/language-guard/accounts.db?mode=ro", uri=True)
linked = db.execute("SELECT value FROM schema_meta WHERE key = 'identity_ledger_id'").fetchone()
trigger = db.execute("SELECT 1 FROM sqlite_master WHERE type = 'trigger' AND name = 'trg_users_require_reserved_id'").fetchone()
max_id = db.execute("SELECT COALESCE(MAX(id), 0) FROM users").fetchone()[0]
ok = bool(linked and linked[0] == ledger["ledger_id"] and trigger and ledger["high_water_mark"] >= max_id)
print("high_water_mark", ledger["high_water_mark"], "max_id", max_id, "LEDGER_OK" if ok else "STOP: ledger check failed")
PY
```
Never create or edit the ledger by hand. If the check fails, leave registration closed and report. Then run the remaining baseline checks in Section 2 step 4 and leave `PUBLIC_REGISTRATION_ENABLED=0`.

**F. Compatible rollback, only if needed**
```bash
BACKUP=$(sudo cat /var/backups/language-guard-admin/pr51-preupgrade/backup-path.txt)
sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback "$BACKUP"     # same checkout, still at $TARGET
```
Expect `ACCOUNT_CREATION_GUARD_CHECKED`, then `ROLLBACK_COMPLETE`. If it stops with `no files were changed`, do not force it. PR #50 then runs in the restricted mode described in Section 5 step 3: no account creation, no erasure, no `accounts.db` restore. Never restore `accounts-pre-migration.db` as part of a rollback, and keep the identity ledger in place. Then repeat block D.

## 3. Stage 2 — Owner-Authorized Private Live Smoke for PR #51 (With Real Edge Access Restriction)

Temporarily setting `PUBLIC_REGISTRATION_ENABLED=1` alone does **not** make a live smoke private. Before opening registration publicly with the 18+-updated `langstudyguard-web` release, enforce a temporary Caddy edge allowlist restricted ONLY to the 3 signup endpoints while preserving the existing durable activation marker:

1. **Confirm the durable activation marker is present** (`/var/backups/language-guard-admin/public-beta-activated.marker`; idempotent check: `sudo ls -la /var/backups/language-guard-admin/public-beta-activated.marker`).
2. **Apply temporary Caddy edge access restriction ONLY for `/api/register`, `/api/verify-email`, and `/api/resend-verification`:**
   - Back up live Caddyfile first (root-only `0600`):
     ```bash
     sudo install -o root -g root -m 0600 /etc/caddy/Caddyfile /var/backups/language-guard-admin/Caddyfile.pre-smoke.bak
     ```
   - Inside the existing `langstudyguard.com` site block in `/etc/caddy/Caddyfile` (placed **before** `reverse_proxy /api/* 127.0.0.1:8765`, without touching website routes, `/api/login`, `/api/session`, `/api/password-reset/*`, `/api/sync/*`, AI routes, `header_up X-Real-IP {remote_host}`, or Brevo operational alerts), add ONLY this temporary matcher using the Owner's verified public IP (`<OWNER_PUBLIC_IP>/32`). In Caddyfile v2 syntax, `header` is a separate matched directive (not a subdirective inside `respond`):
     ```caddy
     @public_beta_signup_smoke_gate {
         path /api/register /api/verify-email /api/resend-verification
         not remote_ip <OWNER_PUBLIC_IP>/32
     }
     header @public_beta_signup_smoke_gate Content-Type "application/json; charset=utf-8"
     header @public_beta_signup_smoke_gate Cache-Control "no-store"
     respond @public_beta_signup_smoke_gate `{"error":"Public registration is currently closed."}` 503 {
         close
     }
     ```
   - Validate and reload Caddy:
     ```bash
     sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile && sudo systemctl reload caddy
     ```
   - **Verify edge isolation from a non-Owner IP** (e.g. mobile cellular): confirm `POST https://langstudyguard.com/api/register`, `/api/verify-email`, and `/api/resend-verification` return HTTP `503` at Caddy, while `/api/login`, `/api/session`, `/api/password-reset/request`, `/api/sync/*`, AI routes, and website pages continue operating normally.
3. **Only after step 2 passes:** set `PUBLIC_REGISTRATION_ENABLED=1` in `/opt/language-guard/.env` and run `sudo systemctl restart language-guard.service` to open signup ONLY to `<OWNER_PUBLIC_IP>/32`.
4. **Run all 6 live verification checks** from `<OWNER_PUBLIC_IP>` using a dedicated Owner test email (never modifying or deleting real learner accounts):

| # | Check | Verification Steps | Expected Pass Criteria |
|---|-------|--------------------|------------------------|
| 1 | **18+ gate, data minimization & Resend OTP** | (a) `POST /api/register` omitting `age_confirmed_18_plus` or with `false` → HTTP `400`, 0 emails; (b) `POST /api/register` with `date_of_birth` → HTTP `400`; (c) `POST /api/register` with Owner test email + password (`>=10` chars) + `"age_confirmed_18_plus": true`. | Unconfirmed/DOB payloads rejected `400`; valid 18+ signup returns `200` (`tx_id`); real email arrives from `LangStudyGuard <noreply@notify.langstudyguard.com>` (`reply-to: mrbin12192003@gmail.com`), 6-digit OTP, DKIM/SPF PASS, zero tracking links. |
| 2 | **Registration, verification & pause check** | (a) Verify wrong OTP (`400`) then valid OTP (`200`); (b) check `SessionObject` includes `"age_confirmed_18_plus": true` and UTC `"age_confirmed_at"`; (c) repeat `/api/register` on same email → identical `200` privacy-preserving shape, 0 emails; (d) verify `/api/resend-verification` returns uniform `200` within cooldown. | Verified test account gets `email_verified: true`, `age_confirmed_18_plus: true`, `plan_tier: "beta_pilot"`, `ai_enabled: true`, `sync_enabled: true`. |
| 3 | **Same account on 18+-updated Website + Desktop `v1.6.1`** | Log in with the newly registered email + password on `langstudyguard.com` (coordinated 18+ website release) AND in installed Desktop `v1.6.1`. | Exact same `user_id` on both; Desktop `session_still_valid()` succeeds with **0 rows** added to `ai_quota.db`; existing PR #50 and legacy PBKDF2 accounts still log in cleanly. |
| 4 | **Password reset & session revocation** | Request `/api/password-reset/request` → confirm `/api/password-reset/confirm` with new password. Test old Web + old Desktop `v1.6.1` tokens. | Both old tokens immediately return `401`; new password logs in cleanly on both Website and Desktop `v1.6.1`. |
| 5 | **Cloud Sync & all 5 AI features (`store=False`)** | With the test account, sync a test word and exercise `/api/grade`, `/api/reading`, `/api/listening`, `/api/enrich`, and `/api/lemmatize`. | Cloud Sync round-trips cleanly (`study_sync.db` separate from `accounts.db`); all 5 AI endpoints return valid `200` on `gpt-6-luna` with `store=False` and zero stored completions in OpenAI Dashboard. |
| 6 | **Rate limits, AI kill switch & ops timers** | (a) Confirm `AI_GLOBAL_DAILY_LIMIT=600` in `.env` and test `AI_EMERGENCY_DISABLE=1` briefly (`503` on AI while `/api/session` stays `200`, then reset to `0` and restart); (b) check `systemctl list-timers 'language-guard*'`; (c) confirm Owner OpenAI billing enforcement settings directly in OpenAI Dashboard (never assume an unverified dollar cap is enforced). | `429` rate limits, `503` kill switch, Brevo ops alerts, `/etc/caddy/Caddyfile` website routing, and all backup/health timers remain healthy and untouched. |

## 4. Stage 3 — Explicit Public Activation Gate (or Return to Paused State)

- **If NOT opening publicly immediately after smoke:**
  1. Set `PUBLIC_REGISTRATION_ENABLED=0` in `/opt/language-guard/.env` and run `sudo systemctl restart language-guard.service`.
  2. Remove the temporary `@public_beta_signup_smoke_gate` block from `/etc/caddy/Caddyfile`, validate (`sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile`), and reload (`sudo systemctl reload caddy`).
  3. Confirm `/api/register`, `/api/verify-email`, and `/api/resend-verification` return `503` from backend while `/var/backups/language-guard-admin/public-beta-activated.marker` remains intact.
- **If opening publicly after ALL 6 Stage 2 checks pass, the coordinated 18+ `langstudyguard-web` release is live, and Owner approves:**
  1. Confirm `PUBLIC_REGISTRATION_ENABLED=1` in `/opt/language-guard/.env` (`language-guard.service` active) and durable marker intact.
  2. Remove **only** the temporary `@public_beta_signup_smoke_gate` block from `/etc/caddy/Caddyfile` (preserving `header_up X-Real-IP {remote_host}` and all website/API routing), validate with `sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile`, and reload with `sudo systemctl reload caddy`.
  3. Confirm public `/api/register` enforces `"age_confirmed_18_plus": true` and website signup flow is live.
  4. Record the live upgrade & verification checkpoint in `.ai/current_state.md` and `.ai/agent_playbook/ACTIVE_HANDOFF.md`, then run Personal AI Brain sync (`sync-brain.cmd`).

## 5. Stage 4 — Pause, Emergency Controls & Compatible Beta-to-Beta Recovery Policy

**CRITICAL INVARIANT:** Production already has `/var/backups/language-guard-admin/public-beta-activated.marker` and verified Public Beta accounts. Downgrading to any **pre-Public-Beta** backend is **PERMANENTLY FORBIDDEN** and fails closed (`ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE`). The removed `--keep-account-store` flag is also rejected fail-closed.

1. **Pause new public signups immediately (non-destructive, preferred incident control):**
   - Set `PUBLIC_REGISTRATION_ENABLED=0` in `/opt/language-guard/.env` and run `sudo systemctl restart language-guard.service`.
   - Immediately blocks `/api/register`, `/api/verify-email` (including previously pending registrations), and `/api/resend-verification` (`503`) while keeping existing PBKDF2 and `scrypt` logins, password recovery, Cloud Sync, and AI 100% online.
2. **Stop AI spending immediately (non-destructive kill switch):**
   - Set `AI_EMERGENCY_DISABLE=1` in `/opt/language-guard/.env` and restart `language-guard.service`. All 5 AI routes fail closed (`503`) while auth and Cloud Sync stay online.
   - Server-side `AI_GLOBAL_DAILY_LIMIT=600` (`ai_quota.db`) and `AI_EMERGENCY_DISABLE=1` are the verified application-layer spending controls. Do **not** treat an unverified OpenAI dollar budget (e.g. \$50) as a verified hard cap unless billing enforcement is explicitly confirmed in the OpenAI Dashboard.
3. **Compatible Public-Beta-to-Public-Beta rollback (e.g. PR #51 back to deployed PR #50 `1bab9a279188`):**
   ```bash
   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback /var/backups/language-guard-admin/updates/<backup-id>
   ```
   - Stops `language-guard.service` before inspecting state; validates that the backup preserves `ai_quota.py`, `auth_limits.py`, `scrypt$` `account_store.py`, and guarded `account_server.py`; restores only the backed-up code files; verifies the **actual** backed-up `OPENAI_MODEL` (`gpt-6-luna`); preserves live `accounts.db`, `study_sync.db`, all `user_id`s (including post-upgrade accounts and additive columns/triggers), `.env` secrets, Caddyfile, and durable activation marker.
   - **PR #50 after a rollback is a restricted recovery mode.** Existing accounts can sign in, sync and reset passwords. Web sign-up (`/api/verify-email`) and `account_server.py add` cannot create an account: a trigger inside `accounts.db` aborts the insert, whatever `PUBLIC_REGISTRATION_ENABLED` says. PR #50 reports this as "account already exists" / "could not be completed". The script prints `ACCOUNT_CREATION_GUARD_CHECKED`, or stops with `no files were changed` if it cannot confirm the trigger.
   - **Do not erase an account while PR #50 is running.** PR #50 has no erasure code. Raw SQL is not blocked by the database, is unsupported, and leaves companion data behind. Deploy PR #51 or later first; creation and erasure then work again.
   - **Do not restore an `accounts.db` snapshot while PR #50 is running.** PR #50 does not read the identity ledger, and a snapshot from before PR #51 has no trigger. Deploy PR #51 or later first.
   - **NEVER restore `accounts-pre-migration.db` during ordinary rollback.** `accounts-pre-migration.db` (`root:root`, `0600`, excluded from `manifest.txt`) is strictly a last-resort disaster archive for catastrophic SQLite file corruption.
4. **Preferred recovery after public activation:** Keep `PUBLIC_REGISTRATION_ENABLED=0` and/or `AI_EMERGENCY_DISABLE=1` as needed and deploy a targeted forward fix via `--public-beta`.

## 6. Retention Classification & Safe Manual GDPR Access / Deletion Procedure

- **Controller & Contact:** Independent individual developer in the Netherlands (`mrbin12192003@gmail.com`). Signed DPAs (Hetzner, Resend, OpenAI — executed 2026-12-21) and private controller details are stored offline by the Owner and **never** committed to Git.
- **Exact Retention Classification (Never conflate count-based, time-based, archive, and processor retention):**
  1. **Rolling local database backups — COUNT-BASED retention (NOT guaranteed 14-day wall-clock expiry):**
     - `deploy/hetzner/backup_accounts.py` retains the **14 newest** `0600` SQLite snapshots (`KEEP = 14`) in `/var/backups/language-guard`. If the backup timer runs less than daily or is paused/triggered manually, older snapshots can remain on disk longer than 14 calendar days. Do **not** claim all backups automatically expire within 14 calendar days unless time-based pruning is implemented and verified.
  2. **Actual time-based pruning (verified in source code):**
     - `ai_quota.db` (`ai_window_hits`, `ai_daily_user_usage`, `ai_daily_route_usage`, `ai_daily_combined_usage`), `lemmatize_quota.db` (`window_hits`, `daily_user_usage`, `daily_global_usage`), and `auth_limits.db` (`email_daily_usage`): rows older than **14 days** (`keep_days=14`) are pruned automatically on subsequent requests.
     - `auth_limits.db` (`auth_hits`): stores SHA-256 bucket digests only and prunes expired timestamps per bucket on next access.
     - `pending_registrations`: expired rows older than **24 hours** past expiry are pruned on subsequent registrations.
  3. **Offsite backups (Phase 18B.9):**
     - Currently **PAUSED / NOT CONFIGURED** (Google Drive not configured; no active offsite upload schedule).
  4. **Root-owned pre-migration / deployment archives:**
     - `/var/backups/language-guard-admin/updates/<backup-id>/accounts-pre-migration.db` (`root:root`, `0600`, excluded from `manifest.txt`) is **NOT automatically rotated** by `backup_accounts.py`. The Owner must manually review and securely delete (`shred -u` / `rm`) superseded pre-migration DB archives on a documented maintenance schedule (e.g. within 14–30 days after upgrade stability is confirmed) so erased user data does not linger indefinitely in root-owned archives.
  5. **OpenAI processor handling (three distinct controls):**
     - **Data sharing / training:** Disabled across all three categories in OpenAI org settings (Owner-verified 2026-12-21).
     - **API content storage:** Disabled via explicit `store=False` in `OpenAIProvider._build_chat_kwargs()` on official OpenAI endpoints (zero account PII, passwords, OTPs, or tokens sent in AI payloads).
     - **Abuse-monitoring retention:** Standard OpenAI API abuse-monitoring retention (governed by OpenAI's executed DPA and API data-usage policy) still applies independently of `store=False` and data-sharing settings; Privacy Notice disclosures must reflect this accurately rather than claiming "zero retention".
- **GDPR Article 12 Response Deadline & Request Intake:**
  - Statutory deadline: **one month** from receipt of a valid request (with applicable GDPR Article 12(3) extension/legal exceptions documented in the Privacy Notice).
  - **Operational note:** `POST /api/account/data-request` records a row in `accounts.db::data_requests` (`status='received'`, rate-limited `5/24h` per `user_id`) and returns `mrbin12192003@gmail.com`, but does **not** automatically email the Owner. Owner must run a regular weekly check (read-only) in addition to monitoring `mrbin12192003@gmail.com`:
    ```bash
    sudo -u guard sqlite3 -readonly /opt/language-guard/accounts.db \
      "SELECT id, user_id, request_type, status, created_at FROM data_requests WHERE status != 'completed' ORDER BY id;"
    ```
  - **Identity verification & secure handling:** For email-only requests (not authenticated via `/api/account/data-request`), verify requester ownership via the verified account email before disclosing or erasing data. Deliver access exports securely (never via unencrypted public links) and delete temporary export files immediately after delivery.
- **Safe Manual Access Export Procedure:**
  - Read-only export for verified `USER_ID`:
    - `accounts.db`: `users` row (excluding `password_hash` and `salt`), `data_requests` rows (excluding OTP hashes/salts and raw bearer session tokens).
    - `study_sync.db`: `vocabulary_entities`, `vocabulary_changes`, `learning_attempts`, `user_progress`, `progress_changes`, and `sync_meta` (`key = 'user_preferences_v1:<USER_ID>'`).
    - `ai_quota.db` & `lemmatize_quota.db`: pseudonymous daily/window usage rows for `user_id`.
  - Mark fulfilled request in `accounts.db`: `UPDATE data_requests SET status = 'completed' WHERE id = <REQ_ID>;`.
- **Safe Manual Erasure Procedure (offline, retryable):**
  - **NEVER** erase an account with bare `DELETE FROM users WHERE id = ?`: it leaves companion data behind. (The ID would still not be reused.)
  - Replace `USER_ID` and `ACCOUNT_EMAIL_OR_USERNAME`. The command refuses to run while the service is active, refuses an ID that does not belong to that account, and exits non-zero unless the erasure is complete:
    ```bash
    sudo systemctl stop language-guard.service
    systemctl is-active --quiet language-guard.service && echo "STOP: service is still running" || \
    sudo -u guard /opt/language-guard/venv/bin/python -c "
    import sys; sys.path.insert(0, '/opt/language-guard')
    import account_store
    result = account_store.erase_account_records(
        USER_ID,
        expected_identifier='ACCOUNT_EMAIL_OR_USERNAME',
        folder='/opt/language-guard',
        sync_db_path='/opt/language-guard/study_sync.db',
        ai_quota_db_path='/opt/language-guard/ai_quota.db',
        lemmatize_quota_db_path='/opt/language-guard/lemmatize_quota.db',
        auth_limits_db_path='/opt/language-guard/auth_limits.db',
    )
    print(result); sys.exit(0 if result['complete'] else 1)
    "
    ```
    If `STUDY_SYNC_DIR`, `AI_QUOTA_DIR`, `LEMMATIZE_QUOTA_DIR` or `AUTH_LIMITS_DIR` is set in `.env`, use those paths. If a database was never created, pass `absent_databases=('lemmatize_quota',)` (names: `study_sync`, `ai_quota`, `lemmatize_quota`, `auth_limits`) instead of its path.
  - Only after `'complete': True`: copy the ledger (below), then `sudo systemctl start language-guard.service`.
  - **If it fails:** nothing is reported complete. Keep the service stopped, repair the database named in the error, and run the same command again. A missing or corrupt database, or an identity ledger that is missing, damaged, foreign or older than the data, is caught before anything is deleted: put the correct file back and run the same command. If a later step fails, the account and its sessions are already gone, and `erasure_journal` keeps the hashed `auth_limits` bucket keys (never the email) so the retry finds everything. `account_store.list_pending_erasures()` lists unfinished ones. Running a completed erasure again is harmless.
  - The five databases are separate files, so this is **not** atomic across them; it is ordered to be repeatable. Stopping the service is what prevents concurrent writes. The final check detects rows written before it runs, not after.
- **Identity ledger (`/opt/language-guard/accounts.identity-ledger.json`):**
  - Holds the highest user ID ever allocated plus erased IDs and times. These are **pseudonymous operational records**, not anonymous data.
  - Never edit, delete or restore it together with `accounts.db`. The rolling backups do not include it.
  - Keep a root-only copy, taken while the service is stopped: `sudo install -o root -g root -m 0600 /opt/language-guard/accounts.identity-ledger.json /var/backups/language-guard-admin/`. A copy is only as good as its date: it does not know about accounts created after it was taken.
- **Disaster Restore Procedure (mandatory after restoring `accounts.db` or any companion database):**
  1. Keep `language-guard.service` **stopped**, with PR #51 or later deployed.
  2. Restore the snapshot over `accounts.db` (remove the old `accounts.db-wal` and `accounts.db-shm`). **Leave the live identity ledger in place.**
  3. Run this in the same way as the erasure command, with the same five paths and without `USER_ID` or `expected_identifier`: `account_store.reconcile_after_restore(folder=..., sync_db_path=..., ai_quota_db_path=..., lemmatize_quota_db_path=..., auth_limits_db_path=...)`.
  4. It raises the ID boundary to the ledger's value and erases every recorded erased ID again. Start the service only if it returns `'complete': True`.
  5. If it raises `ErasureIncompleteError`, the service stays stopped. If the message says `auth_limits (run again after ... UTC)`, see the `auth_limits.db` policy below.
  6. If it raises `IdentityRecoveryError`, the ledger is missing, damaged, foreign or older than the data. Do not start public sign-up and do not recreate the ledger by hand. There is deliberately no bypass: this needs an Owner and Tech Lead decision.
- **`auth_limits.db` restore policy:**
  - **Do not restore an old `auth_limits.db`.** It holds only short-lived rate-limit counters and is not in the rolling backups. Keep the live file.
  - Its rows are hashes of names and emails. After an erasure completes, those identifiers are gone on purpose, so an old copy cannot be searched for the erased person. Each finished erasure leaves a receipt (user ID and time only) in the live file; an old copy has no receipt.
  - If an old copy was restored, the recovery command removes only hits older than 24 hours, the longest rate-limit window, which no longer limit anything. If newer hits from before the erasure remain, it refuses and prints the time from which it can succeed. Keep the service stopped until then (at most 24 hours after the last such hit) and run it again. A copy more than 24 hours old finishes at once.
  - Starting from an empty `auth_limits.db` instead would avoid the wait, but resets every login, OTP and email limit, including the daily email cap. That needs Owner and Tech Lead approval first.
  - The same applies to an account whose row was deleted with raw SQL: its name is unknown, so the erasure reports `auth_limits` as pending until the hits expire.
- **If account creation is refused in normal operation** (`/api/verify-email` returns `503`, or `account_server.py add` ends with `IdentityRecoveryError`): the ledger is missing or older than the data, or a companion database cannot be read. Existing accounts keep working. Do not edit the ledger; restore the live one, repair the named database, or follow the disaster restore procedure.
- **What disaster recovery does not guarantee:**
  - If the whole server is lost, the ledger is lost with it. An old root-only copy is refused when the restored data proves it is stale, but a stale copy that nothing contradicts cannot be detected. That includes a missing account whose only traces were in `auth_limits.db`, which has no user IDs.
  - Restoring a snapshot from before PR #51 onto a server with no ledger looks like a first upgrade. The only protection then is the highest ID in the companion databases.
  - A restored snapshot also brings back passwords, sessions and permissions as they were at that time. Accounts created after the snapshot are lost; their IDs stay retired.
  - Erased data stays in older snapshots until they are rotated or removed (see the retention classes above).
