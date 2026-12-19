# Release / EXE build notes

## Channels (ADR-025)

| Channel | Script | Output | AppData |
|---------|--------|--------|---------|
| production | `build_exe.bat` | `dist/langstudyguard.exe` | `%APPDATA%\langstudyguard` |
| production RC (20.3) | `build_production_rc.bat` | `.local/20d3-release/dist/langstudyguard-rc.exe` (do not overwrite production `dist/`) | exact `<20d3-release>/data` (network-refused) or `<20d3-release>/data-connected` (connected) |
| staging | `build_staging_exe.bat` | `dist-staging/langstudyguard-staging.exe` | `%APPDATA%\langstudyguard-staging` |

Production RC must not overwrite an existing Owner `dist/langstudyguard.exe`. Do not publish a public GitHub Release until separate approval. Upgrade: replace installed EXE after Owner acceptance; rollback: restore `.bak` / previous ZIP. Historical `%APPDATA%\langstudyguard-rc` and generic isolated `LG_DATA_DIR` RC notes apply to earlier RC generations; Phase 20.3 / 20.3B uses the exact roots above plus `LG_AUTHORIZED_RC_ROOT`. See [RC_SMOKE_PRODUCT_OWNER.md](RC_SMOKE_PRODUCT_OWNER.md). Genuine `langstudyguard.exe` install/update/AppData semantics stay unchanged when RC markers are absent. Actual frozen R4 rebuild and production-connected smoke remain **NOT STARTED**.

Each build writes `build_manifest.json` (`channel`, `version`, `commit_sha`) and embeds it in the EXE. `bundle_secrets.py` writes `bundled_secrets.json` with the account-server URL only. It does not copy `EMERGENCY_PASSWORD`, an API key, a session token, or the developer `.env`. Staging bundling never embeds a production `ACCOUNT_SERVER_URL` from `.env`; it forces `http://127.0.0.1:8765`.

## Rules

- Do not overwrite a Product Owner–prepared production EXE with a staging build.
- Staging EXE must not auto-install over `%LOCALAPPDATA%\langstudyguard\`.
- Unknown/mismatched identity fails closed for network writes.
- Production Cloud Sync remains separately gated (`STUDY_SYNC_ENABLED`).

See [STAGING_EXE_PRODUCT_OWNER_GUIDE.md](STAGING_EXE_PRODUCT_OWNER_GUIDE.md).
