# ADR-032 The app says what an AI wrote, and the learner can report it

Status: **Proposed** (in review). Authorized by the Owner and Tech Lead on 2026-12-24. Applies to the direct app and the Microsoft Store app alike.

## Context

Microsoft Store Policy 11.16 asks an app with live AI-generated content to say so and to let people report inappropriate content. Learners of the direct app deserve the same.

## Decision

- **Disclosure at the text itself.** AI readings, listening exercises, sentence corrections and word suggestions carry "Written by AI. It can be wrong." The samples that come with the app do not. Settings has a section "AI and privacy" that says what is sent and to whom.
- **Report at the text itself.** "Report AI content" shows a category, an optional note and the exact report. It opens the learner's own email program with a message to the public support address of the website. The app sends nothing by itself, so the server and its API do not change.
- **What a report holds:** type, category, study language, app version, time, note and the AI text. No account name, device id or study history. The email shows the learner's address, and the dialog says so.
- **While the screen is locked** an email window would stay behind the study page. The report is then kept in `ai_reports.json` on this PC, and Settings offers it later.
- **Privacy Policy** is linked in Settings and on the sign-in page, so it can be read before signing in.

## Consequences

- The Owner reads the reports in the support mailbox and has to act on them.
- A report button that sends straight to the server would be easier for the learner. It needs a server change, a retention rule and a change of the Privacy Policy.
- The Sentence Practice page has no real AI in production. If that changes, it needs the same row.
- The address is a constant in `app/ai_notice.py`. Changing it needs a new version.
