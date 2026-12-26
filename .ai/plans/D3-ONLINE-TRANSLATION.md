# D3: online translation needs an approved provider and the learner's permission

> Status: **prepared for Tech Lead review, 2026-12-26. Not released.** Decision D3 is still open; this change does not decide it. Released versions, v1.8.0 included, are not changed by it. An earlier version of this change blocked online lookups only by the provider switch; the Owner asked for the opt-in on the same day.

A word or sentence goes to MyMemory only when both are true:

1. **Provider approval:** `dictionary.ONLINE_LOOKUP_APPROVED`, a source constant. It is `False`. No setting, environment variable or account can turn it on.
2. **Permission:** the learner pressed "Allow online translation" on this PC (`online_translation`).

So today nothing is sent. No other translation service replaces MyMemory.

## The permission

- Off until chosen, for new and upgrading learners. Kept in `settings.json` under `online_translation`, apart for Guest and for each account ID, with the answer, the notice version and the time (UTC). It is not an account preference and is never synced.
- No clear yes means no: a damaged record, another notice version, an unknown account ID or an unreadable file. A damaged `settings.json` is left as it is.
- A withdrawal counts at once. When it cannot be saved, it still counts until the app closes, and the learner is told.
- Raise `online_translation.NOTICE_VERSION` when the notice changes in a way that needs a new yes. Version 2 added the retention and withdrawal sentences. **Their wording is a draft until the Tech Lead confirms it.** Version 1 was never released.

## The notice

`online_translation_ui.open_notice`, Vietnamese and English. It opens at the first "Translate word", "Translate sentence" or "Save word" that finds nothing on this PC. It names what is sent, warns about personal information, says that MyMemory may keep the text for a long time and use it to improve its services, says what a withdrawal does not delete, and links the Privacy Policy and the MyMemory Terms. The two answers look the same and none is preselected. Closing it decides nothing, so the next use asks again. "Not now" is remembered; Settings can change it.

While the provider is not approved, the app does not ask. The lookup says that online translation is temporarily unavailable, and Settings says the same without a switch. An earlier yes can still be withdrawn there.

The notice does not open while the screen is locked for study, because it could cover the emergency exit.

## Every request

`dictionary._cloud_glosses` is the only caller of the function that knows the address.

- **Only a click can send.** `run_lookup` notes who pressed the button and in which sign-in (`online_translation.Context`), and takes a permit for exactly that. Code without a permit cannot send.
- **The lookup stays with that person.** The context is checked before the notice opens, when it is answered, before the lookup starts again and before sending. After Guest to account, account to Guest, account to account, or signing in again to the same account, the lookup stops and the learner is asked to press the button again. A permission of the next person is never used, and an answer to an old notice is not saved for them.
- **The answer is checked twice.** Saving it and checking the permit are one step under the settings lock, so nothing is saved after a withdrawal or sign-in is stored. Just before the window shows an online result, the permit is checked again.
- **A result found on this PC** needs no permission and is shown in every case.
- **Repeated clicks** do not send the same text twice at the same time. There is no automatic retry.
- **No sample words.** Installation, start and language changes send nothing, with or without approval.

A request that is already on its way cannot be called back.

## Open privacy point: one translation cache for everybody on the PC

Saved translations (`dicts/<language>-vi.sqlite`, `<language>-<own language>.phrases.sqlite`) are shared by Guest and all accounts of one Windows user, as before this change. So:

- A sentence that one person looked up stays on the PC in readable form after they sign out, and another person who looks up the same text gets the saved result without a request and without a permission.
- A withdrawal or sign-out does not delete it. Only removing the study language does, for everybody.

This change does not separate or clear the cache. It needs its own decision: a cache for each person, or a button that clears it.

## What learners notice

- With Vietnamese as own language there is no dictionary file, so a new installation finds no meanings until online translation is available. Learners type them. Setup says so.
- With English as own language the WikDict file works as before.
- Removing a study language deletes its dictionary and saved translations, as before. Both languages now say so.

The WikDict file download, the GitHub update check and the AI features are unchanged.

## Tests

`tests/test_online_translation.py`, with a replaced network only.

## To turn it on

Record the Owner's decision on D3 first, and settle the shared cache above. Check the notice against the provider's answer and its current Terms. Then change the constant, and update the tests and this page in the same change. Learners are still asked one by one.
