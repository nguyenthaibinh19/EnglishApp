# Knowledge lifecycle — EnglishApp `.ai/` (V1)

Owner-approved documentation lifecycle for reducing startup context while preserving decisions, restrictions, and historical evidence.

**Acceptance:** `APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED` (reconciled on verified main `5b53d239c95905c3f09aee117b19b610eac536ef` with Phase 20.3A closeout).

**Authority:** Archiving changes **retrieval placement**, not decision authority. Git + accepted ADRs/invariants + tests/code remain canonical. Personal AI Brain MCP is reference only. Distinguish **canonical main** (accepted) from **active working state** on unmerged branches — see [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md).

## 1. Retrieval temperature (HOT / WARM / COLD)

| Tier | Intent | Typical contents | Default agent behavior |
|------|--------|------------------|------------------------|
| **HOT** | Current operational orientation | `current_state.md`, `deployment_state.md`, `ACTIVE_HANDOFF.md`, `LEADER_ONBOARDING_PROMPT.md`, compact navigation (`README.md`), applicable STOP/safety boundaries surfaced in briefing | Read at session start (or via MCP briefing) |
| **WARM** | Task-relevant depth | Active ADRs, `invariants.md`, `architecture.md`, active/deferred plans, procedures, `lessons.md`, contracts | Retrieve on demand for the active task |
| **COLD** | Historical investigation | Archived checkpoints, superseded designs, retired procedures, completed evidence no longer needed routinely | Retrieve **only** for explicit historical investigation |

Temperature ≠ lifecycle status. An **ACTIVE** restriction may live in a WARM plan; a **HISTORICAL** FAIL may be COLD but still discoverable via [NEGATIVE_KNOWLEDGE.md](NEGATIVE_KNOWLEDGE.md).

## 2. Lifecycle statuses

| Status | Meaning |
|--------|---------|
| **ACTIVE** | Governs current work or operations |
| **PROPOSED** | Design/proposal; not authorized for install/activation |
| **DEFERRED** | Accepted as deferred; do not implement without new brief |
| **SUPERSEDED** | Replaced by a named successor; keep reason discoverable |
| **REJECTED** | Explicitly rejected; do not re-propose without new evidence |
| **RETIRED** | No longer operational; historical interest only |
| **HISTORICAL** | Completed checkpoint/evidence; not current authority |

## 3. Document update strategies

| Strategy | Behavior | Typical categories |
|----------|----------|-------------------|
| **Rolling replacement** | Edit in place; prior text recoverable from Git | `current_state.md`, `ACTIVE_HANDOFF.md`, `roadmap.md` (direction section) |
| **Maintained reference** | Keep current; revise when contracts change | ADRs (append amendments), `invariants.md`, `architecture.md`, procedures still in force |
| **Immutable historical record** | Do not rewrite outcomes to look successful | FAIL/UNSAFE/BLOCKED evidence, security incidents |
| **Append-only evidence** | Add dated entries; do not erase prior rows | `AI_MEMORY_EVALUATION.md`, some plan evidence sections |
| **Controlled archive** | Move to `.ai/archive/` with INDEX metadata + stub or updated links; Owner/Architect approval for material decision retirement or bulk archival | Dated handoffs, completed phase evidence, superseded designs |

**Never rewrite Git history** to hide failures. Prefer Git pathspecs (`<sha>:.ai/...`) for obsolete versions of rolling documents rather than duplicating every old version in the archive.

## 4. Category map (V1)

| Category | Strategy | Default tier |
|----------|----------|--------------|
| `current_state.md` | Rolling replacement | HOT |
| `deployment_state.md` | Rolling replacement (Section 3 grows by one line per deployment) | HOT |
| `ACTIVE_HANDOFF.md` | Rolling replacement | HOT |
| `LEADER_ONBOARDING_PROMPT.md` | Maintained reference | HOT |
| `README.md` (`.ai/`) | Rolling replacement | HOT |
| `roadmap.md` | Rolling + archive older narrative via Git | HOT (compact) / historical text COLD via Git |
| `AI_AGENT_WORKFLOW.md` | Maintained reference | HOT/WARM |
| `invariants.md`, `architecture.md`, accepted ADRs | Maintained reference | WARM (HOT excerpts in briefing only) |
| Active / deferred phase plans (20.x, open restrictions) | Maintained / append evidence | WARM |
| Completed closed phase notes still needed for release scope | Maintained summary + plan file | WARM |
| Dated chat handoffs | Controlled archive | COLD |
| FAIL/UNSAFE/BLOCKED evidence | Immutable + controlled archive allowed | COLD body; HOT/WARM pointer in negative knowledge |
| Proposed toolchain / LocalAI | Maintained as PROPOSED | WARM |
| Retired procedures | Controlled archive | COLD |
| `lessons.md` | Maintained; consolidate duplicates | WARM |
| `AI_MEMORY_EVALUATION.md` | Append-only | WARM |
| `ecosystem/` governance | Maintained | WARM |
| `.ai/archive/` | Controlled archive | COLD |

