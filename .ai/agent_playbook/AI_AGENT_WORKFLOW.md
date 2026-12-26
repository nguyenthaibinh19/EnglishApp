# AI agent collaboration workflow — Study English App / StudyGuard

This is the canonical collaboration workflow. `.ai/procedures/AI_AGENT_WORKFLOW.md` points here. Product position stays in `.ai/current_state.md`, invariants, ADRs, and the roadmap. GitHub `.ai/` remains the approved project memory.

**AI Memory distinction:** the **external** EnglishApp read-only Personal AI Brain MCP pilot is **approved** for briefing and targeted retrieval (verify live Git; Memory is never execution authorization). Installing AI Memory **inside** LangStudyGuard, Taste Skill, capture hooks, write promotion, and related toolchain installers in [AI-TOOLCHAIN-SECURITY-AND-LOCAL-MEMORY.md](../plans/AI-TOOLCHAIN-SECURITY-AND-LOCAL-MEMORY.md) remain **proposed / not audited / not authorized**.

## 1. Roles and decision authority

| Participant | Responsibility | Must not do without approval |
|---|---|---|
| Product Owner (user) | Directly controls roadmap, scope, pace and development priorities; collaborates on real-world testing; approves consequential operations | Is not required to perform routine shell commands or review every micro-edit |
| Antigravity (primary implementation agent and ongoing `.ai/` documentation maintainer) | Works directly with the Owner; recovers architecture/source/tests; implements, tests, and maintains canonical project documentation | Must not self-approve high-risk work as independent QA, invent Owner/Architect decisions, merge, release, or perform unauthorized production actions |
| ChatGPT (Tech Lead / Architect) | Reviews major phases for code quality, architecture, maintainability, documentation, technical debt, security and risks | Must not generate routine implementation briefs, manage the Owner's development pace, self-certify independent QA, or silently authorize later phases |
| Codex (independent QA after major Tech Lead reviews) | Independently challenges reviewed major-phase work under a scoped contract; reports evidence and limitations | Must not become a standing approval gate for every task or perform unauthorized production actions |
| Cursor (previous primary implementation agent; optional support) | Implements or tests bounded tasks when requested; returns complete diff and evidence | Must not assume primary ownership of source or docs, or commit/push source, SSH, deploy, install timers, change secrets, enable Sync, or publish releases unless that exact action is explicitly allowed |

The assistant normally communicates with the Owner **in Vietnamese** and keeps implementation artifacts, code names and repository documentation in clear technical English. Owner decision **2026-12-19** is the current model. Historical models remain dated facts: Cursor-primary (through 2026-11-08 practice) and Owner+ChatGPT primary / ChatGPT documentation owner (**2026-12-17**). ChatGPT no longer generates routine implementation briefs or manages the Owner's development pace.

## 2. Sources of truth

1. Observed code and tests at a **specified commit or worktree** establish implemented behavior.
2. ADRs and invariants establish accepted intent and non-negotiable contracts.
3. Git history proves accepted, committed changes; `origin/main` does **not** include an uncommitted Cursor working tree.
4. `.ai/current_state.md` + `.ai/roadmap.md` describe milestone position. A documentation checkpoint must be pushed when status changes, including a failure. They may still lag source that exists only in a local lab.
5. Developer reports (including Antigravity, ChatGPT, Cursor, or any agent's own work) are evidence claims until the actual diff/logs/test output are reviewed. Do not call developer tests independent QA. Record how independent verification was performed, by whom, and what was not inspected.
6. This handoff and chat history are orientation aids, not a replacement for reading current repository files.

If documents disagree, name the inconsistency; check Git, code, tests and dated acceptance evidence before correcting it. Preserve historical scope statements when they are clearly historical.

## 3. Startup protocol for a new chat or agent

Lifecycle policy: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md). Negative knowledge: [NEGATIVE_KNOWLEDGE.md](NEGATIVE_KNOWLEDGE.md).

**Leader / Architect replacement:** use the continuous handoff and Memory-first onboarding sequence in [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md) (canonical vs active working state; always-ready `ACTIVE_HANDOFF.md`; readiness markers `APP_LEADER_ONBOARDING_ACCEPTED` / `APP_LEADER_ONBOARDING_PARTIAL`). Permanent copy-ready kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Do not duplicate that protocol or the full prompt here.

**Any agent (compact):**

