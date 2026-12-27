# Public Beta Backend Upgrade, Private Smoke, Activation, Pause & Recovery Procedure

> Status:
> - **Current state (2026-12-23, Owner-confirmed, not checked by an agent):** the Free Public Beta is live and public registration is **OPEN** (`PUBLIC_REGISTRATION_ENABLED=1`, `CADDY_SIGNUP_GATE_REMOVED`, `FREE_PUBLIC_BETA_LIVE`). Statements below that signup is closed, the gate is in place or the smoke is not started describe 2026-12-22.
> - **Deployed versions now:** [deployment_state.md](../deployment_state.md). The backend is PR #55 since 2026-12-22, not PR #51.
> - The account service log needs `journalctl --namespace=language-guard`. Commands below without it are from before that change and can return nothing.
> - Sections 3 and 4 describe how to get from a closed to an open registration. Do not run them again on the live service. To pause signups, use Section 5.
> - **Superseded, production earlier on 2026-12-22:** PR [#51](https://github.com/nguyenthaibinh19/EnglishApp/pull/51) was **DEPLOYED** on production at canonical `main` `7994dc59f4670c6636bc13382e2fa5bbfdfa3365` (dark deployment executed by the Owner, 2026-12-22; previous production `1bab9a279188065e33fb214b66cf3f9296d47e64`, PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50)) with verified Public Beta accounts, durable root activation marker (`/var/backups/language-guard-admin/public-beta-activated.marker`), Resend credentials (`RESEND_API_KEY`, `EMAIL_PROVIDER=resend`), `OTP_HMAC_SECRET`, existing website routing (`/etc/caddy/Caddyfile`), `OPENAI_MODEL=gpt-6-luna` (OpenAI SDK `3.20.0`), and **`PUBLIC_REGISTRATION_ENABLED=0`** (public signup CLOSED).
> - **PR [#51](https://github.com/nguyenthaibinh19/EnglishApp/pull/51) (Merged / Deployed dark):** Branch `feat/public-beta-privacy-and-age-closure` (impl `5a5e8742eca8abe8b81088790a5a2d6cc55436e3` + recovery closures `d2b88f5b603866fd4680b25d19b189107ce84661`, `14078cade23d9c1749014d3d0b7bb0b5a066ea65`, `TECH LEAD ACCEPTED` at review HEAD `333c6da2ac52bcb853bf29f13db9164514802a9c`, merge commit `f90176cadc05f693d65ce927205c2f834ace40a9`) adds server-side **18+** registration attestation (`"age_confirmed_18_plus": true`), OpenAI `store=False` on official endpoints, monotonic non-reusable `user_id` allocation + `erased_user_ids` ledger + `erase_account_records()` GDPR erasure helper, and Beta-to-Beta upgrade/recovery verification. **PR #51 production upgrade: COMPLETED (Owner-provided evidence in `.ai/current_state.md`). On 2026-12-22: private registration smoke (Section 3) NOT STARTED, public registration CLOSED.** Whether the smoke was run before the opening on 2026-12-23 is not recorded.
> - **Coordinated Website Dependency:** Before opening public registration, `langstudyguard-web` must ship its coordinated **18+** update submitting `"age_confirmed_18_plus": true` on `POST /api/register` and updating visible eligibility copy to **18+**.
> - **Compliance Status (2026-12-21):** Hetzner, Resend, and OpenAI DPAs executed & reviewed by Owner (kept offline; never committed to Git); OpenAI API data sharing disabled across all three categories; `OpenAIProvider` explicitly sets `store=False` on official OpenAI endpoints (distinct from OpenAI's DPA/API abuse-monitoring retention — see Section 6).
> - **Authorization Rule:** A documented procedure does not authorize execution. The PR #51 production upgrade is complete. The Owner opened registration on 2026-12-23. A new private smoke, or opening registration again after a pause, needs its own explicit Owner authorization. A website deployment authorizes neither.

## 1. Upgrade Scope & Preserved Production State (Public Beta → Public Beta)

> Sections 1, 2 and 2A record the PR #51 upgrade that the Owner completed on 2026-12-22. They are kept as history and as the pattern for later Beta-to-Beta upgrades; do not run them again for PR #51.

Because production ran PR #50 (`1bab9a279188065e33fb214b66cf3f9296d47e64`) at that time, deploying PR #51 was a **compatible Public-Beta-to-Public-Beta backend upgrade**, NOT a first-time deployment.

Running `--public-beta` updates **only** the bounded 15-file Python closure in `/opt/language-guard`:

- **Updated 15-file closure (`PUBLIC_BETA_FILES`):**
  `account_server.py`, `account_store.py`, `ai_quota.py`, `ai_teacher.py`, `app_environment.py`, `auth_limits.py`, `config.py`, `email_sender.py`, `languages.py`, `lemmatize_quota.py`, `sync_http.py`, `ai/__init__.py`, `ai/base.py`, `ai/service.py`, `ai/openai_provider.py`.
- **Untouched 7-file peer modules:** `sync_store.py`, `listening.py`, `listening_content.py`, `reading_schema.py`, `text_utils.py`, `vocab_identity.py`, `vocabulary_model.py`.
- **Zero new pip dependencies:** Python stdlib only. Production OpenAI SDK (`3.20.0`) remains untouched.
- **Preserved byte-for-byte / untouched during upgrade & compatible rollback:**
  - `/etc/caddy/Caddyfile` and live `langstudyguard.com` website routing (`--public-beta` enforces `SKIP_CADDY=1`).
  - Existing `/opt/language-guard/.env` secrets (`OPENAI_API_KEY`, `OPENAI_MODEL=gpt-6-luna`, `RESEND_API_KEY`, `OTP_HMAC_SECRET`, `EMAIL_PROVIDER=resend`, `EMAIL_FROM`, `EMAIL_REPLY_TO`, `PUBLIC_REGISTRATION_ENABLED=0`, `AI_GLOBAL_DAILY_LIMIT=600`, `STUDY_SYNC_ENABLED`, Brevo ops settings).
  - Live `accounts.db` (migrated additively & idempotently in place: adds `age_confirmed_18_plus`, `age_confirmed_at`, `erased_user_ids`, `last_allocated_user_id` high-water mark, and SQLite HWM triggers while preserving every existing legacy PBKDF2 and verified `scrypt$` account and `user_id`) and live `study_sync.db`.
  - Existing durable activation marker `/var/backups/language-guard-admin/public-beta-activated.marker` (`root:root`, `0600`).
  - Existing Brevo operational notification scripts/timers, `/var/backups/language-guard`, `language-guard-accounts-backup.timer`, `language-guard-sync-backup.timer`, `language-guard-sync-verify.timer`, `language-guard-health-report.timer`, and `/opt/language-guard-offbox`.
  - Desktop `v1.6.1` executable (no rebuild required).

## 2. Stage 1 — Pre-Upgrade Verification & Dark Upgrade (`PUBLIC_REGISTRATION_ENABLED=0`)

1. **Pull clean canonical `main` after PR #51 is approved & merged, and verify the exact merged commit SHA:**
   ```bash
   git fetch origin && git checkout main && git pull --ff-only origin main
   git rev-parse HEAD
   ```
   *(Verify `HEAD` matches the exact Tech Lead–approved PR #51 merge commit recorded in `.ai/current_state.md` before executing.)*
2. **Read-only pre-upgrade check on existing production state (do NOT rotate or overwrite existing secrets or Caddy):**
   - Verify `/var/backups/language-guard-admin/public-beta-activated.marker` exists (`root:root`, `0600`).
   - Verify `/etc/caddy/Caddyfile` still contains `header_up X-Real-IP {remote_host}` inside the `/api/*` `reverse_proxy 127.0.0.1:8765` block (`sudo grep -n -C 8 '127.0.0.1:8765' /etc/caddy/Caddyfile`). Do **not** overwrite `/etc/caddy/Caddyfile`.
   - Confirm `/opt/language-guard/.env` (mode `0600`, `guard:guard`) still has `PUBLIC_REGISTRATION_ENABLED=0`, `OPENAI_MODEL=gpt-6-luna`, `EMAIL_PROVIDER=resend`, `RESEND_API_KEY`, `OTP_HMAC_SECRET`, `AI_GLOBAL_DAILY_LIMIT=600`, `EMAIL_DAILY_LIMIT_REGISTER=60`, `EMAIL_DAILY_LIMIT_RECOVERY=30`, `TRUSTED_PROXY_IPS=127.0.0.1,::1`, and `AI_EMERGENCY_DISABLE=0`.
3. **Execute bounded Beta-to-Beta dark upgrade (signup stays disabled):**
   ```bash
   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --public-beta
   ```
   *(Omit `--set-model`; production already runs `gpt-6-luna`. Record the printed `backup=/var/backups/language-guard-admin/updates/<backup-id>` path for compatible Beta-to-Beta rollback if ever needed.)*
4. **Verify dark-upgrade baseline (signup still closed, existing accounts & services healthy):**
   - After the first sign-in, confirm `/opt/language-guard/accounts.identity-ledger.json` exists (`guard:guard`, `0600`) and `sudo journalctl -u language-guard.service` has no `account creation blocked` line. The first upgrade creates this file from the highest ID found in `accounts.db`, `study_sync.db`, `ai_quota.db` and `lemmatize_quota.db`; if one of them cannot be read, account creation stays blocked until it can.
   - Confirm `POST https://langstudyguard.com/api/register`, `/api/verify-email`, and `/api/resend-verification` all return HTTP `503`, **and record which layer answered**. From the VPS or the permitted Owner connection the body must be `Public registration is currently disabled.` (backend). From outside, the existing gate answers instead: `X-LSG-Gate: private` and `Public registration is currently closed.` (Caddy). See Section 3.4.
   - Confirm existing verified Public Beta accounts (`scrypt$`) and legacy PBKDF2 accounts still log in cleanly with unchanged `user_id`s, Desktop `v1.6.1` `session_still_valid()` consumes **0 rows** in `ai_quota.db`, Cloud Sync operates unchanged, and all 5 AI endpoints respond `200` on `gpt-6-luna`.
   - Confirm Caddy `X-Real-IP` forwarding remains intact at the Caddy boundary (client-spoofed `X-Forwarded-For` / `X-Real-IP` headers are ignored).

## 2A. Pinned Owner SSH Procedure — PR #51 Dark Upgrade (EXECUTED by the Owner, 2026-12-22)

**Completed; do not run blocks A–E again.** `main` has moved past this pin, and block B expects the PR #50 code. Block F (compatible rollback) stays available with backup `/var/backups/language-guard-admin/updates/20261222-085348-RuWYvM`.

Owner-only. Run the blocks in order, in one SSH session (`bash`), and stop at the first unexpected result. Nothing here opens registration, edits `.env` or Caddy, or changes the model. Blocks A and B only read production (B also writes a root-only baseline folder); block C is the upgrade.

**Pins**
- Deployed before this upgrade: `1bab9a279188065e33fb214b66cf3f9296d47e64` (PR #50)
- PR #51 merge commit, which fixes the product code: `f90176cadc05f693d65ce927205c2f834ace40a9`
- Final canonical `main`, deployed at that time: `7994dc59f4670c6636bc13382e2fa5bbfdfa3365`, the documentation commit directly on top of it.

**A. Pin the source** (in a clean root- or admin-owned checkout on the VPS; never one that `guard` can write to)
```bash
cd <CLEAN_ENGLISHAPP_CHECKOUT>
OLD=1bab9a279188065e33fb214b66cf3f9296d47e64
PRODUCT=f90176cadc05f693d65ce927205c2f834ace40a9
TARGET=7994dc59f4670c6636bc13382e2fa5bbfdfa3365
git fetch origin
[ "$(git rev-parse origin/main)" = "$TARGET" ] && echo MAIN_PIN_OK || echo "STOP: main is not the approved SHA"
git checkout --detach "$TARGET"
[ -z "$(git status --porcelain)" ] && echo TREE_CLEAN || echo "STOP: checkout is not clean"
git diff --quiet "$PRODUCT" "$TARGET" -- app tests deploy && echo PRODUCT_PIN_OK || echo "STOP: product code differs"
bash -n deploy/hetzner/deploy_lemmatize_update.sh && echo SYNTAX_OK
```

**B. Pre-upgrade checks and baseline** (no secret values are printed)
```bash
APP=/opt/language-guard
BASE=/var/backups/language-guard-admin/pr51-preupgrade
MARKER=/var/backups/language-guard-admin/public-beta-activated.marker
FILES="account_server.py account_store.py ai_quota.py ai_teacher.py app_environment.py auth_limits.py config.py email_sender.py languages.py lemmatize_quota.py sync_http.py ai/__init__.py ai/base.py ai/service.py ai/openai_provider.py"
for f in $FILES; do sudo cat "$APP/$f" | cmp -s - <(git show "$OLD:app/$f") || echo "STOP: $f is not the PR #50 version"; done; echo CODE_COMPARED
systemctl is-active language-guard.service caddy.service
sudo stat -c '%U:%G %a %n' "$MARKER" "$APP/.env"     # root:root 600, then guard:guard 600
sudo grep -E '^(PUBLIC_REGISTRATION_ENABLED|OPENAI_MODEL|EMAIL_PROVIDER|AI_GLOBAL_DAILY_LIMIT|AI_EMERGENCY_DISABLE|EMAIL_DAILY_LIMIT_REGISTER|EMAIL_DAILY_LIMIT_RECOVERY|TRUSTED_PROXY_IPS)=' "$APP/.env"
for k in OPENAI_API_KEY RESEND_API_KEY OTP_HMAC_SECRET; do sudo grep -qE "^$k=.+" "$APP/.env" && echo "$k present" || echo "STOP: $k missing"; done
sudo grep -n -C 8 '127.0.0.1:8765' /etc/caddy/Caddyfile     # must contain header_up X-Real-IP {remote_host}
systemctl list-timers 'language-guard*' --no-pager
df -h /var/backups /opt
sudo test -e "$APP/accounts.identity-ledger.json" && echo "STOP: a ledger already exists before PR #51"

db_state() { sudo -u guard /usr/bin/python3 -I - <<'PY'
import hashlib, sqlite3
db = sqlite3.connect("file:/opt/language-guard/accounts.db?mode=ro", uri=True)
ids = [row[0] for row in db.execute("SELECT id FROM users ORDER BY id")]
print("quick_check", db.execute("PRAGMA quick_check").fetchone()[0])
print("users", len(ids), "max_id", max(ids, default=0), "ids_sha256", hashlib.sha256(repr(ids).encode()).hexdigest())
PY
}
sudo install -d -o root -g root -m 0700 "$BASE"
sudo sha256sum /etc/caddy/Caddyfile "$APP/.env" "$MARKER" | sudo tee "$BASE/files.sha256" >/dev/null
db_state | sudo tee "$BASE/db.txt"
```
Continue only if there is no `STOP`, both services are `active`, `PUBLIC_REGISTRATION_ENABLED=0`, `OPENAI_MODEL=gpt-6-luna`, and `quick_check ok`.

**C. Dark upgrade, with the backup path captured**
```bash
set -o pipefail
sudo bash deploy/hetzner/deploy_lemmatize_update.sh --public-beta 2>&1 | sudo tee "$BASE/deploy.log"; echo "exit=$?"
BACKUP=$(sudo sed -n 's/^POST_DEPLOY_OK: .*backup=//p' "$BASE/deploy.log" | tail -1)
echo "$BACKUP" | sudo tee "$BASE/backup-path.txt"
sudo ls -la "$BACKUP" && sudo cat "$BACKUP/manifest.txt"
```
Do not add `--set-model`. Expect `exit=0`, `POST_DEPLOY_OK: mode=public-beta skip_caddy=1`, a non-empty path, 15 `REPLACED` lines and `accounts-pre-migration.db`. If the script fails after it starts copying, it rolls back by itself; keep `deploy.log`, stop and report. Do not run it again.

**D. Preserved state and closed registration**
```bash
sudo sha256sum -c "$BASE/files.sha256"               # Caddyfile, .env and marker all OK
db_state | sudo diff "$BASE/db.txt" - && echo ACCOUNTS_UNCHANGED
systemctl is-active language-guard.service caddy.service
systemctl list-timers 'language-guard*' --no-pager   # same timers as in B
for host in http://127.0.0.1:8765 https://langstudyguard.com; do for r in register verify-email resend-verification; do
  curl -s -o /dev/null -w "%{http_code} $host/api/$r\n" -X POST "$host/api/$r" -H 'Content-Type: application/json' -d '{}'
done; done                                           # all six must be 503 (status only: Section 3.4 shows which layer answered)
```

**E. Identity ledger.** The ledger is created the first time the new code opens `accounts.db`. Sign in once with an existing Owner account on the website or Desktop `v1.6.1`, then:
```bash
sudo stat -c '%U:%G %a %n' /opt/language-guard/accounts.identity-ledger.json     # guard:guard 600
sudo journalctl -u language-guard.service --since "1 hour ago" --no-pager | grep 'account creation blocked' && echo "STOP: ledger not trusted"
sudo -u guard /usr/bin/python3 -I - <<'PY'
import json, sqlite3
ledger = json.load(open("/opt/language-guard/accounts.identity-ledger.json", encoding="utf-8"))
db = sqlite3.connect("file:/opt/language-guard/accounts.db?mode=ro", uri=True)
linked = db.execute("SELECT value FROM schema_meta WHERE key = 'identity_ledger_id'").fetchone()
trigger = db.execute("SELECT 1 FROM sqlite_master WHERE type = 'trigger' AND name = 'trg_users_require_reserved_id'").fetchone()
max_id = db.execute("SELECT COALESCE(MAX(id), 0) FROM users").fetchone()[0]
ok = bool(linked and linked[0] == ledger["ledger_id"] and trigger and ledger["high_water_mark"] >= max_id)
print("high_water_mark", ledger["high_water_mark"], "max_id", max_id, "LEDGER_OK" if ok else "STOP: ledger check failed")
PY
```
Never create or edit the ledger by hand. If the check fails, leave registration closed and report. Then run the remaining baseline checks in Section 2 step 4 and leave `PUBLIC_REGISTRATION_ENABLED=0`.

**F. Compatible rollback, only if needed**
```bash
BACKUP=$(sudo cat /var/backups/language-guard-admin/pr51-preupgrade/backup-path.txt)
sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback "$BACKUP"     # same checkout, still at $TARGET
```
Expect `ACCOUNT_CREATION_GUARD_CHECKED`, then `ROLLBACK_COMPLETE`. If it stops with `no files were changed`, do not force it. PR #50 then runs in the restricted mode described in Section 5 step 3: no account creation, no erasure, no `accounts.db` restore. Never restore `accounts-pre-migration.db` as part of a rollback, and keep the identity ledger in place. Then repeat block D.

## 3. Stage 2 — Owner-Authorized Private Live Smoke for PR #51 (With Real Edge Access Restriction)

Setting `PUBLIC_REGISTRATION_ENABLED=1` alone does **not** make a live smoke private: the backend then accepts signups from everyone. A Caddy gate must keep the 3 signup endpoints closed to every connection except the Owner's for the whole smoke.

**Three separate controls. Verify each one on its own; none of them proves another.**

| | Control | Where | What proves it |
|---|---|---|---|
| A | Website visibility | Caddy website/preview routing (for example `handle @preview`) | A `GET` (not `HEAD`) of `/` and `/register/` from outside returns the intended HTML page (Section 3.4). Says nothing about `/api/*`. |
| B | Registration edge isolation | Caddy signup gate | From outside, all 3 endpoints return the gate's status **and** `X-LSG-Gate: private` **and** the closed-registration body. |
| C | Backend registration flag | `PUBLIC_REGISTRATION_ENABLED` in `/opt/language-guard/.env` | On the VPS, `http://127.0.0.1:8765` returns `503` `Public registration is currently disabled.` when off. |

A bare `503` is **not** evidence for B. The disabled backend also returns `503`, so a gate that does nothing looks closed until the moment the flag is enabled.

Private smoke is a test for one connection. It is not the public registration decision (Section 4). Deploying or revealing a website never authorizes registration, private or public.

### 3.1 Inspect the live routing first (read-only)

1. Confirm the durable activation marker is present: `sudo ls -la /var/backups/language-guard-admin/public-beta-activated.marker`. Never create, edit or remove it by hand, and never touch `accounts.identity-ledger.json` during a smoke.
2. Read the live file, including any imported file, before proposing any change. Do not paste its IP addresses into Git, issues or reports.
   ```bash
   caddy version
   sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
   sudo grep -nE 'import|order |handle|route|respond|reverse_proxy|X-LSG-Gate|X-Real-IP|remote_ip|client_ip|trusted_proxies|max_size|timeout|read_body' /etc/caddy/Caddyfile
   ```
3. Print the order Caddy really uses. Address ranges are counted, not shown:

```bash
sudo caddy adapt --config /etc/caddy/Caddyfile --adapter caddyfile 2>/dev/null | python3 -I -c '
import json, sys
def matcher(m):
    out = []
    for k, v in m.items():
        if k in ("remote_ip", "client_ip"): out.append("%s(%d ranges)" % (k, len(v.get("ranges", []))))
        elif k == "not": out.append("not[%s]" % " | ".join(matcher(x) for x in v))
        else: out.append("%s=%s" % (k, json.dumps(v)))
    return " & ".join(out)
def walk(routes, depth):
    for r in routes:
        when = " OR ".join(matcher(m) for m in r.get("match", [])) or "(everything)"
        names = [h["handler"] for h in r.get("handle", [])]
        print("  " * depth + "%s%s -> %s" % ("[%s] " % r["group"] if "group" in r else "", when, ", ".join(names)))
        for h in r.get("handle", []): walk(h.get("routes", []), depth + 1)
for name, s in json.load(sys.stdin)["apps"]["http"]["servers"].items():
    print(name, s.get("listen"), "trusted_proxies" if "trusted_proxies" in s else "no trusted_proxies"); walk(s.get("routes", []), 1)
'
```

   Routes with the same `[group]` label are mutually exclusive, and the **first match from the top wins**. The signup gate must be in the same group as, and above, every route that can proxy the 3 signup paths.
4. Check every site block and hostname that reaches `127.0.0.1:8765`. A gate in one site block does not protect another.

**Protected baseline (Owner-verified, 2026-12-22, Caddy v2.11.4, backend flag `0`).** The live file is valid and has `@signupBlocked` with its own `handle @signupBlocked`, a separate `handle @preview`, a fallback `handle` with `reverse_proxy`, and `header_up X-Real-IP {remote_host}`. The Owner observed:

| Request | Permitted Owner Wi-Fi | Outside (cellular) |
|---|---|---|
| `POST` to each of the 3 signup endpoints | `503` from the backend: `Public registration is currently disabled.` | `503` from Caddy: `X-LSG-Gate: private`, `Public registration is currently closed.` |
| `/` | `HEAD`: `200`, `text/html` | `GET`: `200`, `application/json`, `Language Guard account server is running.` |
| `HEAD /register/` | `200`, `text/html` | `501` from the backend, which does not implement `HEAD` |

- The existing gate and `@preview` are protected. **Never duplicate them, and never remove them as an automatic cleanup step.**
- The outside `GET /` result is the **preview fallback** reaching the backend's health answer. It is not the website, and the website is **not** publicly available.
- This covers the two connections tested with the flag at `0`. Still open: the complete matcher, IPv6, other networks, and isolation while the flag is `1`. Repeat 3.4 before every smoke.

### 3.2 Why placement alone is not enough

The former version of this section put a standalone `respond @matcher` "before" the API proxy. **Do not use that pattern.** Caddy does not run Caddyfile directives from top to bottom:

- **Different directives** run in Caddy's fixed order: `header` … `handle` … `respond` … `reverse_proxy`. Any matching `handle` therefore answers before a site-level `respond`, wherever `respond` is written. With `handle`-based API routing the old gate never ran and outside signups reached the backend. (It worked only next to a bare `reverse_proxy`.)
- **Sibling `handle` blocks** are mutually exclusive: only the first match runs. A block without a matcher is always sorted last. Blocks whose matcher has exactly one path are sorted most specific first. Any other matcher, including this gate's (three paths plus an address), **keeps its written order**. So the gate must be written above `handle /api/*` and above any other matched `handle` that can proxy `/api/*`, including `@preview`.
- **`route` blocks or a global `order` option** change these rules. That is why 3.1 step 3 reads the adapted result.
- **The marker must be set inside the gate's own `handle`.** A site-level `header @matcher X-LSG-Gate private` is also added to responses that come from the backend, which would make a broken gate look correct.

### 3.3 Reuse the existing gate, or add one

- **A signup gate exists (the live case): preserve and reuse it. Do not add a second one.** Confirm that its matcher covers exactly `/api/register`, `/api/verify-email` and `/api/resend-verification`. If it has no Owner exception, or an old address, change only that one line in the existing matcher.
- **No gate exists:** add this one inside the existing site block, above every matched `handle` that can proxy `/api/*`:
  ```caddy
  @signupBlocked {
      path /api/register /api/verify-email /api/resend-verification
      not remote_ip <OWNER_PUBLIC_IPV4>/32
  }
  handle @signupBlocked {
      header Content-Type "application/json; charset=utf-8"
      header Cache-Control "no-store"
      header X-LSG-Gate "private"
      respond `{"error":"Public registration is currently closed."}` 503
  }
  ```
  If the site proxies with a bare `reverse_proxy` and has no `handle` blocks, this block still works, because `handle` runs before `reverse_proxy`. If it uses `route`, stop and ask the Tech Lead.
- **IPv4 and IPv6.** `remote_ip` compares one address family at a time. An Owner connection that uses IPv6 does not match an IPv4 `/32` and is blocked, which is the safe direction. Either test with `curl -4` and an IPv4-only connection, or add the Owner's exact IPv6 address as `/128` on the same `not remote_ip` line. Do not allow a wider range. Check `dig +short A langstudyguard.com` and `dig +short AAAA langstudyguard.com`.
- **Proxy topology.** `remote_ip` and `{remote_host}` are the address that connects **directly** to Caddy. This gate is valid only while clients connect straight to Caddy. If the DNS answers belong to a CDN or load balancer, or `trusted_proxies` is configured, stop: allowing the proxy's address would open signup to everyone behind it. Never decide access from a client-supplied `X-Forwarded-For` or `X-Real-IP`. The backend must keep trusting only loopback (`TRUSTED_PROXY_IPS=127.0.0.1,::1`).
- **Shared addresses.** With carrier NAT, a VPN or shared Wi-Fi, other people have the same public IP and would pass the gate. Use a connection whose address only the Owner uses.
- **Leave unchanged:** `header_up X-Real-IP {remote_host}`, API routing, `request_body max_size`, server and proxy timeouts, website routes, and the `@preview` restriction **for the whole private OTP smoke**. The Owner opens the website through the preview on the permitted connection; outsiders keep getting the backend fallback on `GET /`, which health monitoring also reads (`HEALTH_PUBLIC_URL` expects `Language Guard account server is running.`).

If a change is needed, back up, edit, validate, repeat 3.1 step 3, and only then reload:
```bash
sudo install -o root -g root -m 0600 /etc/caddy/Caddyfile /var/backups/language-guard-admin/Caddyfile.pre-smoke.bak
sudoedit /etc/caddy/Caddyfile
sudo diff /var/backups/language-guard-admin/Caddyfile.pre-smoke.bak /etc/caddy/Caddyfile     # only the intended lines
sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile && sudo systemctl reload caddy
```

### 3.4 Prove isolation while the backend flag is still `0`

`{}` creates no account and sends no email in any state. Define this in each shell that runs a check:
```bash
signup_probe() {  # usage: signup_probe -4 https://langstudyguard.com
  for r in register verify-email resend-verification; do
    echo "== $r"
    curl "$1" -sS -i --max-time 10 -X POST "$2/api/$r" -H 'Content-Type: application/json' -d '{}' \
      | tr -d '\r' | grep -iE '^HTTP/|^x-lsg-gate:|^cache-control:|^content-type:|^\{'; echo
  done
}
```

| Run from | Command | Required for **all three** endpoints |
|---|---|---|
| VPS loopback (control C) | `signup_probe -4 http://127.0.0.1:8765` | `503`, no `X-LSG-Gate`, `Public registration is currently disabled.` |
| Known non-Owner connection (control B), for example a phone on mobile data with Wi-Fi and VPN off | `signup_probe -4 https://langstudyguard.com` | The gate's status (`503`), `X-LSG-Gate: private`, `Cache-Control: no-store`, JSON content type, and the gate's closed-registration body |
| The same, over IPv6 | `signup_probe -6 https://langstudyguard.com` | The same gate response. If there is no AAAA record or no IPv6 connection, record "not applicable" or "not tested", never "passed" |
| Permitted Owner connection | `signup_probe -4 https://langstudyguard.com` | `503`, **no** `X-LSG-Gate`, `Public registration is currently disabled.` This proves the Owner reaches the backend |

- Confirm that the outside connection really has a different public address from the Owner's.
- If an existing gate uses a different status or body, write down the exact intended values from the Caddyfile first and compare with those. The marker is required in every case.
- Always record the connection, method, status, content type, `X-LSG-Gate` and body. Never infer the layer from the status:

  | `503` profile | Answered by | Expected from |
  |---|---|---|
  | No `X-LSG-Gate`, `Public registration is currently disabled.` | Backend, flag off | VPS loopback and the permitted Owner connection |
  | `X-LSG-Gate: private`, `Public registration is currently closed.` | Caddy private gate | Every other connection |

- The backend profile from outside means the request **passed the gate**. That is a failure, even though it is a `503`. The gate profile on the Owner connection means the smoke cannot run from there.
- From outside, also confirm that `/api/login`, `/api/session`, `/api/password-reset/request`, `/api/sync/*` and the AI routes still answer from the backend without the marker. The Owner's 2026-12-22 checks did not cover these.
- **Website visibility (control A)** is checked separately, with `GET`:
  ```bash
  for p in / /register/; do
    curl -4 -sS --max-time 10 -o /tmp/page -w "$p %{http_code} %{content_type}\n" "https://langstudyguard.com$p"; head -c 300 /tmp/page; echo
  done
  ```
  During the private stage, outside `GET /` must still return the backend JSON. The website counts as publicly available only when both pages return `200`, `text/html` **and the intended page content**, including the 18+ signup text on `/register/`. Backend JSON with `200`, a redirect, other HTML, or any `HEAD` result does not count.

**Stop here if anything differs.** Leave the flag at `0`.

### 3.5 Enable the backend and prove isolation again

1. Only after every row of 3.4 passes, and with Owner authorization for this smoke: set `PUBLIC_REGISTRATION_ENABLED=1` in `/opt/language-guard/.env` and run `sudo systemctl restart language-guard.service`.
2. **Before any real signup**, repeat the outside probe. All 3 endpoints must still return the full gate response. HTTP `400` from outside means signup is open to the public: go to 3.7 at once.
3. Run the Owner probe. All 3 endpoints must now return HTTP `400` without the marker (the backend rejects `{}`).
4. Repeat the outside probe after every Caddy reload or backend restart, and at the end of the smoke. Keep the gate in place for as long as the flag is `1`.

### 3.6 Run the 6 live checks

Run them from the permitted Owner connection with a dedicated Owner test email, never modifying or deleting real learner accounts. Keep both the signup gate and the `@preview` restriction in place throughout. Check 3 needs the coordinated 18+ website staged behind the preview; the build staged on 2026-12-22 is the older 16+ one, so until then check 3 stays pending.

| # | Check | Verification Steps | Expected Pass Criteria |
|---|-------|--------------------|------------------------|
| 1 | **18+ gate, data minimization & Resend OTP** | (a) `POST /api/register` omitting `age_confirmed_18_plus` or with `false` → HTTP `400`, 0 emails; (b) `POST /api/register` with `date_of_birth` → HTTP `400`; (c) `POST /api/register` with Owner test email + password (`>=10` chars) + `"age_confirmed_18_plus": true`. | Unconfirmed/DOB payloads rejected `400`; valid 18+ signup returns `200` (`tx_id`); real email arrives from `LangStudyGuard <noreply@notify.langstudyguard.com>` (`reply-to: mrbin12192003@gmail.com`), 6-digit OTP, DKIM/SPF PASS, zero tracking links. |
| 2 | **Registration, verification & pause check** | (a) Verify wrong OTP (`400`) then valid OTP (`200`); (b) check `SessionObject` includes `"age_confirmed_18_plus": true` and UTC `"age_confirmed_at"`; (c) repeat `/api/register` on same email → identical `200` privacy-preserving shape, 0 emails; (d) verify `/api/resend-verification` returns uniform `200` within cooldown. | Verified test account gets `email_verified: true`, `age_confirmed_18_plus: true`, `plan_tier: "beta_pilot"`, `ai_enabled: true`, `sync_enabled: true`. |
| 3 | **Same account on 18+-updated Website + Desktop `v1.6.1`** | Log in with the newly registered email + password on `langstudyguard.com` (coordinated 18+ website release) AND in installed Desktop `v1.6.1`. | Exact same `user_id` on both; Desktop `session_still_valid()` succeeds with **0 rows** added to `ai_quota.db`; existing PR #50 and legacy PBKDF2 accounts still log in cleanly. |
| 4 | **Password reset & session revocation** | Request `/api/password-reset/request` → confirm `/api/password-reset/confirm` with new password. Test old Web + old Desktop `v1.6.1` tokens. | Both old tokens immediately return `401`; new password logs in cleanly on both Website and Desktop `v1.6.1`. |
| 5 | **Cloud Sync & all 5 AI features (`store=False`)** | With the test account, sync a test word and exercise `/api/grade`, `/api/reading`, `/api/listening`, `/api/enrich`, and `/api/lemmatize`. | Cloud Sync round-trips cleanly (`study_sync.db` separate from `accounts.db`); all 5 AI endpoints return valid `200` on `gpt-6-luna` with `store=False` and zero stored completions in OpenAI Dashboard. |
| 6 | **Rate limits, AI kill switch & ops timers** | (a) Confirm `AI_GLOBAL_DAILY_LIMIT=600` in `.env` and test `AI_EMERGENCY_DISABLE=1` briefly (`503` on AI while `/api/session` stays `200`, then reset to `0` and restart); (b) check `systemctl list-timers 'language-guard*'`; (c) confirm Owner OpenAI billing enforcement settings directly in OpenAI Dashboard (never assume an unverified dollar cap is enforced). | `429` rate limits, `503` kill switch, Brevo ops alerts, `/etc/caddy/Caddyfile` website routing, and all backup/health timers remain healthy and untouched. |

### 3.7 Unexpected behaviour: close the backend first

1. Set `PUBLIC_REGISTRATION_ENABLED=0` in `/opt/language-guard/.env` and run `sudo systemctl restart language-guard.service`.
2. On the VPS, `signup_probe -4 http://127.0.0.1:8765` must return `503` `Public registration is currently disabled.` for all 3 endpoints. If it does not, keep every gate and run `sudo systemctl stop language-guard.service`. This also stops login, Sync and AI.
3. Only after closure is verified may any gate or Caddyfile change be reverted. Never remove a gate as the first reaction.
4. Keep the activation marker, `accounts.db` and the identity ledger as they are. Do not roll back or restore a database for a routing problem. Record what happened and report to the Tech Lead.

## 4. Stage 3 — Explicit Public Activation Gate (or Return to Paused State)

A passed private smoke is **not** a decision to open registration, and neither is a website release. The default after a smoke is to return to the paused state.

- **Return to the paused state (default):**
  1. Set `PUBLIC_REGISTRATION_ENABLED=0` in `/opt/language-guard/.env` and run `sudo systemctl restart language-guard.service`.
  2. Verify closure on the VPS: `signup_probe -4 http://127.0.0.1:8765` returns `503` `Public registration is currently disabled.` for all 3 endpoints. Do this **before** touching any gate.
  3. **Keep the signup gate and the preview restriction that existed before the smoke.** Undo only a change made for this smoke and recorded as such (compare with `Caddyfile.pre-smoke.bak`). If there is one, validate (`sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile`) and reload (`sudo systemctl reload caddy`). If nothing was changed, do not touch Caddy.
  4. Check both `503` profiles again (Section 3.4): backend-disabled from the Owner connection, private gate from outside. Confirm that `/var/backups/language-guard-admin/public-beta-activated.marker` is intact.
- **Open publicly only if ALL of these hold:** all 6 Stage 2 checks pass, the coordinated 18+ `langstudyguard-web` release is independently accepted and passes the outside HTML content check in Section 3.4, and the Owner gives a **separate, explicit approval for public registration** that names the gate to be removed. Lifting the `@preview` restriction is its own Owner decision. If the preview still blocks the content check, public availability is not verified: do not open signup and do not weaken the check. Before the website replaces the outside `GET /` answer, the Owner must also decide what health monitoring reads.
  1. If registration was paused after the smoke, repeat Sections 3.4 and 3.5 with the gate in place. Then confirm `PUBLIC_REGISTRATION_ENABLED=1` in `/opt/language-guard/.env` (`language-guard.service` active) and durable marker intact.
  2. Under that approval, back up the Caddyfile, then remove **only** the signup gate (the `@signupBlocked` matcher and its `handle`), preserving `header_up X-Real-IP {remote_host}` and all website/API routing. Validate with `sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile`, repeat Section 3.1 step 3, and reload with `sudo systemctl reload caddy`.
  3. From outside, confirm the marker is gone, public `/api/register` enforces `"age_confirmed_18_plus": true` (`{}` returns `400`), and the website signup flow is live. On anything unexpected, follow Section 3.7.
  4. Record the live upgrade & verification checkpoint in `.ai/current_state.md` and `.ai/agent_playbook/ACTIVE_HANDOFF.md`, then run Personal AI Brain sync (`sync-brain.cmd`).

## 5. Stage 4 — Pause, Emergency Controls & Compatible Beta-to-Beta Recovery Policy

**CRITICAL INVARIANT:** Production already has `/var/backups/language-guard-admin/public-beta-activated.marker` and verified Public Beta accounts. Downgrading to any **pre-Public-Beta** backend is **PERMANENTLY FORBIDDEN** and fails closed (`ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE`). The removed `--keep-account-store` flag is also rejected fail-closed.

1. **Pause new public signups immediately (non-destructive, preferred incident control):**
   - Set `PUBLIC_REGISTRATION_ENABLED=0` in `/opt/language-guard/.env` and run `sudo systemctl restart language-guard.service`.
   - Verify closure on the VPS as in Section 3.7 step 2 **before** changing or removing any Caddy signup gate.
   - Immediately blocks `/api/register`, `/api/verify-email` (including previously pending registrations), and `/api/resend-verification` (`503`) while keeping existing PBKDF2 and `scrypt` logins, password recovery, Cloud Sync, and AI 100% online.
2. **Stop AI spending immediately (non-destructive kill switch):**
   - Set `AI_EMERGENCY_DISABLE=1` in `/opt/language-guard/.env` and restart `language-guard.service`. All 5 AI routes fail closed (`503`) while auth and Cloud Sync stay online.
   - Server-side `AI_GLOBAL_DAILY_LIMIT=600` (`ai_quota.db`) and `AI_EMERGENCY_DISABLE=1` are the verified application-layer spending controls. Do **not** treat an unverified OpenAI dollar budget (e.g. \$50) as a verified hard cap unless billing enforcement is explicitly confirmed in the OpenAI Dashboard.
3. **Compatible Public-Beta-to-Public-Beta rollback (e.g. deployed PR #51 back to PR #50 `1bab9a279188`):**
   ```bash
   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback /var/backups/language-guard-admin/updates/<backup-id>
   ```
   - Stops `language-guard.service` before inspecting state; validates that the backup preserves `ai_quota.py`, `auth_limits.py`, `scrypt$` `account_store.py`, and guarded `account_server.py`; restores only the backed-up code files; verifies the **actual** backed-up `OPENAI_MODEL` (`gpt-6-luna`); preserves live `accounts.db`, `study_sync.db`, all `user_id`s (including post-upgrade accounts and additive columns/triggers), `.env` secrets, Caddyfile, and durable activation marker.
   - **PR #50 after a rollback is a restricted recovery mode.** Existing accounts can sign in, sync and reset passwords. Web sign-up (`/api/verify-email`) and `account_server.py add` cannot create an account: a trigger inside `accounts.db` aborts the insert, whatever `PUBLIC_REGISTRATION_ENABLED` says. PR #50 reports this as "account already exists" / "could not be completed". The script prints `ACCOUNT_CREATION_GUARD_CHECKED`, or stops with `no files were changed` if it cannot confirm the trigger.
   - **Do not erase an account while PR #50 is running.** PR #50 has no erasure code. Raw SQL is not blocked by the database, is unsupported, and leaves companion data behind. Deploy PR #51 or later first; creation and erasure then work again.
   - **Do not restore an `accounts.db` snapshot while PR #50 is running.** PR #50 does not read the identity ledger, and a snapshot from before PR #51 has no trigger. Deploy PR #51 or later first.
   - **NEVER restore `accounts-pre-migration.db` during ordinary rollback.** `accounts-pre-migration.db` (`root:root`, `0600`, excluded from `manifest.txt`) is strictly a last-resort disaster archive for catastrophic SQLite file corruption.
4. **Preferred recovery after public activation:** Keep `PUBLIC_REGISTRATION_ENABLED=0` and/or `AI_EMERGENCY_DISABLE=1` as needed and deploy a targeted forward fix via `--public-beta`.

## 6. Retention Classification & Safe Manual GDPR Access / Deletion Procedure

> Workflow, deadlines, identity checks, breach steps, measured retention gaps and the archive-removal procedure: [GDPR_OPERATIONS.md](GDPR_OPERATIONS.md) (Tech Lead accepted, 2026-12-22). This section keeps the exact erasure and restore commands.

- **Controller & Contact:** Independent individual developer in the Netherlands (`privacy@langstudyguard.com`). Signed DPAs (Hetzner, Resend, OpenAI — executed 2026-12-21) and private controller details are stored offline by the Owner and **never** committed to Git.
- **Exact Retention Classification (Never conflate count-based, time-based, archive, and processor retention):**
  1. **Rolling local database backups — COUNT-BASED retention (NOT guaranteed 14-day wall-clock expiry):**
     - `deploy/hetzner/backup_accounts.py` retains the **14 newest** `0600` SQLite snapshots (`KEEP = 14`) in `/var/backups/language-guard`. If the backup timer runs less than daily or is paused/triggered manually, older snapshots can remain on disk longer than 14 calendar days. Do **not** claim all backups automatically expire within 14 calendar days unless time-based pruning is implemented and verified.
  2. **Actual time-based pruning (verified in source code):**
     - `ai_quota.db` (`ai_window_hits`, `ai_daily_user_usage`, `ai_daily_route_usage`, `ai_daily_combined_usage`), `lemmatize_quota.db` (`window_hits`, `daily_user_usage`, `daily_global_usage`), and `auth_limits.db` (`email_daily_usage`): daily counters older than **14 days** (`keep_days=14`) are pruned by the next successful request of that kind, so a quiet service keeps them longer. Request times are pruned after their 60-second window in the same way.
     - `auth_limits.db` (`auth_hits`): stores SHA-256 bucket digests only and prunes expired timestamps only when the **same** bucket is used again. A bucket that is never used again is not pruned.
     - `pending_registrations`: expired rows older than **24 hours** past expiry are pruned only when a later registration with a new email starts, so not while registration is closed.
     - **Daily clean-up on production since 2026-12-23:** removes the expired rows of all tables above and the expired codes and sessions below, whatever the later activity. Values: [GDPR_OPERATIONS.md](GDPR_OPERATIONS.md) Section 1.4.
     - **Not pruned by the service itself:** used or expired `password_reset_codes`, expired `sessions`, and `data_requests` (`data_requests` only by erasure). Still open: [GDPR_OPERATIONS.md](GDPR_OPERATIONS.md) Section 1.3.
  3. **Offsite backups (Phase 18B.9):**
     - Currently **PAUSED / NOT CONFIGURED** (Google Drive not configured; no active offsite upload schedule).
  4. **Root-owned pre-migration / deployment archives:**
     - `/var/backups/language-guard-admin/updates/<backup-id>/accounts-pre-migration.db` (`root:root`, `0600`, excluded from `manifest.txt`) is **NOT automatically rotated** by `backup_accounts.py`. Owner rule: remove the archive manually **30 days after the deployment was verified as successful**, unless a documented recovery, security or legal hold applies. For PR #51 that is **2027-01-21**. Follow [GDPR_OPERATIONS.md](GDPR_OPERATIONS.md) Section 5; no automatic removal.
  5. **OpenAI processor handling (three distinct controls):**
     - **Data sharing / training:** Disabled across all three categories in OpenAI org settings (Owner-verified 2026-12-21).
     - **API content storage:** Disabled via explicit `store=False` in `OpenAIProvider._build_chat_kwargs()` on official OpenAI endpoints (zero account PII, passwords, OTPs, or tokens sent in AI payloads).
     - **Abuse-monitoring retention:** Standard OpenAI API abuse-monitoring retention (governed by OpenAI's executed DPA and API data-usage policy) still applies independently of `store=False` and data-sharing settings; Privacy Notice disclosures must reflect this accurately rather than claiming "zero retention".
- **GDPR Article 12 Response Deadline & Request Intake:**
  - Statutory deadline: **one month** from receipt of a valid request (with applicable GDPR Article 12(3) extension/legal exceptions documented in the Privacy Notice).
  - **Operational note:** `POST /api/account/data-request` records a row in `accounts.db::data_requests` (`status='received'`, rate-limited `5/24h` per `user_id`) and returns `privacy@langstudyguard.com` (the earlier personal address until the [contact migration](../plans/BACKEND-ZOHO-CONTACT-MIGRATION.md) is deployed), but does **not** automatically email the Owner. Owner must run a regular weekly check (read-only) in addition to reading `privacy@langstudyguard.com` and the earlier mailbox:
    ```bash
    sudo -u guard sqlite3 -readonly /opt/language-guard/accounts.db \
      "SELECT id, user_id, request_type, status, created_at FROM data_requests WHERE status != 'completed' ORDER BY id;"
    ```
  - **Identity verification & secure handling:** For email-only requests (not authenticated via `/api/account/data-request`), verify requester ownership via the verified account email before disclosing or erasing data. Deliver access exports securely (never via unencrypted public links) and delete temporary export files immediately after delivery.
- **Safe Manual Access Export Procedure:**
  - Read-only export for verified `USER_ID`:
    - `accounts.db`: `users` row (excluding `password_hash` and `salt`), `data_requests` rows (excluding OTP hashes/salts and raw bearer session tokens).
    - `study_sync.db`: `vocabulary_entities`, `vocabulary_changes`, `learning_attempts`, `user_progress`, `progress_changes`, and `sync_meta` (`key = 'user_preferences_v1:<USER_ID>'`).
    - `ai_quota.db` & `lemmatize_quota.db`: pseudonymous daily/window usage rows for `user_id`.
  - Mark fulfilled request in `accounts.db`: `UPDATE data_requests SET status = 'completed' WHERE id = <REQ_ID>;`.
- **Safe Manual Erasure Procedure (offline, retryable):**
  - **NEVER** erase an account with bare `DELETE FROM users WHERE id = ?`: it leaves companion data behind. (The ID would still not be reused.)
  - Replace `USER_ID` and `ACCOUNT_EMAIL_OR_USERNAME`. The command refuses to run while the service is active, refuses an ID that does not belong to that account, and exits non-zero unless the erasure is complete:
    ```bash
    sudo systemctl stop language-guard.service
    systemctl is-active --quiet language-guard.service && echo "STOP: service is still running" || \
    sudo -u guard /opt/language-guard/venv/bin/python -c "
    import sys; sys.path.insert(0, '/opt/language-guard')
    import account_store
    result = account_store.erase_account_records(
        USER_ID,
        expected_identifier='ACCOUNT_EMAIL_OR_USERNAME',
        folder='/opt/language-guard',
        sync_db_path='/opt/language-guard/study_sync.db',
        ai_quota_db_path='/opt/language-guard/ai_quota.db',
        lemmatize_quota_db_path='/opt/language-guard/lemmatize_quota.db',
        auth_limits_db_path='/opt/language-guard/auth_limits.db',
    )
    print(result); sys.exit(0 if result['complete'] else 1)
    "
    ```
    If `STUDY_SYNC_DIR`, `AI_QUOTA_DIR`, `LEMMATIZE_QUOTA_DIR` or `AUTH_LIMITS_DIR` is set in `.env`, use those paths. If a database was never created, pass `absent_databases=('lemmatize_quota',)` (names: `study_sync`, `ai_quota`, `lemmatize_quota`, `auth_limits`) instead of its path.
  - Only after `'complete': True`: copy the ledger (below), then `sudo systemctl start language-guard.service`.
  - **If it fails:** nothing is reported complete. Keep the service stopped, repair the database named in the error, and run the same command again. A missing or corrupt database, or an identity ledger that is missing, damaged, foreign or older than the data, is caught before anything is deleted: put the correct file back and run the same command. If a later step fails, the account and its sessions are already gone, and `erasure_journal` keeps the hashed `auth_limits` bucket keys (never the email) so the retry finds everything. `account_store.list_pending_erasures()` lists unfinished ones. Running a completed erasure again is harmless.
  - The five databases are separate files, so this is **not** atomic across them; it is ordered to be repeatable. Stopping the service is what prevents concurrent writes. The final check detects rows written before it runs, not after.
- **Identity ledger (`/opt/language-guard/accounts.identity-ledger.json`):**
  - Holds the highest user ID ever allocated plus erased IDs and times. These are **pseudonymous operational records**, not anonymous data.
  - Never edit, delete or restore it together with `accounts.db`. The rolling backups do not include it.
  - Keep a root-only copy, taken while the service is stopped: `sudo install -o root -g root -m 0600 /opt/language-guard/accounts.identity-ledger.json /var/backups/language-guard-admin/`. A copy is only as good as its date: it does not know about accounts created after it was taken.
- **Disaster Restore Procedure (mandatory after restoring `accounts.db` or any companion database):**
  1. Keep `language-guard.service` **stopped**, with PR #51 or later deployed.
  2. Restore the snapshot over `accounts.db` (remove the old `accounts.db-wal` and `accounts.db-shm`). **Leave the live identity ledger in place.**
  3. Run this in the same way as the erasure command, with the same five paths and without `USER_ID` or `expected_identifier`: `account_store.reconcile_after_restore(folder=..., sync_db_path=..., ai_quota_db_path=..., lemmatize_quota_db_path=..., auth_limits_db_path=...)`.
  4. It raises the ID boundary to the ledger's value and erases every recorded erased ID again. Start the service only if it returns `'complete': True`.
  5. If it raises `ErasureIncompleteError`, the service stays stopped. If the message says `auth_limits (run again after ... UTC)`, see the `auth_limits.db` policy below.
  6. If it raises `IdentityRecoveryError`, the ledger is missing, damaged, foreign or older than the data. Do not start public sign-up and do not recreate the ledger by hand. There is deliberately no bypass: this needs an Owner and Tech Lead decision.
- **`auth_limits.db` restore policy:**
  - **Do not restore an old `auth_limits.db`.** It holds only short-lived rate-limit counters and is not in the rolling backups. Keep the live file.
  - Its rows are hashes of names and emails. After an erasure completes, those identifiers are gone on purpose, so an old copy cannot be searched for the erased person. Each finished erasure leaves a receipt (user ID and time only) in the live file; an old copy has no receipt.
  - If an old copy was restored, the recovery command removes only hits older than 24 hours, the longest rate-limit window, which no longer limit anything. If newer hits from before the erasure remain, it refuses and prints the time from which it can succeed. Keep the service stopped until then (at most 24 hours after the last such hit) and run it again. A copy more than 24 hours old finishes at once.
  - Starting from an empty `auth_limits.db` instead would avoid the wait, but resets every login, OTP and email limit, including the daily email cap. That needs Owner and Tech Lead approval first.
  - The same applies to an account whose row was deleted with raw SQL: its name is unknown, so the erasure reports `auth_limits` as pending until the hits expire.
- **If account creation is refused in normal operation** (`/api/verify-email` returns `503`, or `account_server.py add` ends with `IdentityRecoveryError`): the ledger is missing or older than the data, or a companion database cannot be read. Existing accounts keep working. Do not edit the ledger; restore the live one, repair the named database, or follow the disaster restore procedure.
- **What disaster recovery does not guarantee:**
  - If the whole server is lost, the ledger is lost with it. An old root-only copy is refused when the restored data proves it is stale, but a stale copy that nothing contradicts cannot be detected. That includes a missing account whose only traces were in `auth_limits.db`, which has no user IDs.
  - Restoring a snapshot from before PR #51 onto a server with no ledger looks like a first upgrade. The only protection then is the highest ID in the companion databases.
  - A restored snapshot also brings back passwords, sessions and permissions as they were at that time. Accounts created after the snapshot are lost; their IDs stay retired.
  - Erased data stays in older snapshots until they are rotated or removed (see the retention classes above).
