#!/bin/bash
# Safe, bounded production update for /api/lemmatize + persistent quota + Caddy edge timeouts.
# Preserves /opt/language-guard/.env, accounts.db, study_sync.db, STUDY_SYNC_ENABLED,
# all systemd backup/health timers, and /opt/language-guard-offbox untouched.
#
# Usage on the Hetzner VPS (from a clean checkout of canonical main):
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh langstudyguard.com
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run with sudo."
  exit 1
fi

DOMAIN="${1:-langstudyguard.com}"
if [[ -z "${DOMAIN}" || "${DOMAIN}" == *" "* ]]; then
  echo "Usage: sudo bash deploy/hetzner/deploy_lemmatize_update.sh <domain>"
  exit 1
fi

SRC="$(cd "$(dirname "$0")/../.." && pwd)"
APP_DIR="/opt/language-guard"
APP_USER="guard"

if [[ ! -d "${APP_DIR}" || ! -x "${APP_DIR}/venv/bin/python" ]]; then
  echo "Existing installation not found under ${APP_DIR}. Use setup.sh for fresh provisioning."
  exit 1
fi

# Exact bounded Python closure updated for /api/lemmatize + persistent quota.
FILES=(
  account_server.py
  ai_teacher.py
  config.py
  languages.py
  lemmatize_quota.py
  ai/__init__.py
  ai/base.py
  ai/service.py
  ai/openai_provider.py
)

for rel in "${FILES[@]}"; do
  if [[ ! -f "${SRC}/app/${rel}" ]]; then
    echo "Missing source file: ${SRC}/app/${rel}"
    exit 1
  fi
done

# Back up previous copies inside /var/backups/language-guard/server-updates/<timestamp>
STAMP="$(date -u +%Y%m%d-%H%M%S)"
BACKUP_DIR="/var/backups/language-guard/server-updates/${STAMP}"
mkdir -p "${BACKUP_DIR}/ai"
for rel in "${FILES[@]}"; do
  if [[ -f "${APP_DIR}/${rel}" ]]; then
    cp -p "${APP_DIR}/${rel}" "${BACKUP_DIR}/${rel}"
  fi
done
if [[ -f /etc/caddy/Caddyfile ]]; then
  cp -p /etc/caddy/Caddyfile "${BACKUP_DIR}/Caddyfile"
fi

# Copy new modules and verify SHA-256
for rel in "${FILES[@]}"; do
  mkdir -p "${APP_DIR}/$(dirname "${rel}")"
  cp "${SRC}/app/${rel}" "${APP_DIR}/${rel}"
  chown "${APP_USER}:${APP_USER}" "${APP_DIR}/${rel}"
  chmod 0644 "${APP_DIR}/${rel}"
  src_sum="$(sha256sum "${SRC}/app/${rel}" | awk '{print $1}')"
  dst_sum="$(sha256sum "${APP_DIR}/${rel}" | awk '{print $1}')"
  if [[ "${src_sum}" != "${dst_sum}" ]]; then
    echo "Checksum mismatch for ${rel}"
    exit 1
  fi
  echo "VERIFIED ${rel} ${dst_sum}"
done

# Import smoke check under guard user without touching study_sync.db or lemmatize_quota.db
su -s /bin/bash "${APP_USER}" -c "cd '${APP_DIR}' && '${APP_DIR}/venv/bin/python' -c 'import account_server, lemmatize_quota; print(\"IMPORT_OK\")'"

# Validate and install hardened Caddyfile
TMP_CADDY="$(mktemp)"
trap 'rm -f "${TMP_CADDY}"' EXIT
sed "s/TEN_MIEN/${DOMAIN}/g" "${SRC}/deploy/hetzner/Caddyfile" > "${TMP_CADDY}"
caddy validate --config "${TMP_CADDY}" --adapter caddyfile
install -m 0644 "${TMP_CADDY}" /etc/caddy/Caddyfile

# Restart account server and reload Caddy
systemctl restart language-guard.service
systemctl reload caddy || systemctl restart caddy

sleep 1
systemctl is-active --quiet language-guard.service
systemctl is-active --quiet caddy.service

# Post-deploy checks (local health + unauthenticated 401 on /api/lemmatize)
curl -fsS http://127.0.0.1:8765/
echo ""
HTTP_401="$(curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8765/api/lemmatize -H 'Content-Type: application/json' -d '{"word":"huis","sentence":"","language":"nl","native":"vi"}')"
if [[ "${HTTP_401}" != "401" ]]; then
  echo "Expected 401 for unauthenticated /api/lemmatize, got ${HTTP_401}"
  exit 1
fi
echo "POST_DEPLOY_OK: language-guard=active caddy=active /api/lemmatize(unauth)=401 backup=${BACKUP_DIR}"
