# Deploy runbook: monitoring (PR #54) and privacy maintenance (PR #55)

> **Status: EXECUTED by the Owner on 2026-12-22. History and pattern, do not run it again.** Result and limits: [deployment_state.md](../deployment_state.md). The blocks expect the old backend (`OLD`) and stop or mislead on today's server. The text below is unchanged apart from notes marked "Update". Owner-only; no agent has production access. Rehearsed before the deployment with synthetic data in a container without systemd (see "What was not rehearsed").
>
> **Update, before any use as a pattern:** the account service now logs to its own namespace, so its log needs `journalctl --namespace=language-guard`. Before a rollback with Section 2E, stop and disable `language-guard-cleanup.timer`, because PR #51 has no `cleanup` command.

Two components, deployed and rolled back **separately**. Do Part 1, wait for its scheduled check, then do Part 2. Either part can stay deployed when the other is rolled back.

| | Part 1: monitoring | Part 2: backend |
|---|---|---|
| Changes | `health_monitor.py`, `deploy/hetzner/health_report.py`, one drop-in for each health unit | The 15 files of `--public-beta` |
| Restarts | Nothing | `language-guard.service`, once |
| Rollback | Section 1E | Section 2E |

**Not part of this runbook, each needs its own approval:** deleting expired rows (`cleanup --apply`, R1), the clean-up timer (R2), `VACUUM` (E1), log retention (L1, L2), opening registration. Never run `setup.sh` on production. Never start a health unit by hand: it can send a duplicate message. Never edit `health-state.json`, a snapshot, a `-wal`/`-shm`/`-journal` file or the identity ledger.

**Rules for every block:** run the blocks in order, in one `bash` SSH session, and stop at the first `STOP`, `WAIT` or unexpected result. Nothing below prints a secret.

## 0. Pins (repeat this block in every new SSH session)

Use a clean root- or admin-owned checkout, never one that `guard` can write to. `TARGET` is the documentation commit on top of the product commit. Its SHA cannot be written in the commit itself; the hand-off message names it.

```bash
cd <CLEAN_ENGLISHAPP_CHECKOUT>
TARGET=<FINAL_CANONICAL_MAIN_SHA>
PRODUCT=0dc048a8448ce2c6fa1bf2461ddea11dab4304a5     # merge of PR #55, contains PR #54
OLD=7994dc59f4670c6636bc13382e2fa5bbfdfa3365         # deployed backend (PR #51)
APP=/opt/language-guard
PY=$APP/venv/bin/python
W=/var/backups/language-guard-admin/maintenance-0dc048a
UNITS="language-guard-health-check.service language-guard-health-report.service"
FILES="account_server.py account_store.py ai_quota.py ai_teacher.py app_environment.py auth_limits.py config.py email_sender.py languages.py lemmatize_quota.py sync_http.py ai/__init__.py ai/base.py ai/service.py ai/openai_provider.py"
PEERS="sync_store.py listening.py listening_content.py reading_schema.py text_utils.py vocab_identity.py vocabulary_model.py"
git fetch origin
[ "$(git rev-parse origin/main)" = "$TARGET" ] && echo MAIN_PIN_OK || echo "STOP: main is not the approved SHA"
git checkout --quiet --detach "$TARGET"
[ -z "$(git status --porcelain)" ] && echo TREE_CLEAN || echo "STOP: checkout is not clean"
git diff --quiet "$PRODUCT" "$TARGET" -- app tests deploy && echo PRODUCT_PIN_OK || echo "STOP: product code differs"
bash -n deploy/hetzner/deploy_lemmatize_update.sh && echo SYNTAX_OK
sudo install -d -o root -g root -m 0700 "$W"

quiet_window() {  # not near a health check, a backup, the verifier or the daily report
  local m=$((10#$(date +%M) % 30)) u=$((10#$(date -u +%H%M))) a=$((10#$(TZ=Europe/Amsterdam date +%H%M)))
  if (( m < 4 || m > 20 || (u >= 305 && u <= 345) || (u >= 435 && u <= 505) || (a >= 750 && a <= 815) || (a >= 850 && a <= 915) ))
  then echo "WAIT: too close to a scheduled job"; else echo WINDOW_OK; fi
}
db_state() { sudo -u guard /usr/bin/python3 -I - <<'PY'
import hashlib, sqlite3
db = sqlite3.connect("file:/opt/language-guard/accounts.db?mode=ro", uri=True)
ids = [row[0] for row in db.execute("SELECT id FROM users ORDER BY id")]
print("quick_check", db.execute("PRAGMA quick_check").fetchone()[0])
print("users", len(ids), "max_id", max(ids, default=0), "ids_sha256", hashlib.sha256(repr(ids).encode()).hexdigest())
PY
}
```

