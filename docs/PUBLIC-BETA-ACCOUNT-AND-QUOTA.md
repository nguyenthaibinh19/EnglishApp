# Free Public Beta — Account Registration, AI Quotas, Cost Proposal & Learning-Statistics Contract

> **Current state:** Free Public Beta live, registration **OPEN** since 2026-12-23, backend PR #55. Canonical: [.ai/deployment_state.md](../.ai/deployment_state.md). This page is background design; the status line below is from earlier on 2026-12-22.
>
> Status on 2026-12-22 (superseded): **Live Production VPS runs PR #51 (`7994dc59f467`, deployed dark by the Owner 2026-12-22, `PUBLIC_REGISTRATION_ENABLED=0`, `gpt-6-luna`, durable activation marker present); previous production was PR #50 (`1bab9a279188`). PR #51 (`feat/public-beta-privacy-and-age-closure`, impl `5a5e8742eca8` + recovery closures `d2b88f5b6038`, `14078cade23d`) adds 18+ enforcement, OpenAI `store=False`, monotonic non-reusable `user_id` & GDPR erasure safety — TECH LEAD ACCEPTED, MERGED AND DEPLOYED. PUBLIC REGISTRATION CLOSED.**

## 1. Product Model & Identity Architecture (F1)

- **Free Public Beta:** Every email-verified account receives equal Pilot Beta access (`plan_tier = 'beta_pilot'`, `ai_enabled = 1`, `sync_enabled = 1`). No invitation codes, no manual approval gate, no payments/subscriptions/Premium tiers.
- **Commercial-ready separation:** Authentication (`users`, `sessions`, `pending_registrations`, `password_reset_codes`), entitlements (`plan_tier`, `ai_enabled`, `sync_enabled`), voluntary consent (`research_opt_in`), GDPR request tracking (`data_requests`), AI usage accounting (`ai_quota.db`), auth/email rate limits (`auth_limits.db`), and synced learning data (`study_sync.db`) remain cleanly separated so future plans or billing can be added without rewriting core identity or learning tables.
- **Anti-pre-hijacking pending registrations:** Unverified signups are stored in `pending_registrations` keyed by `tx_id` with their own `scrypt` password hash and server-secret-keyed (`HMAC-SHA256` with `OTP_HMAC_SECRET`) 6-digit OTP hash. Multiple pending attempts for the same email cannot overwrite each other. Verification atomically activates ONLY the verified `tx_id` + its registrant's password, creates the account (`username = normalized_email`, `email = normalized_email`, `email_verified = 1`), and invalidates all other competing pending transactions for that email.
- **OTP & password controls:**
  - Server-secret-keyed HMAC-SHA256 OTP hashing (`OTP_HMAC_SECRET` >= 32 bytes; fails closed with HTTP 503 if missing). Plaintext OTPs are never persisted or logged.
  - 15-minute expiry, maximum 5 attempts, single-use consumption, 60-second resend cooldown.
  - New accounts, password changes, and password resets use `hashlib.scrypt` (`n=16384, r=8, p=1`, 10–128 character password policy).
  - Legacy accounts retain exact `id`, `username`, PBKDF2-HMAC-SHA256 verification (no forced password reset), and existing `sessions`. Legacy email-less accounts keep `email = ''` and `email_verified = 0` (never falsely marked verified).
  - Collision guard prevents registering an email matching any existing `users.email` or legacy `users.username`.
  - Desktop `v1.6.1` compatibility: `POST /api/login` accepts `{"username", "password"}` for both legacy usernames and verified email addresses and returns `{"token", "user_id", "username", ...}`.
- **Transactional email provider (Owner infrastructure verified):** Abstracted via `app/email_sender.py` (`ResendEmailSender`, with `DisabledEmailSender` fail-closed default until configured on VPS). Owner has completed Resend Free-plan setup on verified domain `notify.langstudyguard.com` in **Ireland (`eu-west-1`)** (`DKIM: PASS`, `SPF: PASS`, Sending enabled, Receiving disabled, Click/open tracking disabled), sender `LangStudyGuard <noreply@notify.langstudyguard.com>`, reply-to `support@langstudyguard.com` (`EMAIL_REPLY_TO` overrides it). Production `RESEND_API_KEY` is stored securely by the Owner for direct VPS configuration post-approval. Existing Brevo ops-notification infrastructure remains completely untouched.

