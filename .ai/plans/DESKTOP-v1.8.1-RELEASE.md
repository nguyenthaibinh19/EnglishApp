# Desktop v1.8.1: release candidate record

> Status: **CANDIDATE PREPARED, IN REVIEW, NOT MERGED, NOT RELEASED** (PR [#83](https://github.com/nguyenthaibinh19/EnglishApp/pull/83)). Desktop release: **NO-GO**. Windows and the packaged EXE: **PENDING**. The public version stays v1.8.0.

## States

| | State |
|---|---|
| Implementation | Complete on `main` `8bd3b28be4e9cd84b9ef3598c1bc182d4acc269b`, tree `43fda5a90dbef8ad6697ba809fb5c69d7760e4d5` (merge of PR #82, equal to the accepted tree) |
| Candidate | Branch `claude/project-thread-stor14`, code commit `9448d7f82dede06f92bdc958566ea7902958b0a4`; later commits change documents only. The exact HEAD is in the pull request |
| Validation | Linux: below. Windows and EXE: **not started** |
| Deployment | None. This release does not need a backend deployment |
| Release | No tag, no GitHub Release |

## Scope freeze (Tech Lead, 2026-12-27)

Feature development for v1.8.1 is frozen. Only corrections of release blockers found in validation may enter, each reviewed. No other features, redesign, refactoring or speculative performance work.

| In v1.8.1, compared with v1.8.0 | Source |
|---|---|
| Sync notice before sign-in; Guest from the first window | PR #72, [ADR-035](../decisions/ADR-035-sync-notice.md) |
| Online translation only with permission; saved translations apart, with deletion | PR #73 and #75, [design](D3-ONLINE-TRANSLATION.md) |
| Answers over 500 characters do not block sync | PR #76, [behavior](OVERSIZED-ANSWER-SYNC.md) |
| Synced answers count once; waiting answers in the order saved; stored statistics corrected | PR #80 and #82, [evidence](SYNCED-ANSWER-COUNTING.md) |

Accepted limits: F1 and F2 in the last document. **Moved to later:** updating by opening a newer EXE, the lock on every monitor, Emergency exit on the locked "Write a sentence" page, memory growth, and the time that the correction of stored statistics takes at start ([roadmap](../roadmap.md)).

[Release notes, draft](../../docs/RELEASE-NOTES-v1.8.1.md). They must not claim full GDPR compliance.

## Version references

`APP_VERSION` in `app/config.py` is the only authoritative one. `tools/write_build_manifest.py` copies it into `build_manifest.json`, and an EXE reads its version from there. The `.spec` files have no Windows version resource. The updater compares the tag of the latest public release with this version.

Left as they are on purpose: README and links to the public v1.8.0, the v1.8.0 record, `tests/fixtures/v1_8_0/`, and comments about the behavior of old versions. After publication, README, `docs/PROJECT_OVERVIEW.md` and [deployment_state.md](../deployment_state.md) change.

## Validation on Linux (2026-12-27)

Python 3.12, synthetic data, in network namespaces without a route to other computers. Production, MyMemory and email were not contacted.

**Full suite at `9448d7f82ded`: 2912 passed, 33 failed, 0 errors, 32 skipped.** `main` before it: 2897 passed, 33 failed, 32 skipped; the 15 more are the new version tests. The suite ran in four separate groups, not in one process. Two groups ran at `7ce72ea3507b`, which differs only in `tests/test_release_version.py`, a file of another group.

| Failures | Cause |
|---|---|
| 30 | Need Windows (`test_install.py` 25, `test_emergency_credential.py` 1, junction tests 4). Pending, not passed |
| 2 in `test_vps_lemmatize_deploy_preflight.py` | Need a `guard` user. The third documented one passed here, because the test folder was outside `/tmp` |
| 1, `test_reading_lemmatization.py::test_f3_f6_popup_articles_…` | **Not in the documented list.** Depends on which tests ran before it: it fails the same way on `main` `8bd3b28be4e9` with the same group, and passes on both when the file runs with only the deploy test file. Not caused by this candidate; the test that disturbs it was not looked for |

**Version and updater.** The updater code of tag `v1.8.0`, run from source against a local stand-in for GitHub: offers v1.8.1, not v1.8.0; downloads and extracts the ZIP unchanged; refuses a cut-off download. The candidate: does not offer v1.8.1 or v1.8.0, offers v1.8.2. The replacement and restart of the EXE need Windows.

**Packaging.** The production build steps ran in a clean clone, with invented secrets in `.env`. This makes a Linux program, **not the Windows EXE**. Contents: manifest `production`, `1.8.1`, `9448d7f82ded`; `bundled_secrets.json` holds only `https://langstudyguard.com`; none of the invented secrets; no `.env`, settings, database, test or `.ai/` file.

**Data paths.** `app/config.py` differs from v1.8.0 only in the version. `app/app_environment.py`, `app/install.py`, `app/updater.py`, `DutchGuard.spec` and `build_exe.bat` are identical to v1.8.0, so the data and installation folders are the same. Databases written by the real v1.8.0 store are opened in `tests/test_synced_answer_counting.py`.

### Risk: the endpoint depends on `.env` of the build computer

`app/bundle_secrets.py --channel production` takes `ACCOUNT_SERVER_URL` from `.env` and does not check it. Reproduced: without that line it writes `{}`, and with `http://127.0.0.1:8765` it writes that address; both end with success. Such an EXE talks to `127.0.0.1`. The same code built v1.8.0. **Until it is decided otherwise,** the build folder needs an `.env` with only `ACCOUNT_SERVER_URL=https://langstudyguard.com`, and the finished EXE must be inspected: channel, version, commit and endpoint. Proposed, not done because of the freeze: let the production build stop when the address is not `https://langstudyguard.com`.

## Windows validation (required)

The checklist and its tools are private and stay outside this public repository; the Owner has them. Validate an EXE built from the reviewed commit with its own version 1.8.1, not a temporary number.

- Network isolation must be proven before the app opens, and refuse otherwise. A proxy variable alone is not isolation (incident of 2026-12-27, [ACTIVE_HANDOFF.md](../agent_playbook/ACTIVE_HANDOFF.md)).
- The 30 Windows tests and the related test files; clean installation; upgrade from the official v1.8.0 EXE; updater success and failure; downgrade and second update.
- Guest, accounts, switching and sign-out; offline and reconnect; two devices; long answers; both statistics corrections and stored statistics; permission for MyMemory, withdrawal and deletion, with a local stand-in only.
- Screen lock, emergency exit, start with Windows; words, answers and settings unchanged.

## Rollback

- v1.8.0 can open the data again: words, answers and settings stay.
- It also brings back online translation **without permission**, no sync notice, double counting and the sync that stops at a long answer. Translations saved by v1.8.1 are not read by v1.8.0. A second update corrects the statistics.
- So prefer a corrected newer version to going back. The updater never offers an older one.
- Do not move the v1.8.0 tag or replace its files.

## Release blockers

1. Tech Lead review of PR #83.
2. Windows and EXE validation, with evidence.
3. The website's MyMemory policy update (Web Agent) before publication.
4. The Owner's and Tech Lead's decision on releasing while the legal assessment of MyMemory is pending and D3 is open.
5. The Owner's authorization for merge, tag and publication.

Separate, not needed for the desktop files: deployment of PR #74, the Zoho agreement (D4), D8, and the meaning of D5.

## Next actions

- **Tech Lead:** review PR #83; decide the build guard above; authorize the Windows checklist for the exact HEAD.
- **Owner:** run the interactive part of the Windows checklist after that; confirm D5 (removal at 24 months, or keeping for at least 24 months).
- **Agent:** build the EXE from the reviewed commit on Windows, record hashes, then report. Do not merge, tag, publish or deploy.