## Part 1. Monitoring

### 1A. Checks before the change (read only, sends nothing)

```bash
for f in health_handoff.py health_notify.py; do
  sudo cat "$APP/$f" | cmp -s - <(git show "$TARGET:app/$f") && echo "$f unchanged" || echo "STOP: live $f differs from the reviewed version"
done
live_revision() {  # which reviewed commit is a live file? usage: live_revision <repo path> <live path>
  local want c; want=$(sudo cat "$2" | git hash-object --stdin)
  for c in $(git log --format=%H "$TARGET" -- "$1"); do
    [ "$(git rev-parse "$c:$1" 2>/dev/null)" = "$want" ] && { echo "$1 is $(git log -1 --format='%h %cs' "$c")"; return; }
  done
  echo "STOP: live $2 matches no reviewed commit"
}
live_revision app/health_monitor.py "$APP/health_monitor.py"
live_revision deploy/hetzner/health_report.py "$APP/deploy/hetzner/health_report.py"
for f in "$APP/health_monitor.py" "$APP/deploy/hetzner/health_report.py"; do
  sudo test -L "$f" && echo "STOP: $f is a symlink"; sudo stat -c '%U:%G %a %n' "$f"
done

# Every place that can switch sync. Each value found must be 1. A 0 beside a 1 is a conflict: STOP.
sudo grep -nE '^(export )?STUDY_SYNC_ENABLED=' "$APP/.env"
sudo grep -rhoE 'STUDY_SYNC_ENABLED=[^" ]*' /etc/systemd/system/language-guard.service /etc/systemd/system/language-guard.service.d 2>/dev/null
sudo grep -rnE '^EnvironmentFile' /etc/systemd/system/language-guard.service /etc/systemd/system/language-guard.service.d 2>/dev/null     # expect nothing

# HEALTH_PUBLIC_URL as it is effective now, and the complete units with their drop-ins.
for u in $UNITS; do
  systemctl cat "$u" | sudo tee "$W/$u.before" >/dev/null
  echo "$u"; systemctl show -p Environment --value "$u" | tr ' ' '\n' | grep -E '^HEALTH_(PUBLIC_URL|SYNC_EXPECTED)='
done | sudo tee "$W/health-env.before"
```

`HEALTH_SYNC_EXPECTED` must not be set yet. If it is, stop and compare with Section 1C.

Try the new snapshot check on the real newest snapshot, as `guard`, without installing it, writing state or sending anything:

```bash
PRE=$(mktemp -d /tmp/lg-preview.XXXXXX); chmod 755 "$PRE"
for f in health_monitor.py health_notify.py; do git show "$TARGET:app/$f" > "$PRE/$f"; done; chmod 644 "$PRE"/*.py
sudo -u guard "$PY" -B -I - "$PRE" <<'PY'
import os, sqlite3, sys
sys.path.insert(0, sys.argv[1])
import health_monitor as h
print("python", sys.version.split()[0], "sqlite", sqlite3.sqlite_version, "deserialize", hasattr(sqlite3.Connection, "deserialize"))
folder = "/var/backups/language-guard"
name, _info = h._newest_accounts_snapshot(folder)
try:
    print("NEWEST_SNAPSHOT", h.snapshot_integrity(os.path.join(folder, name), "/opt/language-guard/accounts.db"))
except h.SnapshotError as error:
    print("STOP: snapshot check answered", error.reason)
PY
rm -r "$PRE"
```

