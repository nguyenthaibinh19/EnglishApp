# Roadmap

Directional plan — **not** a rigid release commitment. HOT compact view (~8–12 KB). Older checkpoint narratives: Git `3c116b2497ccb7f61d31dc05852dd12250bfebbf:.ai/roadmap.md` and [archive/INDEX.md](archive/INDEX.md).

## Now (2026-12-24)

| Priority | Status | Notes |
|----------|--------|-------|
| **Public product (`v1.8.0`)** | **RELEASED** (Owner-authorized, 2026-12-24) | PR [#65](https://github.com/nguyenthaibinh19/EnglishApp/pull/65). Optional screen lock, fox reminder, Start Menu and desktop shortcuts, reinstall fix. [Record](plans/DESKTOP-v1.8.0-RELEASE.md) |
| **Earlier release (`v1.7.0`)** | **RELEASED** (Owner-authorized, 2026-12-24) | PR [#62](https://github.com/nguyenthaibinh19/EnglishApp/pull/62). Redesign, own language first, sync and settings fixes, one running copy, restart after an update. [Record](plans/DESKTOP-v1.7.0-RELEASE.md) |
| **Earlier release (`v1.6.1`)** | **RELEASED** (Owner-authorized, 2026-12-20) | Merged PR #46 (`7230ab0`) + PR #47 (`9c5bfed…`) + PR #48 (`d1ab6b026a0b`, Tech Lead accepted impl `385292eb441f`). Includes CustomTkinter UI unification, unified single-exercise Adaptive Vocabulary for unlocked and locked ScreenGuard sessions, Dutch A1 Sentence Practice (unlocked), device-local practice/sentence persistence, Phase 20.3B R4 activation-safety preflight, and Reading Hybrid Contextual Lemmatization (F1–F6 + B1–B3 + C1–C2). Independent Codex QA, Gate 3 rollback-reader closure, and VPS `/api/lemmatize` rollout remain unrun/deferred. |
| **App redesign to match the website (PR [#57](https://github.com/nguyenthaibinh19/EnglishApp/pull/57), [#58](https://github.com/nguyenthaibinh19/EnglishApp/pull/58))** | **RELEASED in v1.7.0** (merged 2026-12-23) | Desktop only. [ADR-028](decisions/ADR-028-learner-facing-presentation.md) |
| **Desktop release stabilization (PR [#59](https://github.com/nguyenthaibinh19/EnglishApp/pull/59), [#60](https://github.com/nguyenthaibinh19/EnglishApp/pull/60), [#61](https://github.com/nguyenthaibinh19/EnglishApp/pull/61))** | **RELEASED in v1.7.0** (merged 2026-12-23) | Closed by the Tech Lead. Open points: [ACTIVE_HANDOFF.md](agent_playbook/ACTIVE_HANDOFF.md) Section 4 |
| **Optional screen lock and fox reminder (PR [#63](https://github.com/nguyenthaibinh19/EnglishApp/pull/63), [#64](https://github.com/nguyenthaibinh19/EnglishApp/pull/64))** | **RELEASED in v1.8.0** | Tech Lead accepted. Desktop only. [ADR-029](decisions/ADR-029-optional-screen-lock.md), [ADR-030](decisions/ADR-030-fox-reminder.md) |
| **Next desktop release: v1.8.1** | **NOT STARTED**, no brief | Candidate: update by opening a newer EXE. P2: lock on every monitor, Emergency exit on the locked "Write a sentence" page. Maintenance: installation tests on Linux. [Record](plans/DESKTOP-v1.8.0-RELEASE.md) |
| **Microsoft Store / MSIX compatibility** | **FEASIBILITY SPIKE authorized** (Tech Lead, 2026-12-24) on a separate experimental branch; not part of v1.8.0 | Points to examine: Near-term item 5 |
| **Saved translations apart for each person** | **BACKLOG**, not started. **The Owner decides before the release that contains PR [#73](https://github.com/nguyenthaibinh19/EnglishApp/pull/73)** | Online word and sentence translations apart for each account and Guest, a function in Settings that clears them, a safe migration of the present shared cache. [Proposed design](plans/D3-ONLINE-TRANSLATION.md) |
| **P2: desktop memory growth** | **BACKLOG**, not started | CustomTkinter keeps each closed window with its whole screen in `ScalingTracker.window_widgets_dict`. Older than PR #59; needs its own PR |
| **Free Public Beta backend (PR #50, #51)** | **LIVE, registration OPEN** (Owner-confirmed, 2026-12-23) | Evidence: `PUBLIC_REGISTRATION_ENABLED=1`, `CADDY_SIGNUP_GATE_REMOVED`, `FREE_PUBLIC_BETA_LIVE`; not checked by an agent. GDPR decisions D1–D8 are not recorded as answered. History: deployed dark on 2026-12-22 (`7994dc59f467`), private signup gate Owner-verified from cellular (flag `0`). The order planned then was: GDPR decisions D1–D8 ([register](plans/PUBLIC-BETA-GDPR-REGISTER-AND-ASSESSMENTS.md), open); final QA of the 18+ website and staging behind the preview (separate agent); Owner-authorized private registration smoke; Owner decision to make the website public; separate Owner decision on public registration. [Runbook](procedures/PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md) Sections 3–4 |
| **First post-launch maintenance patch (GDPR)** | **OPEN, high priority. Code merged (PR #55), NOT DEPLOYED** | **GDPR-RET-01** expired OTP, session, rate-limit and quota clean-up; **GDPR-ERASE-01** explicit SQLite `secure_delete`; **GDPR-LOG-01** operational log retention. Deferred by the Owner on 2026-12-22, needs Tech Lead approval to start. [Details](procedures/GDPR_OPERATIONS.md) Section 1.3 |
| **Reading Hybrid Lemmatization** | **MERGED & RELEASED in `v1.6.1`** (PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) `d1ab6b026a0b`) | Shipped desktop Tier 1 conservative offline lemmatizer & dictionary lookup + provenance-safe editable Save popup + ScreenGuard-safe overlay + account-bound explicit `AI refine` client/server contract. Separate VPS deploy of `/api/lemmatize` remains gated on persistent rate limits & quotas, global OpenAI spending safeguards, and Caddy edge protection/timeouts. |
| **Phase 20.3A production RC** | **CLOSED** on main | `APP_20D3A_ARCHITECT_ACCEPTED_CLOSED`; PR [#45](https://github.com/nguyenthaibinh19/EnglishApp/pull/45) `81b53d7…`. [Plan](plans/PHASE-20.3-production-activation-checklist.md) |
| **Phase 20.3B** | Preflight R4 accepted & **MERGED** (`7230ab0`) | PR #46 merged into `main`. Deferred Gate 3 (`APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED`) and 7 Windows symlink/handle skips remain recorded as UNVERIFIED. [Checklist](plans/PHASE-20.3B-production-connected-validation-checklist.md) |
| Knowledge lifecycle V1 | **Architect-accepted closed** | `APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED` |
| Phase 20.2 integrated RC | CLOSED | `APP_20D2_CLOSED_INTEGRATED_RC` |
| Phase 20.1 local candidate | CLOSED / Architect-accepted | PR #43 |
| **18B.9 off-box** | **PAUSED, NOT CLOSED** | Drive NOT CONFIGURED; do not resume without brief |
| 18B.10B–E | NOT AUTHORIZED | 18B.10A audit accepted / implementation deferred |
| AI Memory **in product** | NOT AUTHORIZED | External read-only MCP pilot **is** approved |
| Taste Skill | NOT AUTHORIZED | [AI-TOOLCHAIN…](plans/AI-TOOLCHAIN-SECURITY-AND-LOCAL-MEMORY.md) |

## Released v1.6.0 scope (merged on `main`)

Shipped in `v1.6.0` (Owner-authorized 2026-12-20): CustomTkinter UI unification, unified single-exercise Adaptive Vocabulary across both unlocked and locked ScreenGuard sessions (purpose-aware LRU rotation, exercise completion separate from SRS mastery, practice-only `FUTURE` fallback and `free_review`, exception-safe terminal finalization, resilient Emergency Exit), optional Dutch A1 Sentence Practice (unlocked), device-local practice/sentence persistence, existing account/vocab sync contracts, and ADR-025/Phase 20.3B R4 runtime authorization.

**Still deferred / open:** Gate 3 v1.5.0 rollback-reader closure (`APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED`); 7 R4 Windows symlink/handle preflight skips; full C-APP-AI-001 structured sentence wire extension; live AI grading as default; independent Codex QA (not run prior to Owner release).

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

1. **Reading Word Saving — Hybrid Contextual Lemmatization & Citation Form** (Owner-approved 2026-12-20): design and implement offline lemma index (`dictionary.py` / lightweight lemmatizer) + online context-aware AI citation form (`reading_app.py` `_sentence_at`) + editable Save popup.
2. Synchronize Personal AI Brain (`brain sync --project-id english-app`) against verified `origin/main` after `v1.6.0` release; track Layer 4 staleness separately (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).
3. Resume 18B.9 only under a new Owner brief (Drive/OAuth/age provisioning still outstanding).
4. Optional later product: dictionary enrichment, Reading Lab, Listening analytics (not mastery), website (Antigravity workspace).
5. **Microsoft Store / MSIX compatibility** (future work, no brief yet). Examine what the app does itself today and a Store package may have to do differently: copying itself into place and updating from GitHub (`app/install.py`, `app/updater.py`), the Startup shortcut with `--lock` (ADR-023, ADR-029), the data folder and the move of existing data, one running copy per data folder, the full-screen lock against Store policy, and the notification icon that keeps the app running (ADR-030). Nothing here has been checked against the current Store rules.

## Long-term (directional)

StudyGuard local AI provider (when authorized), evaluation datasets, broader sync transport, code signing / distribution, commercial layer, possible mobile/web clients.

## Deferred / non-goals (now)

- Premature FSRS mixed into Progress persistence.
- Embedding production OpenAI keys in the desktop app.
- Silent cloud TTS fallback for Listening.
- Treating chat history as project source of truth.
- Bundling `.ai/` into the frozen executable.
- Implementing 18B.10B–E or GOV-0C without authorization.
