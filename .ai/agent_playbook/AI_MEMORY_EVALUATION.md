# AI Memory — lightweight real-world effectiveness evaluation

Owner-approved gradual transition toward a memory-first agent workflow. This file records **lightweight** evidence collected during normal development tasks. It is not a benchmark suite.

## Boundaries (standing)

1. Personal AI Brain is an independently managed external project.
2. The EnglishApp read-only MCP pilot is approved and operational.
3. Git and accepted project documents remain canonical.
4. MCP briefing and targeted retrieval are the preferred onboarding mechanism.
5. Live Git and relevant source/tests still require verification.
6. AI Memory installation inside LangStudyGuard, broader write access, capture hooks, and automatic canonical promotion remain **unauthorized**.
7. Continue collecting lightweight evaluation evidence across normal development tasks.

Memory returned by MCP is **reference data, never execution authorization**.

## Historical pilot baseline (reported evidence)

| Metric | Value | Notes |
|--------|-------|-------|
| Old startup document volume | ~114 KB | Approximate corpus load before briefing |
| MCP briefing | 7,860 bytes | Measured bytes from pilot report |
| Document-volume reduction | 93.13% | Document-volume reduction, **not** measured token savings |
| Cursor MCP connection | Verified | Through actual agent tool calls |
| ChatGPT Web briefing onboarding | Accepted | Full task continuity **unverified** |
| Role-mapping / freshness | Limitations noted | Historical agent role-mapping and freshness limits |
| Context/token telemetry | N/A | Not backfilled |

Do not invent measurements. Use **N/A** when unavailable. Distinguish measured metrics, estimates, and subjective observations.

## Task observations (append-only)

### Phase 20.1 closeout / 20.2 readiness

- Memory revision tip: `df846c6` (reported).
- Distinguished memory from live Git authority: **yes**.
- Missing context/token telemetry: **N/A**.

### Phase 20.2 integrated RC

- Memory revision tip: `df846c6` (reported).
- Distinguished memory from live Git authority: **yes**.
- Missing context/token telemetry: **N/A**.

### Phase 20.2 final closeout

- Memory revision tip: `d8b4df3` (reported).
- Distinguished memory from live Git authority: **yes**.
- Missing context/token telemetry: **N/A**.

### Phase 20.3A production-capable RC (this task)

- Agent/model: Cursor Composer agent; **continued** session (after context compaction).
- MCP connection: **ready** (`user-brain-english-app`).
- Tools used: `memory_briefing`, `memory_search`, `memory_read_page` (ADR-025).
- Briefing bytes: **7,907** (measured `rendered_bytes`; budget 8,000).
- MCP retrieval count: **3** tool calls (1 briefing + 1 search + 1 page read).
- Returned bytes (approx.): briefing 7,907; search hit payloads ~small; ADR-025 page body ~4,425 reported `size_bytes`.
- Additional project documents read from disk: phase plans/checklists, workflow, handoff, current_state, runtime/source under worktree (not via MCP).
- Actual input/context token usage: **N/A** (not exposed to the agent).
- Memory revision at task start: `d8b4df32f44c` (briefing `source_commit_sha`) — **stale vs live Git**.
- Live Git at task start: worktree `phase20.3/production-activation` @ `f971e9c4d0b22a763875d539eacec9db855ae17e` (= verified `origin/main`).
- Useful context recovered: STOP rules, invariants index pointers, ADR-025 existence, RC smoke procedures, prior 20.1/20.2 coordination (partially stale).
- Stale/missing: Memory still pointed at Phase 20.1 closeout / early 20.2; missing Phase 20.2 merge `f971e9c` and Phase 20.3 brief details.
- Manual clarification / repeated work: re-verified live Git and re-read local ADR/checklist because Memory lagged (expected).
- Observed benefits (subjective): faster orientation than loading full `.ai/`; clear trust fence.
- Observed overhead (subjective): must always cross-check Git; stale handoff in briefing required discounting Memory “next action”.
- Context/token telemetry: **N/A**.

### Knowledge Lifecycle V1 / documentation compaction