Continue only with `deserialize True` and `NEWEST_SNAPSHOT VERIFIED`. This is also the first direct evidence about the production cause of the old alert.

### 1B. Save and install the two files

```bash
put() {  # atomic, keeps owner and mode. usage: put <git object or saved file> <live path>
  local owner mode; owner=$(sudo stat -c %U "$2"); mode=$(sudo stat -c %a "$2")
  { if sudo test -f "$1"; then sudo cat "$1"; else git show "$1"; fi; } |
    sudo -u "$owner" sh -c 'umask 077; cat > "$1.new" && [ -s "$1.new" ] && chmod "$2" "$1.new" && mv -f "$1.new" "$1"' sh "$2" "$mode" ||
    echo "STOP: $2 was not replaced"
}
sudo test -e "$W/health_monitor.py.before" && echo "STOP: a saved copy already exists; do not overwrite it" || {
  sudo install -o root -g root -m 0600 "$APP/health_monitor.py" "$W/health_monitor.py.before"
  sudo install -o root -g root -m 0600 "$APP/deploy/hetzner/health_report.py" "$W/health_report.py.before"
}
sudo sha256sum "$W"/*.py.before
quiet_window
```

Only after `WINDOW_OK`, and without a pause:

```bash
put "$TARGET:app/health_monitor.py" "$APP/health_monitor.py"
put "$TARGET:deploy/hetzner/health_report.py" "$APP/deploy/hetzner/health_report.py"
live_revision app/health_monitor.py "$APP/health_monitor.py"                              # cc42709
live_revision deploy/hetzner/health_report.py "$APP/deploy/hetzner/health_report.py"      # 9ef6e94
sudo stat -c '%U:%G %a %n' "$APP/health_monitor.py" "$APP/deploy/hetzner/health_report.py"   # same as in 1A
```

### 1C. Tell both units that sync is meant to be on

This sets what the monitor expects. It does not switch sync. The drop-in holds only this variable, so an existing `HEALTH_PUBLIC_URL` override in the unit or another drop-in stays in force. Do **not** copy the unit files from the repository: they would replace a live value.

```bash
for u in $UNITS; do
  f=/etc/systemd/system/$u.d/sync-policy.conf
  if sudo test -e "$f"; then echo "STOP: $f already exists"; else
    sudo install -d -o root -g root -m 0755 "/etc/systemd/system/$u.d"
    printf '[Service]\nEnvironment=HEALTH_SYNC_EXPECTED=on\n' | sudo tee "$f" >/dev/null; sudo chmod 0644 "$f"
  fi
done
sudo systemctl daemon-reload
INSTALLED_AT=$(date '+%Y-%m-%d %H:%M:%S'); echo "$INSTALLED_AT" | sudo tee "$W/monitoring-installed-at"
for u in $UNITS; do
  echo "$u"; systemctl show -p Environment --value "$u" | tr ' ' '\n' | grep -E '^HEALTH_(PUBLIC_URL|SYNC_EXPECTED)='
done | sudo diff "$W/health-env.before" -       # exactly two added lines: HEALTH_SYNC_EXPECTED=on, one for each unit
for u in $UNITS; do systemctl cat "$u" | sudo diff "$W/$u.before" -; done     # only the new sync-policy.conf
systemctl list-timers 'language-guard*' --no-pager
```

Any difference in `HEALTH_PUBLIC_URL`: go to 1E.

### 1D. Verify with the next scheduled check

Wait for the next `:00` or `:30`. Do not start a unit.

```bash
INSTALLED_AT=$(sudo cat "$W/monitoring-installed-at")
sudo journalctl -u language-guard-health-check.service --since "$INSTALLED_AT" --no-pager -o cat
```

