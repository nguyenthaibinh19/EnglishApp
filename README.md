# LangStudyGuard — AI-Powered Language Learning Platform

LangStudyGuard is a Windows desktop product for daily language study. Learning data stays on the computer first. An optional account can synchronize that data across devices, and optional AI features add sentence feedback and generated reading. The public source repository is [EnglishApp](https://github.com/nguyenthaibinh19/EnglishApp).

The current public release, v1.8.0, is a local-first study application with account sync, in a free public beta. It is not a finished consumer platform, and several parts of the ecosystem are still in development.

[![Release v1.8.0](https://img.shields.io/badge/release-v1.8.0-34765B)](https://github.com/nguyenthaibinh19/EnglishApp/releases/tag/v1.8.0)
[![Windows desktop](https://img.shields.io/badge/desktop-Windows%20%7C%20Python%20%7C%20Tkinter%20%7C%20SQLite-29433A)](docs/PROJECT_OVERVIEW.md)
[![v1.5.0 test checkpoint](https://img.shields.io/badge/v1.5.0%20checkpoint-978%20passed%20%C2%B7%2024%20skipped-34765B)](docs/PROJECT_OVERVIEW.md)

The test badge is the older v1.5.0 checkpoint. Results for v1.8.0 are in its [release record](.ai/plans/DESKTOP-v1.8.0-RELEASE.md). This repository does not publish a continuously updated CI status.

- [GitHub Releases](https://github.com/nguyenthaibinh19/EnglishApp/releases)
- [Installation](#getting-started)
- Website, account and API host: [https://langstudyguard.com](https://langstudyguard.com)
- [Documentation](.ai/README.md) and [project overview](docs/PROJECT_OVERVIEW.md)

`langstudyguard.com` serves the public website and the account and sync API used by the desktop release.

## Product screenshots

These images come from synthetic development profiles. They contain starter vocabulary only. They are not captures of a personal learner account. They were made before the v1.7.0 redesign, so the released app looks different.

| | |
|---|---|
| ![LanguageGuard home dashboard in a Phase 19 development preview. The screen shows a Dutch daily study card, a start button, and a guest Cloud Sync status.](docs/assets/screenshots/home-dashboard-preview.png) | ![LanguageGuard vocabulary question in a Phase 19 development preview. The prompt asks for the Dutch word for bicycle.](docs/assets/screenshots/study-session-preview.png) |
| Phase 19 development preview of the home dashboard. | Phase 19 development preview of the vocabulary study card. |
| ![Vocabulary library listing the bundled Dutch starter words, with meanings and an add-word action.](docs/assets/screenshots/vocabulary-library.png) | ![Progress overview for a synthetic Dutch starter library, showing word counts and an empty recent-study history.](docs/assets/screenshots/progress-overview.png) |
| Vocabulary library with the bundled Dutch starter list, from a synthetic development profile. | Progress overview for that same starter profile. No study history has been recorded. |

A signed-in Cloud Sync state is not shown. Guest mode correctly reports sync as disabled. No website or local-AI screenshot is included.

The local speech path prefers System.Speech and uses Windows.Media.SpeechSynthesis only for a same-language gap or an explicitly saved WinRT voice. It does not call a cloud voice. On the development PC used for the audible check, French and Italian had no voice.

## Core features

The current release includes:

- Seven study languages: Dutch, English, French, German, Spanish, Italian, and Portuguese. The interface language is separate and can be Vietnamese or English.
- Adaptive vocabulary practice and a vocabulary library, with stable IDs so a renamed word keeps its history.
- Spaced repetition and a daily study plan that chooses due reviews and new words.
- Attempt History and a Mistake Book derived from the latest attempt.
- AI sentence feedback and AI-generated reading exercises, called through the account server. The desktop build does not contain an API key.
- Listening practice that uses compatible Windows voices already installed on the PC. A missing voice makes listening unavailable for that language only. The product does not claim that all seven languages have a voice on every computer, and it does not fall back to another language or to an online voice.
- Local-first storage. Study remains possible without a network.
- Account synchronization: an offline outbox, explicit conflict handling, and idempotent progress events. While you are signed in, synchronization is automatic and has no separate switch. It includes your exact answers, also those given offline before the connection returned. Guest data stays on the PC.
- Optional screen lock. The learner can turn it on or off in Settings. It stays off until the learner confirms an emergency code on that computer. The code is protected with Windows DPAPI and is not shipped in the download.
- Fox reminders. If the learner agrees, now and then a fox cycles along the top of the screen with a word from the learner's list. While this is on, closing the window leaves the app running behind an icon in the notification area.
- One running copy at a time: opening the app again brings the open window forward.
- A Windows install and update flow. The app can place itself in the user profile and offer a newer GitHub Release.

## LangStudyGuard ecosystem

LangStudyGuard is three workstreams with separate repositories. The desktop application, its account API and the website are public.

### Desktop app and cloud backend

The public [EnglishApp](https://github.com/nguyenthaibinh19/EnglishApp) repository holds the Python desktop application, the account server, and the release process. Learning state and account data use SQLite. The desktop release talks to the account API over HTTPS. The API is deployed on a Hetzner server and is reached at `https://langstudyguard.com`. Installers are published as [GitHub Releases](https://github.com/nguyenthaibinh19/EnglishApp/releases).

### Website

A separate, private Astro project is the product and download site at [langstudyguard.com](https://langstudyguard.com). Its job is public explanation, registration and a safe path to the desktop download.

### Local AI runtime

A separate, private local-AI repository is intended to reduce dependence on an external model provider. The desktop app already has a provider-independent AI boundary. The accepted App–AI contract is **C-APP-AI-001 v0.2.0**. The public app repository includes consumer conformance tests for that contract. A future `LocalAIProvider` would plug into the same boundary.

That local runtime is not integrated into the released app. The release still uses the account server, which calls the existing cloud provider. Private models, datasets, and runtime source are not part of this repository.

## System architecture

Deployed pieces are green. Planned pieces are amber.

```mermaid
flowchart TB
  classDef live fill:#DFEEE4,stroke:#34765B,color:#29433A
  classDef planned fill:#F6DEAC,stroke:#8A5A12,color:#29433A

  UI[Desktop UI]
  Engine[Study and learning engine]
  LocalDB[(Local SQLite)]
  Outbox[Sync engine and outbox]
  API[HTTPS account API]
  ServerDB[(Production database)]
  AIS[AI service and provider boundary]
  CloudAI[Cloud AI provider]
  LocalAI[Planned local AI provider]
  Web[Website and download portal]
  Releases[GitHub Releases]
  Updater[Desktop updater]

  UI --> Engine
  Engine --> LocalDB
  Engine --> Outbox
  Outbox --> API
  API --> ServerDB
  Engine --> AIS
  AIS --> CloudAI
  AIS -.-> LocalAI
  Web --> Releases
  Releases --> Updater
  Updater --> UI

  class UI,Engine,LocalDB,Outbox,API,ServerDB,AIS,CloudAI,Releases,Updater,Web live
  class LocalAI planned
```

The important data rules are:

- The PC is the working copy. Sync is continuity across devices, not a requirement for opening the app.
- Each account has its own local database. One account cannot read another account's rows.
- Vocabulary keeps a stable UUID. Spelling can change without orphaning progress or attempts.
- Progress events are idempotent. Repeating the same accepted event does not create a second learning record.
- A revision mismatch becomes an explicit conflict. The app does not silently pick a winner.

More detail is in the [project overview](docs/PROJECT_OVERVIEW.md) and in [architecture.md](.ai/architecture.md).

## Technology stack

| Area | Released or in active use | Development stage |
|---|---|---|
| Desktop and UI | Python, Tkinter, ttk, CustomTkinter | |
| Backend | Python account service, HTTPS | |
| Database | SQLite on the desktop and on the server | |
| AI integration | Provider boundary, cloud model through the account server | |
| Local AI | | Private runtime and C-APP-AI-001. Not wired into the release. |
| Web | Private Astro site at langstudyguard.com | |
| Infrastructure | Hetzner, Caddy, systemd services, scheduled backups | Google Drive off-box backup is designed and not operational. |
| Testing | pytest. The v1.5.0 checkpoint is recorded below. | |
| Packaging | PyInstaller, GitHub Releases, in-app updater | The Windows executable is unsigned. |

## Engineering and development workflow

LangStudyGuard is built by the product owner with supervised AI assistance. Agents do not merge, deploy, or change production on their own.

| Role | Responsibility |
|---|---|
| Product owner | Sets the product vision, requirements, priorities, and approvals. |
| ChatGPT | Architecture, planning, and implementation review. |
| Cursor | Application implementation and operations that the owner has authorized for that task. |
| Antigravity | The separate website and local-AI workstreams. |
| Codex | Selective independent testing and review, not a gate on every change. |

The lifecycle is: requirements, architecture, a scoped implementation, tests, an evidence-based review, acceptance, merge, release or deployment, then a documentation handoff.

Day-to-day control uses review branches, Architecture Decision Records, engineering invariants, regression tests, and a written project memory so a later session can continue without guessing. Production changes, including sync activation and deployment, require an explicit authorization. App, website, and local-AI repositories stay separate.

Public workflow notes: [AI agent workflow](.ai/agent_playbook/AI_AGENT_WORKFLOW.md), [invariants](.ai/invariants.md), [decisions](.ai/decisions/), and the [ecosystem registry](.ai/ecosystem/REPO_REGISTRY.md).

## Reliability and engineering achievements

These are recorded outcomes of release work. They are not a live dashboard.

- Windows v1.8.0 is published: [LangStudyGuard v1.8.0](https://github.com/nguyenthaibinh19/EnglishApp/releases/tag/v1.8.0). Its production EXE passed an upgrade from v1.7.0 with data preserved, a rollback, a clean installation, live sign-in and sync, the fox, the optional screen lock and emergency exit on Windows 11. See the [release record](.ai/plans/DESKTOP-v1.8.0-RELEASE.md).
- Windows v1.7.0 was published: [LangStudyGuard v1.7.0](https://github.com/nguyenthaibinh19/EnglishApp/releases/tag/v1.7.0). Its production EXE passed a clean installation, an upgrade from v1.6.1 with data preserved, a rollback, live sign-in and sync, screen lock and emergency exit on Windows 11. See the [release record](.ai/plans/DESKTOP-v1.7.0-RELEASE.md).
- Windows v1.5.0 was published: [v1.5.0 — Account Cloud Sync Update](https://github.com/nguyenthaibinh19/EnglishApp/releases/tag/v1.5.0).
- An installed v1.4.0 application updated itself to v1.5.0 through the existing updater.
- The sync design supports offline queues and explicit conflicts.
- The server has a scheduled sync-backup timer, and a manual restore check of a backup was verified.
- At the v1.5.0 release checkpoint the suite was **978 passed, 24 skipped, 0 failed**.

Google Drive off-box backup is not operational. This page does not report private learner activity.

## Getting started

### Install the release

1. Open the [v1.8.0 release](https://github.com/nguyenthaibinh19/EnglishApp/releases/tag/v1.8.0).
2. Download `langstudyguard.zip` from that release.
3. Extract it and start `langstudyguard.exe`.

The executable is unsigned. Windows may say the publisher is unknown. Download the zip only from this repository's GitHub Releases or with the download button on langstudyguard.com, which gives the same GitHub file. This project does not ask you to disable Windows security checks.

On first launch the app copies itself under `%LOCALAPPDATA%\langstudyguard\` and can add a Startup entry. It also adds itself to the Start Menu and asks whether to add a desktop icon. A later release is offered inside the app. Accepting it replaces the installed program and leaves the local study data in place. Starting a downloaded file does not replace an installed copy.

When you update from v1.6.1, a "Failed to load Python DLL" message may appear once. Close it and open the app again.

Create a free account at [langstudyguard.com](https://langstudyguard.com) and use it to sign in. The first run also asks whether the app may lock the screen. A learner who wants the lock chooses or generates an emergency code on that PC; without the lock no code is needed. Screen lock remains off until that code is confirmed. The code stays on the device.

### Develop from source

Python 3.13 is the interpreter used for the Windows builds. From a clone:

```text
py -3 -m pip install -r requirements.txt
copy .env.example .env
py -3 main.py
py -3 -m pytest
```

`.env` is local and ignored by git. Do not commit it. For development, point `ACCOUNT_SERVER_URL` at a local server. Do not point `LG_DATA_DIR` at the production `%APPDATA%\langstudyguard` folder, and do not reuse a production session token. `LOCK_SCREEN=0` in `.env` keeps the window from taking over the desktop while you work. The installed release no longer uses a shared emergency password from `.env`.

There is no GitHub Actions release pipeline in this repository. Packaging notes are in [How to release](.ai/procedures/HOW_TO_RELEASE.md).

## Roadmap and limitations

Current development, not released behavior:

- Independent writing, wider sentence practice, and a grammar companion.
- Multilingual text-to-speech beyond whatever Windows voices are already installed.
- Local AI integration through `LocalAIProvider`.
- Off-box backups and further production hardening.

The account and sync service is a free public beta. Memory use can grow while the app stays open for a long time. Listening depends on the voices installed in Windows. The desktop executable is unsigned. The website and the local AI runtime are separate and are not part of the download.

## Further reading

The engineering map, including which older notes are historical, is in the [project overview](docs/PROJECT_OVERVIEW.md). This repository does not currently include a top-level license file.
