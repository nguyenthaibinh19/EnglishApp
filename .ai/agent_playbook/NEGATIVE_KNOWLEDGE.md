# Negative knowledge — rejected, failed, deferred (discoverable)

Short pointers so agents do not re-propose failed or forbidden approaches. Full evidence stays in plans, archive, GitHub issues, or pinned Git revisions. **Do not rewrite historical FAIL/UNSAFE to look successful.**

| Topic | Status | Why it still matters | Where |
|-------|--------|----------------------|-------|
| Off-box remote backup (18B.9) | PAUSED, **not CLOSED** | Do not resume without Owner brief; Drive **NOT CONFIGURED**; production packaging may be inactive only | [PHASE-18B.9-offbox-status.md](../plans/PHASE-18B.9-offbox-status.md) |
| Pre-fix executable-path audit | ACCEPTED **UNSAFE** (historical) | Path/trust findings still constrain packaging | GitHub Issue #8 comment `7009010670` |
| WSL isolation D5A2D2 | Historical **FAIL** | Isolation gate failed; do not treat as pass | [archive completed plan](../archive/completed-plans/PHASE-18B.9D5A2D2-wsl-isolation.md) |
| Helper-journal D5A2D3 | Historical **FAIL** | Recovery evidence failed | [archive](../archive/completed-plans/PHASE-18B.9D5A2D3-helper-journal-evidence.md) |
| API abuse resistance 18B.10B–E | **NOT AUTHORIZED** | Audit accepted; implementation deferred | [PHASE-18B.10A…](../plans/PHASE-18B.10A-api-abuse-resistance-audit.md) |
| Taste Skill / AI Memory **inside** LangStudyGuard | PROPOSED — not audited — **not authorized** | External read-only MCP pilot **is** approved; product install is not | [AI-TOOLCHAIN…](../plans/AI-TOOLCHAIN-SECURITY-AND-LOCAL-MEMORY.md) |
| `LocalAIProvider` / AI-M4 | **NOT AUTHORIZED** | Keep server-side AI credentials; no local provider activation | ADRs / AI contract notes |
| Cloud Sync production flag | **ON** (Owner-confirmed 2026-12-22); changes **Owner-gated** | Do not collapse observation ≠ authorization; `SKIPPED` ≠ successful restore | ADR-018/022; sync procedures; [deployment_state.md](../deployment_state.md) |
| Deploying PR #54 or PR #55 again | Rejected | Both are live since 2026-12-22. Older texts said "not deployed" | [deployment_state.md](../deployment_state.md) |
| Inferring the deployed backend from `main` or from a desktop release | Rejected | Three separate facts | [deployment_state.md](../deployment_state.md) |
| Dropping or shortening typed wrong answers, or reusing them for research or training | Rejected | Product direction of the Owner, 2026-12-25 | [ADR-033](../decisions/ADR-033-automatic-sync-and-cross-device-mistakes.md) |
| Visitor analytics, IP-based tracking, dataset export, training pipeline | **NOT AUTHORIZED** | Owner, 2026-12-25 | [invariants.md](../invariants.md) |
| Reusing retired trial/RC roots as production | Rejected | `.local\20d1-candidate\`, `.local\20d2-readiness\`, prior RC AppData/recovery are not production | ADR-025; 20.x plans |
| Same-VPS sync backup as off-box recovery | Rejected framing | Off-box remains 18B.9 (PAUSED) | [PHASE-18B.9-offbox-status.md](../plans/PHASE-18B.9-offbox-status.md) |
| Embedding OpenAI keys in desktop EXE | Rejected | Production AI credentials stay server-side | `invariants.md` AI security |
| Silent cloud TTS fallback for Listening | Rejected | Missing voice ⇒ Listening unavailable; no cloud fallback | ADR-015/016 |
| Premature FSRS mixed into Progress | Deferred / non-goal | Keep Progress/SRS semantics stable | `roadmap.md` deferred |
| Treating chat as durable memory | Rejected | `.ai/` + code + tests + Git only | This playbook |
| Network-refused RC as “live production smoke” | Rejected framing | 20d3 network-refused ≠ connected smoke | [ACTIVE_HANDOFF.md](ACTIVE_HANDOFF.md) |
| Invented GradeResult score thresholds contradicting C-APP-AI-001 | Rejected | Validate finite scores; do not invent 0.5/0.85 contradiction gates | Sentence AI route / contract tests |
| Brain Layer 4 vs canonical sync | `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` **unresolved** | Canonical `brain sync` does not prove Layer 4 checkpoint freshness | [AI_MEMORY_EVALUATION.md](AI_MEMORY_EVALUATION.md) |
| Gate 3 upgrade/rollback reader | `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` | Historical v1.5.0 reader dependency closure; not an R4 activation regression | [PHASE-20.3B checklist](../plans/PHASE-20.3B-production-connected-validation-checklist.md) |
| Actual frozen R4 EXE / production-connected run | **NOT STARTED** | Preflight acceptance is not execution permission | current_state / ACTIVE_HANDOFF |

Active restrictions that must remain visible in HOT/WARM even when evidence is COLD: **18B.9 PAUSED**, **18B.10B–E NOT AUTHORIZED**, **Google Drive NOT CONFIGURED**, **LocalAIProvider NOT AUTHORIZED**, **no public release without Owner brief**, **Phase 20.3A production RC Architect-accepted and CLOSED** (`APP_20D3A_ARCHITECT_ACCEPTED_CLOSED`, PR [#45](https://github.com/nguyenthaibinh19/EnglishApp/pull/45)), **Phase 20.3B connected validation, frozen R4 EXE and upgrade run have no record of being run** (the product has since been released up to v1.8.0), **public release remains separately gated**.