- Expect `accounts_integrity` `VERIFIED` and `sync_flag` `VERIFIED` `on-expected`. The unit's `Result=success` proves neither.
- `sync_backup` is `SKIPPED rpo-inactive` until the Owner sets `STUDY_SYNC_RPO_HOURS`. Between the 04:45 UTC sync backup and the 08:00 Amsterdam verifier, `sync_verify` is `UNKNOWN awaiting-scheduled-verify`. Both are normal and send nothing.
- Expect **at most one** `channel=telegram` and one `channel=email` line in the first check, for the states that changed. The next unchanged check must have no `channel=` line.
- Another `accounts_integrity` code: look it up in [HEALTH_MONITORING.md](HEALTH_MONITORING.md). Do not change a backup to clear it.

### 1E. Rollback of monitoring only

```bash
quiet_window     # continue only after WINDOW_OK
put "$W/health_monitor.py.before" "$APP/health_monitor.py"
put "$W/health_report.py.before" "$APP/deploy/hetzner/health_report.py"
for u in $UNITS; do sudo rm -f "/etc/systemd/system/$u.d/sync-policy.conf"; sudo rmdir --ignore-fail-on-non-empty "/etc/systemd/system/$u.d"; done
sudo systemctl daemon-reload
sudo cmp "$W/health_monitor.py.before" "$APP/health_monitor.py" && sudo cmp "$W/health_report.py.before" "$APP/deploy/hetzner/health_report.py" && echo MONITORING_ROLLED_BACK
for u in $UNITS; do systemctl cat "$u" | sudo diff "$W/$u.before" - && echo "$u as before"; done
```

In a new SSH session, run Section 0 first and paste the `put` function from 1B. Leave `health-state.json` alone. The old collector sends one message for the difference and then behaves as before, including its known false alerts.

## Part 2. Backend

### 2A. Checks and baseline (read only, apart from the root-only baseline folder)

```bash
MARKER=/var/backups/language-guard-admin/public-beta-activated.marker
for f in $FILES; do sudo cat "$APP/$f" | cmp -s - <(git show "$OLD:app/$f") || echo "STOP: $f is not the deployed PR #51 version"; done; echo CODE_COMPARED
# The deploy script does not copy these. The new clean-up check uses sync_store.py and what it imports.
for f in sync_store.py vocab_identity.py vocabulary_model.py text_utils.py; do
  sudo cat "$APP/$f" | cmp -s - <(git show "$TARGET:app/$f") && echo "$f compatible" || echo "STOP: live $f is not the reviewed version"
done
systemctl is-active language-guard.service caddy.service
sudo stat -c '%U:%G %a %n' "$MARKER" "$APP/.env" "$APP/accounts.identity-ledger.json"     # root:root 600, then guard:guard 600 twice
sudo grep -E '^(PUBLIC_REGISTRATION_ENABLED|OPENAI_MODEL|AI_EMERGENCY_DISABLE)=' "$APP/.env"
sudo grep -nE '^(export )?(STUDY_SYNC_DIR|AI_QUOTA_DIR|LEMMATIZE_QUOTA_DIR|AUTH_LIMITS_DIR)=' "$APP/.env" && echo "STOP: a database folder is overridden; the checks below assume $APP"
systemctl list-timers 'language-guard*' --no-pager; df -h /var/backups /opt
sudo sh -c 'ls -t /var/backups/language-guard/accounts-*.db | head -1 | xargs stat -c "%y %s %n"'      # a snapshot from the last day
sudo sha256sum /etc/caddy/Caddyfile "$APP/.env" "$MARKER" "$APP/accounts.identity-ledger.json" | sudo tee "$W/files.sha256" >/dev/null
db_state | sudo tee "$W/db.txt"
```

> Written while registration was closed. It has been open since 2026-12-23 (Owner-confirmed), so the expected value is now `PUBLIC_REGISTRATION_ENABLED=1`. Do not change the flag to pass this check. Running this upgrade with open registration was not rehearsed; the Tech Lead should review that first.

Continue only if there is no `STOP`, both services are `active`, `PUBLIC_REGISTRATION_ENABLED` has the value the Owner set (`1` since 2026-12-23), `OPENAI_MODEL=gpt-6-luna` and `quick_check ok`.

