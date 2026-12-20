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
- **VPS / Release boundary:** `/api/lemmatize` has NOT been deployed to VPS `langstudyguard.com` (before deploy: persistent rate limits & quotas, global OpenAI spending safeguards, Caddy edge protection & timeouts); desktop `v1.6.1` runs Tier 1 offline lemmatization cleanly and falls back safely if `Gợi ý AI` is clicked before VPS rollout.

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

Await Owner's next feature priority or a separately scoped VPS `/api/lemmatize` deployment brief (persistent rate limits & quotas, global OpenAI spending safeguards, Caddy edge protection & timeouts). Do not deploy to VPS, publish another release, or touch production learner data without explicit Owner authorization.