Soft UTF-8 budgets (never strip safety-critical knowledge to meet them):

- `current_state.md`: 8–12 KB
- `roadmap.md`: 8–12 KB
- `ACTIVE_HANDOFF.md`: 3–5 KB
- Generated MCP startup briefing: ~8 KB

## 5. Cold Memory layout

```text
.ai/archive/
  INDEX.md
  historical-checkpoints/
  completed-plans/
  superseded-designs/
  retired-procedures/
  historical-handoffs/
```

Each archived item retains (in INDEX and/or file frontmatter): stable id / original path, topic, original status, archive reason, source revision + date, replacement (if any), remaining relevance / unresolved risks, traceable source.

V1: **no tracked ZIP archives**. Prefer Markdown + Git pins.

## 6. AI Memory interoperability

Machine-readable **index only** (no content duplication):

- Document tiers/status: [lifecycle_manifest.yaml](../lifecycle_manifest.yaml) (`path`, `tier`, `status`, `strategy`, optional `notes`).
- Stub → archive provenance: [archive/stub_map.yaml](../archive/stub_map.yaml) (`stub`, `archive`, `git_pathspec` with full source commit).

**Coordinate with Antigravity** before depending on new Personal AI Brain parser behavior. Until lifecycle-aware retrieval exists in the Brain, **do not claim** MCP automatically excludes COLD archives. The external read-only MCP pilot remains approved for briefing; product install of AI Memory remains unauthorized.

Repository remains usable with MCP unavailable: agents follow the startup protocol below using disk files.

## 7. Startup protocol (lifecycle-aware)

1. Compact briefing (MCP `memory_briefing` / Web Brief when available; else HOT files).
2. Verify **live Git** (`origin/main`, active branch/PR, worktree).
3. Retrieve relevant **WARM** documents for the task.
4. Retrieve **COLD** documents only for explicit historical investigation.
5. Read **full** applicable invariants, ADRs, source, and tests before consequential changes.

For **Leader/Architect replacement**, follow the full onboarding sequence and readiness markers in [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md) §3. Keep this section compact; do not duplicate that protocol.

Memory remains **reference context, never execution authorization**.

## 8. Sustainable maintenance

- Update rolling HOT documents in place.
- Close completed phases without repeatedly copying their full narrative into `current_state` / `roadmap`.
- Consolidate duplicate durable lessons into `lessons.md` / `NEGATIVE_KNOWLEDGE.md`.
- Review lifecycle metadata at **release boundaries** or when HOT budgets are significantly exceeded.
- **Explicit approval** required for material decision retirement, deletion, or bulk archival.
- Never rewrite Git history.
- Lifecycle document counts and HOT/WARM/COLD tallies **may change** as the project evolves; treat compaction-advisor numbers as advisory snapshots, not permanent quotas.

## 9. Post-merge Personal AI Brain synchronization

After an **accepted** branch that contains **canonical documentation changes** is **merged into `main`** and **remote `main` has been verified**, the Owner should refresh the external Personal AI Brain project index and Web Brief:

```text
brain sync --project-id english-app
```

Known Web Brief output path (Owner workstation; **not** stored as a second canonical brief inside EnglishApp):

```text
D:\AI memory\brain-data\briefs\english-app-web-brief.md
```

Path verified against Owner sync helper convention (`D:\AI memory\sync-brain.ps1` → `brain-data\briefs\<project_id>-web-brief.md`) and file presence at Continuous Leader handoff addendum time. Roles and fallback rules: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md) §6.

- Do **not** run this sync before the canonical merge.
- Do **not** modify Brain permissions or engine configuration as part of ordinary documentation closeout.
- Do **not** hand-edit a parallel Web Brief under `.ai/`.
- Memory remains reference-only; live Git on `main` stays authoritative until the sync catches up.

### Documentation lint recommendations (manual / future tooling)

- Oversized HOT documents (soft budgets).
- Broken internal Markdown links.
- Missing replacement references after archive.
- Unclassified documents (missing from `lifecycle_manifest.yaml`).
- Contradictory current-state claims.
- Archived material accidentally included in startup briefing.
- Missing active blockers (18B.9 PAUSED, deferred gates, etc.).

Do **not** implement a new application subsystem for documentation management in V1.
