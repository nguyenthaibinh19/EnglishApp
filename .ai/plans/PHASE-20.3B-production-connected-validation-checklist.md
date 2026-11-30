# Phase 20.3B — Production-connected validation and controlled upgrade

Status: **ACTIVATION-SAFETY PREFLIGHT R1 IN REVIEW** on `phase20.3b/production-connected-validation` (PR #46).
Architect decision: `APP_20D3B_ACTIVATION_PREFLIGHT_CHANGES_REQUIRED` (F2/F4 accepted; F1/F3 partial → B1–B4).
Live production-connected execution remains **NOT STARTED** / Owner-gated.

Predecessor: Phase 20.3A **CLOSED** (`APP_20D3A_ARCHITECT_ACCEPTED_CLOSED`, PR #45 merge `81b53d7b8d592fe8bdc418cfb9b444a4b230d273`).
Genuine Leader handoff V1: **CLOSED** (`APP_GENUINE_LEADER_HANDOFF_V1_CLOSED`).

Public release remains **v1.5.0**. Proposed **v1.6.0** is merged unreleased. This checklist is **not** public-release authorization.

## Activation prerequisite (blocking before live work)

Before settings or stores open on any live activation path, startup must validate **exact resolved roots**:

| Role | Exact authorized root (confirm at runtime) |
|------|---------------------------------------------|
| Phase 20.3 RC independent anchor | Frozen EXE layout `…/20d3-release/dist/<langstudyguard-rc*.exe>` (portable). Non-frozen synthetic seam: `LG_TEST_RC_ANCHOR` only (ignored when frozen). |
| Phase 20.3 RC launcher confirmation | `LG_AUTHORIZED_RC_ROOT` must **match** the independent anchor (not sole evidence). |
| Phase 20.3 RC data (network-refused) | Exact `LG_DATA_DIR` = `<anchor>/data` |
| Phase 20.3 RC data (connected) | Exact `LG_DATA_DIR` = `<anchor>/data-connected` |
| Ordinary production AppData | Exact resolved `%APPDATA%\langstudyguard` when `authorize_genuine_production` succeeds |

Do **not** rely only on directory-name segments or two freely rewritten env vars. Containment alone is insufficient — mode-specific exact equality is required. Cross-mode `data` ↔ `data-connected`, base, `dist`, and unrelated children are refused. Connected RC has **no** generic fallback.

**Trust model / limitations:** Independent anchor comes from the verified frozen RC executable path. Owner launchers confirm with `LG_AUTHORIZED_RC_ROOT` and create mode data dirs only after EXE layout checks. Does **not** claim protection against an administrator or malicious process with full host control. No cryptographic signing; no hardcoded Owner workstation path in portable `app/` code.

**Preserve / never activate as production:**

- `.local\20d1-candidate\`
- `.local\20d2-readiness\`
- Prior / retired RC AppData (`%APPDATA%\langstudyguard-rc`)
- Recovery / incident roots (`LanguageGuard-Recovery` and aliases)
- Unauthorized overlapping path aliases / symlink / junction / reparse redirects

### Architect findings (preflight → R1)

| ID | Finding | Result |
|----|---------|--------|
| F1 | Path-segment-only RC auth | Partial after V1; **B1** requires independent EXE-layout anchor + matching env confirmation. |
| F2 | Connected RC generic fallback | **Accepted** at source-review (kept). |
| F3 | Genuine production unrestricted roots | Partial; **B3** validates destination before legacy migration. |
| F4 | Auto account sync after login | **Accepted** documentation (behavior preserved; not executed). |
| B1 | Independent trusted RC root anchor | **Corrected:** frozen `dist/` EXE parent + `LG_AUTHORIZED_RC_ROOT` must match; decoy dual-env rewrite refused; `LG_TEST_RC_ANCHOR` non-frozen only. |
| B2 | Mode-specific exact data roots | **Corrected:** network-refused=`data`, connected=`data-connected`; cross-mode refused. |
| B3 | Validate before migration | **Corrected:** `validate_genuine_production_data_root` before `_migrate_user_data`; legacy source reparse-checked; refused activation skips settings read. |
| B4 | Strict activation path resolution | **Corrected:** fail-closed resolver; INVALID attributes refuse; no soft realpath fallback; missing final under validated parent allowed. |

### Startup validation order

1. Module import / identity resolution (fail closed on identity errors).
2. `config.reload()` — raw RC markers / candidate / isolated-RC isolation errors set `_DATA_ROOT_ERROR` and clear tokens **before** `_read_settings()` (exceptions on RC markers do not fall through).
3. Genuine frozen production: validate exact AppData **before** DutchGuard migration / mkdir.
4. `main()` re-checks isolation **before** `install.prepare()`, UI, sync, or network.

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
