# Active handoff

Rolling HOT coordination for continuous Leader recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified):** `e6419d0a95875df3bf119a6076e954555cb4d8ee`
- **Active branch / revision:** `phase20.3b/production-connected-validation` (activation-safety preflight — unmerged)
- **Canonical ≠ Memory tip:** Personal AI Brain / Web Brief is orientation only; verify live Git. Layer 4 may remain stale (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## 2. Active task and scope

- **Task:** Phase **20.3B activation-safety preflight** only — exact RC / genuine-production root authorization (Architect F1–F4). Delivery tag `APP_20D3B_ACTIVATION_PREFLIGHT_READY_FOR_REVIEW`.
- **Exact scope:** local source + synthetic tests + docs; **no** production-connected launch, real auth/sync, upgrade, EXE replace, or merge to main.
- **Product gate:** Phase **20.3A CLOSED**; Genuine Leader handoff V1 **CLOSED** (`APP_GENUINE_LEADER_HANDOFF_V1_CLOSED`); Phase **20.3B connected validation NOT STARTED**.

## 3. Latest Leader / Owner decisions

- **Architect (genuine handoff docs):** `APP_GENUINE_LEADER_HANDOFF_V1_DOCUMENTATION_CLOSEOUT_ACCEPTED` / `APP_GENUINE_LEADER_HANDOFF_V1_CLOSED`.
- **Previous Leader (transition):** `APP_GENUINE_LEADER_HANDOFF_V1_ACCEPTED`; new ChatGPT Leader is active.
- **This brief:** Authorizes **local activation-safety preflight only** — not production-connected execution.
- **20.3A:** `APP_20D3A_ARCHITECT_ACCEPTED_CLOSED` (PR #45 merge `81b53d7…`).

## 4. Pending corrections / review

- Awaiting Architect review of activation-safety preflight on the review branch.
- Connected smoke / controlled upgrade remain **Owner-gated** next steps after acceptance.

## 5. Blockers / unresolved risks

- Public release **v1.5.0**; proposed **v1.6.0** merged unreleased.
- Production-connected RC / real upgrade / installed EXE / Startup / lock: **not authorized** by this preflight.
- **18B.9 PAUSED**; **18B.10B–E NOT AUTHORIZED**.
- Layer 4 Brain checkpoint freshness still failed after Owner sync (Antigravity feedback; not an App blocker).
- Windows file-symlink privilege limitations → junction/symlink cases may be **UNVERIFIED**, not PASS.

## 6. Local / uncommitted work

- Review-branch changes for F1–F4 + tests + docs until pushed; report `git status` if dirty thereafter.

## 7. Evidence

- Checklist: [PHASE-20.3B-production-connected-validation-checklist.md](../plans/PHASE-20.3B-production-connected-validation-checklist.md)
- Trust boundary: `LG_AUTHORIZED_RC_ROOT` (launcher-supplied exact `20d3-release` base); genuine production exact `%APPDATA%\langstudyguard`
- Launchers: `tools/launch_20d3_network_refused_rc.bat`, `tools/launch_20d3_production_connected_rc.bat.example`
- Eval / Layer 4: [AI_MEMORY_EVALUATION.md](AI_MEMORY_EVALUATION.md)

## 8. Authorized / unauthorized

**Authorized now:** Architect review of this preflight branch; preparation of a future connected-smoke brief (no execution).

**Unauthorized:** Merge to main; production-connected RC launch; real account auth/sync; live AI; production AppData; real upgrade/rollback; EXE/Startup/lock; VPS; Cloud Sync activation; Brain engine changes; inventing Owner/Leader decisions.

## 9. Next permitted action / STOP

1. Architect reviews `APP_20D3B_ACTIVATION_PREFLIGHT_READY_FOR_REVIEW`.
2. Only under a **new** Owner/Architect brief: production-connected RC smoke and/or controlled upgrade.
3. Public release remains separately gated.

**STOP:** No merge, no production-connected execution, no learner-data access from this checkpoint.