1. **Compact briefing** — MCP `memory_briefing` / Web Brief when available; else HOT files (`current_state.md`, `ACTIVE_HANDOFF.md`, `.ai/README.md`). Do not load the entire `.ai/` corpus. Target briefing ~8 KB.
2. **Verify live Git** — `origin/main`, active branch/PR, worktree HEAD. Memory tip SHAs may lag.
3. **Retrieve relevant WARM documents** for the task; **COLD** only for explicit historical investigation.
4. **Read full** applicable invariants, ADRs, source, and tests before consequential changes.
5. Reconcile Memory vs Git; distinguish **canonical main** from **active unmerged** work. Treat Memory as **reference context, never execution authorization**.

GitHub `.ai/` and accepted ADRs/invariants remain canonical. Personal AI Brain is an independently managed external project. The EnglishApp MCP reader pilot is approved when connected; installing AI Memory inside LangStudyGuard, broader write access, capture hooks, and automatic canonical promotion remain **unauthorized**.

**Post-merge Memory sync (Owner):** after an accepted branch with canonical `.ai/` documentation changes is merged into `main` and remote `main` is verified, the Owner runs `brain sync --project-id english-app`. Do not sync before that merge. Do not change Brain permissions or engine configuration for ordinary closeout. See [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md) §9.

`current_state.md` is the accepted product state. `ACTIVE_HANDOFF.md` is continuous coordination only. Antigravity maintains both with the Owner and records actual Owner/Architect decisions; no agent may invent decisions from an unavailable chat.

Ask only for genuinely missing blockers. Start with a pinned, scoped task in direct collaboration with the Owner. Delegate execution only when explicitly needed.

## 4. Every implementation scope / delegated QA brief must contain

- Exact repository and baseline SHA; task/phase and its current gate.
- Outcome and acceptance criteria (observable behavior, error cases, data safety).
- Authorized files or scope, including allowed tests/documentation edits.
- Explicit exclusions, especially `.env`, live data, VPS, release, and neighboring phases.
- Environment assumptions (Windows vs Linux; availability of `systemd-analyze`, symlinks, credentials).
- Tests and evidence required, with skips differentiated from passes.
- Diff and Git status instructions; explicitly list whether **commit**, **push**, **merge**, **SSH**, or **deploy** are authorized. Multiple steps can be preauthorized together in one brief.
- A STOP condition and expected handback report.

Do not assume 'implement' means 'commit', or a pushed tree means 'deployed'. These are distinct operations, **not necessarily distinct approval conversations**: the Owner can explicitly authorize an entire bounded chain in one brief.

## 5. Lean implementation → review → acceptance cycle (Owner direction 2026-11-19; roles updated 2026-12-19)

**Default: ONE TASK → ONE IMPLEMENTATION → ONE CONSOLIDATED REVIEW → TARGETED FIX (IF NEEDED) → MERGE + DOCS.** Optimize for delivery and token use, not maximum checkpoints.

1. **One complete brief:** set outcome, risk level, constraints, acceptance tests and documentation deliverable. The brief may explicitly authorize a bounded chain (inspect → implement → self-fix → test → document → PR/commit/push/merge) in one go. Do not silently add rights not stated in the authorization.
2. **Implement continuously:** Antigravity + Owner inspect the pinned baseline, design within the accepted architecture, implement, correct routine defects and run focused/appropriate adjacent tests. Optional Cursor support returns a coherent diff and evidence when requested. No approval per file or interim test unless truly blocked.
3. **Verify and review at task completion:** inspect material source, security invariants, tests and documentation; distinguish developer verification from independent QA. After major Tech Lead reviews, use independent Codex QA under a bounded contract; an implementing agent must not label its own review independent. Batch material findings and correction work; repeat only for remaining blocking defects, new scope or significant high-risk discoveries.
4. **Source closeout:** if commit/push/merge is included in the original authorization, complete it after the specified gates without asking again. If not, get the missing scoped approval. Keep one PR per logical change when practical. Record the merged SHA and operational/not-operational distinction.
5. **Production/high-risk work:** use one explicit, narrowly bounded Owner authorization that may include preflight → controlled write → verification → documentation/report, and conditional substeps when stated in advance. Apply STOP on drift, unforeseen destructive effects, credential/data exposure, or failed safety gates. **No implied consent** for SSH, daemon-reload, service execution, data migration, secrets, Cloud Sync, or activation; specify each permitted operation and rollback boundary in the brief. Never execute out-of-scope steps to reduce latency.
6. **Documentation is part of Definition of Done:** Antigravity updates current state, applicable architecture/ADR/invariants, roadmap, procedures, handoff and QA evidence as relevant **at task closure** or immediately at a material FAIL/BLOCKED/UNSAFE status. Record exact revision, acceptance scope, unresolved failures/skips and next permitted action; use links rather than duplicating documents. No duplicate documentation commits after each green test or small micro-step. ChatGPT reviews documentation on major phases.