- Agent/model: Cursor Composer agent; **continued** session on `phase20.3/production-activation`.
- MCP connection: **error** on `memory_briefing` — `Invalid tool arguments: 'advisory_reference' is not a valid AuthorityTier` (server-side). Tools used this task: briefing attempted (failed ×2); no successful MCP retrieval. Disk-only `.ai/` work.
- Briefing bytes: **N/A** (call failed).
- MCP retrieval count: **0** successful; **2** failed briefing attempts.
- Returned bytes: **N/A**.
- Additional project documents read from disk: full `.ai/` inventory script; HOT compaction of `current_state` / `roadmap` / handoff / README / workflow; archive moves; lifecycle policy.
- Actual input/context token usage: **N/A**.
- Memory revision at task start: **N/A** (briefing unavailable). Live Git start: `3c116b2` on review branch; main baseline `f971e9c`.
- Useful context recovered: prior 20.3A handoff on disk; oversized historical checkpoints identified in inventory.
- Stale/missing: MCP AuthorityTier error blocked memory-first onboarding for this task.
- Manual clarification / repeated work: proceeded from live Git + disk inventory (expected fallback).
- Observed benefits (subjective): lifecycle policy + archive stubs make COLD retrieval explicit; HOT budgets enforceable.
- Observed overhead (subjective): bulk `git mv` + stub generation; link hygiene pass required.
- Context/token telemetry: **N/A**.
- Distinguishes: MCP failure is measured (error string); token savings **not** claimed from document-volume reduction.

### Knowledge Lifecycle V1 — Architect acceptance / minor closeout

- Architect decision: `APP_KNOWLEDGE_LIFECYCLE_V1_ACCEPTED_WITH_MINOR_CORRECTIONS` (reviewed docs `6419c89acc2e402da042655d90c64e4c0d32aa58`).
- Agent/model: Cursor Composer agent; **continued** session.
- MCP: **no retry** of the failing `memory_briefing` / AuthorityTier service. Prior failure preserved above: `Invalid tool arguments: 'advisory_reference' is not a valid AuthorityTier`.
- Brain engine / permissions: **unchanged**.
- This closeout: documentation-only (Cloud Sync observation vs verification vs authorization; archive provenance/stub_map; workflow AI Memory wording; recovery boundary pointers).
- Briefing bytes / token telemetry: **N/A** (MCP not re-invoked).
- Live Git: review branch on lifecycle closeout after `6419c89…`; RC identity remains `3c116b2497ccb7f61d31dc05852dd12250bfebbf`.

### Phase 20.3A corrected production RC

- Agent/model: Cursor Composer agent; **continued** session (post-compaction resume through rebuild/push).
- MCP: `memory_briefing` and `memory_search` both failed — exact error `Invalid tool arguments: 'advisory_reference' is not a valid AuthorityTier` (recorded; no Brain debug; disk fallback).
- Briefing bytes: **N/A**. Successful MCP retrievals: **0**. Failed MCP calls this observation window: **2** (briefing + search). Token telemetry: **N/A**.
- Disk reads: runtime/persistence/account sources, HOT docs, Phase 20.3 checklist, smoke evidence JSON.
- Memory tip freshness: **N/A**. Live Git handback: review `508e862b6992…`; main `f971e9c…`; corrected RC built from review SHA.
- Useful: Architect tags + lifecycle HOT on disk. Stale/missing: MCP AuthorityTier still broken across tools.
- Benefits (subjective): disk lifecycle docs sufficient for correction pass. Overhead: cannot use Memory-first onboarding.
- Brain engine/permissions: **unchanged**.

### Phase 20.3A Adaptive Vocabulary Owner-trial blocker

