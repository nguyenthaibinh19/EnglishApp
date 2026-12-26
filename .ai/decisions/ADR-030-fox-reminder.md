# ADR-030 The fox brings words to the screen, apart from studying

Status: **Accepted** (Tech Lead, 2026-12-24, including the opt-in) and merged by PR [#64](https://github.com/nguyenthaibinh19/EnglishApp/pull/64) at `f827c388224db73cee7f3175a374746fe3956af1`. Released in v1.8.0 (2026-12-24). The Owner asked for it on 2026-12-24, saw a preview, approved the look and the rules with the fox on its bicycle, and decided later that day that the fox needs an explicit yes. Amends the last line of [ADR-029](ADR-029-optional-screen-lock.md).

## Decision

- Now and then the fox cycles along the top of the screen with a word and its meaning. About one visit in three shows the meaning and asks for the word instead. It stops for 5 seconds, or 20 seconds when it asks, and rides off. A wrong answer shows the word; it is not asked again.
- **Opt-in.** Nothing comes, no icon is shown and nothing keeps the app running before the learner presses "Bật cáo nhắc từ". New learners and those who upgrade are asked once on Home (`app/fox_question.py`). "Để sau" is a no and is not asked again; Settings can change it. Closing the question decides nothing, so the next start asks again. No button is preselected.
- A locked session never shows the question. It comes when that session has ended and the screen is free. Emergency exit never asks.
- The fox and the screen lock are independent; all four combinations work.
- **Only a readable `"enabled": true` is a yes.** While `settings.json` cannot be read or is damaged, an open visit closes, none comes, and the app looks again every minute. The fox never replaces a damaged file; Settings says that the change was not saved. A choice lost with a damaged file counts as a no and is not asked about again.
- It is not study. It writes no attempt, progress, review date or outbox event. Every word of the active language that has a meaning has the same chance, except the last five shown.
- It never takes the keyboard. Only a click in the answer box does, and the keyboard then goes back to the window the learner came from.
- It stays away in a full-screen app, during study (locked or not), while a window of this app has the keyboard, after 5 minutes without input, and for the rest of a day the learner gives it off. A visit that does not fit is dropped, not saved up.
- A visit belongs to the account session and language it was drawn from. Login, logout, a switch or an expired session closes it at once, without showing the answer, and clears the memory of recent words. A language change closes it too.
- Settings: on or off, and about every 60, 30 or 15 minutes. 30 after a yes. `fox_reminder` in `settings.json` belongs to this PC and is never synced.
- **While the fox is on, closing Home hides the window and the app keeps running** behind an icon in the notification area. The icon opens the app, calls the fox, gives it the day off, or quits. With the fox off, not answered or unreadable, or when Windows refuses the icon, closing ends the app as before.
- A finished locked session also ends hidden behind Home. Emergency exit, the updater and a later start that needs the data still end the process; never route them through `fox_companion.close_window`.
- During a locked session the icon has no menu, so it is not a way out.

## Consequences

- The process can run for days. Home is refreshed when it is shown again. The update check still runs only at the start of the app.
- `ui_common.reset_window` leaves a hidden window hidden. Code that needs it visible must show it.
- The window uses Tk's `-transparentcolor`: no soft edges, so the drawing is pixel art. No new dependency; the icon uses `ctypes` (`app/tray_icon.py`). Its window procedure must never call Tk.
