# Production RC — Product Owner smoke notes

This file separates the **current R4 procedure** from **historical RC-generation instructions**. Historical sections are preserved as evidence. They are **not** current executable procedures.

Actual frozen R4 build, launch, authentication, and Sync remain **NOT STARTED**. Explicit Owner authorization is required before any of those operations.

Distinguish revisions:

- Phase **20.3A** production-shaped RC source is **merged** on canonical main and remains **unreleased**.
- Phase **20.3B R4** activation-safety implementation is **unmerged** on PR #46. Independent preflight acceptance is not launch permission.

## Current R4 procedure (PR #46, merged at `7230ab0`; not authorized to execute)

Use this section only after a separately scoped Owner brief. Do not follow the historical `dist-rc` / generic `LG_DATA_DIR` checklist below for R4.

### Independent frozen anchor and confirmation

- Authorized base basename: `20d3-release`
- Independent frozen EXE anchor: `<base>/dist/langstudyguard-rc.exe`
- Launcher confirmation: `LG_AUTHORIZED_RC_ROOT` must match that validated base
- `LG_TEST_RC_ANCHOR` is a non-frozen test seam and must not be used for frozen launches
- Conflicting activation markers fail closed

### Exact mode-specific data roots

| Mode | Data root | Network |
|------|-----------|---------|
| Network-refused 20d3 trial | exact `<base>/data` | `LG_20D3_NETWORK_REFUSED=1`; guest-trial boundary; **not** live connected smoke |
| Production-connected RC | exact `<base>/data-connected` | network-refused marker cleared; **not** a generic fallback from `data` |
| Genuine production | exact `%APPDATA%\langstudyguard` | only when genuine production is authorized; not an RC root |

There is no generic connected-RC fallback to a convenience AppData folder or to historical `%APPDATA%\langstudyguard-rc`.

### Current authorized launcher references

On this R4 branch:

- Network-refused: `tools/launch_20d3_network_refused_rc.bat`
- Production-connected example: `tools/launch_20d3_production_connected_rc.bat.example` (copy to a private local name; do not commit tokens)

Both launchers:

- Require the independent EXE layout before launch
- Set `LG_AUTHORIZED_RC_ROOT`, exact `LG_DATA_DIR`, and `LG_RC_SMOKE=1`
- **Do not create** learner-data directories; the application creates a data root only after activation authorization
- Do not install, register Startup, or activate ScreenGuard lock

Network-refused launch also sets `LG_20D3_NETWORK_REFUSED=1` and must not be described as successful live production-connected smoke.

### Connected login and Sync

Production-connected RC is **not** a guest trial. A successful connected login **may automatically start account sync**. Future connected smoke therefore requires:

- explicit Owner authorization for build, launch, authentication, and Sync
- a **dedicated test account**, never a real learner account
- the exact `<base>/data-connected` root
- confirmation that production AppData, installed EXE, and Startup remain untouched

Network-refused trial clears stored account tokens at the guest-trial boundary and must not start account sync.

### Current R4 Owner gates

Do **not** execute any of the following from this document:

- `build_20d3_production_rc.bat` (fixed output root; creates `data`; may overwrite RC artifacts — see [RELEASE_BUILD.md](RELEASE_BUILD.md))
- either 20d3 launcher
- real authentication, Sync, or AI calls
- production-connected smoke
- replacement of Owner-accepted RC binaries

Before any future authorized 20d3 build, preserve existing Owner-accepted RC artifacts and complete a separately scoped build preflight.

## Historical RC-generation instructions (not applicable to R4)

The remainder of this file records earlier RC generations. `dist-rc\langstudyguard-rc.exe`, generic isolated `LG_DATA_DIR`, and the v1.5.0 guarded launcher are **historical**. They are not the current R4 procedure.

Explicit **RC smoke mode** is independent of the production build channel:

- Uses the production HTTPS account/AI backend (login tests work).
- Requires an explicit isolated data root in `LG_DATA_DIR`. It does not use `%APPDATA%\langstudyguard-rc`.
- Never auto-installs, never registers Startup `--lock`, never runs the production auto-updater.
- Window title / banner: **PRODUCTION BACKEND · RC TEST DATA** (not a fully activated production release).

