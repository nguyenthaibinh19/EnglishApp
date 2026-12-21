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

- **Active feature branch / PR:** PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50) (`feature/web-account-registration-permissions`, base canonical `main` `6a16d6e799932bedb4718c48fdd1553badf151da`, hardened impl `7a6103353d6895e85d2689ce193f014294446779`) — **`DEVELOPER-TESTED / PENDING TECH LEAD REVIEW`** (`APP_PUBLIC_BETA_BACKEND_DEPLOY_READINESS_READY_FOR_REVIEW`).
  - Scope: EnglishApp backend takeover & deploy readiness ONLY (`langstudyguard-web` untouched; Desktop `v1.6.1` rebuild **NOT** required after server-side empty `/api/grade` probe guard).
  - Hardening added on top of baseline `d63740ce`: (1) empty `/api/grade` guard so Desktop `v1.6.1` `session_still_valid()` consumes 0 AI quota while keeping `401` on revocation; (2) `PUBLIC_REGISTRATION_ENABLED=0` non-destructive pause preserving PBKDF2 + `scrypt` logins & password recovery; (3) auth rate limits on `/api/password` (`10/15m`) and `/api/account/data-request` (`5/24h`); (4) complete 15-file stdlib-only `--public-beta` & full `FILES` closure in `deploy_lemmatize_update.sh` (`SKIP_CADDY=1`, PR #49 P1/P2 privilege boundaries, WAL-safe root-only `0600` `accounts-pre-migration.db` disaster snapshot outside `manifest.txt`, fail-closed `ROLLBACK_BLOCKED_SCRYPT_ACCOUNTS` + `--keep-account-store`); (5) exact Website Agent HTTP API contract in [PUBLIC-BETA-ACCOUNT-AND-QUOTA.md](../plans/PUBLIC-BETA-ACCOUNT-AND-QUOTA.md) and Owner deploy + live verification runbook in [PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md](../procedures/PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md).
  - Test evidence (`7a6103353d6895`): `CRLF_COUNT=0`, `bash -n` exit `0` (Git Bash & Ubuntu WSL); 13-file focused suite **`333 passed / 0 skipped / 0 failed`** (`0 warnings`, incl. 3 real Ubuntu WSL `root` vs `daemon` privilege/symlink/rollback suites).
  - Protected boundaries: **NOT merged, NOT deployed to live VPS, website untouched, EXE NOT rebuilt, Brain NOT synced, Codex QA NOT initiated.**
- **Merged on canonical `main` (`6a16d6e79993`):** PR [#49](https://github.com/nguyenthaibinh19/EnglishApp/pull/49) (`TECH LEAD ACCEPTED` at `71c9d1c4d188`, impl `039dbdad6fc9`, merged `912c62bf1e27`, `315/315` tests, live API smoke `7/7`) — GPT-6 Luna migration & P1/P2 deploy hardening. Production VPS deployment: **NOT STARTED**.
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

**STOP** — await ChatGPT Tech Lead review of PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50) (`APP_PUBLIC_BETA_BACKEND_DEPLOY_READINESS_READY_FOR_REVIEW`). After Tech Lead approval & Owner-authorized merge into `main`, Owner runs the bounded deployment and live verification checklist in [PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md](../procedures/PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md) (`sudo bash deploy/hetzner/deploy_lemmatize_update.sh --public-beta --set-model gpt-6-luna`), preserving `/etc/caddy/Caddyfile`, Brevo ops alerts, `accounts.db`, `study_sync.db`, `/var/backups/language-guard`, backup/health timers, `/opt/language-guard-offbox`, and OpenAI SDK `3.20.0`, then syncs Personal AI Brain.
