# Phase 20.3B — Production-connected validation and controlled upgrade

Status: **ACTIVATION-SAFETY PREFLIGHT R4 ACCEPTED (bounded executed contract)** (PR #46; unmerged).
Architect (2026-12-17): `APP_20D3B_R4_INDEPENDENT_REVERIFICATION_ACCEPTED` + `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`.
This accepts the activation preflight only; not Phase 20.3B closeout, merge, actual frozen RC, upgrade, deployment or release.
Live production-connected execution remains **NOT STARTED** / Owner-gated.

Predecessor: Phase 20.3A **CLOSED**. Genuine Leader handoff V1: **CLOSED**.

Public release remains **v1.5.0**. Proposed **v1.6.0** is merged unreleased.

## Reviewed revisions

| Role | SHA |
|------|-----|
| Canonical main | `e6419d0a95875df3bf119a6076e954555cb4d8ee` |
| R3 implementation | `5c90c955f8e778e3fe5e07dbfef50c93bdc9f539` |
| Verified R3 tip (R4 base) | `b073bdf621508461bc032df6d024f913ce38cc73` |
| R4 implementation | `cd490bce3c2dbcb1774677e7df43c217016e445a` |
| Independently reviewed R4 tip | `557a1925e684c666d3fc59a7320a951eb16cb081` |

## Accepted architecture (do not redesign)

Independent frozen EXE-layout anchor + matching launcher confirmation; exact mode roots (`data` / `data-connected`); local-candidate / isolated RC / network-refused RC / connected RC / genuine-production separation; event-first account Sync; local-only Practice/Sentence Skill; stable vocabulary identity / current SRS; existing install and ScreenGuard boundaries.

D2–D5 accepted within executed R3 scope; R4 does not reopen them except to prevent regression.

## Independent R3 re-verification (accepted as QA evidence)

Evidence directory (preserved, unmodified): `D:\EnglishApp\qa-evidence\APP_20D3B_R3_INDEPENDENT`

| Run | Result |
|-----|--------|
| Original 41 probes | 34 passed / 0 failed / 7 skipped |
| Completion 21 probes | 9 passed / 12 failed / 0 skipped |
| Focused adjacent | 151 passed / 1 failed / 3 skipped |

Confirmed outstanding findings A–D drove R4. Probe assertions were **not** weakened.

Original independent probe SHA256: `e668a6a7d8ce31cfc7426010a4f09ee17dd9841c7ba40e8c1c9e9de2f4fcd773`
Completion probe SHA256: `da1e6813e277af83f8f06214c0edfcbcc68226876f61466f5335c1e8f8705bd9`

## R4 dispositions (A–D)

| ID | Severity | Disposition |
|----|----------|-------------|
| A | P1 | Smoke `validate_diagnostics_evidence`: schema/status/completed/nonce/freshness/authorized commit/manifest/mode/anchor/root; `--check` evidence validated before GUI |
| B | P1 | Refusal diagnostics TEMP-only; never `config.data_dir()` / learner mkdir on refuse; `--check` exits nonzero |
| C | P1 | No-follow protected snapshot (`scandir`); reparse/hash-miss ⇒ incomplete; incomplete ≠ unchanged proof |
| D | P2 | Incomplete migration never returns authorized root; `IncompleteMigrationRoot` marker + reload refuse; path-like use raises |

## Developer re-run (R4 corrected source)

Harness: `D:\EnglishApp\qa-evidence\APP_20D3B_R4` (probes **byte-identical** to R3_INDEPENDENT; separate source pin).

**Combined acceptance contract: 55 passed / 0 failed / 7 skipped / 0 errors**

| Run | Result |
|-----|--------|
| Original 41 | 34 passed / 0 failed / 7 skipped |
| Completion 21 | 21 passed / 0 failed / 0 skipped |

All 12 previously failing completion assertions pass. All 43 previously passing assertions remain passing.

Skips: actual OS symlink privilege unavailable (file/dir); exclusive-handle strict realpath case. Actual Windows **junctions** exercised and passing.

Evidence classes: actual Windows filesystem (junctions); injected seams; mocked subprocess; synthetic frozen metadata. **Actual frozen executable behavior: not yet verified.**

## Independent R4 re-verification — Architect accepted (2026-12-17)

Codex report: `APP_20D3B_R4_INDEPENDENT_REVERIFICATION_READY_FOR_ARCHITECT_REVIEW`. Evidence on Owner workstation: `qa-evidence/APP_20D3B_R4_INDEPENDENT/` (`ARCHITECT-REPORT.txt`, suite logs, `source-verification.json`, `source-file-sha256.json`). The Architect reviewed the independent report and checked live GitHub: review tip differs from implementation only in two documentation lines. Raw Windows artifacts have not been opened by the Architect.

- Exact source archive pin: `557a1925e684c666d3fc59a7320a951eb16cb081`; archive SHA256 `ddc6cb6197b6399ffd1bf5debadf1f0036f08d2d4b7ea6cc963561c8cb5ccf61`; all 512 regular members matched after execution per Codex.
- Both historical probe hashes above matched before/after; isolated Windows runner asserted imports from archived source. The R3 SHA constant in the completion suite is a synthetic fixture, not the executed pin.
- Original41: **34 passed / 7 skipped / 0 failed** (exit 0). Completion21: **21 passed / 0 skipped / 0 failed** (exit 0). Combined **55 passed / 7 skipped / 0 failed**. All 12 prior failures corrected and all 43 prior passes retained.
- Seven skips remain **UNVERIFIED**: six real OS symlink cases (WinError 1314 privilege absent), one exclusive-handle OS strict-resolution denial not reproducible. Real Windows junctions passed. Injected seams, synthetic frozen metadata, mocked subprocess and mocked GUI do not establish actual binary/GUI behavior.
- Historical evidence preserved; no whole-project or adjacent independent tests in this run. No live learner data, EXE, Startup, auth, Sync or production actions. Developer full regression below is not a clean pass.

Acceptance is limited to the agreed 62-probe contract with explicit platform limitations. No R5 is required by this evidence; revisit only upon new material findings/regression. Subsequent documentation-only checkpoints must preserve the tested implementation pin. A new Owner/Architect brief must scope actual frozen RC build, isolated smoke and any connected/upgrade actions separately.

## Deferred Gate 3

`APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` — historical v1.5.0 reader dependency closure. Not repaired in R4. Focused suite still surfaces the known failure.

## Regression (R4 developer environment)

- Focused adjacent: **152 passed / 1 failed / 3 skipped** (sole failure = deferred Gate 3 reader)
- Full suite: **1188 passed / 26 skipped / 9 failed / 11 errors** (historical locale/UI/`sentence_window` retained; adaptive UI errors treated as env noise vs R3 baseline 1198/26/9/0; not fixed in R4)
- R3 developer baseline retained: 1198 / 26 / 9 / 0

## Checklist gates

- [x] Independent R3 re-verification accepted as QA evidence
- [x] D2–D5 accepted within executed R3 scope
- [x] R4 A–D corrections + original41 + completion21 re-run
- [x] Independent re-verification of R4 against 62-probe acceptance contract (55 pass / 7 UNVERIFIED skips / 0 fail)
- [x] Architect preflight acceptance (bounded, unmerged)
- [ ] Owner brief for production-connected RC / upgrade
- [ ] Actual frozen RC build + isolated smoke (distinct evidence; preserve 20.3A binaries)

## Documentation reconciliation (2026-12-19)

Documentation-only closeout on this branch. Product source remains the accepted R4 pin. Architecture, invariants, ADR-025/026/027 clarifications, and collaboration-model updates live in `.ai/`. This does not start frozen EXE, connected smoke, or Gate 3 repair.

## STOP

No merge; no production-connected launch; no real learner AppData; no Brain engine changes from this checklist alone.
Preflight accepted only for the executed contract; connected validation and Gate 3 remain open. No merge or operational approval is implied.
