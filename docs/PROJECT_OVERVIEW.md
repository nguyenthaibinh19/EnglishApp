# LanguageGuard project overview

This page is the engineering companion to the public README. It records what is released, what exists only in development, and which older notes are historical.

Product name: LanguageGuard. Repository: `nguyenthaibinh19/EnglishApp`.

## What is released

Windows desktop **v1.8.0** is the public release since 2026-12-24: [LangStudyGuard v1.8.0](https://github.com/nguyenthaibinh19/EnglishApp/releases/tag/v1.8.0), built from `0c5518b9238c956543aade03d941a7a64126f47d`. Hashes, validation and limits: [release record](../.ai/plans/DESKTOP-v1.8.0-RELEASE.md). The release before it is [v1.7.0](https://github.com/nguyenthaibinh19/EnglishApp/releases/tag/v1.7.0) ([record](../.ai/plans/DESKTOP-v1.7.0-RELEASE.md)). **v1.8.1** is a release candidate and is not published: [draft release notes](RELEASE-NOTES-v1.8.1.md).

The rest of this section describes the earlier **v1.5.0** release: [v1.5.0 — Account Cloud Sync Update](https://github.com/nguyenthaibinh19/EnglishApp/releases/tag/v1.5.0), built from `154bf03c6856667cf1322cfe4e6f31996e05e09f`.

The v1.5.0 checkpoint suite was **978 passed, 24 skipped, 0 failed**. That number is a checkpoint, not a live CI badge. This repository has no GitHub Actions release pipeline.

The installed v1.4.0 client updated to that build through the in-app updater. The executable is unsigned.

`https://langstudyguard.com` is the deployed account and sync API. It also serves the public website.

Production Cloud Sync is on, and the free public beta has been open for registration since 2026-12-23. What runs on production, with dates and sources: [deployment state](../.ai/deployment_state.md). Google Drive off-box backup is not configured and is not operational. During the v1.5.0 backend work, a scheduled on-server sync backup was recorded and a manual restore check of a backup was verified. The November 25 timer elapse is a historical observation, not a current status.

## Released after v1.5.0

Phase 19.2B CustomTkinter home and study presentation is merged to `main` (PR #31, `5f8f3c0ad175a82ad61866e23eac64af1bfe47ed`) and was first released in v1.6.0. The README screenshots are older development previews.

Phase 19.3 local multilingual speech is merged to `main` (PR #32, `7aedf7a423d2ef244ce37b5d3f348c7f75ed0241`) and was first released in v1.6.0. Source uses System.Speech when that catalog can speak the language, and Windows.Media.SpeechSynthesis for the same language otherwise. There is no cloud speech fallback.

App-side consumer checks for contract **C-APP-AI-001 v0.2.0** are in the public repository. They do not switch the running app to a local model.

## What is planned or separate

| Workstream | Repository | Public status |
|---|---|---|
| Desktop and account API | `EnglishApp` (public) | v1.8.0 released. API deployed. |
| Website | private Astro repository | Product and download site, live at `langstudyguard.com`. |
| Local AI | private runtime repository | Contract v0.2.0 accepted. `LocalAIProvider` is not authorized in the desktop app. |

Do not treat a private commit, a design note, or a lab backup as a released feature.

## Data and sync design

Accepted decisions worth reading:

- [ADR-002](../.ai/decisions/ADR-002-canonical-study-languages.md) — seven study languages, separate from the interface language.
- [ADR-003](../.ai/decisions/ADR-003-ai-provider-boundary.md) — AI calls go through a provider boundary. Production keys stay on the server.
- [ADR-004](../.ai/decisions/ADR-004-learning-attempt-history.md), [ADR-005](../.ai/decisions/ADR-005-mistake-book-semantics.md), [ADR-006](../.ai/decisions/ADR-006-srs-v2.md) — attempts, mistakes, and review spacing.
- [ADR-007](../.ai/decisions/ADR-007-daily-study-planner.md) and [ADR-008](../.ai/decisions/ADR-008-study-session.md) — the daily plan and the session.
- [ADR-009](../.ai/decisions/ADR-009-stable-vocabulary-identity.md) — immutable vocabulary UUIDs.
- [ADR-016](../.ai/decisions/ADR-016-listening-local-tts.md) — local Windows speech. System.Speech is preferred. WinRT covers the same language when System.Speech cannot. No silent fallback to another language or to a cloud voice.
- [ADR-018](../.ai/decisions/ADR-018-account-cloud-sync.md) and [ADR-022](../.ai/decisions/ADR-022-event-first-automatic-account-sync.md) — account sync, with [ADR-033](../.ai/decisions/ADR-033-automatic-sync-and-cross-device-mistakes.md) for the product direction (its changes are not implemented). ADR-018 is the foundation. Later accepted work turned the pilot on. The foundation note's original "not in production" line is historical.
- [ADR-025](../.ai/decisions/ADR-025-environment-identity-and-isolation.md) — development, staging, and production data roots stay apart.

Older notes may still describe Cloud Sync as off, registration as closed or a backend as not deployed. The [deployment state](../.ai/deployment_state.md) is the later statement. Google Drive remains not configured.

## Where to read next

- [Project memory index](../.ai/README.md)
- [Architecture](../.ai/architecture.md)
- [Invariants](../.ai/invariants.md)
- [Current state](../.ai/current_state.md)
- [Agent workflow](../.ai/agent_playbook/AI_AGENT_WORKFLOW.md)
- [Repository registry](../.ai/ecosystem/REPO_REGISTRY.md)
- [Contract registry](../.ai/ecosystem/CONTRACT_REGISTRY.md)
- [How to release](../.ai/procedures/HOW_TO_RELEASE.md)