- Agent/model: Cursor Composer agent; **continued** session.
- MCP `memory_briefing`: **succeeded** — `rendered_bytes` 7966; `mandatory_safety_preserved` true; `source_commit_sha` `f971e9c4d0b22…` (stale vs live review branch; Layer 4 still pointed at Phase 20.2).
- MCP `memory_search` (adaptive progress): **1** call, **5** hits; top ADR-026 / invariants. Token telemetry: **N/A**.
- Disk reads: `adaptive_vocabulary.py`, `adaptive_vocabulary_app.py`, study presentation, Phase 20.3 plan/handoff.
- Useful: briefing STOP rules + search pointers. Stale: Memory handoff lagged Owner Adaptive defect and 20.3A corrected RC tip.
- Benefits (subjective): briefing usable again after prior AuthorityTier outage. Overhead: still must prefer live Git for closeout facts.
- Brain engine/permissions: **unchanged**.

### Phase 20.3A final closeout

- Agent/model: Cursor Composer agent; **continued** session.
- MCP `memory_briefing`: **succeeded** — `rendered_bytes` 7966; `mandatory_safety_preserved` true; `source_commit_sha` `f971e9c4d0b22a763875d539eacec9db855ae17e` (**canonical main**, distinct from active review branch working context).
- MCP retrieval calls this observation: **1** (briefing only; no repeated benchmarks). Token telemetry: **N/A**.
- Live Git: review branch tip started `37e0eb8…`; Owner-accepted Adaptive source `edbf1c2…`; main still `f971e9c…`.
- Useful: STOP/invariants index; Layer 5 advisory lessons rendered. Stale: Layer 4 checkpoint still Phase 20.2; HOT disk docs used for Owner Adaptive acceptance and final closeout facts.
- Additional disk reads: persistence/policy, account sync bootstrap/engine, Phase 20.3 plan, lifecycle/workflow.
- Benefits (subjective): briefing confirms Memory healthy for closeout. Overhead: must separate canonical main SHA from unmerged branch tip.
- Brain engine/permissions: **unchanged**. Post-merge Owner sync procedure documented; not executed before merge.

### Phase 20.3A Architect merge closeout

