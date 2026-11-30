# Phase 20.3B — Production-connected validation and controlled upgrade

Status: **ACTIVATION-SAFETY PREFLIGHT IN REVIEW** on `phase20.3b/production-connected-validation`.
Live production-connected execution remains **NOT STARTED** / Owner-gated.

Predecessor: Phase 20.3A **CLOSED** (`APP_20D3A_ARCHITECT_ACCEPTED_CLOSED`, PR #45 merge `81b53d7b8d592fe8bdc418cfb9b444a4b230d273`).
Genuine Leader handoff V1: **CLOSED** (`APP_GENUINE_LEADER_HANDOFF_V1_CLOSED`).

Public release remains **v1.5.0**. Proposed **v1.6.0** is merged unreleased. This checklist is **not** public-release authorization.

## Activation prerequisite (blocking before live work)

Before settings or stores open on any live activation path, startup must validate **exact resolved roots**:

| Role | Exact authorized root (confirm at runtime) |
|------|---------------------------------------------|
| Phase 20.3 RC base | `LG_AUTHORIZED_RC_ROOT` → exact resolved `…\20d3-release` (Owner launcher–supplied; **not** hardcoded in portable app code) |
| Phase 20.3 RC data | `LG_DATA_DIR` → exact child under that base (`data` network-refused, `data-connected` connected) |
| Ordinary production AppData | Exact resolved `%APPDATA%\langstudyguard` when `authorize_genuine_production` succeeds |

Do **not** rely only on directory-name segments. Same-name `20d3-release` under unauthorized parents is refused. Connected RC has **no** generic `assert_data_root_allowed` fallback.

**Trust boundary:** Launchers (`tools/launch_20d3_*.bat*`) set `LG_AUTHORIZED_RC_ROOT` to the Owner machine’s authorized base (example layout `D:\EnglishApp\.local\20d3-release`). Untrusted activation markers (`LG_RC_SMOKE`, EXE name, path segment alone) cannot override a missing or mismatched authorized root.

**Preserve / never activate as production:**

- `.local\20d1-candidate\`
- `.local\20d2-readiness\`
- Prior / retired RC AppData (`%APPDATA%\langstudyguard-rc`)
- Recovery / incident roots (`LanguageGuard-Recovery` and aliases)
- Unauthorized overlapping path aliases / symlink / junction / reparse redirects

### Architect findings (preflight)

| ID | Finding | Preflight result |
|----|---------|------------------|
| F1 | Path-segment-only RC auth | **Reproduced** (synthetic same-name parent accepted under old code). **Fixed:** exact `LG_AUTHORIZED_RC_ROOT` containment. |
| F2 | Connected RC generic fallback | **Reproduced** (`synthetic-rc-data` path). **Fixed:** all `rc_smoke` paths require exact authorized root; missing root → UNSUPPORTED / fail closed before settings. |
| F3 | Genuine production unrestricted roots | **Reproduced** (identity-only auth). **Fixed:** exact AppData equality via `validate_genuine_production_data_root`. |
| F4 | Auto account sync after login | **Documented** (behavior preserved). Connected RC is not guest-trial; successful login / frozen startup may call `maybe_start_account_sync` and perform authorized server reads/writes. Future connected smoke must use a dedicated test account and explicitly authorize those operations. **Not executed** in this preflight. |

### Startup validation order

1. Module import / identity resolution (fail closed on identity errors).
2. `config.reload()` — candidate / isolated-RC / production-RC isolation errors set `_DATA_ROOT_ERROR` and clear tokens **before** `_read_settings()`.
3. Genuine frozen production `data_dir()` exact-root check when applicable.
4. `main()` re-checks `data_root_error`, candidate / isolated / production-RC isolation **before** `install.prepare()`, UI, sync, or network.

## Checklist (Owner-gated)

### 1. Preflight

- [x] Activation-safety brief authorized local exact-root work (this branch)
- [x] Verified remote main baseline `e6419d0a95875df3bf119a6076e954555cb4d8ee`
- [x] Exact RC / production root policy implemented + synthetic tests
- [ ] New Owner/Architect brief explicitly authorizes **production-connected** RC smoke and/or controlled upgrade
- [ ] Protected-path before snapshot on the Owner machine (production AppData, installed EXE, Startup)

### 2. Production-connected RC validation (future brief)

- [ ] Launch via Owner-authorized connected procedure (`tools/launch_20d3_production_connected_rc.bat.example` → private launcher with `LG_AUTHORIZED_RC_ROOT`)
- [ ] Dedicated test account; authentication only when explicitly authorized
- [ ] Explicitly distinguish authorized server **reads** vs **writes** after login (F4)
- [ ] Existing vocabulary sync behavior preserved (no practice/sentence sync payloads)
- [ ] ScreenGuard lock / emergency enrollment / production updater / Startup registration remain off for RC
- [ ] Adaptive Vocabulary remains finite and Owner-acceptable under connected isolation

### 3. Controlled upgrade / rollback acceptance (prepare — do not run yet)

Synthetic probe reference: `app/upgrade_v150_v160.py` (fixtures only; no production AppData).

Before any Owner-authorized upgrade gate, record:

- [ ] Backup scope and integrity verification (production AppData)
- [ ] Guest and account separation preserved
- [ ] Vocabulary UUID preservation
- [ ] Vocabulary, Progress/SRS, AttemptHistory, and account outbox preservation
- [ ] Preferences and language settings preservation
- [ ] Idempotent migration
- [ ] SQLite integrity and compatibility
- [ ] v1.5.0 rollback-reader compatibility (`V150_TAG` / `154bf03c…` readers)
- [ ] Treatment of new practice / sentence local files during rollback (`practice_records.db`, `sentence_skill_records.db` — local-only; ignorable by v1.5.0 readers)
- [ ] Explicit distinction: **local file rollback ≠ remote server write rollback**

Do **not** claim reverting local files rolls back remote sync events.

### 4. After validation (still separately gated)

- [ ] Public release brief (if seeking release)
- [ ] Installed EXE / Startup replacement only under explicit Owner authorization

## STOP

- No live backend/credentials/learner data without the authorizing connected brief.
- No VPS operations, force-push, or AI Memory engine/permission changes from this checklist alone.
- Merge of 20.3A / Leader handoff closeout does **not** satisfy connected validation.
- This preflight does **not** authorize merge to main or production-connected execution.
