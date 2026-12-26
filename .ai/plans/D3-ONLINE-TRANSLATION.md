# D3: online translation needs an approved provider and the learner's permission

> Status: **implemented, waiting for the final Tech Lead review. Not merged, not released.** Decision D3 is still open; this change does not decide it. Released versions, v1.8.0 included, are not changed by it.

History, all on 2026-12-26 in PR #73:

| Commit | What |
|---|---|
| Before `5ac9dd5` | Online lookups blocked only by the provider switch |
| `5ac9dd5` | The learner's permission, asked for by the Owner. First review: the lookup must stay with the person who pressed the button; a result must be checked again before it is shown |
| `604832b` | Both corrected, and accepted in the second review. That review found that a saved result could still reach the next person's window |
| `b6b4e68` | Saved results are checked too. The approved notice text is in place |

A word or sentence goes to MyMemory only when both are true:

1. **Provider approval:** `dictionary.ONLINE_LOOKUP_APPROVED`, a source constant. It is `False`. No setting, environment variable or account can turn it on.
2. **Permission:** the learner pressed "Allow online translation" on this PC (`online_translation`).

So today nothing is sent. No other translation service replaces MyMemory.

## The permission

- Off until chosen, for new and upgrading learners. Kept in `settings.json` under `online_translation`, apart for Guest and for each account ID, with the answer, the notice version and the time (UTC). It is not an account preference and is never synced.
- No clear yes means no: a damaged record, another notice version, an unknown account ID or an unreadable file. A damaged `settings.json` is left as it is.
- A withdrawal counts at once. When it cannot be saved, it still counts until the app closes, and the learner is told.
- Raise `online_translation.NOTICE_VERSION` when the notice changes in a way that needs a new yes. Version 2 added the retention and withdrawal sentences. Neither version was ever released, so the approved wording did not need version 3.
- The Tech Lead approved the retention and withdrawal paragraphs as product text on 2026-12-26, while the provider is off. They are used word for word, and the tests check them. **This is not a completed legal assessment**; that stays part of D3.

## The notice

`online_translation_ui.open_notice`, Vietnamese and English. It opens at the first "Translate word", "Translate sentence" or "Save word" that finds nothing on this PC. It names what is sent, warns about personal information, says that under MyMemory's terms the text may be stored long-term and used to improve services, says what a withdrawal stops and does not delete, and links the Privacy Policy and the MyMemory Terms. The two answers look the same and none is preselected. Closing it decides nothing, so the next use asks again. "Not now" is remembered; Settings can change it.

While the provider is not approved, the app does not ask. The lookup says that online translation is temporarily unavailable, and Settings says the same without a switch. An earlier yes can still be withdrawn there.

The notice does not open while the screen is locked for study, because it could cover the emergency exit.

## Every request

`dictionary._cloud_glosses` is the only caller of the function that knows the address.

- **Only a click can send.** `run_lookup` notes who pressed the button and in which sign-in (`online_translation.Context`), and takes a permit for exactly that. Code without a permit cannot send.
- **The lookup stays with that person.** The context is checked before the notice opens, when it is answered, before the lookup starts again and before sending. After Guest to account, account to Guest, account to account, or signing in again to the same account, the lookup stops and the learner is asked to press the button again. A permission of the next person is never used, and an answer to an old notice is not saved for them.
- **The answer is checked twice.** Saving it and checking the permit are one step under the settings lock, so nothing is saved after a withdrawal or sign-in is stored. Just before the window shows an online result, the permit is checked again.
- **A result found on this PC** needs no permission, so it is still shown after a withdrawal. It is not shown when the person or the sign-in has changed since the click: the window then belongs to somebody else. `run_lookup` checks this for every result, saved or online. The next click finds the saved result again.
- **Repeated clicks** do not send the same text twice at the same time. There is no automatic retry.
- **No sample words.** Installation, start and language changes send nothing, with or without approval.

A request that is already on its way cannot be called back.

## To resolve before MyMemory is enabled: one translation cache for everybody on the PC

Saved translations (`dicts/<language>-vi.sqlite`, `<language>-<own language>.phrases.sqlite`) are shared by Guest and all accounts of one Windows user, as before this change. So:

- A sentence that one person looked up stays on the PC in readable form after they sign out, and another person who looks up the same text gets the saved result without a request and without a permission.
- A withdrawal or sign-out does not delete it. Only removing the study language does, for everybody.

This change does not separate, clear or migrate the cache.

**Proposed design. Backlog, not implemented:**

- WikDict dictionary data may stay shared; it says nothing about a learner.
- Word translations and sentence translations that came from the online service are kept apart for each account and for Guest.
- Settings gets a function that clears the learner's saved translations.
- The present cache does not say who looked something up. It needs a safe migration: its entries must not be given to whichever account is signed in, and must not be deleted silently.

## Together with PR #72

PR #72 owns `app/sync_notice.py`, the notice about sync at sign-in. This change does not edit that file and has no second version of it. The new sentence there says that online translation works independently of sync, and that text is sent only when the service is available and the learner has given permission on this device. Only this change makes that true, so **#72 must not be released without this change.** This change does not need #72.

## What learners notice

- With Vietnamese as own language there is no dictionary file, so a new installation finds no meanings until online translation is available. Learners type them. Setup says so.
- With English as own language the WikDict file works as before.
- Removing a study language deletes its dictionary and saved translations, as before. Both languages now say so.

The WikDict file download, the GitHub update check and the AI features are unchanged.

## Tests

`tests/test_online_translation.py`, with a replaced network only.

## To turn it on

Record the Owner's decision on D3 first, and resolve the shared cache above. Check the notice against the provider's answer and its current Terms. Then change the constant, and update the tests and this page in the same change. Learners are still asked one by one.
