# Release / EXE build notes

Documentation only. This file does **not** authorize a build. Do not run these scripts unless a separately scoped Owner brief authorizes that exact build.

## Channels (ADR-025)

Verified against the current scripts on this branch. Do not infer output paths from older RC notes.

| Channel | Script | Output | Data root |
|---------|--------|--------|-----------|
| production | `build_exe.bat` | `dist/langstudyguard.exe` | `%APPDATA%\langstudyguard` |
| historical production RC | `build_production_rc.bat` | `dist-rc/langstudyguard-rc.exe` | historical isolated `LG_DATA_DIR` / older RC notes |
| Phase 20.3 production-shaped RC | `build_20d3_production_rc.bat` | `.local/20d3-release/dist/langstudyguard-rc.exe` | network-refused: exact `<base>/data`; connected: exact `<base>/data-connected` |
| staging | `build_staging_exe.bat` | `dist-staging/langstudyguard-staging.exe` | `%APPDATA%\langstudyguard-staging` |

`build_production_rc.bat` writes only `dist-rc\` and does not write `.local/20d3-release/`. It is **not** the current 20.3 / R4 RC build path.

## Phase 20.3 build script facts (read from source; not executed here)

`build_20d3_production_rc.bat` currently:

- Uses a **fixed** output root: `D:\EnglishApp\.local\20d3-release`
- Creates `%OUT%`, `%OUT%\dist`, `%OUT%\build-work`, and **`%OUT%\data`**
- Writes `%OUT%\build_manifest.json` and also copies that manifest onto the repository `build_manifest.json`
- Packages with PyInstaller `--noconfirm --distpath "%OUT%\dist"` and may **overwrite** existing RC EXE/ZIP artifacts under that fixed tree
- Does not write production `dist\langstudyguard.exe` or historical `dist-rc\`

Because the script can overwrite RC artifacts and creates `data` before any later authorized launch, **existing Owner-accepted RC artifacts must be protected and preserved first**. A future authorized build requires a **separately scoped build preflight**. This documentation task does not modify or execute the script.

Distinguish revisions:

- Phase **20.3A** source is merged on canonical main and remains **unreleased**.
- Phase **20.3B R4** activation-safety implementation was merged with PR #46 (`7230ab0`). An R4 frozen rebuild has **NOT STARTED**.

Production RC must not overwrite an existing Owner `dist/langstudyguard.exe`. Do not publish a public GitHub Release until separate approval. Upgrade: replace installed EXE after Owner acceptance; rollback: restore `.bak` / previous ZIP. Genuine `langstudyguard.exe` install/update/AppData semantics stay unchanged when RC markers are absent.

Each build writes `build_manifest.json` (`channel`, `version`, `commit_sha`) and embeds it in the EXE. `bundle_secrets.py` writes `bundled_secrets.json` with the account-server URL only. It does not copy `EMERGENCY_PASSWORD`, an API key, a session token, or the developer `.env`. Staging bundling never embeds a production `ACCOUNT_SERVER_URL` from `.env`; it forces `http://127.0.0.1:8765`.

A **production** build needs an `.env` with `ACCOUNT_SERVER_URL=https://langstudyguard.com`, written exactly like that, and Git on `PATH` for the commit ID. Otherwise it stops. The production `.spec` files repeat the check. The scripts rename an earlier EXE and ZIP to `*.previous.*`; only one earlier build is kept, so copy accepted artifacts elsewhere first.

## Rules

- Do not overwrite a Product Owner–prepared production EXE with a staging build.
- Staging EXE must not auto-install over `%LOCALAPPDATA%\langstudyguard\`.
- Unknown/mismatched identity fails closed for network writes.
- Production Cloud Sync remains separately gated (`STUDY_SYNC_ENABLED`).
- Do not treat historical `dist-rc/` rebuild notes as the R4 procedure.

See [RC_SMOKE_PRODUCT_OWNER.md](RC_SMOKE_PRODUCT_OWNER.md) and [STAGING_EXE_PRODUCT_OWNER_GUIDE.md](STAGING_EXE_PRODUCT_OWNER_GUIDE.md).
