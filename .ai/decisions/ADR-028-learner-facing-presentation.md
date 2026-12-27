# ADR-028 One look with the website, and plain words for learners

Status: **Accepted.** Requested by the Owner and approved by the Tech Lead on 2026-12-23 (review of PR #57 at `6c06c20c774d`). The pull request was still under review then; it is merged and released in v1.7.0. Amends one rule of [ADR-025](ADR-025-environment-identity-and-isolation.md); the rest of ADR-025 stands.

## Context

The app and langstudyguard.com looked like two products. Learners also read internal terms on ordinary screens: numeric account ids, host names, `production`, raw Cloud Sync states, SRS wording, and preference JSON.

## Decision

- `app/brand.py` owns the product name, the bundled fonts, and the pixel fox. `app/ui_foundation.py` owns colors and widgets. Screens take tokens from there and do not hard-code colors or font names.
- Bundled fonts (Be Vietnam Pro, Bricolage Grotesque; OFL) are loaded for this process only. If loading fails, the app uses Segoe UI.
- `describe_cloud_sync()` labels stay the internal contract. Learners see `account_session.friendly_sync(label)`. Only `Synced` may say that the account holds the data.
- Raw identity, account id, host, commit, and sync detail live in one place, `support_info.py`, opened from the version text in Settings or "Support details" in StudyMaster.
- **Amendment to ADR-025:** a normal production build shows only the product name in titles and before login. Staging, development, release candidates, local candidates, and an identity error keep their title, badge, and banner. The absence of a badge therefore means production.
- Dates shown to learners go through `friendly_time.py`, in local time.
- `app/street_scene.py` draws the website's canal street (its own `scripts/pixel-town.js`, moved to Python; no image files) on every lesson page as well as Home, sign-in, language setup and StudyMaster (Owner request, 2026-12-23). In a lesson the fox waits by its bicycle and rides after a right answer. Text and answers stay on plain cards, never on the picture.
- The street is decoration. It is packed last, so a short window drops the street and never a button. It reads no learner data, stops moving after about half a minute or while hidden, and stays still when Windows animations are off.
- The learner's own language is asked first, on the sign-in window before signing in, then the study language. It can change at any time. Fixed texts are made with `ui_foundation.bilingual`, so an open screen can be redrawn without a restart. A language picked in setup or Settings is sent to the account like the other account preferences. Before, the next sync put the account's old language back.
- A language picked before signing in belongs to the first account that signs in, and never moves to another one. It joins edits not sent yet, on the revision those were made on; a different newer value on the account becomes a conflict for the learner to resolve.
- **Rollback policy:** v1.6.1 does not know about a waiting choice, and nothing it leaves in `settings.json` says who signed in. This version ends the file with a line break, which v1.6.1 does not write. If it is missing, a choice still waiting for the next sign-in is dropped, never given to anyone. A choice that already has an owner is kept. The cost: after a rollback the learner may have to choose again.
- Accounts that sign in before the server gives their id each keep their own waiting choice, under a short hash of the name.
- An upload holds only the preferences the learner changed. Everything else on the account stays as it is, including absent fields and activity keys this app does not know.

## Consequences

- Reading questions are shown whole at any length. True / False / Not Given shows each label once, and a click on the words answers.
- No change to study rules, SRS, network, or screen-lock behavior. One sync fix: the learner's own language is now sent (see above); the server API and conflict rules are unchanged. `settings.json` can hold `native_pending` (owner to language) until that account's store has the choice. The account store gets `_prefs_edits`, which records what was edited. v1.6.1 ignores both keys and can read the files.
- Word meanings already saved in one language are not translated when the learner changes language.
- PyInstaller specs must bundle `data/assets` and the two font licences.
- Tests that pinned internal wording now pin the plain wording and the non-production badges.
