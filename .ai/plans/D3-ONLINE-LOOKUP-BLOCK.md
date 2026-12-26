# D3: online word and sentence lookups blocked

> Status: **prepared for Tech Lead review, 2026-12-26. Not released.** Decision D3 is still open; this change does not decide it. Released versions, v1.8.0 included, are not changed by it.

`dictionary.ONLINE_LOOKUP_APPROVED` is `False` in the source. While it is, the desktop app sends no word and no sentence to MyMemory. No setting, environment variable or account can turn it on. No other translation service replaces it.

## Every way to MyMemory

`dictionary._cloud_glosses` is the only function that builds the address. It is reached from:

| Trigger | Path | What was sent | Now |
|---|---|---|---|
| "Translate word" in Reading | `reading_app` → `lookup_with_headword` | Word, Vietnamese learners only | Saved result, or a message |
| "Save word" in Reading with an empty meaning | same | Word, Vietnamese learners only | Saved result, or a message; type the meaning and save |
| "Translate word" in Listening | `word_lookup_overlay` → `lookup` | Word, Vietnamese learners only | Saved result, or a message |
| "Translate sentence" in Reading and Listening | `translate_sentence` | Whole sentence, every learner | Saved result, or a message |
| First language setup, adding a language, changing the own language to Vietnamese | `install` → `_install_vietnamese` | One fixed sample word per study language | Nothing to install |
| Every time the study page opens | `_ensure_missing_dictionaries` → `is_ready`, then `install` | The sample word again, when its saved result was missing | Reports ready; no download window |
| Meaning in the quiz | `learner_gloss` → `lookup` | Nothing: used for English only, from the local file | Unchanged |

- **Saved results.** They are read before the network was ever used, and still are. A saved result needs no request.
- **Retry.** There is no automatic retry. A failed lookup was sent again when the learner pressed the button again, and a missing sample word when the study page opened again.
- **Guest and signed in.** The dictionary code does not look at the account. Both behaved the same, and both are blocked.

## What learners notice

- With Vietnamese as own language there is no Vietnamese dictionary file. A new installation finds no meanings until the learner types them. Setup says so.
- With English as own language the local WikDict file works as before. Only sentence translation stops.
- Removing a study language still deletes its saved meanings. They cannot be looked up again for now, and the Vietnamese text on that page says so.

## Not covered

The WikDict file download (a language code) and the GitHub update check are unchanged. They carry no word or sentence. AI features go through the account server and are unchanged.

## Tests

`tests/test_online_lookup_block.py` replaces the network and fails on any attempt: all paths above, repeated presses, Guest and signed in, all seven languages, saved results, the English file, and the real setup, study, Reading and Listening screens. A control test removes the block and sees the request.

## To allow lookups again

Record the Owner's decision on D3 first. Then change the constant and update the tests and this page in the same change. The two Vietnamese texts follow the constant.