Genuine `langstudyguard.exe` install / update / AppData behavior is unchanged when RC markers are absent.

### Historical RC markers (any one)

1. EXE basename starts with `langstudyguard-rc` (default historical output of `build_production_rc.bat` into `dist-rc\`)
2. CLI flag `--rc-smoke`
3. Environment `LG_RC_SMOKE=1`

Detection: `app_environment.is_release_candidate_smoke()` — resolved **before** settings and data paths initialize.

### Historical data isolation

RC smoke validates `LG_DATA_DIR` before settings are loaded and before Sync Engine starts. A missing or invalid root stops the process. It does not open a stored session, a database, or network synchronization.

Refused for ordinary historical RC smoke, including a path that overlaps or redirects to them:

- `%APPDATA%\langstudyguard-rc`
- `%APPDATA%\langstudyguard`
- `%LOCALAPPDATA%\langstudyguard`
- `%LOCALAPPDATA%\LanguageGuard-Recovery`

A genuine `langstudyguard.exe` without RC markers still uses its production AppData directory and does not require `LG_DATA_DIR`.

The already-built v1.5.0 candidate does not contain this check. Start that binary only through `D:\EnglishApp\.local\labs\18d1\launch_rc_smoke.py`. The launcher applies the same refusals and also requires the data root to be a directory under `D:\EnglishApp\.local\data`. It refuses the 18D.1 incident root `.local\data\18d1-v1.5.0-rc`.

| Path | Production | Historical RC smoke |
|------|------------|---------------------|
| Data root | `%APPDATA%\langstudyguard` | Explicit `LG_DATA_DIR` only |
| Default RC AppData | Not used | **Refused** |
| Settings marker | `production` (or legacy unmarked) | `production-rc` only |
| Adopt production tokens | Yes (genuine prod only) | **Never** |
| Auto-import / migrate prod data | N/A | **Never** |
| `LG_DATA_DIR` → production AppData, install, or recovery | Allowed for prod EXE when it is that EXE's own root | **Refused** |

### Historical first-run behavior

| Machine state | Running | What happens |
|---------------|---------|--------------|
| Any PC | RC smoke without an approved `LG_DATA_DIR` | Stops before settings, databases, install, or sync. |
| PC with Language Guard installed | RC smoke with an approved isolated root | Uses only that root. Does **not** read, copy, or overwrite production settings, Guest data, account SQLite, the protected RC account, installed EXE, Startup, or updater state. |
| Clean PC | genuine `langstudyguard.exe` | Copies into the production install directory and does not create Startup `--lock` until the local emergency code is acknowledged. An existing shortcut is left unchanged. `--lock` does not engage until that acknowledgement. |

### Historical safe Owner smoke checklist (second PC) — not R4

1. Copy only `dist-rc\langstudyguard-rc.exe` (or ZIP) — do **not** replace any installed production EXE.
2. Start it with an explicit isolated `LG_DATA_DIR` that is not a protected directory above. For the already-built v1.5.0 candidate, use the guarded launcher and do not double-click the EXE.
3. No Python, Conda, or localhost backend required — account/login APIs use the production HTTPS backend from the production channel manifest.
4. Confirm chrome shows **PRODUCTION BACKEND · RC TEST DATA**.
5. Confirm data is only under the approved `LG_DATA_DIR`. Production `%APPDATA%\langstudyguard` and `%APPDATA%\langstudyguard-rc` stay unchanged.
6. Confirm Cloud Sync stays **OFF** / not “Synced” unless a separate decision authorizes it.
7. Confirm no production updater prompt and no new Startup `langstudyguard.lnk`.
8. Log in / switch / log out — session is stored only in the approved RC settings file.

### Historical boundaries

- Do not enable production Cloud Sync.
- Do not publish a public GitHub Release from this RC.
- Historical rebuilds used `dist-rc/` and never overwrote Owner `dist\langstudyguard.exe` / ZIP / `.bak`.
- These historical steps are **not applicable to R4**.
