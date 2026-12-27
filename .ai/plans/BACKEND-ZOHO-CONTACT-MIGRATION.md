# Backend contact addresses: from a personal mailbox to LangStudyGuard mailboxes

> Status 2026-12-27: **Tech Lead accepted and MERGED (PR [#74](https://github.com/nguyenthaibinh19/EnglishApp/pull/74) at `07c987dfac37`). NOT DEPLOYED.** The production backend still gives the Owner's earlier personal address. Sections 3 and 4 prepare a deployment; they do not authorize one. Every production command is Owner-only.

## 1. Who uses which address

| Address | Provider | Used for |
|---|---|---|
| `support@langstudyguard.com` | Zoho Mail | `Reply-To` of the verification and password-reset emails |
| `privacy@langstudyguard.com` | Zoho Mail | `contact` in the answer of `POST /api/account/data-request` (copy of the data, deletion); privacy contact in the documents |
| `contact@langstudyguard.com` | Zoho Mail | General questions. The backend does not send this address |
| `noreply@notify.langstudyguard.com` | Resend | Sender of both code emails. Unchanged |
| Kept in root-only files on the server | Brevo, Telegram | Operational health alerts. Unchanged |

Owner-confirmed on 2026-12-26: MX, SPF, DKIM, DMARC and MFA are set up, the three Zoho addresses receive outside mail, and Resend password-reset emails still arrive. No agent checked this.

**Brevo's role, from the source:** `language-guard-health-report.timer` runs every day at 09:00 Europe/Amsterdam. The collector passes the result to the notifier, which sends it by Telegram and by Brevo. State-change alerts, checked every 30 minutes, take the same route. Brevo sends nothing to users. Sender and recipient are read from `/etc/language-guard/brevo.sender` and `brevo.recipient`, never from the application's `.env`, so this change cannot reach them. That it works this way on the live server is **UNVERIFIED** here.

## 2. What changes

| Part | Change |
|---|---|
| `app/email_sender.py` | `DEFAULT_EMAIL_REPLY_TO` is `support@`. `EMAIL_REPLY_TO` still overrides it; an empty value means the default |
| `app/account_server.py` | `_PUBLIC_CONTACT_EMAIL` is `privacy@`. It has no override |
| `deploy/hetzner/server.env.example` | Example value |
| `tests/test_public_contact_addresses.py` | Both emails through the real routes, override, both request types, unchanged answer fields, Brevo |

Not touched: code generation, expiry, rate limits, sign-in, database schema, sending domain, providers, the deploy script, desktop screens. The desktop app on `main` shows no contact address, so no desktop release is needed.

**Website:** the answer keeps the same fields. The live website already uses the three new addresses (its PRs 18 and 19, deployed 2026-12-26). On the public privacy, terms, account and login pages no earlier address was found, and the account page no longer uses `contact` from the answer (checked 2026-12-26). So the website shows the right address before this backend change is deployed. It showed the earlier address until that day.

**Microsoft Store drafts:** `REPORT_ADDRESS` in `app/ai_notice.py` (PR #69) is still the earlier address. Change it in that PR before a Store build.

## 3. Deployment plan (not executed)

**Facts to start from**

- The deployed backend is `0dc048a8448ce2c6fa1bf2461ddea11dab4304a5` (PR #55, Owner-confirmed, recorded in PR #71).
- Deploy the approved merge commit on `main` with `--public-beta`. Of the 15 files, three differ from production: `account_server.py`, `email_sender.py` and **`config.py`**. The last one carries the desktop changes of v1.7.0 and v1.8.0 and comes along because the script copies the whole set.
- **The code alone may not change `Reply-To`.** If `EMAIL_REPLY_TO` is set on the server, it wins. An earlier runbook lists it among the existing settings, so expect it. The deploy script keeps `.env` as it is.
- The privacy address has no setting. Only the code changes it.
- One restart of `language-guard.service` is needed. The script does it. Caddy, timers, the health collector and the notifier are not touched.

**Before**

1. Owner go-ahead for the deployment **and** for the `.env` line. Tech Lead review of the merged commit.
2. `support@` and `privacy@` are read regularly. Keep reading the earlier mailbox: emails already sent, and code emails until this is deployed, still point to it.
3. Set the pins of [MONITORING_AND_PRIVACY_DEPLOY_RUNBOOK.md](../procedures/MONITORING_AND_PRIVACY_DEPLOY_RUNBOOK.md) Section 0 with these values, then use its blocks 2A to 2C. Its clean-up preview (2A) and "all six 503" check (2C) do not apply: registration is open, and `PUBLIC_REGISTRATION_ENABLED` must stay `1`.

```bash
OLD=0dc048a8448ce2c6fa1bf2461ddea11dab4304a5
PRODUCT=<APPROVED_MERGE_SHA>
TARGET=<FINAL_CANONICAL_MAIN_SHA>
W=/var/backups/language-guard-admin/contact-addresses
```

**A. Read only: is the reply address overridden?** Prints the matching lines only.

```bash
sudo grep -nE '^(export )?(EMAIL_REPLY_TO|EMAIL_PROVIDER|EMAIL_FROM)=' "$APP/.env"
sudo grep -rnE 'EMAIL_REPLY_TO|EnvironmentFile' /etc/systemd/system/language-guard.service /etc/systemd/system/language-guard.service.d 2>/dev/null
```

| Result | Do |
|---|---|
| No `EMAIL_REPLY_TO` | Nothing. The new default applies |
| One line in `.env` | Step B |
| Set in the unit or a drop-in | STOP. The unit wins over `.env`; ask the Tech Lead |

**B. Only if `.env` overrides it**, directly before the deployment, so that one restart is enough:

```bash
sudo install -o root -g root -m 0600 "$APP/.env" "$W/env.before"      # secrets: stays root-only
sudo -u guard sed -i 's/^\(export \)\?EMAIL_REPLY_TO=.*/EMAIL_REPLY_TO=support@langstudyguard.com/' "$APP/.env"
sudo diff "$W/env.before" "$APP/.env" | grep -c '^>'                   # 1
sudo stat -c '%U:%G %a' "$APP/.env"                                    # guard:guard 600
```

Then take the baseline checksums of block 2A again, because `.env` changed.

**C. Deploy:** `quiet_window`, then block 2B (`--public-beta`, without `--set-model`). Expect `POST_DEPLOY_OK: mode=public-beta skip_caddy=1` and 15 `REPLACED` lines. Write down the backup path.

**D. Verify, without sending an email**

```bash
cd "$APP" && sudo -u guard "$PY" -B -c 'import os, config, email_sender, account_server
print("reply-to", os.getenv("EMAIL_REPLY_TO") or email_sender.DEFAULT_EMAIL_REPLY_TO)
print("privacy", account_server._PUBLIC_CONTACT_EMAIL)'
curl -s -o /dev/null -w '%{http_code}\n' https://langstudyguard.com/api/health                                        # 200
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://langstudyguard.com/api/register -H 'Content-Type: application/json' -d '{}'    # 400, registration still open
```

Also: 15 of 15 files equal `$TARGET`, `.env`, Caddyfile, marker and identity ledger unchanged since the baseline, accounts unchanged, `language-guard-cleanup.timer` still enabled, no `account creation blocked` line in `sudo journalctl --namespace=language-guard -u language-guard.service`. Next morning the 09:00 report arrives once by Telegram and once by email.

**E. One real email, only with the Owner's approval:** request a password reset for the Owner's own account and read the header: `From` is `noreply@notify.langstudyguard.com`, `Reply-To` is `support@langstudyguard.com`, DKIM and SPF pass. Do not enter the code. Do not send a data request as a test: it stays in the database as a real one.

**F. Afterwards:** remove `$W/env.before` once the deployment is accepted (it contains secrets). The new `accounts-pre-migration.db` archive falls under the 30-day rule ([GDPR_OPERATIONS.md](../procedures/GDPR_OPERATIONS.md) Section 5). Record the deployment in the current-state documents.

**Smaller alternative:** if only `Reply-To` has to change quickly and `.env` overrides it, step B and one restart are enough. The privacy address then stays the earlier one.

## 4. Rollback

```bash
sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback "$BACKUP"      # path from step C; expect ROLLBACK_COMPLETE
```

- It puts the 15 files of `0dc048a8448c` back and restarts the service. Accounts, sync data, `.env` and Caddy stay. The clean-up command exists in that version, so its timer can stay on.
- The privacy address is then the earlier one again. **`EMAIL_REPLY_TO` in `.env` is not rolled back**, and may stay on `support@`: the old code honours it. To undo it too, change that line back and restart.
- Never restore `accounts-pre-migration.db` in a rollback.
- If mail to the new addresses fails while the backend is healthy, no code rollback is needed for `Reply-To`: set `EMAIL_REPLY_TO` to a mailbox that works and restart.

## 5. Evidence (synthetic data, no email sent, no production access)

Product commit `2d0afbf7682077bef111ef238b19d0d9de0bc3f3`, base `10ffbd8263a839d10c6270acaaca6dd1a7b7ce0b`. Linux container, Python 3.12.

- New file: 9 passed. With `test_web_account_registration.py`: 20 passed.
- Full suite, branch and `main` in the same environment: branch 2209 passed, 53 failed, 32 skipped, 8 errors; `main` 2200 passed, 53 failed, 32 skipped, 8 errors. The nine extra passes are the new file.
- One failure differed on each side. `test_locked_adaptive_safety.py::test_bridge_note_finished_exception_cleans_up_restores_parent_and_never_replays` is **flaky on both**: alone it failed 3 of 10 times on the branch and 3 of 10 on `main` (`missing_chars` missing on the card). The other, in `test_reading_lemmatization.py`, passed 10 of 10 on both.
- 13 of the failures are deploy tests that could not find `dotenv` in the container's system Python. With it installed, and temporary files outside `/tmp`, 11 of them pass and 2 still fail, the same 2 on `main`. Three more need WSL and were skipped. The deploy script itself is unchanged.
- **Rehearsal** with the real script in its synthetic mode, starting from the 22 server files of `0dc048a8448c`, registration open and the earlier address set in `.env`:

| Step | `Reply-To` | Privacy contact |
|---|---|---|
| Before | earlier | earlier |
| After the deployment, `.env` unchanged | **earlier** | `privacy@` |
| `.env` line changed, or removed | `support@` | `privacy@` |
| After the rollback, earlier `.env` | earlier | earlier |

15 of 15 files matched after each direction, `.env` and Caddyfile were unchanged by the script, accounts were kept, and the server ran with the new `config.py` without any desktop module.

**Not tested:** Windows, a packaged app, real systemd, Caddy, Resend, Brevo and Zoho, the live versions of Python and SQLite.

**Production, read only, 2026-12-26:** no agent has server access. The public health address answered `200`. `EMAIL_REPLY_TO` on the server, the live email provider, other live contact settings and the daily report are **UNVERIFIED**. The Tech Lead saw the earlier address in the `Reply-To` of a real production email; that fits both an override and the old default.

## 6. Open

- **D4 stays OPEN.** Moving the address does not settle it. The Zoho data processing agreement is waiting for a signature, and its scope has to be confirmed. Privacy requests contain personal data, and the website already publishes `privacy@`, so the agreement should be signed soon. The recommendation is to have it signed before this backend change is deployed.
- **D8 stays OPEN.** Nothing here is a statement that the service complies with the GDPR.
- The [register](PUBLIC-BETA-GDPR-REGISTER-AND-ASSESSMENTS.md) (row P10 and D4) names Zoho since 2026-12-27. When this change is deployed, update [deployment_state.md](../deployment_state.md) with the evidence.
