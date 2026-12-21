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

- **Active feature branch / PR:** PR [#49](https://github.com/nguyenthaibinh19/EnglishApp/pull/49) (`feat/openai-gpt6-luna-migration`, impl `039dbdad6fc9`, branched from canonical `main` `b33fc55da323`, `DEVELOPER-TESTED / PENDING TECH LEAD REVIEW`). PR #46, PR #47, and PR #48 are all merged on `main`.
- **Active task (`APP_OPENAI_MIGRATION_FINAL_PRIVILEGE_CLOSURE`):** Closes final P1 & P2 deployment security items on PR #49 (preserving all accepted provider migration, token budgets, F1–F3, and root backup hierarchy work): (P1) eliminates all root path-based `cp`/`chown`/`chmod`/`rm`/`mv`/`mkdir` on `guard`-writable `APP_DIR` via drop-privilege `safe_app_fs` + `update_env_model`/`validate_env_model_file` (`dir_fd` + `O_NOFOLLOW | O_DIRECTORY` + `lstat` symlink rejection + atomic `O_CREAT|O_EXCL|O_NOFOLLOW`/`renameat` across staging, backup reads, deploy writes, `.env` replacement, and rollback restores/removals, preserving root-only `0700`/`0600` backup confidentiality); (P2) removes `-p Environment` and `-p EnvironmentFiles` from `systemctl show` so no credentials can enter process argv while keeping `MainPID` + `/proc/<MainPID>/environ` allowlisted verification. Verification (`039dbdad6fc9`): `CRLF=0`, Git Bash + Ubuntu Linux `bash -n`, `test_vps_lemmatize_deploy_preflight.py` **`12/12 passed`** (incl. real Ubuntu WSL Linux kernel `root` vs `daemon` symlink-attack + normal deploy/rollback suites) + 10 AI/API suites **`303/303 passed`** (`315/315` total); prior bounded live API smoke (`a6cbf50912c2`): **`7/7 passed`**. Live VPS, Caddy, `.env`, EXE, DBs, Sync, website, and Brain untouched.
- **Completed milestone (`v1.6.1`):** Reading Hybrid Contextual Lemmatization & Consistency Closure (`385292eb441f`, merged `d1ab6b026a0b`) built from `main` as production `langstudyguard.exe` (`version=1.6.1`), installed locally (preserving `langstudyguard.v1.5.0.exe.bak`), and published as GitHub Release `v1.6.1`.
- **Test evidence (`385292eb441f`):** `tests/test_reading_lemmatization.py` **`173 passed / 0 skipped / 0 failed`**; focused + 17 adjacent suites **`347 passed / 0 skipped / 0 failed`**.
- **VPS `/api/lemmatize` hardening & preflight/rollback closure (`d581b4a1f2c4` + `e2e97da80c5a` + `a4897d8e19fd` + `a5502e9eb5cd`, `DEVELOPER-TESTED` on `main`):** Added persistent SQLite quota/rate/daily/global guard (`app/lemmatize_quota.py` → lazy `lemmatize_quota.db`, `30/min`, `300/user/day`, `5000/global/day`, fail-closed `503`), 8 KB + 15s bounded body read on `/api/lemmatize`, hardened `deploy/hetzner/Caddyfile`, and fail-closed `deploy/hetzner/deploy_lemmatize_update.sh` (exact 10-file closure including `app_environment.py`; live `listening.py` kept untouched; pre-copy Caddy + staged import validation; all-or-nothing `REPLACED`/`ADDED`/`REPLACED_CADDY` manifest pre-validation; explicit `|| return 1` error propagation across `restart_services`, `check_live_health`, `check_rollback_health`, and `restore_from_backup` so Bash `errexit` suppression in `if !` / OR-list contexts cannot mask failures; bounded `curl` timeouts). Test evidence (`a5502e9eb5cd`): `bash -n` (exit 0) + **`208 passed / 0 failed`** including `TEST_MODE=0` stubbed-command regressions.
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

Await Tech Lead review of PR [#49](https://github.com/nguyenthaibinh19/EnglishApp/pull/49) (`feat/openai-gpt6-luna-migration`, impl `039dbdad6fc9`). After Tech Lead acceptance and merge to `main`, Owner may run the isolated AI/model migration on Hetzner before 2027-01-14 (`sudo bash deploy/hetzner/deploy_lemmatize_update.sh --ai-only --set-model gpt-6-luna` to preserve live Caddyfile/website routing byte-for-byte, or `--skip-caddy --set-model gpt-6-luna` when also deploying `/api/lemmatize`), verify live AI routes with a test account, and record the live deploy SHA in `.ai/`. Scoped manual rollback (from root-controlled backup tree): `sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback /var/backups/language-guard-admin/updates/<backup-id>`. Do not modify `accounts.db`, `study_sync.db`, `/var/backups/language-guard`, backup/health timers, `/opt/language-guard-offbox`, or upgrade the production OpenAI SDK (`3.20.0`) unnecessarily.
