# Phase 20.3B — Production-connected validation and controlled upgrade

Status: **ACTIVATION-SAFETY PREFLIGHT R3 READY FOR INDEPENDENT RE-VERIFICATION** (PR #46).
Architect: `APP_20D3B_R2_INDEPENDENT_QA_ACCEPTED` + `APP_20D3B_ACTIVATION_PREFLIGHT_R3_REQUIRED`.
Live production-connected execution remains **NOT STARTED** / Owner-gated.

Predecessor: Phase 20.3A **CLOSED**. Genuine Leader handoff V1: **CLOSED**.

Public release remains **v1.5.0**. Proposed **v1.6.0** is merged unreleased.

## Reviewed revisions

| Role | SHA |
|------|-----|
| Canonical main | `e6419d0a95875df3bf119a6076e954555cb4d8ee` |
| R2 implementation | `b7a7c44f01efa9453899bbdf00ff0df7704a141f` |
| Verified R2 tip | `4fabbfe170986e2e2099366a21a3ba48e11820b9` |

## Accepted architecture (do not redesign)

Independent frozen EXE-layout anchor + matching launcher confirmation; exact mode roots (`data` / `data-connected`); local-candidate / isolated RC / network-refused RC / connected RC / genuine-production separation; event-first account Sync; local-only Practice/Sentence Skill; stable vocabulary identity / current SRS; existing install and ScreenGuard boundaries.

## Independent QA (Codex) — accepted as evidence, not milestone acceptance

Evidence directory (preserved, unmodified): `D:\EnglishApp\qa-evidence\APP_20D3B_R2`

| Run | Result |
|-----|--------|
| 41 independent probes (R2 delivery) | 19 passed / 15 failed / 7 skipped / 0 errors |
| Focused existing tests | 149 passed / 1 failed / 3 skipped |

Confirmed defects D1–D8 drove R3. Probe assertions were **not** weakened.

## R3 dispositions (D1–D8)

| ID | Severity | Disposition |
|----|----------|-------------|
| D1 | P1 | Bounded no-follow recursive legacy migration; nested junction skip; incomplete when unsafe skipped |
| D2 | P1 | Full frozen EXE + dist + ancestry validation before deriving anchor |
| D3 | P1 | Forbidden ancestry (`20d1-candidate`, `20d2-readiness`, `LanguageGuard-Recovery`, `langstudyguard-rc`) on anchor/data |
| — | — | Strict `os.path.realpath(..., strict=True)` for existing paths/parents; permission-denied OS bypass remains **UNVERIFIED** |
| D4 | P1 | `config.raw_activation_claim_present()` independent of `learning_runtime`; claimed+policy failure refuses before settings |
| D5 | P2 | B5 replaced with actual `main()` + real call-site sentinels |
| D6 | P1 | Machine-readable `diagnostics_evidence.json` + nonzero `--check` refusal exit |
| D7 | P1 | Launchers + smoke: **no** pre-auth mkdir; smoke validates full policy first |
| D8 | P2 | Protected-path manifest with per-file hashes; incomplete ≠ unchanged |

## Independent probe re-run (R3 corrected source)

Harness: `D:\EnglishApp\qa-evidence\APP_20D3B_R3` (probes **byte-identical** to R2; source pin + `run_qa_r3.py` documented).

**Result: 34 passed / 7 skipped / 0 failed / 0 errors**

Skips: actual OS symlink privilege unavailable (file/dir); exclusive-handle strict realpath case; platform limits. Actual Windows **junctions** exercised and passing (including D1 nested junction).

Evidence classes: actual Windows filesystem (junctions); injected seams; mocked subprocess; synthetic frozen metadata. **Actual frozen executable behavior: not yet verified.**

## Deferred Gate 3

`APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` — Codex found `ModuleNotFoundError: text_utils` in v1.5.0 reader path after archive-context fix. Not established as R2 activation regression. **Do not expand R3 into upgrade implementation.**

## Regression (R3 developer environment)

- Adjacent activation/staging/install/env: **passed**
- Full suite: **1198 passed / 26 skipped / 9 failed / 0 errors** (Tcl errors cleared in this env; remaining 9 are locale/UI/`sentence_window` — not fixed in R3)
- R2 baseline retained for comparison: 1185 / 26 / 9 / 11

## Checklist gates

- [x] Independent QA report accepted
- [x] R3 D1–D8 corrections + original probe re-run
- [ ] Independent Codex re-verification of R3
- [ ] Architect preflight acceptance
- [ ] Owner brief for production-connected RC / upgrade
- [ ] Actual frozen RC build + isolated smoke (distinct evidence; preserve 20.3A binaries)

## STOP

No merge; no production-connected launch; no real learner AppData; no Brain engine changes from this checklist alone.
Independent re-verification remains required before preflight acceptance.
