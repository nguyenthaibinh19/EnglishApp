# GDPR operations: retention, requests, breaches and archive removal

> Status: **Accepted by the Tech Lead and merged (PR [#53](https://github.com/nguyenthaibinh19/EnglishApp/pull/53), 2026-12-22).** The technical remedies were deployed on 2026-12-22 and 2026-12-23 (Owner-confirmed, [deployment_state.md](../deployment_state.md)); Section 1.3 lists what is still open. Documentation only. A documented step does not authorize running it: every production command is Owner-only.
> Register, legal assessments, transfer checklist and open decisions: [PUBLIC-BETA-GDPR-REGISTER-AND-ASSESSMENTS.md](../plans/PUBLIC-BETA-GDPR-REGISTER-AND-ASSESSMENTS.md).
> Exact erasure and restore commands: [PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md](PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md) Section 6. They are not repeated here.
> Never put request details, exports, names, addresses or incident evidence in Git, issues, pull requests or chat.

## 1. What is really kept, and for how long

Read from the source at `8f044268a8d4`. The password-reset, session, pending-registration, `auth_hits`, `ai_quota.db` and `secure_delete` behaviour was also reproduced on 2026-12-22 with synthetic data in a temporary folder. No agent inspected the live server; live values come from the Owner (Section 1.3 and [deployment_state.md](../deployment_state.md)).

### 1.1 Databases

"Validity" is when a record stops working. It is not when the row is deleted.

**Since 2026-12-23 a daily clean-up also runs on production** (02:30 UTC, Owner-confirmed). It removes the expired rows that the table marks "never" or "only when", with the values in Section 1.4. The table shows what the service does by itself, so it describes production again if that timer stops.

| Data | Validity | When the service itself deletes rows |
|---|---|---|
| `pending_registrations` (email, password hash, code hash) | 15 minutes | More than 24 hours after expiry (failed sends about 1 hour after creation), but **only when someone starts a registration with a new email**. While registration is closed, nothing removes them |
| `password_reset_codes` (email, code hash) | 15 minutes | Undelivered rows: at that user's next reset request, after 1 hour. **Used and expired rows: never**, except by erasure |
| `sessions` (token, user ID) | 30 days | At logout, password change or reset, deactivation or erasure. **Expired rows: never** otherwise |
| `auth_limits.db` `auth_hits` (hashed IP, email, username or user ID) | 15 minutes to 24 hours | Only when the **same** bucket is used again. **A bucket that is never used again stays**, for example an IP address seen once |
| `auth_limits.db` `email_daily_usage` (counts only) | 1 day | Older than 14 days, when the next email is sent |
| `ai_quota.db` request times | 60 seconds | At the next successful AI request on the same route |
| `ai_quota.db` daily counts | 1 day | Older than 14 days, at the next successful AI request |
| `lemmatize_quota.db` | 60 seconds / 1 day | Same rules, at the next successful `/api/lemmatize` request |
| `data_requests` | None | Only by erasure of the account |
| `users`, `study_sync.db` | Life of the account | Only by erasure. Words deleted by the user leave a deletion record and earlier versions in the change history |
| Erased-account identity records | None | Never. Reviewed every 12 months (assessment 3.2) |

So "14 days" and "24 hours" are clean-up rules that depend on later activity or on the daily timer, **not guaranteed maximum periods**. Do not publish them as maximums.

### 1.2 Backups, archives and logs

| Item | Behaviour |
|---|---|
| `accounts.db` snapshots (`/var/backups/language-guard`) | The **14 newest** scheduled snapshots. Not a guaranteed 14 days: if the timer stops, old ones stay |
| `study_sync.db` snapshots (`…/study-sync`) | Also the 14 newest. The timer was recorded as active on 2026-11-24, and the monitor verified a sync backup on 2026-12-22 |
| Pre-upgrade archives (`/var/backups/language-guard-admin/updates/<backup-id>/`) | `accounts-pre-migration.db` is a full copy of `accounts.db`. No automatic removal. Section 5 |
| Off-site backup | Not configured |
| App log (own journal namespace `language-guard`) | Peer address, method and route from fixed lists, status and error type. No query strings. Behind Caddy the logged address is the loopback proxy |
| Caddy log | Live inspection by the Owner: no runtime access log and no custom logger configured. Caddy's own operational and error log still goes to the system journal and can include visitor IP addresses. **No period is set for it** |
| Journal retention | Account service namespace: `MaxRetentionSec=14day`, `MaxFileSec=1day` (Owner-confirmed). **Not covered:** its entries from before the change, every other system log, Caddy, provider logs, backups and archives |

### 1.3 Gaps and proposed remedies

**Position on 2026-12-25 (Owner-confirmed):** remedies A, B and C are deployed. A deployed remedy closes the technical gap only. It does not settle the legal and retention questions, which stay with the [register](../plans/PUBLIC-BETA-GDPR-REGISTER-AND-ASSESSMENTS.md) Section 5.

**History:** on 2026-12-22 the Owner first deferred the remedies to a post-launch maintenance patch, then authorized them the same day. Public statements must always describe the real behaviour in Sections 1.1 and 1.2.

| Item | Covers | Technical part | Still open |
|---|---|---|---|
| **GDPR-RET-01** Clean-up of expired codes (OTP), sessions, rate-limit and quota rows | G1, G3, G4, G5 and the expired rows in G2; remedy A | **DEPLOYED.** First run removed 29 rows, 0 eligible left, accounts unchanged. Daily timer verified on 2026-12-23 | Legal review of the periods; carrying out D5 (private logs) and D6 (inactive accounts); `data_requests` rows; no alert is recorded for a clean-up that stops |
| **GDPR-ERASE-01** Explicit SQLite `secure_delete` | G7; remedy B | **DEPLOYED** with PR #55 | No production erasure after the deployment is recorded. Older traces are not shown to be gone; no `VACUUM` was run (E1). Existing backups were not erased. A manual erasure does not check for unexpected triggers |
| **GDPR-LOG-01** Operational log retention | G6; remedy C | **DEPLOYED.** Log privacy test passed, query strings excluded, 14 days for the account service, Caddy inspected | Older journal entries, other system logs, and a period for Caddy's operational and error log (L2) |

Storing session tokens only as hashes (rest of G2) is in none of these items and still needs its own decision.

**Live evidence from before the deployment (Owner-provided, 2026-12-22; not observed by an agent)**
- `SECURE_DELETE=1`. This lowers the present risk in G7. It is the server's default, not a guarantee by the application: repeat the check before each erasure and after any change to Python, SQLite or the operating system.
- Journal disk usage: **2.4 GB**. This confirms that logs accumulate. It does not show how old the oldest entry is or which personal data is in it.

The gaps as they were found on 2026-12-22, before the remedies were deployed. **The token storage in G2 is still open.**

| Gap | Finding |
|---|---|
| G1 | Used and expired password-reset rows, with the email address, are never removed |
| G2 | Expired session rows are never removed. Tokens are stored unhashed, so a stolen database or snapshot would contain usable tokens for sessions that are still valid |
| G3 | Rate-limit rows for buckets that are not used again are never removed |
| G4 | Old pending registrations, including password hashes, stay while registration is closed |
| G5 | Quota rows of a quiet service stay past 14 days |
| G6 | No time limit for the journal, and the live Caddy logging is unknown |
| G7 | Erased data can stay readable in free space of the database file, and be copied into new snapshots, if SQLite's `secure_delete` is off. The code does not set it. Reproduced: with it off, an erased email was still in the live file **and** the next snapshot although the erasure reported `complete`; with it on, it was gone. Ubuntu's own Python has it on by default |

- **Remedy A (backend, closes G1, G3, G4, G5 and the expired rows in G2).** One small function that deletes only rows that no longer have any effect: reset codes and pending registrations 24 hours after expiry, expired sessions, rate-limit rows older than 24 hours, quota rows older than 14 days. It must never touch `users`, `data_requests`, the identity records or `erasure_journal`, and must keep the rule against deleting unexpired `auth_limits` rows. Needs tests. How it is triggered is part of the approval.
- **Remedy B (backend, closes G7).** Set `PRAGMA secure_delete=ON` on every connection that deletes personal data, with a test. Storing only a hash of session tokens (rest of G2) is a larger change that affects active sessions; handle it separately.
- **Remedy C (server, closes G6).** Owner chooses a journal time limit, for example 30 days, after checking the live settings.

**Read-only checks for the Owner (they change nothing):**
```bash
sudo -u guard /opt/language-guard/venv/bin/python -c "import sqlite3; print(sqlite3.connect(':memory:').execute('PRAGMA secure_delete').fetchone())"   # (1,) = on
sudo journalctl --disk-usage
systemd-analyze cat-config systemd/journald.conf | grep -iE '^(MaxRetentionSec|SystemMaxUse|MaxFileSec|Storage)='
sudo grep -nE '^\s*(log|output|format|roll_)' /etc/caddy/Caddyfile
systemctl list-timers 'language-guard*' --no-pager
```
If the first line prints `(0,)`, tell the Tech Lead **before** carrying out any erasure.

### 1.4 Deployed remediation (PR #55)

PR #55, authorized by the Owner on 2026-12-22 for the first maintenance release, accepted by the Tech Lead and merged at `0dc048a8448c`. **Deployed by the Owner on 2026-12-22**, with the first clean-up, the timer and the log change as later separate steps ([deployment_state.md](../deployment_state.md) Section 3). Agents tested with synthetic data only.

| Item | In the code | Owner steps |
|---|---|---|
| **GDPR-RET-01** | `account_server.py cleanup` counts, `cleanup --apply` deletes. `account_store.purge_expired_records()` | Done: deployment, R1, R2, count of 0 |
| **GDPR-ERASE-01** | `secure_delete=ON` on every server connection to `accounts.db`, `study_sync.db`, `ai_quota.db`, `lemmatize_quota.db` and `auth_limits.db`. An erasure reads it back on each database and stops before deleting if it is not exactly on | Done: deployment. Open: E1 |
| **GDPR-LOG-01** | The request log holds only the peer address, a method and route from fixed lists (`other` or `invalid` for everything else) and the status. Paths, queries, headers, malformed requests and exception texts are not written | Done: L1, live inspection, the server change below. Open: L2 for the error log |

**What the clean-up deletes**

| Rows | Deleted when | Origin of the value |
|---|---|---|
| `pending_registrations` | More than 24 hours after expiry; never sent: 1 hour after creation | Existing rule, before that run only by a new registration |
| `password_reset_codes` | The same two rules | 24 hours: remedy A. 1 hour: existing rule |
| `sessions` | At expiry. A valid session is never touched | Remedy A |
| `auth_hits`, `ai_window_hits`, `window_hits` | 24 hours old, the longest limit window in use | Remedy A |
| Daily email, AI and lemmatize counts | Older than 14 days | Existing rule |

It never touches `users`, `data_requests`, `erased_user_ids`, `erasure_journal`, `schema_meta`, the erasure receipts, the identity ledger, `study_sync.db` or any backup. One run deletes at most 20,000 rows per table, in transactions of 500. An interrupted run is safe and the next run continues. `complete: false` or exit code 1 means run it again or read `errors`. It refuses to run when the identity ledger is missing, foreign or older than the data: old quota rows can be the only proof of a stale restore. Finish recovery first.

It never creates, migrates or repairs a database or the ledger. Before anything is counted or deleted, every existing database is checked read-only, and one bad database stops the whole run with nothing changed. The output then names the `database` and a `reason`: `not-a-file`, `empty`, `not-a-database`, `unreadable`, `unexpected-schema` (something that this code creates is missing or has another definition, or the schema version is not supported), `unsafe-schema` (a trigger that is not the server's own, a foreign key or a virtual table, because a delete could then reach other rows), `damaged` or `no-identity-metadata`. A missing optional database is listed under `absent` and is not an error. The cleaned tables, and the `study_sync.db` tables that prove which user IDs exist, must have exactly the server's columns. Other extra plain tables, indexes and columns are allowed. `study_sync.db` is accepted in schema versions 1, 2 and 3, because the server migrates it only when a sync request opens it. For the other databases an old schema is refused until the server itself has opened that database once. With `--apply` the schema is checked again on the writing connection, and a run stops if the schema changes between batches. Do not create or edit a database by hand to clear a refusal.

Counting uses read-only connections. A closed WAL database is read into memory, because SQLite would otherwise leave `-wal` and `-shm` files beside it. If the server has the database open, or it is larger than 256 MiB, it is opened with `mode=ro`; SQLite may then touch or leave those two helper files, but never the database or the content of the WAL.

**Limits of secure deletion**

- It works from the moment it is on. Text that SQLite copied or freed earlier **with the setting off** can survive an erasure. Reproduced: rows written with it off left 22 traces after a complete erasure, and none when it had been on. The Owner's live check showed it on, but not since when. Only `VACUUM` rewrites the file (decision E1).
- While any connection is open, deleted text can remain in the `-wal` file. It goes when the last connection closes, which is why an erasure runs with the service stopped.
- It does not change existing snapshots, pre-upgrade archives, or blocks the file system or provider has already freed. Section 2.6 still applies.

**Log retention: applied by the Owner with 14 days**

A setting in `journald.conf` would change the whole server. This one covers only the account service. The files below are the reviewed proposal with the confirmed values; the live files were not read by an agent.

```ini
# /etc/systemd/system/language-guard.service.d/log-namespace.conf
[Service]
LogNamespace=language-guard

# /etc/systemd/journald@language-guard.conf
[Journal]
MaxRetentionSec=14day
MaxFileSec=1day
```

- `MaxFileSec` is needed. Journald removes whole files, so without it an entry can stay up to a month longer than the period.
- The change takes effect after `daemon-reload` and a service restart. Logs are then read with `journalctl --namespace=language-guard -u language-guard.service`. **Without `--namespace` the command can return nothing and look like a pass.** Older runbook blocks do not have it.
- Old entries stay in the main journal. This proposal does not delete them.
- To undo it, remove both files, run `daemon-reload` and restart the service.
- It was not rehearsed by an agent on a systemd host. The Owner verified the namespace and the service health on production.
- Caddy is separate. The live inspection found no access log and no custom logger, but its error log can hold IP addresses. The same `LogNamespace=` drop-in is possible for Caddy.

**Decisions for the Owner**

| # | Decision | Position on 2026-12-25 |
|---|---|---|
| R1 | Approve the values in the clean-up table | **Carried out** by the Owner (`FIRST_PRODUCTION_CLEANUP_OK`) |
| R2 | What starts the clean-up | **Carried out:** the daily timer `language-guard-cleanup.timer` (`AUTOMATIC_CLEANUP_ENABLED_OK`) |
| E1 | **OPEN, not done.** Whether to run one `VACUUM` of `accounts.db` and `study_sync.db` to remove possible older traces | Only if secure deletion may have been off before. It needs the service stopped, a verified fresh backup, free disk space and a separate approval |
| L1 | Log period for the account service | **Applied: 14 days** |
| L2 | Whether and for how long Caddy may log IP addresses | Access log: none configured. Operational and error log: **OPEN** |

**Still open, for a separate maintenance task:** the check for unexpected triggers protects the clean-up only. A manual account erasure does not run it yet.

**Order used for the deployment (done, kept as the pattern).** Deployed with [MONITORING_AND_PRIVACY_DEPLOY_RUNBOOK.md](MONITORING_AND_PRIVACY_DEPLOY_RUNBOOK.md). The code files are part of the normal `--public-beta` deployment and need no database migration. The timer and the log change are separate steps.

1. Count only, then read the output:
   ```bash
   cd /opt/language-guard && sudo -u guard venv/bin/python account_server.py cleanup
   ```
2. Check that a good new snapshot exists. After approval of R1, run it with `--apply` and repeat step 1. Every count must be 0, apart from rows that expired in between.
3. Only after approval of R2, install the two templates and enable the timer.

To undo: disable the timer **first**, then roll back the code. PR #51 has no `cleanup` command, so an enabled timer would fail every night. Deleted rows are not restored, and nothing uses them. Older snapshots keep them until rotation. After restoring one, reconcile first and then run the clean-up.

**Handoff to `langstudyguard-web`** (not edited here). The Privacy Notice must keep describing the behaviour in Sections 1.1 and 1.2 as they are now. The technical conditions for more precise wording are met since 2026-12-23, but whether the live notice was changed is not recorded here. With legal review it can say: with a clean-up that runs every day, codes and unfinished registrations are removed within two days after they expire, expired sessions within a day, limit records within two days after the request, and daily usage counts within 16 days. Backups can hold older copies. The 14 days may be given only for the account service log, not for all logs. This is input for the notice, not legal approval.

## 2. Access and erasure requests

### 2.1 Deadline

- Reply **without undue delay and within one month of receipt**. Count from the day the request arrives, by any route, not the day it is noticed. Example: received 10 January, reply by 10 February.
- For complex or numerous requests the period can be extended by up to two further months. The person must be told, with reasons, within the first month.
- If a request is refused, say why within one month and mention the right to complain to the Autoriteit Persoonsgegevens and to go to court.

### 2.2 Intake

1. Requests arrive as a row in `data_requests` (from a signed-in user) or as an email. **The server sends the Owner no alert.** Check both at least weekly with the read-only query in the runbook, Section 6.
2. Write each request in the **private request log**: reference, date received, route, type, user ID, deadline, identity check, actions, date closed. Do this first: erasure deletes the `data_requests` row, so this log is the only remaining proof. Keep it minimal, without copies of exported data, and remove an entry 24 months after it is closed unless a reason to keep it is recorded (Owner decision D5).
3. Confirm receipt.

### 2.3 Identity check

- **Request from a signed-in account:** the session is normally enough. Ask for more only if there is a real doubt.
- **Request by email:** it must come from, or be confirmed by a reply from, the verified email address of the account. A "From" line alone can be forged, so send a message to the stored address and wait for the answer.
- **Older accounts without an email:** ask the person to sign in and submit the request there.
- Do not ask for an identity document by default. Never ask for a password or code.
- If the check fails, release and delete nothing, and explain what is missing.

### 2.4 Access

1. Collect the data read-only, following the export list in the runbook, Section 6. Add sign-in session expiry times and any open verification or reset records (dates only).
2. Never include password hashes, salts, code hashes, session tokens or other people's data.
3. Include the information Article 15 requires: purposes, categories, recipients, retention, rights, source, and transfers with their safeguards. Take it from the register. State open items honestly.
4. Say that snapshots contain older copies of the same data, and that records on the user's own device are not on the server.
5. Deliver to the verified address in a protected file, with the password through another route. Delete the working copy after delivery, mark the request `completed` as in the runbook, and close the log entry.

### 2.5 Erasure

1. Confirm the user ID **and** the account name or email. Tell the person that erasure is final and offer an export first.
2. Note the newest `accounts-*.db` and `study-sync-*.db` snapshot and every pre-upgrade archive that still exists.
3. Run the runbook procedure with the service stopped. It is finished only at `'complete': True`. **Never use raw SQL.**
4. Copy the identity ledger as the runbook says and start the service.
5. Reply: what was erased; that older snapshots still hold a copy until newer ones replace them, and pre-upgrade archives until their removal date; that an ID number and times are kept so the ID is never reused and a restored backup is erased again; that local data on their computer is theirs to delete. **Do not promise a fixed number of days for backups.**
6. Data already sent to OpenAI or Resend follows their retention. Neither receives an account ID from the app. Resend holds the email address, so if a copy may still be there, use the provider's own deletion route.

### 2.6 Backup reconciliation

- Keep the log entry open until no snapshot from before the erasure is left in either folder and every older archive is removed. Check by the timestamp in the file name (UTC).
- Do not delete rolling snapshots by hand to speed this up. Faster removal needs an Owner decision and a check that a good newer snapshot exists.
- **After any restore, `reconcile_after_restore()` is mandatory before the service starts** (runbook, Section 6). It erases every recorded person again. A restored `study_sync.db` counts too.

## 3. Personal-data breach

A breach is any loss, change, disclosure or unavailability of personal data, including a lost backup or an email to the wrong person.

| Who | Responsible for |
|---|---|
| Owner (controller) | Every decision, the 72-hour clock, notifying the authority and the people affected, the private incident log |
| Tech Lead | Technical assessment, containment plan, approving any fix |
| Agents | Report to the Owner at once, keep evidence unchanged, take no production action without authorization |
| Hetzner, OpenAI, Resend | Tell the controller without undue delay (public terms of OpenAI and Resend; confirm for Hetzner in the Owner's copy) |

1. **Start the clock.** Write down when the Owner became aware (UTC). A provider's notice counts.
2. **Contain** with the existing controls: close registration, `AI_EMERGENCY_DISABLE=1`, or stop the service (runbook, Sections 3.7 and 5). Replace exposed keys. Do not delete logs, databases or the ledger.
3. **Assess:** which data, how many people, whether passwords, tokens or learning text are included, likely harm. If a database or snapshot leaked, treat its unexpired sessions as compromised.
4. **Authority:** notify the Autoriteit Persoonsgegevens **within 72 hours** of becoming aware, unless a risk to people is unlikely. If information is missing, notify in time and complete it later. If late, give the reason.
5. **People affected:** if the risk is high, tell them without undue delay, in plain language: what happened, likely effects, what was done, what they can do, contact.
6. **Record every breach**, also those not notified, with facts, effects, action and the reason for the decision.
7. **Afterwards:** cause, fix, and whether the register needs a change.

The EU "Digital Omnibus" proposal would change these breach rules. In October 2026 it was still a [negotiating position, not law](https://legal247.no/en/insights/digital-omnibus-gdpr/). The 72-hour rule above applies until a change takes effect.

## 4. Yearly check

Every 12 months (registration opened on 2026-12-23; whether this check was done before it is not recorded): register and legal bases; both legitimate-interest assessments, including the erased-account review; provider and transfer checklist; Section 1 against the current code; open requests, breaches and archives.

**Inactive accounts (Owner decision D6):** review by hand after 12 months without activity. If deletion is planned, tell the person at least 30 days before, and then use the erasure procedure in Section 2.5. Nothing is deleted automatically. A way to find these accounts has not been written or tested.

**Older accounts without an 18+ confirmation (D7):** handle each one separately. Never set the confirmation for someone or backdate it.

## 5. Manual removal of pre-upgrade archives

**Rule (Owner):** remove a pre-upgrade archive **30 days after its deployment was verified as successful**, unless a hold applies. Removal is manual. No timer or script may do it.

**What is removed:** `accounts-pre-migration.db`, the only file in the archive that holds user data. It is not listed in `manifest.txt`, so the code files stay usable for a compatible rollback. An archive made with `--set-model` also holds a copy of `.env` with secrets: decide about that file separately, because rollback needs it.

**Never remove under this procedure:** `public-beta-activated.marker`, any identity ledger or its root-only copy, rolling snapshots, live databases, or `manifest.txt` and `files/`.

**Schedule**

| Archive | Verified | Due |
|---|---|---|
| `20261222-085348-RuWYvM` (PR #51) | 2026-12-22 | **2027-01-21** |
| `20261222-210514-GGwjP4` (PR #55) | 2026-12-22, to be confirmed by the Owner | **2027-01-21** |
| Older archives, including PR #50 | Date to be taken from the Owner's records | Verification date + 30 days |

**Holds.** The Owner may postpone for one of these reasons only, written in the private archive log with a new review date at most 30 days ahead:
- **Recovery:** the deployment is unstable, or no newer good snapshot exists.
- **Security:** the archive is evidence in an open incident.
- **Legal:** a claim, an authority's request or a legal duty needs it.

**Steps (Owner only, one archive at a time)**

1. List the archives. This changes nothing:
   ```bash
   sudo find /var/backups/language-guard-admin -name 'accounts-pre-migration.db' -printf '%TY-%Tm-%Td %s bytes %p\n'
   ```
2. Check all of these. If one fails, stop and record a hold:
   - 30 days have passed since verification, and no hold applies.
   - `language-guard.service` is healthy, and no restore, rollback or unfinished erasure is in progress.
   - A newer scheduled snapshot exists and passes this check, which prints `ok`:
     ```bash
     sudo -u guard bash -c 'f=$(ls -1 /var/backups/language-guard/accounts-*.db | tail -1); echo "$f"; /usr/bin/python3 -I -c "import sqlite3,sys; print(sqlite3.connect(\"file:\"+sys.argv[1]+\"?mode=ro&immutable=1\", uri=True).execute(\"PRAGMA integrity_check\").fetchone()[0])" "$f"'
     ```
3. Write the backup ID, file size, reason and date in the private archive log **before** removing anything.
4. Remove exactly one file, by its full path, with no wildcard. `rm -i` asks for confirmation:
   ```bash
   sudo rm -i -- /var/backups/language-guard-admin/updates/<backup-id>/accounts-pre-migration.db
   ```
   `shred` gives no guarantee on journaling file systems or virtual disks, so do not claim forensic destruction.
5. Run step 1 again, confirm that only that file is gone, and complete the log entry. Then update open erasure requests that were waiting for it (Section 2.6).

If a provider snapshot of the whole server exists, it contains the same archives. Include it in the review.
