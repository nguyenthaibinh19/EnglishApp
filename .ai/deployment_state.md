# Deployment state (canonical)

> HOT. The only place that states what runs where. Other documents link here and do not repeat it. Last reconciled 2026-12-27 against `main` at `8bd3b28be4e9`. **Nothing was deployed or released since 2026-12-26.**
> **No agent has production access.** "Owner-confirmed" means evidence from the Owner's own production sessions, passed on by the Owner and the Tech Lead. It was not checked independently.

## 1. Current state

| Item | State | Date | Provenance |
|---|---|---|---|
| Repository `main` | `8bd3b28be4e9cd84b9ef3598c1bc182d4acc269b` when this record was made (PR #71 to #82 merged). It holds desktop changes that are **not released** and the backend change of PR #74 that is **not deployed**. The v1.8.1 candidate (PR #83) is not in it | 2026-12-27 | Git |
| Public desktop release | **v1.8.0**, stable, tag and merge `683d5efbe92245bd2b7283f83d6cf597b4e023e9`. [Release](https://github.com/nguyenthaibinh19/EnglishApp/releases/tag/v1.8.0), [record](plans/DESKTOP-v1.8.0-RELEASE.md) | 2026-12-24 | GitHub |
| **Deployed backend source** | **`0dc048a8448ce2c6fa1bf2461ddea11dab4304a5`** (PR [#55](https://github.com/nguyenthaibinh19/EnglishApp/pull/55), approved HEAD `086382415b577407b442703d4dc30e126975907b`). Deployment `20261222-210514-GGwjP4` | 2026-12-22 | Owner-confirmed |
| **Deployed monitoring source** | PR [#54](https://github.com/nguyenthaibinh19/EnglishApp/pull/54), approved HEAD `cc4270922b3503f1f786d977193097c811693aaa`, merge `b0eb3f22dbd7b24547eae373f0eba0299d20769f`. `HEALTH_SYNC_EXPECTED=on` in both health units | 2026-12-22 | Owner-confirmed |
| Automatic clean-up | `language-guard-cleanup.timer`, daily 02:30 UTC, `Persistent=true`, runs as `guard`, enabled and active | First scheduled run 2026-12-23 | Owner-confirmed |
| Account-service log | Own journal namespace `language-guard`, `MaxRetentionSec=14day`, `MaxFileSec=1day` | Date not in the evidence | Owner-confirmed |
| Public registration | **OPEN.** `PUBLIC_REGISTRATION_ENABLED=1`, Caddy signup gate removed | 2026-12-23 | Owner-confirmed |
| Cloud Sync | **ON.** The monitor reported `sync_flag` `on-expected` and `sync_verify` `VERIFIED` | 2026-12-22 | Owner-confirmed |
| Website | `langstudyguard-web` production `f73475fd392d4712e61d2f00cd13fc0c67f7eebc`. Deployment `20261226-201739-f73475fd392d`. Its `main` is `0cfbe7d4e08f040212bf870cc9cd0bfa9454f309`; the last merge there (its PR #20) is documentation only, so the difference is expected | 2026-12-26 | Confirmed by the Owner and the Tech Lead, including a check of the public site |
| Public contact addresses | **Website:** `support@`, `privacy@` and `contact@langstudyguard.com` (Zoho Mail). **Backend: not changed yet.** The deployed backend still has the earlier personal address as the default reply address of code emails and in the answer to a data request; the website ignores that answer value. The change is PR [#74](https://github.com/nguyenthaibinh19/EnglishApp/pull/74), **merged on 2026-12-27, not deployed** | 2026-12-26 | Website: as above. Backend: source of the deployed commit; the live `EMAIL_REPLY_TO` setting is not recorded |

The website offers the ZIP as a direct download; the file itself is still hosted on GitHub. Its changelog redirect points to [releases/latest](https://github.com/nguyenthaibinh19/EnglishApp/releases/latest). Registration stayed open during the static deployment of 2026-12-24.

## 2. Separate states

| Word | Means | Does **not** mean |
|---|---|---|
| IMPLEMENTED | The change exists on a branch | Tested or accepted |
| TESTED | Named tests ran, with the platform stated | Tested on Windows or as a packaged EXE, unless it says so |
| REVIEWED | The Tech Lead gave a result for a named commit | Merged. A later commit needs its own review |
| MERGED | In `main` | Deployed or released |
| DEPLOYED | Runs on the server | Released to desktop users |
| RELEASED | A public desktop version contains it | That everybody has updated |
| PRODUCTION VERIFIED | The live result was checked, with date and by whom | Legally assessed |

A merged commit, a published desktop release and a deployed backend are **different facts**. None proves another.

- Desktop v1.7.0 and v1.8.0 did not deploy a backend. The deployed backend is older than `main`, and that is expected.
- `app/config.py` belongs to the 15-file backend set **and** to the desktop app, and it changed after `0dc048a8448c`. So "backend files on `main`" and "deployed backend" are not identical today. Since PR #74, `account_server.py`, `email_sender.py` and `deploy/hetzner/server.env.example` differ too. The other 12 backend files are unchanged (checked with Git, 2026-12-27). Deploying needs the Owner.
- **PR #54 and PR #55 are deployed. Do not recommend deploying them again.** `7994dc59f467` is history.
- A backend deployment does not install timers, log settings or the health collector. Each has its own step.
- Only an Owner-confirmed production session, or direct evidence from the server, changes Section 1. Add a line to Section 3 at the same time.

## 3. Deployment log

| Date | What | Evidence markers (Owner-confirmed) |
|---|---|---|
| 2026-12-26 | Website, its PR #18 and PR #19: merged, deployed and publicly verified. Production is now `f73475fd392d`, deployment `20261226-201739-f73475fd392d` | No marker given. Confirmed by the Owner and the Tech Lead |
| 2026-12-24 (superseded) | Website for v1.8.0, `b07f5c2f00cb85cfbdd4de6d6a78b64b7fda0451` (its PR #12), deployment `20261224-162105-b07f5c2f00cb` | `WEBSITE_V180_DEPLOY_OK` |
| 2026-12-23 | Free Public Beta opened | `PUBLIC_REGISTRATION_ENABLED=1`, `CADDY_SIGNUP_GATE_REMOVED`, `FREE_PUBLIC_BETA_LIVE` |
| 2026-12-23 | First scheduled clean-up: exit 0, `complete=true`, `errors={}`, 0 eligible rows | `AUTOMATIC_CLEANUP_ENABLED_OK` |
| After the PR #55 deployment, exact time not in the evidence | First clean-up on production: 29 rows removed (1 password reset, 1 pending registration, 11 sessions, 16 authentication limits), 0 eligible left, accounts unchanged | `FIRST_PRODUCTION_CLEANUP_OK` |
| After the PR #55 deployment, exact time not in the evidence | Log namespace and retention for the account service; local and public health verified afterwards. Caddy inspected: no runtime access log and no custom logger configured | `BACKEND_LOG_RETENTION_CONFIGURED_OK`, `CADDY_RUNTIME_INSPECTION_OK` |
| 2026-12-22 | Backend PR #55, `0dc048a8448c` | `PR55_DEPLOY_OK`, `PR55_CODE_PARITY_OK`, `PR55_POST_DEPLOY_VERIFIED_OK`, `LOG_PRIVACY_OK`, `ACCOUNTS_UNCHANGED` |
| 2026-12-22 | Monitoring PR #54. The scheduled check gave `accounts_integrity`, `sync_flag`, `sync_verify` and public health `VERIFIED`. Telegram and email accepted by the providers | `PR54_LIVE_VERIFIED_OK` |
| 2026-12-22 (superseded) | Backend PR #51, `7994dc59f4670c6636bc13382e2fa5bbfdfa3365`, dark | [current_state.md](current_state.md), historical checkpoints |
| Until 2026-12-22 (superseded) | Backend PR #50, `1bab9a279188065e33fb214b66cf3f9296d47e64` | Same |

## 4. Not covered by this evidence

**Erasure and old data**
- No production erasure after the deployment is recorded.
- Secure deletion works from the moment it is on. Older traces in the database files are not shown to be gone, and no compaction (`VACUUM`) was done.
- Existing backups and archives were not erased. They still go by rotation or by hand.

**Logs.** The 14 days cover only the account service's own namespace. They do **not** cover earlier journal entries, other system logs, Caddy's operational or error logs, provider logs, backups or archives.

**Monitoring**
- Provider acceptance is not proof that every later message arrives. That the email volume problem is solved for good needs longer observation.
- The earlier false backup alarm stays recorded in [HEALTH_MONITORING.md](procedures/HEALTH_MONITORING.md). The evidence does not state its production cause.
- The evidence does not mention `STUDY_SYNC_RPO_HOURS`. Until it is set, a stopped sync backup is not detected by age.
- The public health result is from before the website became public. What `HEALTH_PUBLIC_URL` checks now is not recorded.

**Beta and website**
- The evidence does not mention registration with real email delivery, the private smoke of the old plan, or the text of the live Privacy Notice.
- The website repository was not opened for this record, and no agent of this repository checked the public site.
- The website still needs a MyMemory policy update before the next desktop release. That work belongs to the Web Agent.

**Archive.** The PR #55 deployment also leaves a pre-upgrade archive. With verification on 2026-12-22, manual removal is due **2027-01-21**, like the PR #51 archive ([GDPR_OPERATIONS.md](procedures/GDPR_OPERATIONS.md) Section 5). The Owner confirms the date in the private log.

## 5. For the next operator

- The account service log is now read with `sudo journalctl --namespace=language-guard -u language-guard.service`. Without `--namespace` a check can come back empty and look like a pass. Older runbook blocks do not have it yet.
- Rolling the backend back to PR #51 removes the `cleanup` command. Stop and disable `language-guard-cleanup.timer` first, or it fails every night.
- The comments in `deploy/hetzner/language-guard-cleanup.*` still say "template, open decision". They describe the repository file, not production.
