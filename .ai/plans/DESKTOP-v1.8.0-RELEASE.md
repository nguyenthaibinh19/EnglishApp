# Desktop v1.8.0: release record

**RELEASED 2026-12-24** (published 15:28:31 UTC). Public, stable, Latest: [v1.8.0](https://github.com/nguyenthaibinh19/EnglishApp/releases/tag/v1.8.0).

## Approval

The Owner authorized the merge, the tag and the public release on 2026-12-24, after the release-critical checks. The same day the Owner added the Start Menu shortcut, the desktop question and the reinstall fix. The Tech Lead accepted their design, asked for correction F1 (rollback ownership) and accepted it at `0c5518b9238c`.

## Source and artifacts

| Item | Value |
|---|---|
| Release source | `0c5518b9238c956543aade03d941a7a64126f47d` (branch `release/v1.8.0`, baseline `853f4568afc0`) |
| Merge | PR [#65](https://github.com/nguyenthaibinh19/EnglishApp/pull/65), `683d5efbe92245bd2b7283f83d6cf597b4e023e9`; its tree equals the release source tree `da42255c834c` |
| Tag | `v1.8.0`, lightweight, on the merge commit |
| Embedded manifest | channel `production`, version `1.8.0`, commit `0c5518b9238c`, API `https://langstudyguard.com` |
| `langstudyguard.exe` | 37,582,237 bytes, SHA-256 `dad52b88eb34fc81d54ebbf26e37d4eb81455a6b27f6a95bef20bc2631ad8011` |
| `langstudyguard.zip` | 37,105,616 bytes, SHA-256 `346c439483c308db0d646673d25c27f46a5244120c1c667976bbe195d16add70` |

The published files are the validated ones; nothing was rebuilt.

## Windows validation of the production EXE

Done on 2026-12-24 in the separate Windows 11 account LSGTest. A tool recorded the results unless marked "Owner".

| Check | Result |
|---|---|
| Upgrade v1.7.0 to v1.8.0 with the v1.7.0 updater; update started from v1.8.0 (private source) | Pass; app reopened by itself |
| Words, answers and settings after upgrade, rollback to v1.7.0 and reinstall | Unchanged |
| Start Menu shortcut after an update and after a clean installation; Windows Search | Pass |
| Desktop question: Yes makes the icon, No makes none | Pass |
| Reinstall after the EXE was deleted, with the Startup shortcut left | Pass; data and shortcut unchanged |
| Fox: question, "not now", tray icon, call, dismissal, Quit | Pass; the look: Owner |
| Second monitor (125%) and another display scaling on the main one | Pass; the look: Owner |
| Account switch and study language switch | Pass; accounts and languages stay apart |
| Lock on and off, right code, second launch while locked | Pass; refusal of a wrong code: Owner |
| Emergency exit after the "Write a sentence" page ("Skip, next word" first) | Pass (Owner) |
| Start with Windows: lock and fox each on and off | Pass, see below |
| Clean installation, sign-in, words back from the live server | Pass, see below |

The main tool recorded 72 of 75 checks as passed. No failure was an app defect:

1. Words "124 before, 4 after" the clean installation: the tool had added up two accounts (4 + 120). The signed-in account had its 4 words again.
2. No lock seen at the first Windows sign-in: the Owner had already entered the code. A repeat passed.
3. Startup shortcut seen before the emergency code: this happens when "Do not lock" is chosen first, which is allowed. A repeat that chose the lock gave the right order.

Tests on Windows at `0c5518b9238c`: `tests/test_install.py` 38 passed; 21 related files 568 passed, 3 skipped, 1 failed (in the v1.7.0 baseline). The full suite ran at `6532fbb`, before F1: 2079 passed, 152 failed, 39 skipped, 12 errors. 150 failures and all errors are the v1.7.0 baseline; the other two fail now and then, also without these changes.

## Checks after publication

- Without sign-in: the release page and the `releases/latest` API return `v1.8.0`, not a draft, not a prerelease, with both files at the right sizes. Both public downloads have the SHA-256 values above.
- The v1.7.0 updater code, run from its source against the public API, offers v1.8.0, downloads the ZIP and extracts the approved EXE. GitHub caches the API answer for 60 seconds, so the first request after publication still got v1.7.0. No installed app was updated from the public release in this check.

## Known limitations and backlog

- P2: with several monitors the lock covers only the main one.
- P2: the locked "Write a sentence" page has no Emergency exit of its own; it is there after "Skip, next word".
- P2: memory growth while the app stays open.
- v1.8.1 candidate: update by opening a newer downloaded EXE.
- Maintenance, not blocking: `app/owned_file.py` and `app/app_shortcuts.py` use Windows calls, so the installation tests do not run on Linux. Do not weaken the Windows tests to change that.
- The app is not signed; SmartScreen can warn. Updating from v1.6.1 or earlier can show `Failed to load Python DLL` once.
- Validated on one PC, Windows 11.
