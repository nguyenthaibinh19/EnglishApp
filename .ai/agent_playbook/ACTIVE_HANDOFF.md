# Active handoff

Rolling HOT coordination. Product position: [current_state.md](../current_state.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Checkpoint metadata

- Written: 2026-11-30.
- Closeout: Phase 20.3A + Adaptive Vocabulary non-termination fix (**do not merge** without Architect acceptance; Adaptive **not** Owner-accepted yet).
- Knowledge Lifecycle V1: **`APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED`**.
- Prior: `APP_20D3A_PRODUCTION_FOUNDATION_ACCEPTED_CORRECTIONS_REQUIRED`.
- Verified main: `f971e9c4d0b22a763875d539eacec9db855ae17e`.
- Branch: `phase20.3/production-activation`.
- Fix/review SHA: `edbf1c2692d82b54cbe99515347241864428bf10`.
- Rebuilt RC SHA-256: `33c8b5d74560e9626bac019889f1fcf9cb10d03b59461e1d99f28ff992edaf5e`.
- Owner-trial RC that showed the blocker: source `508e862…` → `langstudyguard-rc-from-508e862.exe`.
- Proposed version: **v1.6.0** (not public). Public release remains **v1.5.0**.
- Network-refused launcher: `tools/launch_20d3_network_refused_rc.bat`.

## 2. Evidence

- Checklist: [PHASE-20.3-production-activation-checklist.md](../plans/PHASE-20.3-production-activation-checklist.md) — Owner defect + root cause recorded there.
- Adaptive fix: stay-on-success ladder; truthful `Tự nhớ N/M` progress; hard defer after presentation bound.
- Adaptive Owner acceptance: **pending** focused network-refused retest.
- Archive: [archive/INDEX.md](../archive/INDEX.md) · [stub_map.yaml](../archive/stub_map.yaml)

## 3. Next authorized action

1. Owner retests Adaptive Vocabulary on the rebuilt network-refused RC (5 new words → `Tự nhớ 5/5`).
2. Architect reviews closeout package after Owner Adaptive retest signal.
3. Connected smoke / real AppData upgrade / public release / Startup / lock — **Owner-gated**.

## 4. STOP

- No secrets or learner records in chat.
- Do not resume 18B.9 or implement 18B.10B–E.
- Do not describe network-refused trial as live production-connected smoke.
- Do not mark 20.3A as released.
- Do not modify the AI Memory Brain engine; AuthorityTier MCP failure is recorded, not re-debugged.
