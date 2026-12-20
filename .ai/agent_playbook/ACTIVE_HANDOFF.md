# Active handoff

Rolling HOT coordination for continuous recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent ChatGPT Tech Lead kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical `main` merges (2026-12-20):**
  - PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46) (`phase20.3b/production-connected-validation`, `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`) merged at `7230ab0`.
  - PR [#47](https://github.com/nguyenthaibinh19/EnglishApp/pull/47) (`feat/ui-unification`, accepted impl `c7eb6a7e2baf`, closeout docs `cade1c145440`, `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED`) merged at `9c5bfed5cdd1a90337fb5901e55573435c07aeec`.
  - PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) (`feat/reading-lemmatization`, Tech Lead accepted impl `385292eb441f`, docs `7c7034738fc3`) merged at `d1ab6b026a0ba5cd5e231eb5b81fe2bf6fc71b21`.
- **Public release:** **`v1.6.1`** (Owner-authorized release 2026-12-20 from `main`, asset `langstudyguard.zip`; `APP_VERSION = "1.6.1"`).
- **Personal AI Brain:** Synchronized against `origin/main` after `v1.6.1` push (`sync-brain.ps1`); Layer 4 staleness (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`) tracked separately.

## 2. Active task and scope

- **Active feature branch / PR:** None open (PR #46, PR #47, and PR #48 are all merged on `main`).
- **Completed milestone (`v1.6.1`):** Reading Hybrid Contextual Lemmatization & Consistency Closure (`385292eb441f`, merged `d1ab6b026a0b`) built from `main` as production `langstudyguard.exe` (`version=1.6.1`), installed locally (preserving `langstudyguard.v1.5.0.exe.bak`), and published as GitHub Release `v1.6.1`.
- **Test evidence (`385292eb441f`):** `tests/test_reading_lemmatization.py` **`173 passed / 0 skipped / 0 failed`**; focused + 17 adjacent suites **`347 passed / 0 skipped / 0 failed`**.
- **VPS `/api/lemmatize` hardening & preflight/rollback closure (`d581b4a1f2c4` + `e2e97da80c5a` + `a4897d8e19fd`, `DEVELOPER-TESTED` on `main`):** Added persistent SQLite quota/rate/daily/global guard (`app/lemmatize_quota.py` → lazy `lemmatize_quota.db`, `30/min`, `300/user/day`, `5000/global/day`, fail-closed `503`), 8 KB + 15s bounded body read on `/api/lemmatize`, hardened `deploy/hetzner/Caddyfile`, and fail-closed `deploy/hetzner/deploy_lemmatize_update.sh` (includes `app_environment.py` in the 10-file closure, validates Caddy + staged imports before modifying live files, pre-validates all `REPLACED`/`ADDED`/`REPLACED_CADDY` manifest entries and backup files before restoring anything, rejects missing backups/unsafe paths/restart or health failures instead of reporting false `ROLLBACK_COMPLETE`, and bounds all `curl` probes with `--connect-timeout 5 --max-time 10`). Test evidence (`a4897d8e19fd`): **`207 passed / 0 failed`** (`test_vps_lemmatize_deploy_preflight.py`, `test_hetzner_package.py`, `test_reading_lemmatization.py`, `test_sync_api.py`, `test_login_api_compatibility.py`).
- **VPS / Release boundary:** Live VPS `langstudyguard.com` (`2.28.42.32`) has **NOT** been modified; awaiting Owner execution on the VPS (plus confirming OpenAI billing cap). Desktop `v1.6.1` runs Tier 1 offline lemmatization cleanly in the meantime.

## 3. Latest Leader / Owner decisions

- Owner (2026-12-20): Authorized merging Tech Lead–accepted PR #48 (`d1ab6b026a0b`) into `main`, releasing/installing **`v1.6.1`** as the official production build, and syncing Personal AI Brain.
- Tech Lead (2026-12-20): Approved PR #48 (`feat/reading-lemmatization`, `385292eb441f` / `7c7034738fc3`) and earlier `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED` (`c7eb6a7e2baf` / `bf42d4d3717d`).
- Architect (2026-12-17): `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED` (55 pass / 7 UNVERIFIED skips / 0 fail). Deferred: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` (Gate 3).

## 4. Remaining open gates / limitations

- Independent Codex QA was not executed prior to Owner-authorized `v1.6.0` release.
- Six real Windows symlink cases + one exclusive-handle denial remain **UNVERIFIED**; Gate 3 rollback-reader closure (`APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED`) remains **UNVERIFIED**; `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` remains open in Personal AI Brain.
- Full regression on `c7eb6a7e2baf` (`1,264` total): `1,226 passed / 26 skipped / 12 baseline/env failed / 0 errors` (`test_health_monitor.py` standalone `58 pass / 5 skip / 0 fail` + remaining suite `1,168 pass / 21 skip / 12 fail / 0 err`). Single-process full pytest still hits unrelated cross-thread `tkinter.font.Font.__del__` GC deadlock in `test_health_monitor.py`.

## 5. Local worktrees

- `D:\EnglishApp`: unrelated `phase18b8/health-monitoring` (untouched).
- `D:\EnglishApp-worktrees\release-v1.6.0`: canonical `main` (clean release worktree).
- Original v1.5.0 backup: `C:\Users\mrbin\AppData\Local\langstudyguard\langstudyguard.v1.5.0.exe.bak` (`36,250,260` B, SHA-256 `6954DBDA…`, untouched).

## 6. Next permitted action

When Owner proceeds with the live VPS rollout, pull the latest `main` (`a4897d8e19fd` / docs HEAD) and run `sudo bash deploy/hetzner/deploy_lemmatize_update.sh langstudyguard.com` on VPS `2.28.42.32`, then verify live `/api/lemmatize` and record the live deploy SHA in `.ai/`. Manual rollback if ever needed: `sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback <backup_dir>`. Do not modify `.env`, `accounts.db`, `study_sync.db`, backup/health timers, or `/opt/language-guard-offbox`.
