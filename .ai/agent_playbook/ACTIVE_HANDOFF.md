# Active handoff

Rolling HOT coordination for continuous recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent ChatGPT Tech Lead kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical `main` merges (2026-12-20):**
  - PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46) (`phase20.3b/production-connected-validation`, `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`) merged at `7230ab0`.
  - PR [#47](https://github.com/nguyenthaibinh19/EnglishApp/pull/47) (`feat/ui-unification`, accepted impl `c7eb6a7e2baf`, closeout docs `cade1c145440`, `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED`) merged at `9c5bfed5cdd1a90337fb5901e55573435c07aeec`.
  - PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) (`feat/reading-lemmatization`, Tech Lead accepted impl `385292eb441f`, docs `7c7034738fc3`) merged at `d1ab6b026a0ba5cd5e231eb5b81fe2bf6fc71b21`.
  - PR [#49](https://github.com/nguyenthaibinh19/EnglishApp/pull/49) (`feat/openai-gpt6-luna-migration`, `TECH LEAD ACCEPTED` at review HEAD `71c9d1c4d188`, accepted impl `039dbdad6fc9`, `APP_OPENAI_MIGRATION_APPROVED_FOR_CANONICAL_MERGE`) merged into canonical `main` at `912c62bf1e278d3a51c4b9f03cb7ede6e65155e1` (2026-12-21).
  - PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50) (`feature/web-account-registration-permissions`, **`TECH LEAD CODE ACCEPTED`** at review HEAD `d7d8200560aee3fe8ee8fbe06d8027b1f647d35e`, approved impl `e4d9ec26d222edaa1f042a75d09947a0a91318ea`, `APP_PUBLIC_BETA_CODE_REVIEW_ACCEPTED`) merged into canonical `main` at `e4e59162ea4e83551c68f677f05375c93cc8ba27` (2026-12-21).
- **Public release:** **`v1.6.1`** (Owner-authorized release 2026-12-20 from `main`, asset `langstudyguard.zip`; `APP_VERSION = "1.6.1"`).
- **Personal AI Brain:** Synchronized against `origin/main` after `v1.6.1` push (`sync-brain.ps1`); Layer 4 staleness (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`) tracked separately.

## 2. Active task and scope

- **Active feature / review branch:** `feat/public-beta-privacy-and-age-closure` (off canonical `main` `1bab9a279188065e33fb214b66cf3f9296d47e64`, impl `b6219380f9f31fe6275dda877b1fe6be8e3165ef`) — **`DEVELOPER-TESTED / PENDING TECH LEAD REVIEW`** (`APP_PUBLIC_BETA_FINAL_PRIVACY_AND_AGE_CLOSURE`).
  - Changes: strict server-side **18+** boolean attestation (`age_confirmed_18_plus: true` on `/api/register` + store + `verify_registration()`, rejecting unsolicited DOB/ID fields `400`, additive `users.age_confirmed_18_plus` & `age_confirmed_at`); explicit `store=False` on official OpenAI endpoints in `OpenAIProvider._build_chat_kwargs()` (omitted on custom `OPENAI_BASE_URL` for compatibility); verified zero account PII/passwords/OTPs/tokens in all 5 AI operations; verified analytics disabled & Cloud Sync unaffected; documented 2026-12-21 Owner DPA completion (Hetzner, Resend, OpenAI; OpenAI data sharing disabled across all 3 categories), retention rules, manual GDPR procedure, and launch blockers.
  - Test evidence (`b6219380f9f3`): 14-file focused suite **`342 passed / 0 skipped / 0 failed`** (`0 warnings`). Desktop `v1.6.1` compatible (no rebuild). Coordinated `langstudyguard-web` update required to send `age_confirmed_18_plus: true` and show `18+`.
  - **Deployment state:** **NOT merged. Production deployment: NOT STARTED. Live verification: PENDING. Public registration: CLOSED.** Live VPS, `.env`, Caddyfile, DBs, Brevo ops alerts, website, and EXE remain untouched. Brain sync deferred.
- **Merged on canonical `main` (`1bab9a279188`):** PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50) (`TECH LEAD CODE ACCEPTED`, merged `e4e59162ea4e`) & PR [#49](https://github.com/nguyenthaibinh19/EnglishApp/pull/49) (`gpt-6-luna` active on production). Public release: **`v1.6.1`**.

## 3. Latest Leader / Owner decisions

- Tech Lead (2026-12-21): `APP_PUBLIC_BETA_CODE_REVIEW_ACCEPTED` — accepted PR #50 at review HEAD `d7d8200560ae` (impl `e4d9ec26d222`) after independent probes passed; entering FEATURE FREEZE and Owner-controlled deployment preparation. Merged into canonical `main` at `e4e59162ea4e`.

- Tech Lead (2026-12-21): `APP_OPENAI_MIGRATION_APPROVED_FOR_CANONICAL_MERGE` — accepted PR #49 at review HEAD `71c9d1c4d188` (impl `039dbdad6fc9`) including P1 & P2 privilege closures; merged into canonical `main` at `912c62bf1e27`.
- Owner (2026-12-20): Authorized merging Tech Lead–accepted PR #48 (`d1ab6b026a0b`) into `main`, releasing/installing **`v1.6.1`** as the official production build, and syncing Personal AI Brain.
- Tech Lead (2026-12-20): Approved PR #48 (`feat/reading-lemmatization`, `385292eb441f` / `7c7034738fc3`) and earlier `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED` (`c7eb6a7e2baf` / `bf42d4d3717d`).
- Architect (2026-12-17): `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED` (55 pass / 7 UNVERIFIED skips / 0 fail). Deferred: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` (Gate 3).

## 4. Remaining open gates / limitations

- Independent Codex QA was not executed prior to Owner-authorized `v1.6.0` release.
- Six real Windows symlink cases + one exclusive-handle denial remain **UNVERIFIED**; Gate 3 rollback-reader closure (`APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED`) remains **UNVERIFIED**; `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` remains open in Personal AI Brain.
- Full regression on `c7eb6a7e2baf` (`1,264` total): `1,226 passed / 26 skipped / 12 baseline/env failed / 0 errors` (`test_health_monitor.py` standalone `58 pass / 5 skip / 0 fail` + remaining suite `1,168 pass / 21 skip / 12 fail / 0 err`). Single-process full pytest still hits unrelated cross-thread `tkinter.font.Font.__del__` GC deadlock in `test_health_monitor.py`.

## 5. Local worktrees

- `D:\EnglishApp`: unrelated `phase18b8/health-monitoring` (untouched).
- `D:\EnglishApp-worktrees\release-v1.6.0`: canonical `main` (`1bab9a279188`, clean release worktree).
- `D:\EnglishApp-web-auth-pr`: `feat/public-beta-privacy-and-age-closure` (active review branch off `1bab9a279188`).
- Original v1.5.0 backup: `C:\Users\mrbin\AppData\Local\langstudyguard\langstudyguard.v1.5.0.exe.bak` (`36,250,260` B, SHA-256 `6954DBDA…`, untouched).

## 6. Next permitted action

**STOP** — await ChatGPT Tech Lead review of `feat/public-beta-privacy-and-age-closure` (`b6219380f9f3` / docs HEAD). Do not merge, deploy to VPS, open public registration, rebuild Desktop EXE, modify `langstudyguard-web`, or run Brain sync until Tech Lead approves and Owner authorizes. After approval & coordinated `langstudyguard-web` 18+ update, Owner executes [PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md](../procedures/PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md).
