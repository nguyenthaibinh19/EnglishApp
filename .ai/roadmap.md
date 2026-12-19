# Roadmap

Directional plan — **not** a rigid release commitment. HOT compact view (~8–12 KB). Older checkpoint narratives: Git `3c116b2497ccb7f61d31dc05852dd12250bfebbf:.ai/roadmap.md` and [archive/INDEX.md](archive/INDEX.md).

## Now (2026-12-19)

| Priority | Status | Notes |
|----------|--------|-------|
| **Phase 20.3A production RC** | **CLOSED** on main | `APP_20D3A_ARCHITECT_ACCEPTED_CLOSED`; PR [#45](https://github.com/nguyenthaibinh19/EnglishApp/pull/45) `81b53d7…`; proposed v1.6.0 merged **unreleased**. [Plan](plans/PHASE-20.3-production-activation-checklist.md) |
| **Phase 20.3B** | Preflight R4 accepted; connected/upgrade **NOT STARTED** | Unmerged PR #46. Actual frozen EXE and production-connected execution remain Owner-gated. [Checklist](plans/PHASE-20.3B-production-connected-validation-checklist.md) |
| Knowledge lifecycle V1 | **Architect-accepted closed** | `APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED` |
| Phase 20.2 integrated RC | CLOSED | `APP_20D2_CLOSED_INTEGRATED_RC` |
| Phase 20.1 local candidate | CLOSED / Architect-accepted | PR #43 |
| Public product | **v1.5.0** | Installed download; Study button = legacy locked quiz. Proposed v1.6.0 merged source adds unlocked Adaptive; public release remains separately gated. |
| Learning 19.2B–19.6 + 20.x | Merged, **unreleased** | Adaptive / practice / sentence / Library-Progress-Settings + 20.3A RC source |
| **18B.9 off-box** | **PAUSED, NOT CLOSED** | Drive NOT CONFIGURED; do not resume without brief |
| 18B.10B–E | NOT AUTHORIZED | 18B.10A audit accepted / implementation deferred |
| AI Memory **in product** | NOT AUTHORIZED | External read-only MCP pilot **is** approved |
| Taste Skill | NOT AUTHORIZED | [AI-TOOLCHAIN…](plans/AI-TOOLCHAIN-SECURITY-AND-LOCAL-MEMORY.md) |

## Proposed v1.6.0 scope (merged, unreleased)

In scope for later Owner-gated activation: unlocked Adaptive Vocabulary, optional Dutch A1 Sentence Practice, device-local practice/sentence persistence, existing account/vocab sync contracts, ADR-025 production RC path.

**Deferred** for initial v1.6.0 unless separately accepted: locked Adaptive replacement; full C-APP-AI-001 structured sentence wire extension; live AI grading as default.

## Closed learning work (merged / unreleased)

| Phase | Merge | Plan |
|------:|-------|------|
| 19.6 Library / Progress / Settings | `e3a6386…` PR #42 | [PHASE-19.6…](plans/PHASE-19.6-library-progress-settings.md) |
| 19.5B Structured feedback / skill | `98cf219…` PR #41 | [PHASE-19.5B…](plans/PHASE-19.5B-structured-feedback-sentence-skill.md) |
| 19.5A Sentence practice | `5812be0…` PR #40 | [PHASE-19.5A…](plans/PHASE-19.5A-sentence-practice.md) |
| 19.4C Adaptive integration | `55a1efc…` PR #38 | [PHASE-19.4C…](plans/PHASE-19.4C-adaptive-study-integration.md) |
| 19.4B Practice records | `91d3c60…` PR #36 | [PHASE-19.4B…](plans/PHASE-19.4B-practice-records.md) |
| 19.4A Adaptive vocabulary | `e333731…` PR #34 | [PHASE-19.4A…](plans/PHASE-19.4A-adaptive-vocabulary.md) |
| 19.3 Multilingual audio (WinRT path) | `7aedf7a…` PR #32 | [PHASE-19.3…](plans/PHASE-19.3-multilingual-audio.md) |
| 19.2B Study UI | `5f8f3c0…` PR #31 | [PHASE-19.2B…](plans/PHASE-19.2B-study-ui.md) |

Accepted UX direction (spec): [PHASE-19.1…](plans/PHASE-19.1-ux-redesign-spec.md). Item 8 (mascot) remains deferred.

## Account / sync / ops (stable facts)

- **18C.1 / 18C.2 / 18C.3B CLOSED** (Architect-accepted).
- **Cloud Sync:** historical pilot observation **ON** (2026-11-24); **not rechecked** 2026-11-27; further activation/timer changes still **Owner-gated**. Do not equate that observation with a current verified reading or with release authorization.
- Sync-backup timer stays **disabled** unless Owner-authorized; natural `SKIPPED` ≠ successful restore; same-VPS sync backup ≠ off-box recovery.
- Trial roots (`.local\20d1-candidate\`, `.local\20d2-readiness\`, prior RC AppData) are **not** production data.
- Windows installation safety: [ADR-023](decisions/ADR-023-windows-installation-safety.md). Startup `--lock` hotfix still **DEFERRED** (undiagnosed).
- Off-box map (paused): [PHASE-18B.9-offbox-status.md](plans/PHASE-18B.9-offbox-status.md). FAIL/UNSAFE pointers: [NEGATIVE_KNOWLEDGE.md](agent_playbook/NEGATIVE_KNOWLEDGE.md).

## Architecture phases 1–18B.8 (summary)

Phases **1–14** established scheduler separation, language registry, AI abstraction, pytest, attempts, Mistake Book, SRS v2, planner, StudySession, Home, Library, vocab UUID, model v2. **14.5** project memory. **15–17** enrichment, progress dashboard, Listening foundation + local TTS + AI listening content. **18A–18B.8** account sync foundation through production **monitoring**. Detail lives in ADRs and archived/completed plans — do not re-copy into HOT docs.

## Near-term (directional)

1. After documentation closeout: Antigravity recovers architecture/source/tests with the Owner. Next product gates remain actual frozen RC build / isolated smoke, then separately scoped connected smoke / controlled upgrade. Public release stays separately gated. PR #46 remains unmerged.
2. After an **accepted merge to verified remote `main`**, Owner may run `brain sync --project-id english-app`. Do not sync from this unmerged review branch. Sync does not necessarily refresh Layer 4 checkpoints.
3. Resume 18B.9 only under a new Owner brief (Drive/OAuth/age provisioning still outstanding).
4. Optional later product: dictionary enrichment, Reading Lab, Listening analytics (not mastery), website (Antigravity workspace).

## Long-term (directional)

StudyGuard local AI provider (when authorized), evaluation datasets, broader sync transport, code signing / distribution, commercial layer, possible mobile/web clients.

## Deferred / non-goals (now)

- Premature FSRS mixed into Progress persistence.
- Embedding production OpenAI keys in the desktop app.
- Silent cloud TTS fallback for Listening.
- Treating chat history as project source of truth.
- Bundling `.ai/` into the frozen executable.
- Implementing 18B.10B–E or GOV-0C without authorization.
