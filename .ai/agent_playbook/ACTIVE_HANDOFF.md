# Active handoff

Rolling HOT coordination for continuous recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent ChatGPT Tech Lead kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical `main` merges (2026-12-20):**
  - PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46) (`phase20.3b/production-connected-validation`, `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`) merged at `7230ab0`.
  - PR [#47](https://github.com/nguyenthaibinh19/EnglishApp/pull/47) (`feat/ui-unification`, accepted impl `c7eb6a7e2baf`, closeout docs `cade1c145440`, `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED`) merged at `9c5bfed5cdd1a90337fb5901e55573435c07aeec`.
  - PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) (`feat/reading-lemmatization`, Tech Lead accepted impl `385292eb441f`, docs `7c7034738fc3`) merged at `d1ab6b026a0ba5cd5e231eb5b81fe2bf6fc71b21`.
  - PR [#49](https://github.com/nguyenthaibinh19/EnglishApp/pull/49) (`feat/openai-gpt6-luna-migration`, `TECH LEAD ACCEPTED` at review HEAD `71c9d1c4d188`, accepted impl `039dbdad6fc9`, `APP_OPENAI_MIGRATION_APPROVED_FOR_CANONICAL_MERGE`) merged into canonical `main` at `912c62bf1e278d3a51c4b9f03cb7ede6e65155e1` (2026-12-21).
- **Public release:** **`v1.6.1`** (Owner-authorized release 2026-12-20 from `main`, asset `langstudyguard.zip`; `APP_VERSION = "1.6.1"`).
- **Personal AI Brain:** Synchronized against `origin/main` after `v1.6.1` push (`sync-brain.ps1`); Layer 4 staleness (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`) tracked separately.

## 2. Active task and scope

- **Active feature branch / PR:** PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50) (`feature/web-account-registration-permissions`, base canonical `main` `6a16d6e799932bedb4718c48fdd1553badf151da`, final activation-gate closure impl `e4d9ec26d222edaa1f042a75d09947a0a91318ea`, accepted website dependency `langstudyguard-web` @ `f6dea3081333f9e07fa3c6698217687a6ce1a5c8`) — **`DEVELOPER-TESTED / PENDING FINAL TECH LEAD REVIEW`** (F1 Tech Lead ACCEPTED).
  - Scope: EnglishApp backend & Desktop `v1.6.1` compatibility ONLY (`langstudyguard-web` untouched; no desktop rebuild required; live production already runs `gpt-6-luna`).
  - Final activation-gate closure (`e4d9ec26d222`): (1) uniform `/api/resend-verification` HTTP `200` across real-in-cooldown, dummy, expired, unknown, and consumed txs while enforcing actual 60s server-side email cooldown silently; (2) durable root-owned activation marker `/var/backups/language-guard-admin/public-beta-activated.marker` (`root:root:600`, `--record-public-beta-activation`, auto-latched on active state, surviving pause/restart/empty DB and never removed by rollback, blocking pre-Beta downgrades while preserving forward recovery and compatible Beta-to-Beta rollback); (3) temporary Caddy edge restriction (`@public_beta_signup_smoke_gate` on `/api/register`, `/api/verify-email`, `/api/resend-verification`) documented for Owner-authorized private live smoke while preserving login, recovery, AI, Cloud Sync, website routing, and Brevo ops alerts. API contract: [PUBLIC-BETA-ACCOUNT-AND-QUOTA.md](../plans/PUBLIC-BETA-ACCOUNT-AND-QUOTA.md); runbook: [PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md](../procedures/PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md).
  - Test evidence (`e4d9ec26d222`): `CRLF_COUNT=0`, `bash -n` exit `0` (Git Bash & Ubuntu WSL); 13-file focused + adjacent suite **`337 passed / 0 skipped / 0 failed`** (`0 warnings`, incl. resend confidentiality, durable marker surviving pause + empty DB, F1 concurrency tests, and 3 real Ubuntu WSL `root` vs `daemon` suites).
  - Protected boundaries: **NOT merged, NOT deployed to live VPS, website untouched, EXE NOT rebuilt, Brain NOT synced, Codex QA NOT initiated.**
- **Merged on canonical `main` (`6a16d6e79993`):** PR [#49](https://github.com/nguyenthaibinh19/EnglishApp/pull/49) (`TECH LEAD ACCEPTED` at `71c9d1c4d188`, impl `039dbdad6fc9`, merged `912c62bf1e27`, `315/315` tests, live API smoke `7/7`) — GPT-6 Luna migration & P1/P2 deploy hardening. Production now runs `gpt-6-luna`.
- **Public release (`v1.6.1`):** Reading Hybrid Lemmatization (`385292eb441f`, merged `d1ab6b026a0b`) installed locally (preserving `langstudyguard.v1.5.0.exe.bak`) and published on GitHub Releases as `v1.6.1`.

## 3. Latest Leader / Owner decisions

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
- `D:\EnglishApp-worktrees\release-v1.6.0`: canonical `main` (`6a16d6e79993`, clean release worktree).
- `D:\EnglishApp-web-auth-pr`: PR #50 (`feature/web-account-registration-permissions`, active backend takeover worktree).
- Original v1.5.0 backup: `C:\Users\mrbin\AppData\Local\langstudyguard\langstudyguard.v1.5.0.exe.bak` (`36,250,260` B, SHA-256 `6954DBDA…`, untouched).

## 6. Next permitted action

**STOP** — await final ChatGPT Tech Lead review of PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50) (`e4d9ec26d222` / docs HEAD). After Tech Lead approval & Owner-authorized merge into `main`, Owner follows [PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md](../procedures/PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md): dark-deploy with `PUBLIC_REGISTRATION_ENABLED=0` (`sudo bash deploy/hetzner/deploy_lemmatize_update.sh --public-beta`; production runs `gpt-6-luna`), verify Caddy `X-Real-IP`, record durable activation marker (`--record-public-beta-activation --reason private-live-smoke`), enforce temporary Caddy edge signup restriction (`@public_beta_signup_smoke_gate`), run 6-step private live smoke with website `f6dea3081333f9e07fa3c6698217687a6ce1a5c8` + Desktop `v1.6.1`, remove temporary Caddy block only after smoke passes & Owner approves public opening, and then sync Personal AI Brain.
