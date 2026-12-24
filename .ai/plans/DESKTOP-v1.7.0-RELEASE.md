# Desktop v1.7.0: release record

**RELEASED 2026-12-24** (published 09:56:55 UTC). Public, stable, Latest: [v1.7.0](https://github.com/nguyenthaibinh19/EnglishApp/releases/tag/v1.7.0).

## Approval

The Owner authorized the merge, the tag and the public release on 2026-12-24. The Owner's release task states that the Tech Lead's technical approval is complete; the Tech Lead's task of the same day accepted the source and the updater correction at `09a6fb6b986e`.

## Source and artifacts

| Item | Value |
|---|---|
| Release source | `09a6fb6b986e7561ce56237051872b5bccf4e437` (branch `release/v1.7.0`) |
| Merge | PR [#62](https://github.com/nguyenthaibinh19/EnglishApp/pull/62), `e72affb1680484d116d103107ebba63ce00c674d`; its tree equals the release source tree `ced60c7cc4b0` |
| Tag | `v1.7.0`, lightweight, on the merge commit |
| Embedded manifest | channel `production`, version `1.7.0`, commit `09a6fb6b986e`, API `https://langstudyguard.com` |
| `langstudyguard.exe` | 37,524,480 bytes, SHA-256 `4f442464800a93f4c0cc3fbb8660199f0add75c592fc815d197cd9214d4f32ae` |
| `langstudyguard.zip` | 37,048,243 bytes, SHA-256 `49998bd2eef77f81bdb88cb5015140ea269da65a34a92f08cba23def29d6e069` |

The published files are the validated ones; nothing was rebuilt.

## Windows validation of the production EXE

Done on 2026-12-24 in a separate Windows 11 account with synthetic words. A tool recorded the results unless marked "Owner".

| Check | Result |
|---|---|
| Clean installation; Startup shortcut created after the emergency code was set | Pass |
| Upgrade v1.6.1 to v1.7.0 with the v1.6.1 updater | Pass; `Failed to load Python DLL` once, manual restart worked |
| Words, attempts and settings after upgrade, rollback and reinstall | Unchanged |
| Update started from v1.7.0 (private source) | Pass; app reopened by itself |
| Sign-in and Cloud Sync with the live server | Pass; words and attempts came back after the clean installation |
| Full-screen lock, emergency exit | Pass; refusal of a wrong code: Owner |
| Second launch, also while locked | Pass; one window |
| Listening sound | Pass (Owner) |

Full test suite on Windows at `09a6fb6b986e`: 1928 passed, 150 failed, 39 skipped, 12 errors. None of the failures or errors is outside the recorded `main` baseline.

## Checks after publication

- Without sign-in: the release page and the `releases/latest` API return `v1.7.0`, not a draft, not a prerelease, with both files at the right sizes. Both public downloads have the SHA-256 values above.
- The v1.6.1 updater code, run from its source against the public API, offers v1.7.0, picks the ZIP and extracts the approved EXE. No installed app was updated from the public release in this check.

## Known limitations

- Updating from v1.6.1 can show `Failed to load Python DLL` once, because the old updater does the restart. Fixed for updates that start from v1.7.0.
- The app is not signed; SmartScreen can warn.
- Memory growth while the app stays open remains P2 backlog.
- Validated on one PC, Windows 11, one screen size.
