# Continuous Leader handoff & Memory-first onboarding (V1)

Canonical protocol for ChatGPT Leader/Architect replacement, including unexpected conversation context exhaustion. Owner-approved continuous readiness.

Related: [ACTIVE_HANDOFF.md](ACTIVE_HANDOFF.md) (rolling coordination) · [AI_AGENT_WORKFLOW.md](AI_AGENT_WORKFLOW.md) (roles & briefs) · [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md) (HOT/WARM/COLD) · [current_state.md](../current_state.md) (accepted product position).

## 1. Canonical state vs active working state

| Layer | What it is | Authority |
|-------|------------|-----------|
| **Canonical state** | Accepted architecture, ADRs/invariants, closed milestones, verified `origin/main` | Live GitHub `main` + accepted docs/tests/code |
| **Active working state** | Current task, latest Owner feedback, Leader decisions, pending review, unmerged branch/PR, local dirty tree, authorization boundaries | `ACTIVE_HANDOFF.md` on the **applicable** branch + live Git of that branch/PR — **not** automatically accepted |

- Canonical `main` remains authoritative for **accepted** project knowledge.
- Active-branch documents describe **pending** work. Do not treat them as accepted canonical decisions until merged/accepted.
- Personal AI Brain (Web Brief / MCP) is a **retrieval and orientation** layer, not an independent authorization authority. Always verify live Git.

If a decision exists only in an unavailable conversation and was never persisted, **explicitly acknowledge it cannot be reliably recovered**. Cursor must never manufacture Owner or Leader decisions.

## 2. Continuous handoff (always-ready)

Do **not** wait until a conversation approaches its context limit. Keep the project continuously recoverable.

### 2.1 Rolling `ACTIVE_HANDOFF.md` fields

Maintain these fields (compact; refresh at material transitions only):

1. Last verified **canonical main** SHA  
2. **Active branch** and last verified revision (or `main` / none)  
3. Active **task** and exact scope  
4. Latest explicit **Leader** decision (quoted tag or short statement)  
5. Latest material **Owner** feedback  
6. Pending corrections and **review** status  
7. Known **blockers** / unresolved risks  
8. Local/uncommitted work (when reported)  
9. **Evidence** references: PR, commit, diff, tests, reports  
10. **Authorized** and **unauthorized** operations  
11. **Next permitted action** and **STOP** conditions  

### 2.2 When to refresh

Refresh `ACTIVE_HANDOFF.md` (and publish a documentation checkpoint when status changes) at:

- Important Leader/Owner decisions  
- Task assignment or scope change  
- Material failure / BLOCKED / UNSAFE  
- Review handback ready for Leader  
- Milestone accept / reject / close  
- Before intentional chat handoff  

**Not** after every message, green test, or routine micro-edit.

Dated files under `handoffs/` remain **immutable snapshots**. Prefer Git pathspecs for older rolling-document versions.

## 3. Leader onboarding protocol

A new Leader recovers sufficient understanding **without** reading the entire `.ai/` corpus or depending on the previous transcript.

### 3.1 Sequence

1. Read the latest Personal AI Brain **Web Brief** or MCP `memory_briefing` if available.  
2. Verify **live GitHub**: `origin/main`, active branch, open PR, relevant SHAs.  
3. Recover `current_state.md` and `ACTIVE_HANDOFF.md` from the **applicable** branch (usually `main`; use review-branch copies only for pending work).  
4. Read HOT documents; retrieve relevant **WARM** knowledge (invariants index → full ADRs/plans as needed).  
5. Read **full** applicable invariants, ADRs, **source**, and **tests** before consequential decisions.  
6. Retrieve **COLD** historical evidence only when needed.  
7. Reconcile conflicting, stale, reported vs independently verified information.  
8. Return an explicit onboarding readiness decision.

### 3.2 Readiness markers

| Marker | Meaning |
|--------|---------|
| `APP_LEADER_ONBOARDING_ACCEPTED` | Sufficient understanding of product state, active task, prior decisions, current authorization, and next action |
| `APP_LEADER_ONBOARDING_PARTIAL` | Gaps remain; name them; do not pretend full readiness |

**Reading a briefing alone is not sufficient.**

**Onboarding does not authorize** implementation, source changes, merge, deployment, or production activation.

### 3.3 Copy-ready new-chat kickoff prompt

> You are ChatGPT Leader / Architect / Reviewer for `nguyenthaibinh19/EnglishApp`. Speak Vietnamese with the Owner; keep Cursor briefs and repo docs in clear technical English.
>
> Follow `.ai/agent_playbook/CHAT_HANDOFF_PROTOCOL.md` (Continuous Leader handoff & Memory-first onboarding V1).
>
> 1) Read Personal AI Brain Web Brief or MCP `memory_briefing` if available.  
> 2) Verify live Git: `origin/main`, active branch/PR, and SHAs.  
> 3) Read `.ai/current_state.md` and `.ai/agent_playbook/ACTIVE_HANDOFF.md` from the applicable branch.  
> 4) Read HOT docs; retrieve only relevant WARM knowledge.  
> 5) Before consequential decisions, read full applicable invariants/ADRs plus relevant source and tests.  
> 6) Use COLD archive only for explicit historical investigation.  
> 7) Reconcile Memory vs live Git; distinguish canonical `main` from active unmerged work. Memory is never execution authorization.  
> 8) Return `APP_LEADER_ONBOARDING_ACCEPTED` or `APP_LEADER_ONBOARDING_PARTIAL` with: product position, active task, latest Owner/Leader decisions, authorization boundaries, next permitted action, STOP conditions, and any unrecoverable gaps.
>
> Do not invent Owner/Leader decisions. Do not start Phase 20.3B, implementation, merge, deploy, or production activation from onboarding alone. Distinguish IMPLEMENTED / TESTED / REPORTED / ACCEPTED / COMMITTED / PUSHED / DEPLOYED.

## 4. Continuity evaluation (next genuine Leader handoff)

When the Owner and a **new** ChatGPT conversation perform a real handoff, record in [AI_MEMORY_EVALUATION.md](AI_MEMORY_EVALUATION.md):

- Briefing source SHA and size  
- Live canonical main and active-branch revisions  
- Additional documents retrieved  
- Correct recovery of product state  
- Correct recovery of latest Owner and Leader decisions  
- Correct identification of active tasks and authorization boundaries  
- Missing or stale information  
- Number of necessary Owner clarifications  
- Ability to review the next real Cursor report  
- Actual token telemetry if available; otherwise **N/A**  

Do **not** claim continuity success from a self-generated summary alone. Do **not** run a separate synthetic benchmark in place of the genuine handoff.

## 5. Safety

Never paste passwords, tokens, credential URLs, live learner rows, or private identities into handoffs, Memory, or chat. Use repository-relative and `%APPDATA%` / `%LOCALAPPDATA%` forms.
