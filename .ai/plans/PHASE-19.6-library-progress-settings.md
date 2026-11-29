# Phase 19.6 — Library, Progress and Settings Product Experience

**Status:** Closed — merged, unreleased (`APP_19D6_CLOSED_LIBRARY_PROGRESS_SETTINGS`)  
**Architect decisions:** `APP_19D5B_ARCHITECT_ACCEPTED_CLOSED` → foundation accepted; `APP_19D6_FOUNDATION_ACCEPTED_CLOSEOUT_CORRECTIONS_REQUIRED` → closeout corrections applied  
**Baseline:** `5c2b05694e599630288fdd9aacf87e127b21497b`  
**Review checkpoint:** `0c6fa15d80a0fdbfd55cee9bfede85dba8119b33`  
**Merge PR:** [#42](https://github.com/nguyenthaibinh19/EnglishApp/pull/42) at `e3a63867b6e13069aad85c9b4abee2d1a723c4c0`  
**Branch:** `phase19.6/library-progress-settings`

## Implemented

Presentation and usability over the real FreeHome shell (no new learning engine).

### Shared visual system
- Warm cream background, white cards, soft green primary actions via `ui_foundation`.
- Segoe UI / existing CustomTkinter dependencies and keyboard helpers reused.
- English and Vietnamese UI copy; settings notes wrap at minimum width.

### Words — Vocabulary Library
- Redesigned `VocabularyLibraryApp`: language title, truthful count, labeled Search, All / To review / New / Needs attention filters (`FILTER_*` keys unchanged).
- Compact rows with word, truncated meaning, quiet `learning_state_label`; full content remains in Word Detail.
- Prominent Add word; Normal + Slow pronunciation through `speech_player`.
- Empty library and empty search states.
- FreeHome `_open_bank` destroys and reopens when study language changes (no cross-language lift/edit).

### Add Word / Word Detail — stable UUID targeting
- Add Word: Word + Meaning required; alternatives/example under More details; Save primary; Cancel writes nothing.
- Detail / edit / delete / enrichment capture vocabulary UUID + account/language binding at open.
- Mutations resolve by UUID (`resolve_vocab_target` / `commit_vocab_edit`); never fall back to a stale store index after reorder/delete/sync.
- Stale enrichment callbacks are rejected when account, language, or UUID no longer match.

### You — Progress
- Practiced + new headline, 7-day strip, Words to practice, recent independent answers.
- Practice these words → existing Mistake Book → `VocabQuizApp` path (lift on repeat).
- Open Mistake Book as secondary destination (lift on repeat).
- Practice/Mistake Book children close on Progress language change; callbacks ignore crossed account/language bindings.
- Honest empty attention state; no SRS/mastery calculation in the widget.

### Sentence-practice summary (true read-only)
- `sentence_skill_summary.py` reuses `adaptive_unlocked_allowed` (frozen + opt-in + isolated root + unlocked guard).
- Resolves expected DB path; if missing → empty without creating directories/files.
- Opens existing DB read-only (no schema init/migrations/writes); closes owned resources.
- Unavailable copy never includes exception text or filesystem paths.
- Preserves selection policy and provisional vs reviewed evidence separation.

### Settings (FreeHome)
Four sections: Study; Account and Cloud Sync; Voice; Emergency.
- Study language / native / Reading / Listening; lock note (no lock behavior change).
- Native change rebuilds localized settings controls.
- AccountPanel + truthful sync status; conflict actions only when conflicts exist; guest import only when eligible.
- Practice and sentence history described as device-local (no raw record-type names in learner copy).
- Guest Import tracked in ownership lifecycle; consent bound to approved account+language; invalidated on account/language change and Home→Study launch; destination revalidated before grant/import.
- Voice opens existing multilingual voice settings.
- Emergency via existing `emergency_enroll` (codes never in titles).
- Account switch closes library, progress, mistake, settings, conflict, and guest-import windows; no duplicate sync poller.

## Simulated / demonstration only
- Synthetic guest data under `D:\EnglishApp\.local\19d6-preview`.
- Screenshots via `scripts/library_progress_settings_demo.py`.
- No live AI, no production AppData, no real accounts in screenshots.

## Still requires production activation
- Adaptive Study / sentence summary remain behind `LG_ADAPTIVE_STUDY` + isolated `LG_DATA_DIR`.
- Installed Study button stays legacy locked quiz (unchanged).
- No EXE rebuild / release for this phase.
- Practice and sentence history remain device-local (no cloud sync).
- No Grammar Library browser; no mascot/animation.
- **Next product priority:** Production Integration and Release Candidate preparation — pending a separate Architect brief.

## Reproduction

```bat
set LG_DATA_DIR=D:\EnglishApp\.local\19d6-preview
set LG_ADAPTIVE_STUDY=1
set LOCK_SCREEN=0
python scripts/library_progress_settings_demo.py
```

Evidence: `D:\EnglishApp\.local\19d6-preview\library-progress-settings-evidence.json`  
Screenshots: `D:\EnglishApp\.local\19d6-preview\screenshots\`

## Verification (exact counts)

Closeout focused + adjacent (per-file isolated Tk sessions):

| Suite | Result |
|-------|--------|
| `test_phase19_6_library_progress_settings.py` (focused) | **12 passed** |
| Vocabulary / account add-word / Mistake Book / practice | 12 + 6 + 12 + 8 |
| Progress / learning progress / viewmodel / progress.py | 16 + 5 + 5 |
| Voice prefs | 1 |
| Home account lifecycle / FreeHome sync / ui_foundation / audio | 1 + 8 (1 skipped) + 3 + 10 |
| Adaptive study integration | 12 |
| ctk keyboard / study card / corrections / screen lock | 1 + 1 + 1 + 11 |

**Total: 125 passed, 1 skipped, 0 failed** (per-file runs).

Focused behavioral coverage includes: Practice these words dispatch, Add Word save/cancel/duplicate, Settings activity-toggle sync, UUID targeting after reorder, stale enrichment rejection, Guest Import account-close invalidation, Sentence Summary without DB (asserts DB still absent), Progress rendering without authoritative learning writes.

## Restrictions honored
No production access; no live AI; no new learning features; no SRS/mastery changes; no account/server schema migrations; no Cloud Sync protocol changes; no new preference keys; no Practice/Sentence history cloud sync; no deployed API / C-APP-AI-001 changes; no installed Study-button activation; no adaptive locked-session activation; no Grammar Library; no EXE rebuild; no force-push.
