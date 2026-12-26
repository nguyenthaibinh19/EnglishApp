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
- Raise `online_translation.NOTICE_VERSION` when the notice changes in a way that needs a new yes.

## The notice

`online_translation_ui.open_notice`, Vietnamese and English. It opens at the first "Translate word", "Translate sentence" or "Save word" that finds nothing on this PC. It names what is sent, warns about personal information, and links the Privacy Policy and the MyMemory Terms. The two answers look the same and none is preselected. Closing it decides nothing, so the next use asks again. "Not now" is remembered; Settings can change it.

While the provider is not approved, the app does not ask. The lookup says that online translation is temporarily unavailable, and Settings says the same without a switch. An earlier yes can still be withdrawn there.

The notice does not open while the screen is locked for study, because it could cover the emergency exit.

## Every request

`dictionary._cloud_glosses` is the only caller of the function that knows the address.

- **Only a click can send.** The screens take a permit when the button is pressed and hand it on. Code without a permit cannot send.
- **Before sending** the permit must still belong to the same person, sign-in and decision. Otherwise nothing is sent. **After the answer** it is checked again; an answer that comes too late is neither shown nor saved.
- **Repeated clicks** do not send the same text twice at the same time. There is no automatic retry.
- **Saved translations** are read first and need no permission.
- **No sample words.** Installation, start and language changes send nothing, with or without approval.

A request that is already on its way cannot be called back.

## What learners notice

- With Vietnamese as own language there is no dictionary file, so a new installation finds no meanings until online translation is available. Learners type them. Setup says so.
- With English as own language the WikDict file works as before.
- Removing a study language deletes its dictionary and saved translations, as before. Both languages now say so.

The WikDict file download, the GitHub update check and the AI features are unchanged.

## Tests

`tests/test_online_translation.py`, with a replaced network only.

## To turn it on

Record the Owner's decision on D3 first. Check the notice against the provider's answer and its current Terms. Then change the constant, and update the tests and this page in the same change. Learners are still asked one by one.
