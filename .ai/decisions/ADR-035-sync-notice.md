# ADR-035 Say what syncs before anything is sent

Status: **Accepted** (Tech Lead, 2026-12-27) and merged by PR [#72](https://github.com/nguyenthaibinh19/EnglishApp/pull/72) at `3f5bce145c86b7906f5e18cc96041b0284d43a76`. Not released. ADR-031 and ADR-032 belong to the open Microsoft Store drafts, and ADR-034 is not used on `main`.

## Context

The Owner keeps account sync automatic, without a switch, and keeps the exact wrong answers for the Mistake Book on another PC. The sign-in screen spoke only about saved words and AI.

## Decision

- The Tech Lead's text (Vietnamese and English, `app/sync_notice.py`) stands above the fields of every sign-in form: first start, sign-in again from an activity that needs AI, and account switch. The Privacy Policy is linked on the same form.
- `maybe_start_account_sync` starts no worker for an account that has not seen the current text on this PC. This covers a session that was saved before an update. `settings.json` keeps `sync_notice_seen`: account ID and text version. It is never synced. An unreadable record counts as not seen.
- For such a session the app shows the text once at the start, before the study page and before the screen lock. **Continue** starts sync. **Not now** and closing the window leave it waiting until the next start. **Sign out and use Guest** signs out.
- It informs. It is not consent: no checkbox, no sync switch. Raise `sync_notice.VERSION` when the text changes in a way that learners must read again.
- While sync waits, changes stay in that account's own outbox on this PC. The status says "Not synced".
- A notice belongs to the sign-in it was opened for (`account_session.session_stamp`: token, account ID and authentication epoch). When that changed, Continue and Sign out do nothing: no account is marked, no sync starts and nobody is signed out. At the start the text then comes again for the account that is signed in now. The same holds for a sign-in form (it asks to press Sign in again), for the sign-out question, and for a late refusal of an old session by the server.
- Only a whole number counts as a version that was read; JSON `true` does not. An unreadable `settings.json` is left as it is, and a higher version is never lowered.
- Settings can show the text again. This is not offered on a locked page, where a dialog could cover the emergency exit.
- The first sign-in window offers **Use Guest**. The text sends learners to Guest, and until now the installed app could not start without an account. The choice is not saved: the next start asks again.
- The sentence on online translation is the Tech Lead's approved wording of 2026-12-26, in both languages. It says that text is sent only with the learner's permission on this PC. That is true only with the permission check of PR #73, which is merged too, so **this text must not be released without it**. `VERSION` stays 1, because no earlier text was released.
- [docs/SYNC_DATA_FIELDS.md](../../docs/SYNC_DATA_FIELDS.md) lists the fields. A test compares it with the real requests.

## Unchanged

Database schemas, the server, the sync protocol, stored answers and history, AI requests and dictionary look-ups.

## Exception: answers over 500 characters

The notice says that exact answers sync. An answer with a text over 500 characters stays on that PC in full and is not sent; the account card then says "Partly synced" and names the word (PR #76, [behavior](../plans/OVERSIZED-ANSWER-SYNC.md)).
