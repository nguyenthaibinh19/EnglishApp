# Desktop v1.8.1: release candidate record

> Status: **CANDIDATE PREPARED, IN REVIEW, NOT MERGED, NOT RELEASED** (PR [#83](https://github.com/nguyenthaibinh19/EnglishApp/pull/83)). Desktop release: **NO-GO**. Windows and the packaged EXE: **PENDING**. The public version stays v1.8.0.

## States

| | State |
|---|---|
| Implementation | Complete on `main` `8bd3b28be4e9cd84b9ef3598c1bc182d4acc269b`, tree `43fda5a90dbef8ad6697ba809fb5c69d7760e4d5` (merge of PR #82, equal to the accepted tree) |
| Candidate | Branch `claude/project-thread-stor14`, code commits `9448d7f82dede06f92bdc958566ea7902958b0a4` (version) and `770f69f35b459272f2b8884a03c99ced77ea5c05` (build correction); later commits change documents only. The exact HEAD is in the pull request |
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

**Full suite at `770f69f35b45`: 2980 passed, 32 failed, 0 errors, 35 skipped.** The same files on `main` `8bd3b28be4e9`: 2898 passed, 32 failed, 32 skipped. **The 32 failures are the same tests, compared name by name.** The 82 more are new tests; the 3 more skipped run `build_exe.bat` and need Windows. Both ran in alphabetical order in one process, with the three keyboard files apart under openbox.

| Failures | Cause |
|---|---|
| 30 | Need Windows (`test_install.py` 25, `test_emergency_credential.py` 1, junction tests 4). Pending, not passed |
| 2 in `test_vps_lemmatize_deploy_preflight.py` | Need a `guard` user. The third documented one passed here, because the test folder was outside `/tmp` |

**The popup test that failed in an earlier, split run** (`test_reading_lemmatization.py::test_f3_f6_popup_articles_…`): a fault in test isolation, not in the popup, the screen lock or the emergency exit. `test_prefs_write_failure.py` leaves an invented sign-in token behind; the popup test then runs as signed in, and its word is not saved where the test looks for it. Both files alone reproduce it, on `main` and on this branch. In alphabetical order another test between them hides it. The correction is a separate pull request, not part of PR #83.

**Version and updater.** The updater code of tag `v1.8.0`, run from source against a local stand-in for GitHub: offers v1.8.1, not v1.8.0; downloads and extracts the ZIP unchanged; refuses a cut-off download. The candidate: does not offer v1.8.1 or v1.8.0, offers v1.8.2. The replacement and restart of the EXE need Windows.

**Packaging, at `9448d7f82ded`.** The production build steps ran in a clean clone, with invented secrets in `.env`. This makes a Linux program, **not the Windows EXE**. Contents: manifest `production`, `1.8.1`, `9448d7f82ded`; `bundled_secrets.json` holds only `https://langstudyguard.com`; none of the invented secrets; no `.env`, settings, database, test or `.ai/` file.

**Data paths.** `app/config.py` differs from v1.8.0 only in the version. `app/app_environment.py`, `app/install.py` and `app/updater.py` are identical to v1.8.0, so the data and installation folders are the same. Databases written by the real v1.8.0 store are opened in `tests/test_synced_answer_counting.py`.

## Production build correction (Tech Lead, 2026-12-27)

**Problem.** `app/bundle_secrets.py --channel production` took any `ACCOUNT_SERVER_URL` from `.env`, or none, and reported success. Such an EXE talks to `127.0.0.1` or to a foreign server.

**Correction**, commit `770f69f35b459272f2b8884a03c99ced77ea5c05`:

- A production build accepts exactly `https://langstudyguard.com`. The whole text is compared, so another scheme, host, port, login, path, query or fragment is refused, also a slash at the end. The refused value is not shown, because it can contain a password.
- `DutchGuard.spec` and `LangStudyGuard20d3Rc.spec` check the two bundled files again before anything is packaged: that address, no other key, channel `production`, and a full commit ID. So an old or hand-made file is refused too, also when PyInstaller is started by hand.
- The three production scripts (`build_exe.bat`, `build_production_rc.bat`, `build_20d3_production_rc.bat`) first rename an earlier EXE and ZIP to `*.previous.*`, delete the old manifest and configuration, and check the address before anything else. A failure removes what the failed run made. A missing ZIP is a failure.
- Development and staging builds and the key allowlist are unchanged.

**Evidence.** `tests/test_production_build_guard.py`, run with the code before the correction (without the later test for a missing commit): 54 failed, 11 passed; with it: all 67 pass on Linux and 3 need Windows. Those 3 passed under Wine 9 with the Windows version of Python 3.13. The real `build_exe.bat` also ran there: no address, localhost, no commit and a missing ZIP each ended with exit code 1 and no EXE or ZIP under the release name; the production address gave an EXE and a ZIP. `build_production_rc.bat` refused a staging address. **Wine is not Windows**, and PowerShell and Git were stand-ins there. `build_20d3_production_rc.bat` was not run, because it writes to a fixed folder.

## Artifact integrity (Tech Lead, 2026-12-27)

- The release is **the exact EXE and ZIP that passed the Windows validation**. No new build after the merge.
- Condition: the tree of the merge commit equals the tree of the tested candidate, and both hashes equal the recorded ones. The manifest in the EXE names the candidate commit, not the merge commit, as for v1.8.0.
- Any later commit on PR #83, or another build, makes new files and needs a new validation.
- Record: commit and tree, SHA-256 of EXE and ZIP, version, channel, server address, versions of Python, PyInstaller and all packages, build command, Windows version, and the results. The private toolkit writes most of it. The filled record is private until the Owner publishes.
- `build_exe.bat` does not pin PyInstaller. The version that was used belongs in the record.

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

## Open Owner decisions that touch this release

**D3, MyMemory. Not decided; `ONLINE_LOOKUP_ENABLED` stays `True` until then.**

| | A. Ship with MyMemory switched off | B. Ship with the learner's permission |
|---|---|---|
| App | One line: `ONLINE_LOOKUP_ENABLED = False` in `app/dictionary.py`. The texts for this state exist | No change |
| Tests | Tried in a copy: the line alone fails 228 tests that assume the provider is on. One fixture and one changed assertion make all 488 of the two files pass | No change |
| Learner | Nothing goes to MyMemory. Saved translations work and can be deleted. New words with Vietnamese meanings are typed by hand, because there is no Vietnamese dictionary file | Asked first, off by default |
| Release notes | Rewrite the item on online translation and the points on asking and withdrawing | No change |
| Windows checklist | Replace the checks on asking, allowing, sending and withdrawing by "says unavailable, sends nothing, saved translations work" | No change |
| Website | Policy: MyMemory is off in v1.8.1, but versions up to v1.8.0 still send without asking | Policy: permission, what is sent, IP address, retention, withdrawal, and versions up to v1.8.0 |
| Later | Switching on needs a new release | Switching off needs a new release |

Both need the website update, because v1.8.0 stays in use. Neither closes D3: the assessment stays pending, and WikDict and GitHub belong to it too. A changes the candidate, so it has to be decided **before** the Windows validation.

**D5, private request log.** [Current behavior](../procedures/GDPR_OPERATIONS.md): the log is kept by hand outside the server; no code knows it and nothing removes entries. The server table `data_requests` has no closing date and is emptied only by erasing the account. It does not touch this release. Options after the decision: (1) a monthly manual check with a removal date per entry; (2) also a small private script for that log; (3) only if the server rows are to follow the same period: a new column for the closing date, a rule for old rows without one, the clean-up, tests, and a backend deployment. Backups keep older copies until rotation in every option.

## Release blockers

1. Final Tech Lead review of PR #83 (approved at `856b16c01839` with the required build correction).
2. Windows and EXE validation, with evidence.
3. The website's MyMemory policy update (Web Agent) before publication.
4. The Owner's choice between A and B for D3, before the Windows validation.
5. The Owner's authorization for merge, tag and publication.

Separate, not needed for the desktop files: deployment of PR #74, the Zoho agreement (D4), D8, and the meaning of D5.

## Next actions

- **Tech Lead:** review the build correction in PR #83; authorize the Windows checklist for the exact HEAD.
- **Owner:** choose A or B for D3; run the interactive part of the Windows checklist after the authorization; confirm D5 (removal at 24 months, or keeping for at least 24 months).
- **Agent:** build the EXE from the reviewed commit on Windows, record hashes, then report. Do not merge, tag, publish or deploy.
