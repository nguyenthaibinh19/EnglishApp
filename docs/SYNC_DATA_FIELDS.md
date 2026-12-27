# What account sync sends

These are the fields that the Windows app sends to the account server while an account with sync access is signed in. `tests/test_sync_notice.py` (`test_only_the_documented_fields_are_sent`) fails when a request holds another field, so change this file together with the code.

Guest study sends none of this. Nothing is sent before the learner has seen the sync notice ([ADR-035](../.ai/decisions/ADR-035-sync-notice.md)). AI requests, dictionary look-ups and the update check are separate from sync and are not listed here.

**Kept** describes the account server. "Until erasure" means that no shorter limit exists today: the data stays until the account is erased ([GDPR operations](../.ai/procedures/GDPR_OPERATIONS.md)). Backups follow their own rotation.

## Every request

| Field | Purpose | Kept |
|---|---|---|
| `Authorization` header (session token) | Shows which account the request belongs to. The body never names an account | 30 days at most. A password change or reset ends it earlier |
| `User-Agent: LanguageGuard-Sync` | Names the app, without version or computer | Not stored by the server |

## A word is added or changed: `vocabulary/put`

| Field | Purpose | Kept |
|---|---|---|
| `language_code`, `vocab_id` | Which word in which study language | Until erasure |
| `payload.word`, `payload.meaning` | The word and its meaning | Until erasure, earlier versions too |
| `payload.alternatives`, `part_of_speech`, `forms`, `pronunciation` | Accepted answers and word details, when present | Until erasure, earlier versions too |
| `payload.examples` | Example sentences. A word saved while reading can hold its sentence | Until erasure, earlier versions too |
| `payload.note` | The learner's note | Until erasure, earlier versions too |
| `expected_revision`, `operation_id` | Find conflicts, and make a repeated request harmless | Until erasure |

## A word is deleted: `vocabulary/delete`

`language_code`, `vocab_id`, `expected_revision` and `operation_id`, as above. The server marks the word as deleted. Earlier versions stay until erasure.

## A vocabulary answer: `progress/accept`

| Field | Purpose | Kept |
|---|---|---|
| `event_id` | One answer counts once, also after a retry | Until erasure |
| `device_id` | Random ID for this account on this PC, not taken from hardware. Compared when an answer is sent again | Until erasure |
| `language_code`, `vocab_id` | Which word | Until erasure |
| `user_answer` | The learner's answer, right or wrong, for the Mistake Book and history on another PC | Until erasure |
| `expected_answer`, `word_snapshot`, `prompt` | The correct answer, the word and the question at that moment, for the same screens | Until erasure |
| `verdict`, `mastered`, `hint_used` | Result, review schedule and statistics | Until erasure |
| `occurred_at` | When the answer was given, for daily activity | Until erasure |
| `algorithm_id` | Which review schedule applies | Until erasure |

**Exact wording.** The study screens remove spaces, tabs and line breaks before and after an answer, before it is saved. Everything inside it stays as typed: accents, capitals, punctuation and repeated spaces. Saving, sync, the server and the other PC do not change it again.

Introduction, multiple choice, missing letters, guided typing, sentence practice, reading and listening do not create this request.

**Exception, answers over 500 characters.** When the answer, the correct answer, the word or the question has more than 500 characters (Unicode code points), the app does not send that answer. It is not shortened or deleted: it stays in full on this PC, does not reach other PCs, and does not count in the account's progress. The account card then says "Partly synced" and names the word. An answer that the server refuses as invalid (HTTP 400) also stays, and is tried again when sync starts the next time. Everything else goes on syncing ([details](../.ai/plans/OVERSIZED-ANSWER-SYNC.md)).

## Study preferences: `preferences/put`

| Field | Purpose | Kept |
|---|---|---|
| `values.study_languages`, `values.reading_level`, `values.native`, `values.activities` | The same study languages, level, app language and activities on each PC. Only values that the learner changed are sent | Until replaced or erased |
| `expected_revision` | Find conflicts | Until replaced |

## Downloads: `vocabulary/changes`, `progress/changes`, `preferences/get`

`after_cursor` and `limit` say which changes this PC already has. The server does not store them.
