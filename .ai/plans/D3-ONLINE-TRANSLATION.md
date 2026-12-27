# D3: online translation only with the learner's permission

> Status: **Tech Lead accepted and MERGED on 2026-12-27 (PR [#73](https://github.com/nguyenthaibinh19/EnglishApp/pull/73) and [#75](https://github.com/nguyenthaibinh19/EnglishApp/pull/75)), not released.** Released versions, v1.8.0 included, still look up online without asking.

## Owner decision, 2026-12-26

`MYMEMORY_ENABLED_WITH_EXPLICIT_USER_OPT_IN`

| Matter | State |
|---|---|
| Provider, operational decision | **ENABLED CONDITIONALLY**: MyMemory may be used for learners who have allowed it, also while its answer is awaited |
| Learner's permission, default | **OFF** |
| Legal assessment | **PENDING** |
| Clarification from the provider | **PENDING** |
| D3 | **OPEN** |

This replaces the earlier instruction to keep MyMemory switched off until the provider answers. It is a decision about operation. It does not say that MyMemory meets any legal requirement, and nothing here claims that GDPR compliance is complete.

History, all on 2026-12-26 in PR #73:

| Commit | What |
|---|---|
| Before `5ac9dd5` | Online lookups blocked only by the provider switch |
| `5ac9dd5` | The learner's permission, asked for by the Owner. First review: the lookup must stay with the person who pressed the button; a result must be checked again before it is shown |
| `604832b` | Both corrected, and accepted in the second review. That review found that a saved result could still reach the next person's window |
| `b6b4e68` | Saved results are checked too. The approved notice text is in place |
| `2bfce0e` | The Owner's decision above: the provider switch is on, and has a name that speaks of operation, not of approval |

A word or sentence goes to MyMemory only when both are true:

1. **Provider switched on:** `dictionary.ONLINE_LOOKUP_ENABLED`, a source constant. It is `True`. `False` stops every request for everybody. No setting, environment variable or account can change it.
2. **Permission:** the learner pressed "Allow online translation" on this PC (`online_translation`).

No other translation service replaces MyMemory.

## The permission

- Off until chosen, for new and upgrading learners. Kept in `settings.json` under `online_translation`, apart for Guest and for each account ID, with the answer, the notice version and the time (UTC). It is not an account preference and is never synced.
- No clear yes means no: a damaged record, another notice version, an unknown account ID or an unreadable file. A damaged `settings.json` is left as it is.
- A withdrawal counts at once. When it cannot be saved, it still counts until the app closes, and the learner is told.
- Raise `online_translation.NOTICE_VERSION` when the notice changes in a way that needs a new yes. Version 2 added the retention and withdrawal sentences. Neither version was ever released, so the approved wording did not need version 3.
- The Tech Lead approved the retention and withdrawal paragraphs as product text on 2026-12-26. They are used word for word, and the tests check them. On the same day the sentence about saying no and the setup sentence about typing or translating were approved too. **This is not a completed legal assessment**; that stays part of D3.

## The notice

`online_translation_ui.open_notice`, Vietnamese and English. It opens at the first "Translate word", "Translate sentence" or "Save word" that finds nothing on this PC. It names what is sent, warns about personal information, says that under MyMemory's terms the text may be stored long-term and used to improve services, says that the learner can say no and keep studying offline, says what a withdrawal stops and does not delete, and links the Privacy Policy and the MyMemory Terms. The two answers look the same and none is preselected. Closing it decides nothing, so the next use asks again. "Not now" is remembered; Settings can change it.

When the provider is switched off, the app does not ask. The lookup says that online translation is temporarily unavailable, and Settings says the same without a switch. An earlier yes can still be withdrawn there.

The notice does not open while the screen is locked for study, because it could cover the emergency exit.

## Every request

`dictionary._cloud_glosses` is the only caller of the function that knows the address.

- **Only a click can send.** `run_lookup` notes who pressed the button and in which sign-in (`online_translation.Context`), and takes a permit for exactly that. Code without a permit cannot send.
- **The lookup stays with that person.** The context is checked before the notice opens, when it is answered, before the lookup starts again and before sending. After Guest to account, account to Guest, account to account, or signing in again to the same account, the lookup stops and the learner is asked to press the button again. A permission of the next person is never used, and an answer to an old notice is not saved for them.
- **The answer is checked twice.** Saving it and checking the permit are one step under the settings lock, so nothing is saved after a withdrawal or sign-in is stored. Just before the window shows an online result, the permit is checked again.
- **A result found on this PC** needs no permission, so it is still shown after a withdrawal. It is not shown when the person or the sign-in has changed since the click: the window then belongs to somebody else. `run_lookup` checks this for every result, saved or online. The next click finds the saved result again.
- **Repeated clicks** do not send the same text twice at the same time. There is no automatic retry.
- **No sample words.** Installation, start and language changes send nothing, also for a learner who has allowed online translation.

A request that is already on its way cannot be called back.

## Saved translations belong to one person

Owner decision, 2026-12-26: keep them apart, and let learners delete them. Implemented in PR #75, merged on 2026-12-27, not released. It must be in the release that contains #73. The Tech Lead's findings F6 (deletion of the shared files after an account change) and F7 (an answer that brought deleted translations back) of 2026-12-26 are corrected.

| Files in `dicts/` | What | Who reads | Who writes |
|---|---|---|---|
| `<language>-en.sqlite3` | The WikDict download; says nothing about a learner | Everybody | The download |
| `people/guest/`, `people/account-<id>/` | Words and sentences answered by the online service | That person | That person's lookups |
| `<language>-vi.sqlite`, `*.phrases.sqlite` directly in `dicts/` | Translations of versions up to 1.8.0, shared by everybody | Everybody, after their own | **Nobody** |

- Nobody can tell who looked up what in the old files. So they are not given to an account, not copied and not deleted by the app itself.
- Two people who look up the same text each send it, each with their own permission.
- **Settings** deletes the translations of the person using the app, and separately the old shared ones, with a warning that this is for everybody on the PC. Both ask first, and both belong to the person and the sign-in that pressed the button: after any change nothing is deleted. That check and the deletion are one step under the settings lock. A file that is in use is reported and can be tried again.
- **A deletion also counts for lookups that are under way.** A lookup keeps the moment of its click (`Permit.clicked`). When the learner has deleted these translations since, the answer is still shown but not saved. This holds for all translations and for the removal of one language, per person, and it does not touch the permission. No lock is held while the network is used.
- Only the known file names are deleted, with their SQLite sidecars (`-journal`, `-wal`, `-shm`). The sidecars of a database that could not be deleted stay, because SQLite may need them.
- **Removing a study language** deletes the English file and the learner's own translations of it. The old shared files and those of other people stay.
- Sign-out and a withdrawal delete nothing, as the notice says.
- After going back to 1.8.0, the old files work and the new folders are not read.

**What this does not solve:** the files are not encrypted. Somebody who uses the same Windows account can still open the files of another person on purpose.

## Together with PR #72

Both are merged. PR #72 owns `app/sync_notice.py`, the notice about sync at sign-in. This change does not edit that file and has no second version of it. The new sentence there says that online translation works independently of sync, and that text is sent only when the service is available and the learner has given permission on this device. Only this change makes that true, so **#72 must not be released without this change.** This change does not need #72.

## What learners notice

- **New installation:** nothing is sent during setup. With Vietnamese as own language there is no dictionary file, so learners type a meaning or allow online translation at their first lookup. Setup says so.
- **Update from v1.8.0:** v1.8.0 looked up online without asking. After the update nobody has given permission, so the first lookup that finds nothing on this PC opens the notice and sends nothing before a yes. Saved translations keep working.
- With English as own language the WikDict file works as before.
- Removing a study language deletes its dictionary and the learner's own saved translations. Both languages now say so.

The WikDict file download, the GitHub update check and the AI features are unchanged.

## Tests

`tests/test_online_translation.py`, with a replaced network only.

## To switch it off for everybody

Set `dictionary.ONLINE_LOOKUP_ENABLED` to `False` and release. Learners then see that online translation is temporarily unavailable, saved translations keep working, and an earlier yes can still be withdrawn. Tests with the `switched_off` fixture cover this state.

## Before a release

- Saved translations apart for each person are in the same release.
- Check on Windows and in the packaged EXE.
- When the provider answers, or its Terms change, check the notice against them. Raise `NOTICE_VERSION` when learners need to be asked again.
