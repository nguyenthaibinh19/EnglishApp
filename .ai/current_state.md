# Current state

> HOT rolling snapshot. Soft budget ~8–12 KB UTF-8. Historical narrative: Git pathspecs + [archive/INDEX.md](archive/INDEX.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](agent_playbook/KNOWLEDGE_LIFECYCLE.md).

## Product position (released vs merged vs pending)

| Layer | State |
|-------|--------|
| **Public release** | **v1.6.1** (Owner-authorized release 2026-12-20 from `main`, adding Tech Lead–accepted PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) `d1ab6b026a0b` on top of v1.6.0 / PR #46 `7230ab0` / PR #47 `9c5bfed…`). Historical v1.5.0 release (`154bf03c…`, 978 passed / 24 skipped / 0 failed) remains backed up locally as `langstudyguard.v1.5.0.exe.bak`. |
| **Merged on main** | Phases **19.2B–19.6**, **20.1–20.3A**, **20.3B R4** (PR #46 `7230ab0`), **UI Unification + Unified Locked/Unlocked Adaptive Vocabulary** (PR #47 `9c5bfed…`, impl `c7eb6a7e2baf`), and **Reading Hybrid Lemmatization & Consistency Closure** (PR #48 `d1ab6b026a0b`, impl `385292eb441f`). |
| **Phase 20.1 / 20.2** | **CLOSED** on main. 20.1 PR [#43](https://github.com/nguyenthaibinh19/EnglishApp/pull/43). 20.2 Architect `APP_20D2_ARCHITECT_ACCEPTED_CLOSED`. |
| **Phase 20.3A** | **CLOSED** — `APP_20D3A_ARCHITECT_ACCEPTED_CLOSED` / `APP_20D3A_CLOSED_PRODUCTION_RC`. PR [#45](https://github.com/nguyenthaibinh19/EnglishApp/pull/45) merge `81b53d7b8d592fe8bdc418cfb9b444a4b230d273`. Adaptive Owner-accepted (`APP_20D3A_ADAPTIVE_OWNER_TRIAL_ACCEPTED`). Proposed **v1.6.0** merged, **not** released. |
| **Knowledge lifecycle V1** | **Architect-accepted closed** (`APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED`). |
| **Continuous Leader handoff V1** | **Architect-accepted closed** (`APP_CONTINUOUS_LEADER_HANDOFF_V1_ARCHITECT_ACCEPTED_CLOSED`). Permanent kickoff: [LEADER_ONBOARDING_PROMPT.md](agent_playbook/LEADER_ONBOARDING_PROMPT.md). |
| **Genuine Leader transition** | **CLOSED** — `APP_GENUINE_LEADER_HANDOFF_V1_CLOSED` / docs closeout accepted. Historical ChatGPT Leader conversation. |
| **Phase 20.3B** | **Activation-safety preflight R4 accepted & MERGED (PR #46 `7230ab0`)** — `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`; independent 55 pass / 7 UNVERIFIED skips / 0 fail. Separate frozen R4 RC smoke remains NOT STARTED; Gate 3 rollback reader closure remains **UNVERIFIED** (`APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED`). [checklist](plans/PHASE-20.3B-production-connected-validation-checklist.md). |

## Architecture & operations (short)

- Desktop is local-first. Production AI credentials stay **server-side**. `LocalAIProvider` **NOT AUTHORIZED**.
- **Production Cloud Sync (three facts):** (1) historical pilot **ON** 2026-11-24; (2) **not rechecked** 2026-11-27; (3) further activation still **Owner-gated**. `SKIPPED` ≠ restore success.
- Runtime modes: local-candidate / isolated 20d2 / network-refused 20d3 / production-connected RC / installed production — `learning_runtime` policy.
- Practice / sentence records **device-local**. Genuine production persistence requires verified identity and exact AppData. Identity: [ADR-025](decisions/ADR-025-environment-identity-and-isolation.md).
- Public `v1.6.0` (canonical `main`): both unlocked and locked ScreenGuard Vocabulary route to unified single-exercise Adaptive Vocabulary (`adaptive_vocab_allowed`); Sentence Practice remains unlocked-only (`adaptive_unlocked_allowed`). Historical `v1.5.0` remained classic `VocabQuizApp`.

### Operational recovery boundaries (concise)

- Do not promote `.local\20d1-candidate\`, `.local\20d2-readiness\`, prior RC AppData, or recovery roots as production.
- Authorized 20d3 RC: independent frozen layout under `.local\20d3-release\`; network-refused data exact `<base>/data`; connected data exact `<base>/data-connected`; `LG_AUTHORIZED_RC_ROOT` must match. Ordinary production AppData: `%APPDATA%\langstudyguard` when genuine production is authorized.
- Backup timers gated; `SKIPPED` is not restore success.
- UNSAFE audit / `--lock` DEFERRED / D5A2D2–D3 FAIL — [NEGATIVE_KNOWLEDGE.md](agent_playbook/NEGATIVE_KNOWLEDGE.md).

## Current task / review checkpoint

- **Merged PRs on canonical `main` (2026-12-20):**
  - PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46) (`phase20.3b/production-connected-validation`) merged at `7230ab0` (`APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`).
  - PR [#47](https://github.com/nguyenthaibinh19/EnglishApp/pull/47) (`feat/ui-unification`, impl `c7eb6a7e2baf`, docs `cade1c145440`) merged at `9c5bfed5cdd1a90337fb5901e55573435c07aeec` (`APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED` at source-review level).
  - PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) (`feat/reading-lemmatization`, final accepted impl `385292eb441f`, docs `7c7034738fc3`) **Tech Lead accepted & merged into `main`** at `d1ab6b026a0ba5cd5e231eb5b81fe2bf6fc71b21`:
    - Reading Hybrid Contextual Lemmatization with F1–F6, B1–B3, and C1–C2 protections (conservative offline lemmatization & `dictionary.lookup_with_headword`, word/meaning provenance preserving manual meanings on edit and explicit `AI refine`, empty-word rejection, worker-owned `finally` inflight cleanup, authoritative account-bound `LemmatizeAuthContext`, article-aware duplicates, strict AI/HTTP validation with `max_tokens=160` and in-process `429` limits, ScreenGuard-safe overlay).
    - Test evidence (`385292eb441f`): `tests/test_reading_lemmatization.py` **`173 passed / 0 skipped / 0 failed`**; focused + 17 adjacent suites (Reading, Dictionary, AI, Vocab, Account, Env Isolation, ScreenGuard) **`347 passed / 0 skipped / 0 failed`**. Historical `2a48918b7d8d` combined full run: `1,378 passed / 26 skipped / 11 failed / 14 errors` (`10` pre-existing host/baseline failures + transient/dual-Tk single-process artifacts).
  - **Public release `v1.6.1`:** Owner-authorized build from `main` (`channel=production`, `version=1.6.1`, `bundled_secrets.json` containing only `account_server_url=https://langstudyguard.com`), installed locally to `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe` (preserving `langstudyguard.v1.5.0.exe.bak` untouched), and published on GitHub Releases as `v1.6.1` (`langstudyguard.zip`). Independent Codex QA was not run prior to Owner-authorized `v1.6.0`/`v1.6.1` releases.
  - **VPS `/api/lemmatize` hardening on `main` (`d581b4a1f2c4`, `DEVELOPER-TESTED`, live VPS deploy pending interactive SSH):**
    - Added `app/lemmatize_quota.py` (separate lazy SQLite `lemmatize_quota.db`, zero PII/tokens, survives restarts: `30/min` per-user sliding window, `300/day` per-user UTC cap, `5000/day` global UTC cap, `2/user` & `8/global` concurrency, HTTP `429` on limit, fail-closed HTTP `503` on DB error) + 8 KB body cap / 15s bounded read timeout on `/api/lemmatize` + hardened `deploy/hetzner/Caddyfile` (`read_body 15s`, `read_header 10s`, `write 90s`, `idle 2m`, `max_size 80KB`, `response_header_timeout 75s`, security headers) + idempotent update script `deploy/hetzner/deploy_lemmatize_update.sh` (preserves `.env`, `accounts.db`, `study_sync.db`, `STUDY_SYNC_ENABLED`, backup/health timers, and `/opt/language-guard-offbox`).
    - Test evidence (`d581b4a1f2c4`): `test_hetzner_package.py` + `test_reading_lemmatization.py` (`175` tests) + `test_sync_api.py` + `test_login_api_compatibility.py` = **`202 passed / 0 skipped / 0 failed`**.
    - Live VPS execution status: automated non-interactive SSH to `root@2.28.42.32` returned `Permission denied (publickey,password)`; live VPS `langstudyguard.com` still runs prior server source until Owner provides SSH access or runs `sudo bash deploy/hetzner/deploy_lemmatize_update.sh langstudyguard.com` on the VPS. OpenAI account billing cap remains an Owner-managed safeguard alongside the `5000/day` server global cap.
- **Owner Memory sync:** run `sync-brain.cmd` / `brain sync --project-id english-app` against verified `origin/main` after `v1.6.1` release push. Layer 4 finding `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` remains tracked separately.
- **Coordination:** [ACTIVE_HANDOFF.md](agent_playbook/ACTIVE_HANDOFF.md).

## Applicable restrictions

- No public release / installed EXE / Startup / actual ScreenGuard lock without Owner authorization.
- No live production backend / live AI / real learner AppData without a new Owner-gated 20.3B brief.
- **18B.9 PAUSED, NOT CLOSED.** Drive **NOT CONFIGURED**. **18B.10B–E NOT AUTHORIZED**.
- External read-only AI Memory MCP pilot **approved**; in-product AI Memory / Taste Skill **not authorized**.
- Do not reopen accepted R4 or introduce R5 from documentation work.

## Next authorized action

1. Complete live VPS rollout of `d581b4a1f2c4` via `sudo bash deploy/hetzner/deploy_lemmatize_update.sh langstudyguard.com` (requires Owner SSH session or SSH credentials) and verify live `/api/lemmatize` + OpenAI billing cap, or move to Owner's next feature.
2. Track remaining open gates separately as Owner prioritizes: Gate 3 rollback-reader closure (`APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED`), 7 R4 Windows symlink/handle cases, optional independent Codex QA, and Brain Layer 4 freshness (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## Pointers (WARM)

- [invariants.md](invariants.md) · [architecture.md](architecture.md) · [roadmap.md](roadmap.md)
- [archive/INDEX.md](archive/INDEX.md) · [AI_AGENT_WORKFLOW.md](agent_playbook/AI_AGENT_WORKFLOW.md)
