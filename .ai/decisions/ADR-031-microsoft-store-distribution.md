# ADR-031 The Microsoft Store is a second way to get the same app

Status: **Proposed** (in review). The Owner and Tech Lead authorized the work on 2026-12-24. Not released and not submitted to Microsoft. For the Store app only, amends [ADR-023](ADR-023-windows-installation-safety.md), [ADR-025](ADR-025-environment-identity-and-isolation.md) and [ADR-029](ADR-029-optional-screen-lock.md).

## Context

The Store (ID `9P9BX7TR285F`) becomes the main way to get LangStudyGuard. The direct EXE stays for now. A trial with a real package on Windows Server 2022 and 2025 showed what a package changes.

## Decision

- **One codebase.** The same commit gives the direct EXE (`DutchGuard.spec`) and the Store package (`packaging/msix`). Study features are identical.
- **Two facts must agree** (`app/distribution.py`): what `build_manifest.json` says and what Windows says about the package that contains the EXE. Any disagreement stops the app before it reads or writes data. A manifest without `distribution` is a direct build, as every version up to v1.7.0 is. Other modules ask `distribution.is_store()`.
- **Data.** The Store app keeps everything under its own `LocalState\langstudyguard`. The process sets `APPDATA` to `LocalState` before it imports `config` or `single_instance`, so every existing rule about the production folder protects the Store folder unchanged. Windows removes this folder on uninstall.
- **Never `%APPDATA%\langstudyguard`.** Windows lets a package write real files into a folder there that already exists, so that path would mix both apps.
- **Windows installs and updates.** The Store app never copies itself, never uses the GitHub updater and never writes a Startup shortcut. A shortcut made by a package is real and would stay after an uninstall.
- **Identity values** come from Partner Center and are in `packaging/msix/identity.json`. `build_msix.py` refuses to build a Store package while one is empty. Test packages have another name, so they can never be confused with the Store app.
- **`runFullTrust` is the only capability.** The app is a normal desktop program.
- **Each consent is its own question.** The screen lock, starting with Windows and the fox are asked separately, with equal buttons, and each has its own setting. All three are off until the learner says yes.
- **Screen lock.** In the Store app only a saved yes locks (`config.screen_lock_on()`). An existing code alone does not.
- **Always a way out.** The emergency code works as before. The Store app also has "Leave without the code": one clear question, then the app closes and the session does not count as finished. No reason, wait or network is needed.
- **Start with Windows** is a `StartupTask` that is off after installation (`app/store_startup.py`). Windows shows it in its own Settings and has the last word: when the learner turned it off there, the app says so and cannot turn it on. A start by Windows counts as `--lock`, which only locks when the learner turned the lock on.
- **One of the two apps at a time.** The Store app holds the instance name of the direct app while it runs (`app/store_coexist.py`). It does not start while the direct app is open, and says so. A direct app that starts later finds its place taken and opens no study window.
- **Copying old data is optional and only copies.** At the first start the Store app offers to copy words, progress, practice records and four study choices from the direct app, from a fixed list. The files of the direct app are only read. The copy is checked by hash and appears by one rename, so a stopped copy leaves nothing behind.
- **Never copied:** sign-in, tokens, device id, unsent account changes, emergency code, and the choices for the lock, startup and the fox. Answer history that an account already received stays behind too, because sending it again would count it twice. The question says when the old app may still hold unsent changes.
- The `winrt` packages are only in the Store build (`requirements-store.txt`).

## Consequences

- The Store app starts without the data of the direct app. Copying it is optional, at the first start only.
- The Store refuses a package whose version is not higher than the last one, or whose fourth number is not 0. One version belongs to one commit.
- When the direct v1.7.0 finds its place taken by the Store app, its message speaks of another Windows session. That is wrong, but it changes no data.
- The package is not signed here. The Store signs it.
- `.github/workflows/store-package.yml` builds a test package, installs it on a throwaway machine, opens it, runs the Windows App Certification Kit and uninstalls it.