## 2. Bounded AI Spending & Abuse Proposal (F2 — For Owner Approval)

The previously proposed 10,500 global AI calls/day is **retired**. The implemented shared persistent quota guard (`app/ai_quota.py` → `ai_quota.db`) covers **all five AI routes** (`/api/grade`, `/api/reading`, `/api/listening`, `/api/enrich`, `/api/lemmatize`), persists across service restarts, fails closed (`503`) on DB errors, and provides an instant **emergency kill switch** (`AI_EMERGENCY_DISABLE=1` → HTTP `503`).

### Conservative Default Caps (All Env-Overridable)

| Scope / Route | Rate / User | Daily / User | Route Global / Day | Concurrent (User / Global) | Est. Avg Tokens / Call |
|---|---:|---:|---:|---:|---:|
| `/api/grade` | 10 / min | 40 / day | 250 / day | 2 / 6 | ~700 |
| `/api/reading` | 3 / min | 6 / day | 80 / day | 1 / 4 | ~1,800 |
| `/api/listening` | 3 / min | 6 / day | 80 / day | 1 / 4 | ~1,400 |
| `/api/enrich` | 10 / min | 25 / day | 150 / day | 2 / 6 | ~700 |
| `/api/lemmatize` | 30 / min | 80 / day | 300 / day | 2 / 8 | ~350 |
| **Combined Hard Cap (All 5 Routes)** | — | — | **600 / day** (`AI_GLOBAL_DAILY_LIMIT`) | **8 combined** | — |

### Bounded Monthly Cost Envelope (Proposal for Owner Approval)

- Under the **600 combined calls/day** hard server cap:
  - Typical mixed usage (~650 avg tokens/call): ~390k tokens/day (~11.7M tokens/month).
  - Worst-case adversarial mix (maxing out 80 reading + 80 listening + 250 grade + 150 enrich + 40 lemmatize = 600 calls/day): ~550k tokens/day (~16.5M tokens/month).
  - Paired with Owner-verified billing controls in the OpenAI Dashboard (do **not** assume an unverified dollar cap is enforced), spend is bounded at the application layer by verified `AI_GLOBAL_DAILY_LIMIT=600` (`ai_quota.db`) and the `AI_EMERGENCY_DISABLE=1` kill switch.
