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
  - **Reading Word Saving — Hybrid Contextual Lemmatization & Final Contract Closure (F1–F6 + B1–B3 + C1–C2)** (`385292eb441f`, closing baseline `b611f098af7b` — **`DEVELOPER-TESTED` / `PENDING TECH LEAD REVIEW`**):
    - C1: Explicit `AI refine` preserves manually entered meanings (both same-lemma and changed-lemma proposals stage behind explicit `Dùng gợi ý AI` / `Apply AI` acceptance and invalidate on subsequent edits; seamless AI replacement preserved when no manual meaning exists).
    - C2: `AIService.lemmatize_word` treats `auth_context.use_account_proxy=True` as authoritative — conflicting routing arguments (`profile` or `use_account_proxy=False`) fail closed with `AIError` and never invoke the direct provider; legitimate server-side and explicit non-account calls remain preserved.
    - F1–F6 + B1–B3 preserved: conservative offline lemmatization & `dictionary.lookup_with_headword`, word/meaning provenance, empty-word rejection, worker-owned `finally` inflight cleanup, account-bound `LemmatizeAuthContext` + `account_auth_epoch()` + `account_generation`, article-aware duplicates, strict AI/HTTP validation (`max_tokens=160`, `429`), ScreenGuard-safe overlay.
  - Test evidence (`385292eb441f`): `tests/test_reading_lemmatization.py` **`173 passed / 0 skipped / 0 failed`**; focused + 17 adjacent suites (Reading, Dictionary, AI, Vocab, Account, Env Isolation, ScreenGuard) **`347 passed / 0 skipped / 0 failed`**. Historical `2a48918b7d8d` combined full run: `1,378 passed / 26 skipped / 11 failed / 14 errors` (`10` pre-existing host/baseline failures + transient/dual-Tk single-process artifacts).
  - VPS deployment prerequisites (NOT YET DEPLOYED): `/api/lemmatize` is not deployed to live `langstudyguard.com`; before production VPS rollout, add persistent/cross-restart rate limits & quotas, global OpenAI spending safeguards, Caddy edge protection, and timeouts.
- **Coordination:** [ACTIVE_HANDOFF.md](agent_playbook/ACTIVE_HANDOFF.md).

## Applicable restrictions

- No public release / installed EXE / Startup / actual ScreenGuard lock without Owner authorization.
- No live production backend / live AI / real learner AppData without a new Owner-gated 20.3B brief.
- **18B.9 PAUSED, NOT CLOSED.** Drive **NOT CONFIGURED**. **18B.10B–E NOT AUTHORIZED**.
- External read-only AI Memory MCP pilot **approved**; in-product AI Memory / Taste Skill **not authorized**.
- Do not reopen accepted R4 or introduce R5 from documentation work.

## Next authorized action

1. Await ChatGPT Tech Lead review of PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) (`feat/reading-lemmatization`, C1–C2 final contract closure at `385292eb441f`).
2. Track remaining open gates separately as Owner prioritizes: Gate 3 rollback-reader closure (`APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED`), 7 R4 Windows symlink/handle cases, optional independent Codex QA, VPS deployment prerequisites for `/api/lemmatize`, and Brain Layer 4 freshness (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## Pointers (WARM)

- [invariants.md](invariants.md) · [architecture.md](architecture.md) · [roadmap.md](roadmap.md)
- [archive/INDEX.md](archive/INDEX.md) · [AI_AGENT_WORKFLOW.md](agent_playbook/AI_AGENT_WORKFLOW.md)
