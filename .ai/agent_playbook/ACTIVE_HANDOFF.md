# Active handoff

Rolling HOT coordination for continuous Leader recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified):** `e6419d0a95875df3bf119a6076e954555cb4d8ee`
- **Active branch / revision:** `phase20.3b/production-connected-validation` @ `b7a7c44f01efa9453899bbdf00ff0df7704a141f` (PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46))
- **Verified R1 review HEAD:** `d013e874f58a4aef8a8df8e2e430fddca7834fae`
- **R2 review HEAD:** `b7a7c44f01efa9453899bbdf00ff0df7704a141f`
- **Canonical ≠ Memory tip:** Personal AI Brain is orientation only. Layer 4 may remain stale (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## 2. Active task and scope

- **Task:** Phase 20.3B activation-safety preflight **R2 targeted safety corrections** (B4.1 / B3.1 / B5 / frozen / smoke). Delivery: `APP_20D3B_ACTIVATION_PREFLIGHT_R2_READY_FOR_REVIEW`.
- **Architect decision recorded:** `APP_20D3B_ACTIVATION_PREFLIGHT_R1_CHANGES_REQUIRED`.
- **Exact scope:** local activation-safety source/tests/docs/tools only. No merge, connected smoke, real auth/sync, upgrade, or EXE replace.
- **Product gate:** 20.3A CLOSED; Genuine Leader handoff V1 CLOSED; 20.3B connected validation NOT STARTED.

## 3. Latest Leader / Owner decisions

- **Architect (R1):** `APP_20D3B_ACTIVATION_PREFLIGHT_R1_CHANGES_REQUIRED` — accepted B1/B2/F2/F4; required B3.1/B4.1/B5/frozen/smoke fixes.
- **Architect (genuine handoff):** `APP_GENUINE_LEADER_HANDOFF_V1_DOCUMENTATION_CLOSEOUT_ACCEPTED` / `APP_GENUINE_LEADER_HANDOFF_V1_CLOSED`.
- **20.3A:** `APP_20D3A_ARCHITECT_ACCEPTED_CLOSED` (PR #45).

## 4. Pending corrections / review

- Awaiting Architect re-review of R2 on PR #46.
- Connected smoke / controlled upgrade remain Owner-gated after acceptance.
- Actual frozen RC rebuild + distinct isolated smoke evidence still required before connected activation (historical 20.3A EXE/evidence preserved).

## 5. Blockers / unresolved risks

- Public release **v1.5.0**; proposed **v1.6.0** merged unreleased.
- Production-connected RC / real upgrade / EXE / Startup / lock: **not authorized**.
- **18B.9 PAUSED**; **18B.10B–E NOT AUTHORIZED**.
- Real Windows dangling symlink / file-symlink privilege cases remain **UNVERIFIED** on this host (injected seams covered).
- Host-admin / fully compromised process is **out of threat model** for RC env confirmation.

## 6. Local / uncommitted work

- Report `git status` if dirty after R2 push.

## 7. Evidence

- Checklist: [PHASE-20.3B-production-connected-validation-checklist.md](../plans/PHASE-20.3B-production-connected-validation-checklist.md)
- Trust: independent frozen EXE layout anchor (`…/20d3-release/dist/<rc-exe>`) + matching `LG_AUTHORIZED_RC_ROOT`; synthetic `LG_TEST_RC_ANCHOR` non-frozen only
- Mode roots: network-refused `<base>/data`; connected `<base>/data-connected`
- Smoke evidence path (future): `network-refused-smoke-evidence-preflight-r2.json` (does not overwrite 20.3A JSON)
- PR: https://github.com/nguyenthaibinh19/EnglishApp/pull/46

## 8. Authorized / unauthorized

**Authorized now:** Architect review of R2 preflight.
**Unauthorized:** Merge; production-connected execution; real learner AppData; Brain engine changes; inventing decisions.

## 9. Next permitted action / STOP

1. Architect reviews `APP_20D3B_ACTIVATION_PREFLIGHT_R2_READY_FOR_REVIEW`.
2. Connected smoke / upgrade only under a **new** Owner/Architect brief.
3. Public release remains separately gated.

**STOP:** No merge or production-connected activation from this checkpoint.