- **Auth & Transactional Email Protection (`app/auth_limits.py` → `auth_limits.db`):**
  - Stores only SHA-256 digests of rate-limit bucket keys.
  - Uses trusted-proxy IP extraction (`TRUSTED_PROXY_IPS=127.0.0.1,::1` + Caddy `header_up X-Real-IP {remote_host}`); ignores client-spoofed forwarding headers from untrusted peers.
  - Segregated daily email capacity: `EMAIL_DAILY_LIMIT_REGISTER=60` and `EMAIL_DAILY_LIMIT_RECOVERY=30` (within Resend's 100 emails/day free tier with headroom) so registration bursts can **never** starve legitimate password recovery.

## 3. Migration & Non-Destructive Rollback Safety (F3)

- `app/account_store.py` performs additive, transactional, idempotent migrations (`BEGIN IMMEDIATE`, `busy_timeout=5000`, `WAL` compatible) guarded by an in-process lock for safe concurrent startup.
- Pre-deployment backups MUST use SQLite online backup (`backup_accounts.py` / `sqlite3.Connection.backup()`, WAL-safe, mode `0600`), never raw `cp` of a live WAL database.
- **Non-destructive code rollback rule:** Because schema changes are strictly additive (old code still reads `id, username, password_hash, salt, active, created_at`), rolling back application code **MUST NOT** automatically overwrite `accounts.db` with a pre-migration snapshot once any new user has registered or synced learning data in `study_sync.db`. Restore `accounts.db` only in a confirmed corruption disaster.
- **Account ID recovery:** after a rollback to PR #50, existing accounts work but no account can be created (enforced inside `accounts.db`). After restoring any `accounts.db` snapshot, `reconcile_after_restore()` must succeed before the service starts. Steps and limits: [runbook](../.ai/procedures/PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md) Sections 5-6.
- Root/guard privilege boundaries remain unchanged: `guard` runs `account_server.py` and health probes; root owns systemd drop-ins and backup archives (`0700`/`0600`).

## 4. Privacy, Legal Accuracy & Future Learning-Statistics Contract (F4)

- **Data Controller:** Independent individual developer in the Netherlands; public contacts: `privacy@langstudyguard.com` (personal data), `support@langstudyguard.com` (help), `contact@langstudyguard.com` (other questions). No KvK/company registration is claimed.
- **Pseudonymous data accuracy:** `user_id`, `ai_quota.db` usage counters, and `auth_limits.db` hashed buckets are **pseudonymous personal data** under GDPR when linkable to an account — never represented as "anonymous data".
- **Age eligibility (Owner-approved 2026-12-21):** Minimum age **18 years** (replacing the prior 16+ proposal). Enforced server-side via strict boolean `"age_confirmed_18_plus": true` on `POST /api/register` (and `verify_registration()`). No date of birth or identity documents are collected or accepted.
- **Processor DPAs, OpenAI handling & retention accuracy (Owner-verified 2026-12-21):** Hetzner, Resend, and OpenAI DPAs have been executed and reviewed by the Owner (kept offline; never committed to Git). OpenAI API data sharing is disabled across all three categories, and `OpenAIProvider` explicitly sends `store=False` on official OpenAI endpoints across all five AI operations (zero account PII/passwords/OTPs/tokens sent to OpenAI); standard OpenAI API abuse-monitoring retention under the OpenAI DPA/policy remains distinct. Rolling local backups use **count-based** retention (`KEEP = 14` newest snapshots, not guaranteed 14-day wall-clock expiry); offsite backups (Phase 18B.9) are paused/not configured; root-owned pre-migration archives require manual scheduled deletion. GDPR Art. 12 data-request deadline is **one month** (with statutory exceptions). Account IDs are strictly monotonic and non-reusable (`schema_meta['last_allocated_user_id']` + SQLite triggers + `erased_user_ids` ledger + `account_store.erase_account_records()`), preventing cross-account data exposure and disaster-restore resurrection.
- **GDPR documentation (accepted 2026-12-22; D1 and D2 Owner-approved without independent legal review; D5, D6 and D7 decided by the Owner, operational checks outstanding; D3, D4 and D8 open):** register, legitimate-interest assessments and transfer checklist in [.ai/plans/PUBLIC-BETA-GDPR-REGISTER-AND-ASSESSMENTS.md](../.ai/plans/PUBLIC-BETA-GDPR-REGISTER-AND-ASSESSMENTS.md); requests, breaches, measured retention and archive removal in [.ai/procedures/GDPR_OPERATIONS.md](../.ai/procedures/GDPR_OPERATIONS.md). The Ireland (`eu-west-1`) setting in Section 1 is Resend's sending region only; Resend states that it stores customer data in the United States.
- **No analytics pipeline in this launch:** Only the voluntary boolean preference `users.research_opt_in` (default `0`, toggleable anytime via `POST /api/preferences/consent`, with zero impact on Free Public Beta access) is implemented now.

### Documented Future Minimal Learning-Statistics Contract (Schema v1 — Not Yet Collecting)

If and only if a future milestone enables optional learning-statistics collection for users with `research_opt_in = 1`:

| Field | Type | Purpose / Minimization Rule |
|---|---|---|
| `schema_version` | `string` (`"lsg.stats.v1"`) | Contract version |
| `pseudonymous_subject_id` | `string` (salted rotating hash) | Separates study trends from email/username; still treated as pseudonymous personal data |
| `language_code` | `string` (`nl\|en\|fr\|de\|es\|it\|pt`) | Target study language |
| `cefr_level` | `string` (`A1..C2`) | Difficulty calibration |
| `exercise_type` | `string` (`vocab\|sentence\|reading\|listening`) | Exercise category |
| `outcome` | `string` (`correct\|partial\|incorrect`) | Learning outcome for SRS/adaptive modeling |
| `response_latency_bucket` | `string` (`<3s\|3-10s\|10-30s\|>30s`) | Coarsened timing bucket (no raw keystroke telemetry) |
| `interval_days_before` / `after` | `integer` | Spaced-repetition interval progression |
| `day_bucket_utc` | `string` (`YYYY-MM-DD`) | Day-level granularity (no exact wall-clock timestamp) |

Explicitly **excluded** from future learning statistics: raw student sentences, personal notes, Mistake Book free text, IP addresses, device fingerprints, email addresses, and third-party tracking IDs.
