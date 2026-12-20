# Active handoff

Rolling HOT coordination for continuous recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent ChatGPT Tech Lead kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical `main` merges (2026-12-20):**
  - PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46) (`phase20.3b/production-connected-validation`, `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`) merged at `7230ab0`.
  - PR [#47](https://github.com/nguyenthaibinh19/EnglishApp/pull/47) (`feat/ui-unification`, accepted impl `c7eb6a7e2baf`, closeout docs `cade1c145440`, `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED`) merged at `9c5bfed5cdd1a90337fb5901e55573435c07aeec`.
- **Public release:** **`v1.6.0`** (Owner-authorized release 2026-12-20 from `main`, asset `langstudyguard.zip`; `APP_VERSION = "1.6.0"`).
- **Personal AI Brain:** Synchronized against `origin/main` after `v1.6.0` push (`sync-brain.cmd`); Layer 4 staleness (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`) tracked separately.

## 2. Active task and scope

- **Active feature branch / PR:** `feat/reading-lemmatization` / PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) (branched from `origin/main` `b5ff10f0f443`, worktree `D:\EnglishApp-worktrees\reading-lemmatization`).
- **Prior reviewed baseline:** impl `91f02f956dd8` / reviewed HEAD `fbe8a63e52a5`.
- **Corrected implementation SHA (F1–F6):** `2a48918b7d8dfd8dc6082613c0861810237c6d3d` (10 files).
- **Status:** `DEVELOPER-TESTED` / `PENDING TECH LEAD REVIEW` (`APP_READING_LEMMATIZATION_SAFETY_CORRECTION_READY_FOR_TECH_LEAD_REVIEW`).
- **Scope (F1–F6 corrections):**
  - F1 (`app/lemmatizer.py`, `app/dictionary.py`): conservative offline lemmatization across all 7 languages; verified dictionary headwords never overridden; no unverified suffix heuristics in no-pack mode; `existing_words` never proves semantic equivalence; multi-candidate dict hits retain surface; preserves German noun capitalization and accents.
  - F2 (`app/reading_app.py`, `app/ai/service.py`, `app/ai_teacher.py`, `app/account_client.py`): immutable `_PopupRequestSnapshot` + `StringVar.trace_add("write")` revision tracking across Save, Translate, Toggle, AI, account/language change, and close; eliminates all 3 reproduced word/meaning mixups; passes explicit `language_code`/`native_code` without `profile` to preserve account proxy.
  - F3 (`app/lemmatizer.py`, `app/reading_app.py`): article-aware `inspect_existing_vocab_entry` (`de pad` ≠ `het pad`, `de bal` ≠ `het bal`, `der/die/das Band`, `le/la tour`; preserves `fiets` ↔ `de fiets`; ambiguous bare matches prompt article clarification rather than silently selecting one).
  - F4 (`app/ai/base.py`, `app/ai/openai_provider.py`, `app/account_server.py`, `app/lemmatizer.py`): strict non-string/malformed lemma & metadata rejection (`AIError`), invalid AI never overwrites offline suggestions, explicit study-language + native-language (`vi`|`en`) validation on `/api/lemmatize` before provider invocation.
  - F5 (`app/reading_app.py`, `app/ai/openai_provider.py`, `app/account_server.py`): explicit non-blocking `Gợi ý AI` / `AI refine` button (zero auto-calls on click), scoped bounded session cache (`128`), client in-flight dedupe, `max_tokens=160`, server in-process per-account sliding-window rate limit (`30/min`) and concurrency guard (`2/user`, `8/global`, HTTP `429`).
  - F6 (`app/reading_app.py`): in-window `tk.Frame` overlay never pauses ScreenGuard, clamps above `_emergency_btn`, releases `grab_set` on close/Escape/outside-click/failure, routes outside clicks on `_emergency_btn` to `_emergency_exit`, and ignores post-destroy callbacks.
- **Test evidence (`2a48918b7d8d`):** `tests/test_reading_lemmatization.py` `165 passed / 0 failed`; focused + 16 adjacent suites `320 passed / 1 skipped / 0 failed`; standalone `test_health_monitor.py` `58 passed / 5 skipped / 0 failed`; full remaining suite `1,320 passed / 21 skipped / 11 failed / 14 errors` (combined `1,429`: `1,378 passed / 26 skipped / 11 failed / 14 errors` — `10` pre-existing host/baseline failures + `1` transient localhost failure in `test_app_environment_isolation.py` + `14` Miniconda dual-Tk setup errors in `test_locked_adaptive_safety.py`, both suites passing `32/32` standalone).
- **VPS / Release boundary:** `/api/lemmatize` has NOT been deployed to VPS `langstudyguard.com` (before deploy, add persistent/cross-restart quota, Caddy edge rate-limit/body-read timeout, and global OpenAI budget cap); public release remains `v1.6.0` (`fda24795e12c`); installed local EXE (`35EC02A6…`) and v1.5.0 backup (`6954DBDA…`) untouched; Brain sync NOT run.
- **Completed prior milestone:** PR #46 & PR #47 merged into `main`; `v1.6.0` released (`fda24795e12c`), locally installed, and Personal AI Brain synced (`b5ff10f0f443`).

## 3. Latest Leader / Owner decisions

- Owner (2026-12-20): Authorized merging PR #46 & PR #47 to `main`, building/installing and publishing GitHub Release `v1.6.0`, syncing AI Memory, and scheduling Reading Hybrid Contextual Lemmatization as the next feature.
- Tech Lead (2026-12-20): `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED` at source-review level for `c7eb6a7e2baf` / `bf42d4d3717d` and ADR-026 amendment.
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

Await ChatGPT Tech Lead review of PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) (`feat/reading-lemmatization`, F1–F6 safety corrections at `2a48918b7d8d` + docs checkpoint). Do not merge, deploy `/api/lemmatize` to VPS, rebuild production EXE, release, or run `brain sync` without explicit Owner authorization.
