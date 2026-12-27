# How to release (current repository reality)

Documented from existing files only. **No CI/CD pipeline is defined in this repo.**

## Build (developer machine)

```text
build_exe.bat
```

This installs/uses PyInstaller with `DutchGuard.spec` and produces:

```text
dist\langstudyguard.exe
dist\langstudyguard.zip
```

The build stops unless `.env` has `ACCOUNT_SERVER_URL=https://langstudyguard.com` ([details](RELEASE_BUILD.md)). Publish the files that were validated and do not build again after the merge.

Prefer distributing the **zip** (fewer browser/SmartScreen rough edges than a bare `.exe`).

## Publish

1. Create a GitHub Release on the configured update repo (`UPDATE_REPO` in config).
2. Attach **`langstudyguard.zip`** (and optionally the exe).
3. Tag/version must be understandable by the in-app updater (`app/updater.py` reads GitHub Releases latest).

There is no automated GitHub Actions release workflow in-tree as of this writing.

## Server / account

- **A desktop release does not deploy the backend, and a backend deployment does not release the app.** Record each in [deployment_state.md](../deployment_state.md).
- Account server runs separately (Hetzner); production OpenAI key lives in server `.env`, not in the desktop build.
- Manual VPS deploy/restart steps are **operator knowledge** — not automated in this repository. Do not invent a deploy script here if none exists.

## Known debt (current)

- **Unsigned** Windows binary → SmartScreen / “unknown publisher” warnings
- Zip-based distribution
- Manual release upload
- Manual VPS operations for the account server

## Before a release that changes the look

- The `.spec` files bundle `data/assets` (fonts, fox, icon) and the two OFL font licences. Check on Windows that the built app shows the bundled fonts.
- RC and test builds keep screen lock and auto-update off, so try both separately before publishing.

## After release

- Smoke a downloaded zip on a clean Windows machine when possible.
- Confirm auto-update prompt still finds the new tag/asset.
- Do **not** ship `.ai/` as required runtime data.