**Risk proportionality:** Low-risk UI/docs/small refactor → implement/test/docs and close within preauthorized scope. Medium-risk feature/API/AI changes → one PR and consolidated Leader review. High-risk security/production/DB/credentials → rigorous fail-closed evidence with scoped Owner authorization, but still batch internal checks and minimize unnecessary handoffs.

Historical results, especially security FAIL/UNSAFE, must remain traceable after successful corrections. A previously rejected or skipped test does not become PASS by virtue of a later task.

## 6. Approval vocabulary

- **Proposed / Planning:** discussion and design only.
- **Design accepted:** architecture approved; implementation not implicitly authorized.
- **Repo-only implementation authorized:** source and synthetic tests may change locally; no commit unless explicitly authorized.
- **Source review approved:** final reviewed diff may be committed when explicitly authorized.
- **GitHub verified:** remote SHA, parent and exact file scope checked.
- **Production deployment authorized:** separately scoped change with preflight, rollback and post-deploy acceptance.
- **CLOSED:** milestone accepted with specified evidence; deferred tests remain deferred.

Never blur: prepared ≠ committed ≠ pushed ≠ installed ≠ enabled ≠ operational ≠ activated.

## 7. Project-specific non-negotiables (verify against current invariants)

- Windows desktop is local-first; production AI credentials remain server-side.
- Production Cloud Sync is **ON** (Owner-confirmed 2026-12-22, [deployment_state.md](../deployment_state.md)). That is not authorization for a change: do not touch its timers or `STUDY_SYNC_ENABLED` without an explicit Owner milestone. Disabled Sync routes must not create `study_sync.db` when Sync is meant to stay inactive.
- Accounts backup timer and `accounts.db` are protected from incidental Sync work.
- Production Sync backups on the same VPS are **not** off-box recovery; 18B.9 is separate.
- `setup.sh` is not the tool for a controlled narrow production deploy.
- Never mutate genuine user AppData, accounts, tokens, production credentials, or backups as a test fixture.
- `SKIPPED`, `UNKNOWN`, `NOT INSTALLED`, `VERIFIED` and provider API acceptance have different meanings; do not imply all are success.
- When the owner has explicitly deferred a QA gate (for example, seven Linux-only tests), keep it visible as a risk, do not silently reopen or mark PASS.

## 8. How the Tech Lead should respond

State a concise verdict and exactly one next action. On major phases, review architecture, quality, documentation, security and risks; do not generate routine implementation briefs or manage the Owner's development pace. Antigravity implements with the Owner. If delegated Cursor support is needed, use one consolidated brief and feedback batch. Review proportionately to risk. Keep unresolved blockers explicit. Do not promise background completion.

See `ENGINEERING_AND_DIFF_STANDARD.md` for coding/review standards. See [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md) for continuous Leader handoff and Memory-first onboarding; see [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md) for the permanent new-chat kickoff.

## 9. Establish the baseline before acting

1. Read [`.ai/current_state.md`](../current_state.md), then the roadmap, invariants, and the ADR for the task.
2. In the worktree named by the brief, run `git rev-parse HEAD`, `git branch --show-current`, and `git status --short`. Uncommitted files are part of the baseline when the brief says so.
3. Treat three trees as different facts: this worktree, GitHub `main` (`git ls-remote origin refs/heads/main` when a push or deploy is in scope), and the deployed backend source in [`deployment_state.md`](../deployment_state.md). A published desktop release is a fourth fact. **A merged commit, a published release and a deployed backend are separate states;** none proves another. Before you recommend a deployment, check that record. After the Owner confirms one, update it the same day, with date and provenance.
4. Prefer code, tests, ADRs, and dated evidence over a chat summary. If they disagree, name the disagreement and stop before "correcting" production.
5. Update `.ai/` in the same authorized change when a phase, architecture rule, operational state, or safety fix changes. A dated handoff is an immutable snapshot. `ACTIVE_HANDOFF.md` is the rolling coordination checkpoint. Neither overrides `current_state.md`. No agent may invent an Owner or Architect decision.
6. Report commands, counts, skips, SHAs, and what was not run. Label `UNVERIFIED` when the evidence was not read.
7. Source commit, source push/merge, deploy, timer install, Startup change, release, and `STUDY_SYNC_ENABLED=1` must each be **explicitly within an authorized scope**, but may be bundled in **one upfront approval** when sufficiently bounded. A documentation-only checkpoint under `.ai/` has standing authority. A brief that says only "implement" does not automatically include a push or deploy.
8. Do not write passwords, tokens, `.env` values, learner progress, or private user paths into `.ai/`, diffs meant for GitHub, or issue comments. Use `%LOCALAPPDATA%`, `%APPDATA%`, and repository-relative paths.

