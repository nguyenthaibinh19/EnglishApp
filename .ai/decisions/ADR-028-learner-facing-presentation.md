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
- `app/street_scene.py` draws the website's canal street (its own `scripts/pixel-town.js`, moved to Python; no image files). It is lively on Home, sign-in, language setup, StudyMaster, reading load, and a finished session. Behind exercises and reading it is faded and still.
- The street is decoration. It is packed last, so a short window drops the street and never a button. It reads no learner data, stops moving after about half a minute or while hidden, and stays still when Windows animations are off.

## Consequences

- No change to study rules, SRS, sync, storage, network, or screen-lock behavior.
- PyInstaller specs must bundle `data/assets` and the two font licences.
- Tests that pinned internal wording now pin the plain wording and the non-production badges.