Try the new clean-up check against the live databases **before** deploying it. It only counts. The new files and copies of the live peer modules run from a temporary folder as `guard`:

```bash
PRE=$(mktemp -d /tmp/lg-preview.XXXXXX); chmod 755 "$PRE"; mkdir -m 755 "$PRE/ai"
for f in $FILES; do git show "$TARGET:app/$f" > "$PRE/$f"; done
for f in $PEERS; do sudo cat "$APP/$f" > "$PRE/$f"; done; chmod 644 "$PRE"/*.py "$PRE"/ai/*.py
sudo -u guard "$PY" -B -I - "$PRE" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1])
import account_store
try:
    result = account_store.purge_expired_records("/opt/language-guard")
    print(json.dumps(result, sort_keys=True))
    print("SCHEMA_COMPATIBLE" if not result["errors"] and not result["applied"] else "STOP: see errors")
except Exception as error:
    print("STOP: refused", type(error).__name__, getattr(error, "database", ""), getattr(error, "reason", ""))
PY
rm -r "$PRE"
```

`SCHEMA_COMPATIBLE` is required. A refusal changed nothing. Send its database name and reason to the Tech Lead. Do not repair a database by hand. `absent` may name a database that was never created.

### 2B. Deploy

```bash
quiet_window     # continue only after WINDOW_OK
```
```bash
set -o pipefail
sudo bash deploy/hetzner/deploy_lemmatize_update.sh --public-beta 2>&1 | sudo tee "$W/deploy.log"; echo "exit=$?"
BACKUP=$(sudo sed -n 's/^POST_DEPLOY_OK: .*backup=//p' "$W/deploy.log" | tail -1)
echo "$BACKUP" | sudo tee "$W/backup-path.txt"
[ -n "$BACKUP" ] && sudo ls -la "$BACKUP" && sudo cat "$BACKUP/manifest.txt" || echo "STOP: not deployed, read deploy.log"
```

Do not add `--set-model`. Expect `exit=0`, `POST_DEPLOY_OK: mode=public-beta skip_caddy=1`, a non-empty path, 15 `REPLACED` lines and `accounts-pre-migration.db`. If the script fails after it starts copying, it rolls back by itself. `ROLLBACK_COMPLETE` in the log confirms it. `ROLLBACK_FAILED` means the old files are back but the service did not answer: read `systemctl status language-guard.service` and `journalctl -u language-guard.service -n 50` at once, because the backend may be down. In both cases keep `deploy.log`, stop and report. Do not run it again. The new `accounts-pre-migration.db` archive also falls under the 30-day removal rule ([GDPR_OPERATIONS.md](GDPR_OPERATIONS.md) Section 5): write down its date.

### 2C. Verify

```bash
for f in $FILES; do sudo cat "$APP/$f" | cmp -s - <(git show "$TARGET:app/$f") || echo "STOP: $f differs"; done; echo CODE_COMPARED
sudo sha256sum -c "$W/files.sha256"                  # Caddyfile, .env, marker and identity ledger all OK
db_state | sudo diff "$W/db.txt" - && echo ACCOUNTS_UNCHANGED
systemctl is-active language-guard.service caddy.service
systemctl list-timers 'language-guard*' --no-pager   # same timers as in 2A, no language-guard-cleanup.timer
for host in http://127.0.0.1:8765 https://langstudyguard.com; do for r in register verify-email resend-verification; do
  curl -s -o /dev/null -w "%{http_code} $host/api/$r\n" -X POST "$host/api/$r" -H 'Content-Type: application/json' -d '{}'
done; done                                           # all six 503
curl -s -o /dev/null 'http://127.0.0.1:8765/runbook-check?note=SYNTHETIC"MARKER'
sudo journalctl -u language-guard.service --since '-2 min' --no-pager -o cat > /tmp/lg-log.txt
grep -c 'SYNTHETIC\|MARKER\|runbook-check' /tmp/lg-log.txt     # 0
grep -m1 'method=GET route=other status=200' /tmp/lg-log.txt; rm /tmp/lg-log.txt
sudo journalctl -u language-guard.service --since '-1 hour' --no-pager | grep 'account creation blocked' && echo "STOP: ledger not trusted"
```

