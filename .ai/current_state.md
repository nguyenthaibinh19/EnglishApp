# Current state

> HOT rolling snapshot. Soft budget ~8–12 KB UTF-8. Historical narrative: Git pathspecs + [archive/INDEX.md](archive/INDEX.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](agent_playbook/KNOWLEDGE_LIFECYCLE.md).

## Product position (released vs merged vs pending)

| Layer | State |
|-------|--------|
| **Public release** | **v1.6.0** (Owner-authorized release 2026-12-20 from `main`, merging PR #46 `7230ab0` and PR #47 `9c5bfed…`; source-review accepted via `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED`). Historical v1.5.0 release (`154bf03c…`, 978 passed / 24 skipped / 0 failed) remains backed up locally as `langstudyguard.v1.5.0.exe.bak`. |
| **Merged on main** | Phases **19.2B–19.6**, **20.1–20.3A**, **20.3B R4** (PR #46 `7230ab0`), and **UI Unification + Unified Locked/Unlocked Adaptive Vocabulary** (PR #47 `9c5bfed…`, impl `c7eb6a7e2baf`). |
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
  - Test evidence on accepted implementation `c7eb6a7e2baf`: focused 13-suite run `197 passed / 3 skipped / 1 host-locale native=vi baseline failure` (`tests/test_locked_adaptive_safety.py` 14/14 PASS); combined full regression (`1,264` total): `test_health_monitor.py` standalone `58 passed / 5 skipped / 0 failed` + remaining suite `1,168 passed / 21 skipped / 12 baseline/env failed / 0 errors` = `1,226 passed / 26 skipped / 12 failed / 0 errors` (zero introduced regressions). Independent Codex QA was not run prior to Owner-authorized `v1.6.0` release.
  - **Public release `v1.6.0`:** Built from `main` (`channel=production`, `version=1.6.0`, `bundled_secrets.json` containing only `account_server_url=https://langstudyguard.com`), installed locally to `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe` (preserving `langstudyguard.v1.5.0.exe.bak` untouched), and published on GitHub Releases as `v1.6.0` (`langstudyguard.zip`).
- **Owner Memory sync:** run `sync-brain.cmd` / `brain sync --project-id english-app` against verified `origin/main` after `v1.6.0` release push. Layer 4 finding `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` remains tracked separately.
- **Active feature PR branch (`feat/reading-lemmatization`, PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48), branched from `main` @ `b5ff10f0f443`):**
  - **Reading Word Saving — Hybrid Contextual Lemmatization & Safety Corrections (F1–F6)** (`2a48918b7d8d`, correcting reviewed `91f02f956dd8` / `fbe8a63e52a5` — **`DEVELOPER-TESTED` / `PENDING TECH LEAD REVIEW`**):
    - F1: Conservative offline lemmatization (verified dictionary headwords never overridden; no unverified suffix rules in no-pack mode; `existing_words` never proves semantic equivalence; multi-candidate dictionary hits stay conservative; German capitalization & accents preserved).
    - F2: Immutable popup-scoped `_PopupRequestSnapshot` + `StringVar.trace_add("write")` revisions across Save/Translate/Toggle/AI/account/language/close; eliminates stale word+meaning mixups; preserves account-proxy routing via explicit `language_code`/`native_code` without `profile`.
    - F3: Article-aware `inspect_existing_vocab_entry` distinguishes conflicting explicit articles (`de pad` vs `het pad`, `de bal` vs `het bal`, `der/die/das Band`, `le/la tour`) and handles ambiguous bare matches without silently picking the wrong entry.
    - F4: Strict `sanitize_lemmatize_ai_payload` rejects non-string/malformed lemmas & metadata; `/api/lemmatize` validates supported study languages (no default fallback) and native languages (`vi`|`en`) before invoking the provider.
    - F5: Explicit non-blocking `Gợi ý AI` / `AI refine` button (zero auto-calls on word click), scoped bounded session cache (`128`), client in-flight dedupe, `max_tokens=160`, server in-process per-account rate limit (`30/min`) & concurrency guard (`2/user`, `8/global`, HTTP `429`).
    - F6: In-window `tk.Frame` overlay never pauses ScreenGuard, clamps above `_emergency_btn`, releases grab on close/Escape/outside-click/failure, routes outside clicks on Emergency Exit safely, and ignores post-destroy callbacks.
  - Test evidence (`2a48918b7d8d`): `tests/test_reading_lemmatization.py` `165 passed / 0 failed`; focused + 16 adjacent suites `320 passed / 1 skipped / 0 failed`; standalone `test_health_monitor.py` `58 passed / 5 skipped / 0 failed`; full remaining suite `1,320 passed / 21 skipped / 11 failed / 14 errors` (combined `1,429`: `1,378 passed / 26 skipped / 11 failed / 14 errors` — `10` pre-existing host/baseline failures + `1` transient socket failure in `test_app_environment_isolation.py` + `14` Miniconda dual-Tk setup errors in `test_locked_adaptive_safety.py`, both suites passing `32/32` standalone).
  - VPS deployment prerequisites (NOT YET DEPLOYED): `/api/lemmatize` is not deployed to live `langstudyguard.com`; before production VPS rollout, add persistent/cross-restart rate limits, Caddy edge rate limiting + body-read timeout, and global OpenAI spend/budget cap in addition to the in-process guard.
- **Coordination:** [ACTIVE_HANDOFF.md](agent_playbook/ACTIVE_HANDOFF.md).

## Applicable restrictions

- No public release / installed EXE / Startup / actual ScreenGuard lock without Owner authorization.
- No live production backend / live AI / real learner AppData without a new Owner-gated 20.3B brief.
- **18B.9 PAUSED, NOT CLOSED.** Drive **NOT CONFIGURED**. **18B.10B–E NOT AUTHORIZED**.
- External read-only AI Memory MCP pilot **approved**; in-product AI Memory / Taste Skill **not authorized**.
- Do not reopen accepted R4 or introduce R5 from documentation work.

## Next authorized action

1. Await ChatGPT Tech Lead review of PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) (`feat/reading-lemmatization`, F1–F6 safety corrections at `2a48918b7d8d`).
2. Track remaining open gates separately as Owner prioritizes: Gate 3 rollback-reader closure (`APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED`), 7 R4 Windows symlink/handle cases, optional independent Codex QA, VPS deployment prerequisites for `/api/lemmatize`, and Brain Layer 4 freshness (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## Pointers (WARM)

- [invariants.md](invariants.md) · [architecture.md](architecture.md) · [roadmap.md](roadmap.md)
- [archive/INDEX.md](archive/INDEX.md) · [AI_AGENT_WORKFLOW.md](agent_playbook/AI_AGENT_WORKFLOW.md)
