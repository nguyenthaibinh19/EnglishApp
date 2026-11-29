# Negative knowledge — rejected, failed, deferred (discoverable)

Short pointers so agents do not re-propose failed or forbidden approaches. Full evidence stays in plans, archive, GitHub issues, or pinned Git revisions. **Do not rewrite historical FAIL/UNSAFE to look successful.**

| Topic | Status | Why it still matters | Where |
|-------|--------|----------------------|-------|
| Off-box remote backup (18B.9) | PAUSED, **not CLOSED** | Do not resume without Owner brief; Drive **NOT CONFIGURED**; production packaging may be inactive only | [PHASE-18B.9-offbox-status.md](../plans/PHASE-18B.9-offbox-status.md) |
| Pre-fix executable-path audit | ACCEPTED **UNSAFE** (historical) | Path/trust findings still constrain packaging | GitHub Issue #8 comment `7009010670` |
| WSL isolation D5A2D2 | Historical **FAIL** | Isolation gate failed; do not treat as pass | [archive completed plan](../archive/completed-plans/PHASE-18B.9D5A2D2-wsl-isolation.md) |
| Helper-journal D5A2D3 | Historical **FAIL** | Recovery evidence failed | [archive](../archive/completed-plans/PHASE-18B.9D5A2D3-helper-journal-evidence.md) |
| API abuse resistance 18B.10B–E | **NOT AUTHORIZED** | Audit accepted; implementation deferred | [PHASE-18B.10A…](../plans/PHASE-18B.10A-api-abuse-resistance-audit.md) |
| Taste Skill / AI Memory **inside** LangStudyGuard | PROPOSED — not audited — **not authorized** | External MCP reader pilot ≠ install into product | [AI-TOOLCHAIN…](../plans/AI-TOOLCHAIN-SECURITY-AND-LOCAL-MEMORY.md) |
| `LocalAIProvider` / AI-M4 | **NOT AUTHORIZED** | Keep server-side AI credentials; no local provider activation | ADRs / AI contract notes |
| Cloud Sync production flag | OFF unless separately authorized | Do not set `STUDY_SYNC_ENABLED=1` casually; `SKIPPED` ≠ successful restore | ADR-018/022; sync procedures |
| Embedding OpenAI keys in desktop EXE | Rejected | Production AI credentials stay server-side | `invariants.md` AI security |
| Silent cloud TTS fallback for Listening | Rejected | Missing voice ⇒ Listening unavailable; no cloud fallback | ADR-015/016 |
| Premature FSRS mixed into Progress | Deferred / non-goal | Keep Progress/SRS semantics stable | `roadmap.md` deferred |
| Treating chat as durable memory | Rejected | `.ai/` + code + tests + Git only | This playbook |
| Network-refused RC as “live production smoke” | Rejected framing | 20d3 network-refused ≠ connected smoke | [ACTIVE_HANDOFF.md](ACTIVE_HANDOFF.md) |
| Invented GradeResult score thresholds contradicting C-APP-AI-001 | Rejected | Validate finite scores; do not invent 0.5/0.85 contradiction gates | Sentence AI route / contract tests |

Active restrictions that must remain visible in HOT/WARM even when evidence is COLD: **18B.9 PAUSED**, **18B.10B–E NOT AUTHORIZED**, **Google Drive NOT CONFIGURED**, **LocalAIProvider NOT AUTHORIZED**, **no public release without Owner brief**, **Phase 20.3A RC pending review (not Architect-accepted / not released)**.
