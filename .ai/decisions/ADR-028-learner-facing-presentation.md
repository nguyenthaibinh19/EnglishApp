# ADR-028 One look with the website, and plain words for learners

Status: **Proposed.** Requested by the Owner on 2026-12-23. Waiting for review of the pull request. Amends one rule of [ADR-025](ADR-025-environment-identity-and-isolation.md); the rest of ADR-025 stands.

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
- The learner's own language is asked first, on the sign-in window before signing in, then the study language. It can change at any time. Fixed texts are made with `ui_foundation.bilingual`, so an open screen can be redrawn without a restart. A language picked in setup or Settings is marked as a change to send, like the other account preferences. Before, the next sync put the account's old language back.

## Consequences

- Reading questions are shown whole at any length. True / False / Not Given shows each label once, and a click on the words answers.
- No change to study rules, SRS, network, or screen-lock behavior. One sync fix: the learner's own language is now sent (see above); the protocol and conflict rules are unchanged. `settings.json` gets one short-lived key, `native_chosen_by`, removed at the first sync.
- Word meanings already saved in one language are not translated when the learner changes language.
- PyInstaller specs must bundle `data/assets` and the two font licences.
- Tests that pinned internal wording now pin the plain wording and the non-production badges.