Then sign in once with an existing Owner account in Desktop `v1.6.1` and check one sync and one AI request. The identity ledger changes only when an account is created or erased, so its checksum must still match afterwards.

### 2D. Count only

```bash
sudo -u guard sh -c 'cd /opt/language-guard && exec venv/bin/python -B account_server.py cleanup'
```

It prints counts, never names or addresses, and deletes nothing. Expect `"applied": false` and `"errors": {}`. `"complete": false` is normal for a count. **Stop here** and send the output for decision R1.

### 2E. Rollback of the backend only

```bash
quiet_window     # continue only after WINDOW_OK
BACKUP=$(sudo cat /var/backups/language-guard-admin/maintenance-0dc048a/backup-path.txt)
[ -n "$BACKUP" ] && sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback "$BACKUP" || echo "STOP: rollback not completed"     # same checkout, still at $TARGET
for f in $FILES; do sudo cat "$APP/$f" | cmp -s - <(git show "$OLD:app/$f") || echo "STOP: $f is not the PR #51 version"; done; echo CODE_COMPARED
sudo sha256sum -c "$W/files.sha256"; db_state
```

Expect `ROLLBACK_COMPLETE`. PR #51 keeps every identity-ledger protection, so account creation and erasure keep working after this rollback. It logs request paths and queries again, and the `cleanup` command is gone. **Never restore `accounts-pre-migration.db` in a rollback, and leave the identity ledger in place.** If `backup-path.txt` is empty because the deploy failed, read `deploy.log` first: the script has already rolled back.

## 3. Later steps that need their own approval

> **Update:** R1, R2 and L1 (14 days) were carried out by the Owner. E1 was not. L2 is open for Caddy's error log. Details: [GDPR_OPERATIONS.md](GDPR_OPERATIONS.md) Section 1.4.

1. **R1, first real deletion.** After the Owner approves the values and the counts from 2D, and with a good snapshot from the same day: the 2D command with `--apply`, then 2D again. Counts must be 0, apart from rows that expired in between. Deleted rows do not come back.
2. **R2, automatic clean-up.** Only after step 1 was checked and with a **separate** approval: [GDPR_OPERATIONS.md](GDPR_OPERATIONS.md) Section 1.4. Until then `systemctl list-unit-files 'language-guard-cleanup*'` must list nothing.
3. **E1, L1, L2:** not prepared for execution here.

## 4. Verify the scheduled notifications

Read only, on the day after Part 1, after 10:05 Amsterdam time. Do not send a test message.

```bash
sudo journalctl -u language-guard-health-report.service -u language-guard-health-check.service --since "$(sudo cat /var/backups/language-guard-admin/maintenance-0dc048a/monitoring-installed-at)" --no-pager -o short-iso | grep 'channel='
```

- One 09:00 report for each channel, with `PROVIDER_ACCEPTED`. That means the provider took it. The Owner confirms that Telegram and email each arrived **once**.
- No message for the normal wait between the 04:45 UTC sync backup and the 08:00 verifier.
- Any other line must match a real state change in the check output just above it.

## 5. What to report

The output of 1A, 1D, 2A (compatibility), 2C, 2D and Section 4, the `$BACKUP` path, and any `STOP`. Leave out `.env`, addresses and message bodies. GDPR-RET-01, GDPR-ERASE-01 and GDPR-LOG-01 stay **OPEN** until the Tech Lead accepts this production evidence and the open decisions are made. (Update: the technical parts are deployed; what is left is in GDPR_OPERATIONS.md Section 1.3.)

**What was not rehearsed:** real systemd units and timers, sandboxing, Caddy, the public address, Telegram, email, and the live versions of Python, SQLite and the databases.
