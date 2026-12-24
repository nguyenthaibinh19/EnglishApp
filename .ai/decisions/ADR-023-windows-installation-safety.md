# ADR-023 Windows installation safety

Status: **Accepted. Source committed at `3dff28d3f78a22da0fda73a50168ed9c3d6e9d57`.**

This decision is the `app/install.py` behavior and `tests/test_install.py` committed at `3dff28d3f78a22da0fda73a50168ed9c3d6e9d57`. Remote `main` is not claimed by this status update. It does not authorize a GitHub Release, a VPS change, or Cloud Sync.

Baseline before the patch: `09556f909b0ce6d8dcc27816800ef6bcd308f1ab`.

## Amendment for v1.8.0 (Owner, 2026-12-24; design accepted by the Tech Lead the same day, correction F1 awaits acceptance)

The Owner deleted the installed executable in a test account. The app could then not be installed again, because `langstudyguard.lnk` was still in Startup. The Owner also found that a learner has no easy way to find the installed app.

- Only the installed executable decides whether the app is installed. A leftover `langstudyguard.lnk` does not stop a first install and is left byte-for-byte unchanged. This replaces the second condition of "First install runs only when" below.
- A first install adds `LangStudyGuard.lnk` to the Start Menu, so Windows search finds the app, and asks once whether to put the same shortcut on the desktop. "No" and closing the question make nothing.
- The installed executable adds the Start Menu shortcut once, so a learner who updates gets it too. `start-menu-shortcut.done` in the install folder records that. A shortcut the learner deletes is not made again.
- These shortcuts open the app without `--lock`. An existing file with that name is never replaced. A shortcut that cannot be made never stops the install or the start.
- If the first launch fails, the executable and the shortcuts made by that attempt are removed, but only while they are still the same files with the same content (`owned_file.py`: Windows file ID and SHA-256, checked and deleted through one handle that keeps others out). A file that was replaced, edited or is in use stays, and the error message names it. A path alone never proves whose file it is (F1).
- An incomplete copy is deleted through the handle that made it. The Startup shortcut is written elsewhere first and appears in one step, so a failed registration has nothing to remove.
- Updating by opening a newer downloaded file stays out of v1.8.0.

## Context

The frozen Windows app copies itself to `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe` on first install and creates one user Startup shortcut whose arguments are `--lock`.

The previous installer used `shutil.copy2`. That preserves the source timestamp, so an older executable launched from another directory could replace a newer installed file and leave the old timestamp in place. The child then rewrote the Startup shortcut. A launch from the repository `dist` tree did that on 2026-11-06.

## Decision

- A non-frozen source run does not copy, seed, or touch Startup.
- When the running frozen executable is already the installed path, seed missing sample vocabularies only. Do not copy and do not call Startup registration.
- When the installed file already exists and this executable is a different path, stop. Do not overwrite the installed file, do not start it, and do not create or change Startup. The refusal message stays non-sensitive.
- First install runs only when the destination file is absent and `langstudyguard.lnk` is absent. The copy is an exclusive create with a size check and fsync.
- Startup registration creates `langstudyguard.lnk` only when that name is absent. It does not delete `Dutch Guard.lnk` or any unrelated shortcut. The shortcut target is the installed executable, the arguments are `--lock`, and the working directory is the install directory.
- If first-install launch fails, remove only the executable and Startup link created by that attempt. Leave a pre-existing shortcut byte-for-byte.
- A successful process spawn does not prove the child finished initializing. If the child exits after spawn, the new executable and shortcut can remain. That limitation is accepted for this decision.

The in-app updater is unchanged. It can still replace the installed executable when the learner accepts an update from the installed app. An external copy cannot take that path.

## Local binary evidence (2026-11-08)

These hashes were checked in the authorized host procedure. This ADR does not launch the app.

| Location | SHA-256 |
|---|---|
| Isolated build, official `dist\langstudyguard.exe`, ZIP entry `langstudyguard.exe`, and the installed executable | `bbcd5e9a8bb22c72acdf863c94b68f6dbb7cc76717b737c6b93b0e50b28d58c3` |

The user confirmed a normal Home Dashboard open and close. That launch did not create a Startup shortcut. Afterward, one new user Startup shortcut was created with target `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe`, arguments `--lock`, and that install directory as the working directory. The shortcut was not launched. Emergency Exit under `--lock` has not been confirmed on this build.

## Consequences

- Windows installation safety is not closed. The source is committed at `3dff28d3f78a22da0fda73a50168ed9c3d6e9d57`. Automatic Startup `--lock` and Emergency Exit under `--lock` remain unverified.
- Future installer edits must keep the tests in `tests/test_install.py` aligned with this decision.
- See [current_state.md](../current_state.md) and [invariants.md](../invariants.md).
