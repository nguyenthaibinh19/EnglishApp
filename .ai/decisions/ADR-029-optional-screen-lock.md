# ADR-029 The learner decides whether the app locks the screen

Status: **Accepted** (Tech Lead, 2026-12-24) and merged by PR [#63](https://github.com/nguyenthaibinh19/EnglishApp/pull/63) at `d60140aa6b67625eee909d0b69c9cfca636c1548`. Released in v1.8.0 (2026-12-24). F1 and F2 of the review at `3b9f677928ae` are resolved. The Owner asked for the setting on 2026-12-24. Amends the Startup rule of [ADR-023](ADR-023-windows-installation-safety.md).

## Decision

- `settings.json` holds `screen_lock` (`true`, `false`, or absent). Read it with `config.screen_lock_on()`; absent in a readable file, or no file yet, means on, as in every version up to v1.7.0. It belongs to this PC and is never synced.
- **Unreadable (F1):** a file that cannot be opened, damaged content, or a value that is not `true` or `false` never locks. Nothing is asked, and `set_screen_lock` refuses to replace a damaged file. Another setting change may still rewrite a damaged file, as before; it then leaves an empty file `settings.json.rebuilt`, so an absent choice does not look like one from an older version. The installed app then asks again.
- **On:** nothing changes.
- **Off:** no page locks. A start with Windows opens the normal Home page. Study pages can be left at any time and show no emergency exit; an unfinished part stays unfinished. No emergency code is needed.
- Emergency exit is shown only while `ScreenGuard.locks_the_user()` is true, so it is also gone on a PC without a usable code, where the lock never worked.
- `ScreenGuard` applies the setting itself, once, when a page opens. No caller can lock against it, and a running session keeps the lock it started with, also on the pages it opens later and when the settings break or recover meanwhile.
- The setting is only in Settings on Home, which a locked session cannot reach.
- A PC with an emergency code keeps the lock and is not asked. Without a code, the installed app asks once at the start. Closing the question decides nothing, and the next start asks again.
- A `--lock` start that finds the app open in another Windows session asks it to close only if this start will really lock (F2). `single_instance.claim` cannot know that, because settings may be read only after the identity checks, so `main._resolve_blocked_start` decides and then calls `Instance.ask_to_close`. Otherwise it only explains, like an ordinary start.
- The Startup shortcut always says `--lock`, and the setting decides what that does. Changing the setting never touches the shortcut. It is now also created when a new learner chooses not to lock. An existing shortcut is still never changed.

## Consequences

- v1.7.0 and earlier ignore the key, so a rollback locks again if a code exists.
- Without the lock, Sentence Practice is available, as in every unlocked session.
- A learner with the lock on is not locked at a start where the settings cannot be read.
- Closing the window ends the app, unless the fox reminder is on ([ADR-030](ADR-030-fox-reminder.md)).
