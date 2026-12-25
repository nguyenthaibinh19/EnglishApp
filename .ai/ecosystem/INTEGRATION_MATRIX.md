# Integration matrix

Separate **implemented** from **planned**. Do not claim Web, App, and AI are already technically integrated.

## Implemented (confirmed)

| From | To | Mechanism | Status | Notes |
|---|---|---|---|---|
| Desktop client | Account server | HTTPS `/api/*` on `langstudyguard.com` | Implemented | App-owned |
| Desktop updater | GitHub Releases API | Public Releases query | Implemented | App-owned |
| Website | App facts | Manual/curated metadata mirror | Conceptual only | No runtime import; Web private |

## Not implemented / blocked

| From | To | Status |
|---|---|---|
| Website production hosting | Apex domain static routes | **Deployed by the Owner** ([deployment_state.md](../deployment_state.md)). Was not authorized in W1 |
| Website | Live account registration | Registration is open since 2026-12-23 (Owner-confirmed). The website code was not checked from this repository |
| App | Google Drive off-box production backup | **NOT CONFIGURED**; Phase 18B.9 open; D5A2D2 FAIL |
| App | Vocabulary Cloud Sync | **ON** (Owner-confirmed 2026-12-22). Older rows that say OFF are historical. |
| App | Local AI runtime (`langstudyguard-ai`) | AI repo **exists**; integration **NOT IMPLEMENTED**; `C-APP-AI-001` **wire v0.2.0 ACCEPTED** (not a deployment) |

## Planned (proposed only)

| From | To | Prerequisite |
|---|---|---|
| App | Local AI runtime | Wire v0.2.0 accepted; finish strict App grading consumer test, explicit Owner AI-M4 implementation approval, and real runtime integration tests |
| Web | App API (future account/download flows) | Owner-approved routing topology; C-WEB-APP-001 |
| Web | Signed release portal | App release contract C-REL-001; verification gates |

## Compatibility validation rule

Before an integration may be marked **implemented** in this matrix:

1. Contract row exists in [CONTRACT_REGISTRY.md](CONTRACT_REGISTRY.md) with non-`proposed` path or explicit acceptance.
2. Evidence is recorded in the owner repo (tests, plan, or acceptance note).
3. Breaking consumer impact has Product Owner approval.
4. System Leader has reviewed cross-repo risk.

Agents must not update this matrix to “implemented” without that evidence.