## 10. Current collaboration practice (Owner decision 2026-12-19)

This working model supersedes the 2026-12-17 Owner+ChatGPT primary-developer practice and the earlier Cursor-primary practice dated 2026-11-08. It is not a product architecture change. Those earlier assignments remain historical facts.

- Product Owner directly controls roadmap, scope, pace and development priorities.
- Antigravity is the primary implementation agent and ongoing `.ai/` documentation maintainer, working directly with the Owner.
- ChatGPT is Tech Lead and Architect. Reviews major phases for code quality, architecture, maintainability, documentation, technical debt, security and risks. Does not generate routine implementation briefs or manage pace.
- Codex performs independent QA after major Tech Lead reviews.
- Cursor is the previous primary implementation agent, available for optional support.
- Carry out implementation in a known worktree or scoped PR with actual source/test access. If Windows-specific or other external execution cannot be performed in the current environment, label the limitation and arrange a bounded run; do not pretend cloud/Linux results establish Windows behavior.
- After each substantial completed part/task or material blocker, publish the applicable documentation checkpoint under §11. Keep GitHub live source and docs recoverable without the chat transcript; preserve tested SHAs.
- GitHub-to-Slack notification can ring. It does not start agent work. No operational autonomous agent bridge; do not poll or start a Cloud Agent without a separately authorized scope.

## 11. Documentation checkpoints

The project owner granted this rule on 2026-11-16. It is standing authorization for documentation only. It is not authorization to commit application source, tests, labs, secrets, or to deploy.

Publish concise documentation as part of the **same logical task** at these moments:

- At task closure/merge/installation when the project status, architecture or next gate changes.
- Immediately for material **FAILED / BLOCKED / UNSAFE** outcomes, even if the task is not accepted.
- Before a genuine agent/conversation handoff or loss of continuity; refresh `ACTIVE_HANDOFF.md` rather than replicating the entire roadmap (see [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md) continuous handoff — do not wait for context exhaustion).
- When long-running work needs a durable checkpoint, only if significant uncommitted state would otherwise be lost.

**Do not** checkpoint after every green test, small subtask, routine correction, review comment, or ordinary chat message. Prefer one coordinated docs update with the source PR and a single final status sync, keeping historical failures traceable. On a short task, docs in the same PR are sufficient.

Do not wait for ACCEPTED. A failed experiment stays in the history. Do not commit a keystroke, temporary output, or an unchanged status.

Use `.ai/current_state.md` for the active gate, `.ai/roadmap.md` for direction, `.ai/plans/` for task evidence, `.ai/decisions/` for architecture, and `.ai/agent_playbook/handoffs/` for a historical chat snapshot. Refresh `.ai/agent_playbook/ACTIVE_HANDOFF.md` when coordination changes, and publish it through this section. It does not replace `current_state.md`. Label each fact as one of: IMPLEMENTED, TESTED, REPORTED, PENDING REVIEW, CHANGES REQUIRED, ACCEPTED, COMMITTED, PUSHED, DEPLOYED, ACTIVE. A reported pass is not an independent verification. A documentation commit is not a source commit and not a deployment. A failure is not a successful milestone.

For FAILED, BLOCKED, or REJECTED work, record the step, the time, what was attempted, the environment, the result and reason, the lab or worktree identifier, sanitized hashes, what is still unverified, and the STOP condition. When a later correction succeeds, add a new checkpoint that names the earlier failure. Do not rewrite Git history to hide a result.

Before every documentation push: read `git status` and `origin/main`; review the whole staged diff; reject secrets, credentials, session URIs, private identities, production data, and any source file; stage exact `.ai/` paths only; do not use `git add -A`; commit; push a fast-forward only. If the remote has moved or unrelated changes would be included, stop and report BLOCKED. Do not force-push, reset, discard, or stash unrelated work.

Source commits, releases, VPS changes, systemd changes, database operations, Google API calls, credential provisioning, Cloud Sync, and deletion remain separately gated.