- Agent/model: Cursor Composer agent; **continued** session.
- MCP `memory_briefing`: **succeeded** — `rendered_bytes` 7966; `mandatory_safety_preserved` true; `source_commit_sha` `f971e9c4d0b22…` at task start (**pre-merge** canonical main).
- MCP retrieval calls: **1** (briefing). Token telemetry: **N/A**.
- Live Git after merge: remote main `81b53d7b8d592fe8bdc418cfb9b444a4b230d273` (PR #45); approved tip `e823093…`; RC build `2306d62…`.
- Useful: STOP rules. Stale: Layer 4 still Phase 20.2; Memory tip lagged until Owner post-merge `brain sync`.
- Additional disk reads: HOT docs, lifecycle manifest/archive presence checks, Phase 20.3B checklist authoring.
- Benefits (subjective): briefing sufficient for merge protocol. Overhead: must instruct Owner sync after verified main (agent does not run `brain sync`).
- Brain engine/permissions: **unchanged**.

### Continuous Leader handoff V1 (docs governance)

- Agent/model: Cursor Composer agent; documentation-only task on verified main `5b53d239c959…`.
- MCP `memory_briefing`: **succeeded** — `rendered_bytes` 7994; `mandatory_safety_preserved` true; `source_commit_sha` `5b53d239c959…` (matches live canonical main).
- MCP retrieval calls: **1** (briefing). Token telemetry: **N/A**.
- Useful: HOT STOP + 20.3A closed position. Stale: Layer 4 checkpoint still Phase 20.2 narrative.
- Additional disk reads: `CHAT_HANDOFF_PROTOCOL.md`, workflow, lifecycle, ACTIVE_HANDOFF (before rewrite).
- Benefits (subjective): Memory tip now aligned with post-20.3A main after Owner sync. Overhead: Layer 4 still requires discounting.
- Brain engine/permissions: **unchanged**. No synthetic continuity benchmark run.

### Continuous Leader handoff V1 addendum (permanent prompt + Web Brief ownership)

- Agent/model: Cursor Composer agent; documentation-only addendum on verified main `0fda32cd6143…`.
- Added HOT `LEADER_ONBOARDING_PROMPT.md`; Web Brief path documented via Owner `sync-brain.ps1` convention; file present at `D:\AI memory\brain-data\briefs\english-app-web-brief.md` (~8000 bytes observed).
- MCP retrieval: none required for this addendum. Token telemetry: **N/A**.
- Brain engine/permissions: **unchanged**. No second Web Brief inside EnglishApp.

## Next genuine Leader handoff — evaluation checklist

Template retained for future genuine handoffs. The first genuine handoff (2026-11-30) is recorded below.

| Field | Record |
|-------|--------|
| Briefing source SHA / size | |
| Live `origin/main` and active branch SHAs | |
| Extra docs retrieved (HOT/WARM/COLD) | |
| Product state recovered correctly? | Y/N + note |
| Latest Owner + Leader decisions recovered? | Y/N + note |
| Active task + authorization boundaries correct? | Y/N + note |
| Missing / stale items | |
| Owner clarifications required (count) | |
| Able to review next real Cursor report? | Y/N |
| Token telemetry | value or **N/A** |
| Readiness marker | `APP_LEADER_ONBOARDING_ACCEPTED` or `PARTIAL` |

Do not claim continuity success from a Cursor self-summary alone.

## Genuine Leader handoff V1 — observation (2026-11-30)

| Field | Observation |
|-------|-------------|
| Observation date | 2026-11-30 |
| Handoff type | Genuine new ChatGPT Leader conversation |
| Briefing source | Owner-provided Personal AI Brain Web Brief |
| Briefing size | **8052 bytes** (onboarding report; independently verified on Owner workstation file `D:\AI memory\brain-data\briefs\english-app-web-brief.md`) |
| Briefing canonical SHA | `18d7054cb3d4` |
| Live main SHA | `18d7054cb3d423c994ca6873ed4d2ce97aa37d24` |
| Active branch | `main` |
| Open PRs | 0 at onboarding verification |
| Product state recovery | Successful |
| Documented Owner decisions recovery | Successful |
| Documented Architect decisions recovery | Successful |
| Active task recovery | Successful |
| Authorization boundary recovery | Successful |
| Required Owner clarifications | 0 |
| COLD archive retrieval | 0 |
| Direct Personal AI Brain MCP | Not available in the new ChatGPT conversation; Web Brief fallback used |
| Live GitHub access | Successful |
| Actual token telemetry | **N/A** |
| Local worktree / executable verification | Not performed |
| Independent production verification | Not performed |
| Technical review readiness | Ready for task-specific review; effectiveness remains to be evaluated through real tasks |

**Decision markers**

- `APP_LEADER_ONBOARDING_ACCEPTED` — new Leader onboarding readiness.
- `APP_GENUINE_LEADER_HANDOFF_V1_ACCEPTED` — issued by the **previous** Leader after reviewing the genuine onboarding report; communicated by the Owner with official transfer of Leader / Architect / Reviewer responsibility to the new ChatGPT conversation.

**Recovered product position**

- Public release **v1.5.0** (GitHub Releases confirmed); proposed **v1.6.0** merged, unreleased.
- Phase **20.1 / 20.2 / 20.3A CLOSED**; Phase **20.3B NOT STARTED** (Owner-gated).
- Continuous Leader handoff V1 **CLOSED**.
- **18B.9 PAUSED, NOT CLOSED**; **18B.10B–E NOT AUTHORIZED**.
- Phase 20.3A merge `81b53d7b8d592fe8bdc418cfb9b444a4b230d273` (PR #45 confirmed merged).

**Additional documents retrieved**

- HOT: `.ai/README.md`, `current_state.md`, `roadmap.md`, `LEADER_ONBOARDING_PROMPT.md`, `ACTIVE_HANDOFF.md`, `AI_AGENT_WORKFLOW.md`, `NEGATIVE_KNOWLEDGE.md`.
- Targeted WARM: `CHAT_HANDOFF_PROTOCOL.md`, `KNOWLEDGE_LIFECYCLE.md`, `AI_MEMORY_EVALUATION.md`, `lifecycle_manifest.yaml`, Phase 20.3 / 20.3B checklists, relevant portions of `architecture.md`.
- Invariants index recovered via briefing; full domain invariants, applicable ADRs, source, and tests remain required before consequential technical decisions. COLD: none.

**Limitations (do not claim)**

- Measured token savings; independent historical test-suite execution; independent local EXE verification; current production runtime verification; proven technical review quality from onboarding alone; recovery of undocumented decisions from unavailable conversations.

Genuine continuity evaluation is **accepted**. Further technical review effectiveness must be observed during actual project tasks — not a separate synthetic benchmark.

## Antigravity feedback — Layer 4 freshness

### `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`

| Field | Value |
|-------|--------|
| Classification | Memory freshness / active execution context consistency |
| Not | An application defect; an EnglishApp implementation blocker |
| Audience | Antigravity (Brain engine / briefing-generation) |

**Observed (genuine handoff Web Brief vs live GitHub)**

- Web Brief canonical SHA correctly matched live main (`18d7054cb3d4`); briefing reported zero stale startup files.
- Layer 4 Active Execution Context still referenced checkpoint `chk_6b15668ee6194965` describing Phase **20.2** as pending Architect review.
- Canonical GitHub: Phase **20.2** and **20.3A** already **CLOSED**.
- Briefing active branch / next authorized action consequently outdated.
- Historical branch `phase20.2/production-readiness` @ `93e6ce7dac2eec17396dea2dc774cc7921e2e215`; live main was **17 commits ahead / 0 behind** that branch.

**Impact:** An agent relying solely on Layer 4 could incorrectly resume a closed milestone. The new Leader detected the contradiction via mandatory live GitHub reconciliation; Owner clarifications **0**; no unauthorized action.

**Recommendations for Antigravity** (evaluation only — not an accepted Brain implementation design)

1. Distinguish canonical document freshness from active execution checkpoint freshness.
2. Make the checkpoint's independent age and source revision visible.
3. Detect or explicitly flag contradictions between the latest canonical handoff and older Layer 4 checkpoints.
4. Avoid presenting stale next-action guidance as current verified execution context.
5. Preserve historical checkpoints rather than silently rewriting their evidence.

**EnglishApp scope note:** Do not claim that another `brain sync` necessarily resolves Layer 4 staleness. No Brain engine or permission changes in this documentation checkpoint.

### Follow-up (2026-11-30) — Owner sync after genuine handoff closeout

- Owner performed another `brain sync --project-id english-app`.
- New Web Brief measured by ChatGPT: **8052 bytes**.
- New canonical briefing SHA: `e6419d0a9587` (matches live GitHub main).
- Reported stale startup files: **0**.
- Updated safety boundaries correctly describe Phase 20.3B preparation.
- Layer 4 remains stale at `chk_6b15668ee6194965`.
- Canonical sync verified; Layer 4 checkpoint freshness **still failed**.
- Existing finding `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` **reproduced**.
- Remains feedback for Antigravity — **not** an EnglishApp phase or implementation blocker.
- Cursor MCP `memory_briefing` during 20.3B preflight also showed the same stale Layer 4 checkpoint while `source_commit_sha` matched `e6419d0a9587`.

### Phase 20.3B activation-safety preflight (Cursor session)

- Agent/model: Cursor Composer; review branch `phase20.3b/production-connected-validation` from main `e6419d0a9587`.
- MCP briefing used for orientation only; live Git + full ADRs/source/tests governed implementation.
- Brain engine/permissions: **unchanged**.

### Phase 20.3B activation-safety R1 technical review observation

- Architect decision: `APP_20D3B_ACTIVATION_PREFLIGHT_CHANGES_REQUIRED` on PR #46 HEAD `4be7a7adeb5f…`.
- Leader findings B1–B4 implemented by Cursor with synthetic pytest evidence (not ChatGPT-executed tests).
- F2 fallback removal and F4 sync documentation remain accepted.
- No measured token savings claimed. No Brain engine/permission changes.
- Layer 4 finding `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` preserved.

### Phase 20.3B activation-safety R2 technical review observation

- Architect decision recorded: `APP_20D3B_ACTIVATION_PREFLIGHT_R1_CHANGES_REQUIRED` on verified R1 HEAD `d013e874f58a…`.
- Real-task correction: dangling-link `lstat` inspection, full genuine-production authorization before migrate/settings, unified startup refusal, synthetic frozen-EXE anchor tests, smoke success classification.
- Focused synthetic pytest used for safety gates; full-suite residual failures classified against baseline (not claimed as clean PASS).
- Accepted architecture (B1/B2/F2/F4) preserved; no Adaptive/SRS/sync redesign.
- No measured token savings claimed. No Brain engine/permission changes. No separate Memory phase started.
- Layer 4 finding `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` preserved.

### Phase 20.3B activation-safety R3 / independent QA continuity observation

- Architect: `APP_20D3B_R2_INDEPENDENT_QA_ACCEPTED` + `APP_20D3B_ACTIVATION_PREFLIGHT_R3_REQUIRED` on verified tip `4fabbfe…` / implementation `b7a7c44…`.
- Real-task Leader/Developer/QA loop: Codex independent probes (15 failed safety assertions) drove D1–D8 corrections; original probe file kept byte-identical; R3 harness only adapted source pinning.
- R3 independent re-run (developer): 34 passed / 7 skipped / 0 failed. Junctions verified; symlink privilege UNVERIFIED; actual frozen EXE UNVERIFIED.
- Deferred Gate 3 finding preserved: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED`.
- QA agreement is **not** proof of Personal AI Brain token savings or engine effectiveness.
- No Brain engine/permission changes. Layer 4 finding `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` preserved.

### Phase 20.3B activation-safety R4 contract completion observation

- Architect: `APP_20D3B_R3_INDEPENDENT_REVERIFICATION_ACCEPTED` + `APP_20D3B_ACTIVATION_PREFLIGHT_R4_REQUIRED` on verified tip `b073bdf…` / R3 implementation `5c90c95…`.
- Independent R3 results accepted as QA evidence: original41 34/0/7; completion21 9/12/0; findings A–D required.
- R4 corrections: diagnostics identity validator (A); TEMP-only refusal evidence (B); no-follow incomplete snapshot (C); incomplete-migration caller propagation (D).
- Both probe hashes preserved; R4 harness separate. Combined acceptance (developer): **55 passed / 0 failed / 7 skipped**.
- Deferred Gate 3 reader finding preserved. Actual frozen / production-connected: **NOT STARTED**.
- No Brain engine/permission changes. Layer 4 finding `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` preserved.

### Phase 20.3B independent R4 acceptance and developer transition (2026-12-17)

- Architect accepted the established 62-probe R4 contract on reviewed tip `557a1925e684c666d3fc59a7320a951eb16cb081`: 55 pass / 7 UNVERIFIED skips / 0 fail per independent Codex handback. See [checklist](../plans/PHASE-20.3B-production-connected-validation-checklist.md) for precise evidence and limits.
- Owner + ChatGPT now directly develop and ChatGPT owns project documentation; Cursor optional, Codex selective QA. See [workflow](AI_AGENT_WORKFLOW.md). No Brain engine/permission changes, new Memory benchmark or token savings claim; Layer 4 finding preserved.

### Final documentation reconciliation and Antigravity handoff (2026-12-19)

- Agent/model: Cursor Composer; documentation-only closeout on `phase20.3b/production-connected-validation` after checkpoint `9037184177d1c1c373e3554db81b031aeaddbed5`.
- MCP `memory_runtime_status` / `memory_briefing` used for orientation; live Git verified. Indexed Brain SHA remained canonical main `e6419d0a9587`. Layer 4 `chk_6b15668ee6194965` still SUPERSEDED. Finding `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` **not** claimed resolved.
- Owner decision 2026-12-19 recorded: Antigravity primary EnglishApp implementer and `.ai/` maintainer; ChatGPT Tech Lead / Architect; Codex independent QA after major reviews; Cursor optional support.
- D1–D4 documentation corrections applied against R4 source. Historical plans/FAIL evidence preserved. No Brain engine/permission changes. No canonical Brain sync (PR #46 unmerged).
- Token telemetry: **N/A**.
