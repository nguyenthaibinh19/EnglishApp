# Phase 19.6 — Library, Progress and Settings Product Experience

**Status:** Ready for review (`APP_19D6_LIBRARY_PROGRESS_SETTINGS_READY_FOR_REVIEW`)  
**Architect decision:** `APP_19D5B_ARCHITECT_ACCEPTED_CLOSED`  
**Baseline:** `5c2b05694e599630288fdd9aacf87e127b21497b`  
**Branch:** `phase19.6/library-progress-settings`

## Implemented

Presentation and usability over the real FreeHome shell (no new learning engine).

### Shared visual system
- Warm cream background, white cards, soft green primary actions via `ui_foundation`.
- Segoe UI / existing CustomTkinter dependencies and keyboard helpers reused.
- English and Vietnamese UI copy.

### Words — Vocabulary Library
- Redesigned `VocabularyLibraryApp`: language title, truthful count, search above list, All / To review / New / Needs attention filters (`FILTER_*` keys unchanged).
- Compact rows with word, truncated meaning, quiet `learning_state_label`.
- Prominent Add word; Normal + Slow pronunciation through `speech_player`.
- Empty library and empty search states.
- FreeHome `_open_bank` destroys and reopens when study language changes (no cross-language lift/edit).

### Add Word / Word Detail
- Add Word: Word + Meaning required; alternatives/example under More details; Save primary; Cancel writes nothing.
- Optional values preserved when More details stays collapsed.
- Word Detail keeps meaning, pronunciation (Normal/Slow), forms, POS, examples, review/attempt history, edit/delete, AI enrichment draft/review/apply (no live AI in demo).
- Stable UUID identity via existing `commit_vocab_edit` / store adapters.

### You — Progress
- Redesigned `ProgressApp`: practiced + new headline, 7-day strip, Words to practice, recent independent answers.
- Practice these words → existing Mistake Book → `VocabQuizApp` path.
- Open Mistake Book as secondary destination.
- Honest empty attention state; no SRS/mastery calculation in the widget.

### Sentence-practice summary (secondary)
- `sentence_skill_summary.py` presentation model over `SentenceSkillRecord`.
- Env-gated (`LG_ADAPTIVE_STUDY=1` + `LG_DATA_DIR`); does not create a DB for emptiness.
- Separates reviewed-correct, assisted, and provisional AI; device-local note.
- No fabricated grammar mastery percentage.

### Settings (FreeHome)
Four sections: Study; Account and Cloud Sync; Voice; Emergency.
- Study language / native / Reading / Listening; lock note (no lock behavior change).
- AccountPanel + truthful sync status; conflict actions only when conflicts exist; guest import only when eligible.
- PracticeRecord / SentenceSkillRecord marked not cloud-synced.
- Voice opens existing multilingual voice settings.
- Emergency via existing `emergency_enroll` (codes never in titles).
- Account switch closes library, progress, mistake, settings, conflict windows; no duplicate sync poller.

## Simulated / demonstration only
- Synthetic guest data under `D:\EnglishApp\.local\19d6-preview`.
- Screenshots via `scripts/library_progress_settings_demo.py`.
- No live AI, no production AppData, no real accounts in screenshots.

## Still requires production activation
- Adaptive Study / sentence summary remain behind `LG_ADAPTIVE_STUDY` + isolated `LG_DATA_DIR`.
- Installed Study button stays legacy locked quiz (unchanged).
- No EXE rebuild / release for this phase.
- PracticeRecord and SentenceSkillRecord remain device-local (no cloud sync).
- No Grammar Library browser; no mascot/animation.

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

Per-file adjacent suite (isolated Tk sessions):

| Suite | Result |
|-------|--------|
| `test_phase19_6_library_progress_settings.py` | **9 passed** |
| Vocabulary / account add-word / Mistake Book / practice | 12 + 6 + 12 + 8 |
| Progress / learning progress / viewmodel / progress.py | 16 + 5 + 5 |
| Voice prefs | 1 |
| Home account lifecycle / FreeHome sync / ui_foundation / audio | 1 + 9 (1 skipped) + 3 + 10 |
| Adaptive study integration | 12 |
| ctk keyboard / study card / corrections / screen lock | 1 + 1 + 1 + 11 |

**Total: 122 passed, 1 skipped, 0 failed** (per-file runs).

## Restrictions honored
No production access; no live AI; no new learning engine; no SRS/mastery changes; no account/server schema migrations; no new synced preference fields; no PracticeRecord/SentenceSkillRecord cloud sync; no deployed API / C-APP-AI-001 changes; no installed Study-button activation; no adaptive locked-session activation; no Grammar Library; no EXE rebuild.
