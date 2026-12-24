# ADR-029 The learner decides whether the app locks the screen

Status: **Proposed.** The Owner asked for the setting on 2026-12-24. Points marked "default" were proposed to the Owner and not confirmed one by one. Amends the Startup rule of [ADR-023](ADR-023-windows-installation-safety.md).

## Decision

- `settings.json` holds `screen_lock` (`true`, `false`, or absent). Read it with `config.screen_lock_on()`; absent means on, as in every version up to v1.7.0. It belongs to this PC and is never synced.
- **On:** nothing changes.
- **Off:** no page locks. A start with Windows opens the normal Home page. Study pages can be left at any time and show no emergency exit; an unfinished part stays unfinished. No emergency code is needed.
- Emergency exit is shown only while `ScreenGuard.locks_the_user()` is true, so it is also gone on a PC without a usable code, where the lock never worked.
- `ScreenGuard` applies the setting itself, once, when a page opens. No caller can lock against it, and a running session keeps the lock it started with.
- Default: the setting is only in Settings on Home, which a locked session cannot reach.
- Default: a PC with an emergency code keeps the lock and is not asked. Without a code, the installed app asks once at the start. Closing the question decides nothing, and the next start asks again.
- The Startup shortcut always says `--lock`, and the setting decides what that does. Changing the setting never touches the shortcut. It is now also created when a new learner chooses not to lock. An existing shortcut is still never changed.

## Consequences

- v1.7.0 and earlier ignore the key, so a rollback locks again if a code exists.
- Without the lock, Sentence Practice is available, as in every unlocked session.
- Closing the window ends the app, unless the fox reminder is on ([ADR-030](ADR-030-fox-reminder.md)).
