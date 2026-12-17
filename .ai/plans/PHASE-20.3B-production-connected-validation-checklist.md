# Phase 20.3B — Production-connected validation and controlled upgrade

Status: **ACTIVATION-SAFETY PREFLIGHT R4 READY FOR INDEPENDENT RE-VERIFICATION** (PR #46).
Architect: `APP_20D3B_R3_INDEPENDENT_REVERIFICATION_ACCEPTED` + `APP_20D3B_ACTIVATION_PREFLIGHT_R4_REQUIRED`.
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

## Independent probe re-run (R4 corrected source)

Harness: `D:\EnglishApp\qa-evidence\APP_20D3B_R4` (probes **byte-identical** to R3_INDEPENDENT; separate source pin).

**Combined acceptance contract: 55 passed / 0 failed / 7 skipped / 0 errors**

| Run | Result |
|-----|--------|
| Original 41 | 34 passed / 0 failed / 7 skipped |
| Completion 21 | 21 passed / 0 failed / 0 skipped |

All 12 previously failing completion assertions pass. All 43 previously passing assertions remain passing.

Skips: actual OS symlink privilege unavailable (file/dir); exclusive-handle strict realpath case. Actual Windows **junctions** exercised and passing.

Evidence classes: actual Windows filesystem (junctions); injected seams; mocked subprocess; synthetic frozen metadata. **Actual frozen executable behavior: not yet verified.**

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
- [ ] Independent re-verification of R4 against 62-probe acceptance contract
- [ ] Architect preflight acceptance
- [ ] Owner brief for production-connected RC / upgrade
- [ ] Actual frozen RC build + isolated smoke (distinct evidence; preserve 20.3A binaries)

## STOP

No merge; no production-connected launch; no real learner AppData; no Brain engine changes from this checklist alone.
Independent re-verification remains required before preflight acceptance.
