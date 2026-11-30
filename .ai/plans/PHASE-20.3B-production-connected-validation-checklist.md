# Phase 20.3B — Production-connected validation and controlled upgrade

Status: **NOT STARTED** — Owner/Architect brief required before any live activation.

Predecessor: Phase 20.3A **CLOSED** (`APP_20D3A_ARCHITECT_ACCEPTED_CLOSED`, PR #45 merge `81b53d7b8d592fe8bdc418cfb9b444a4b230d273`).

Public release remains **v1.5.0**. Proposed **v1.6.0** is merged unreleased. This checklist is **not** public-release authorization.

## Activation prerequisite (blocking before live work)

Before settings or stores open on any live activation path, startup must validate **exact resolved roots**:

| Role | Exact authorized root (confirm at runtime) |
|------|---------------------------------------------|
| Phase 20.3 production-shaped RC data | Resolved path under `D:\EnglishApp\.local\20d3-release\` (typically `...\20d3-release\data`) via explicit `LG_DATA_DIR` |
| Ordinary production AppData | Resolved `%APPDATA%\langstudyguard` only when `authorize_genuine_production` succeeds |

Do **not** rely only on directory-name segments. Confirm canonical resolved paths (normalized absolute paths) match the authorized roots above.

**Preserve / never activate as production:**

- `.local\20d1-candidate\`
- `.local\20d2-readiness\`
- Prior / retired RC AppData (`%APPDATA%\langstudyguard-rc`)
- Recovery / incident roots (`LanguageGuard-Recovery` and aliases)
- Unauthorized overlapping path aliases

## Checklist (Owner-gated)

### 1. Preflight

- [ ] New Owner/Architect brief explicitly authorizes production-connected RC smoke and/or controlled upgrade
- [ ] Verified remote main SHA recorded
- [ ] Exact RC data root and production AppData root resolved and logged before settings/stores open
- [ ] Protected-path before snapshot (production AppData, installed EXE, Startup)

### 2. Production-connected RC validation

- [ ] Launch via Owner-authorized connected procedure (`tools/launch_20d3_production_connected_rc.bat.example` → authorized launcher)
- [ ] Account authentication only when explicitly authorized
- [ ] Existing vocabulary sync behavior preserved (no practice/sentence sync payloads)
- [ ] ScreenGuard lock / emergency enrollment / production updater / Startup registration remain off for RC
- [ ] Adaptive Vocabulary remains finite and Owner-acceptable under connected isolation

### 3. Controlled upgrade / rollback

- [ ] Owner-authorized backup of production AppData before any upgrade
- [ ] Controlled upgrade probe from v1.5.0 → proposed v1.6.0 candidate
- [ ] Rollback / reader compatibility evidence recorded
- [ ] No silent promotion of trial/recovery roots

### 4. After validation (still separately gated)

- [ ] Public release brief (if seeking release)
- [ ] Installed EXE / Startup replacement only under explicit Owner authorization

## STOP

- No live backend/credentials/learner data without the authorizing brief.
- No VPS operations, force-push, or AI Memory engine/permission changes from this checklist alone.
- Merge of 20.3A does **not** satisfy this checklist.
