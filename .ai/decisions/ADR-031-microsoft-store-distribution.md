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
- The `winrt` packages are only in the Store build (`requirements-store.txt`).

## Consequences

- The Store app starts without the data of the direct app. Copying it is a separate, optional step.
- The Store refuses a package whose version is not higher than the last one, or whose fourth number is not 0. One version belongs to one commit.
- The package is not signed here. The Store signs it.
- `.github/workflows/store-package.yml` builds a test package, installs it on a throwaway machine, opens it, runs the Windows App Certification Kit and uninstalls it.
