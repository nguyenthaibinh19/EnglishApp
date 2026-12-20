#!/bin/bash
# Safe, bounded production update for /api/lemmatize + persistent quota + Caddy edge timeouts.
# Preserves /opt/language-guard/.env, accounts.db, study_sync.db, STUDY_SYNC_ENABLED,
# all systemd backup/health timers, and /opt/language-guard-offbox untouched.
#
# Production usage on the Hetzner VPS (from a clean checkout of canonical main):
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh langstudyguard.com
#
# Manual rollback to a previously recorded backup directory:
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback /var/backups/language-guard/server-updates/<timestamp>
set -euo pipefail

SRC="$(cd "$(dirname "$0")/../.." && pwd)"
APP_DIR="/opt/language-guard"
BACKUP_ROOT="/var/backups/language-guard/server-updates"
CADDYFILE_PATH="/etc/caddy/Caddyfile"
APP_USER="guard"
PY_BIN="${APP_DIR}/venv/bin/python"
TEST_MODE=0
FAIL_STAGE=""
MODE="deploy"
DOMAIN="langstudyguard.com"
ROLLBACK_DIR=""

# Exact bounded Python closure updated for /api/lemmatize + persistent quota.
# Includes app_environment.py (imported at top level by config.py) and lemmatize_quota.py.
FILES=(
  account_server.py
  ai_teacher.py
  app_environment.py
  config.py
  languages.py
  lemmatize_quota.py
  ai/__init__.py
  ai/base.py
  ai/service.py
  ai/openai_provider.py
)

# Pre-existing peer modules expected to remain in APP_DIR (never overwritten by this update).
REQUIRED_EXISTING_PEERS=(
  account_store.py
  sync_http.py
  sync_store.py
  listening.py
  listening_content.py
  reading_schema.py
  text_utils.py
  vocab_identity.py
  vocabulary_model.py
)

while [[ $# -gt 0 ]]; do
  case "$1" in
    --rollback)
      MODE="rollback"
      ROLLBACK_DIR="${2:-}"
      shift 2
      ;;
    --synthetic-test-root)
      # Isolated unit-test harness only; refuses production paths.
      TEST_ROOT="${2:-}"
      if [[ -z "${TEST_ROOT}" || "${TEST_ROOT}" == /opt* || "${TEST_ROOT}" == /etc* || "${TEST_ROOT}" == /var* ]]; then
        echo "Refusing unsafe --synthetic-test-root: ${TEST_ROOT}"
        exit 1
      fi
      TEST_MODE=1
      APP_DIR="${TEST_ROOT}/app_live"
      BACKUP_ROOT="${TEST_ROOT}/backups"
      CADDYFILE_PATH="${TEST_ROOT}/Caddyfile"
      PY_BIN="${TEST_PYTHON:-python3}"
      shift 2
      ;;
    --inject-failure)
      FAIL_STAGE="${2:-}"
      shift 2
      ;;
    -*)
      echo "Unknown option: $1"
      exit 1
      ;;
    *)
      DOMAIN="$1"
      shift
      ;;
  esac
done

if [[ "${TEST_MODE}" -eq 0 && "${EUID}" -ne 0 ]]; then
  echo "Run with sudo."
  exit 1
fi

run_as_app_user() {
  local workdir="$1"
  local py_code="$2"
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    (
      cd "${workdir}"
      env -u STUDY_SYNC_ENABLED -u STUDY_SYNC_DIR PYTHONPATH="${workdir}" PYTHONDONTWRITEBYTECODE=1 \
        "${PY_BIN}" -c "${py_code}"
    )
  else
    su -s /bin/bash "${APP_USER}" -c \
      "cd '${workdir}' && env -u STUDY_SYNC_ENABLED -u STUDY_SYNC_DIR PYTHONPATH='${workdir}' PYTHONDONTWRITEBYTECODE=1 '${PY_BIN}' -c \"${py_code}\""
  fi
}

validate_caddyfile() {
  local candidate="$1"
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    if [[ "${FAIL_STAGE}" == "caddy_validate" ]]; then
      echo "Injected caddy validate failure"
      return 1
    fi
    grep -q "reverse_proxy 127.0.0.1:8765" "${candidate}"
    grep -q "read_body" "${candidate}"
    return 0
  fi
  caddy validate --config "${candidate}" --adapter caddyfile
}

restart_services() {
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    if [[ "${FAIL_STAGE}" == "restart" ]]; then
      echo "Injected service restart failure"
      return 1
    fi
    return 0
  fi
  systemctl restart language-guard.service
  systemctl reload caddy || systemctl restart caddy
}

check_live_health() {
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    if [[ "${FAIL_STAGE}" == "health" ]]; then
      echo "Injected health check failure"
      return 1
    fi
    return 0
  fi
  sleep 1
  systemctl is-active --quiet language-guard.service
  systemctl is-active --quiet caddy.service

  curl -fsS http://127.0.0.1:8765/
  echo ""

  local route code
  for route in /api/lemmatize /api/session /api/grade /api/reading /api/listening /api/enrich; do
    code="$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:8765${route}" \
      -H 'Content-Type: application/json' \
      -d '{"word":"huis","sentence":"","language":"nl","native":"vi"}')"
    if [[ "${code}" != "401" ]]; then
      echo "Expected 401 for unauthenticated ${route}, got ${code}"
      return 1
    fi
  done
  return 0
}

restore_from_backup() {
  local bdir="$1"
  local manifest="${bdir}/manifest.txt"
  if [[ ! -f "${manifest}" ]]; then
    echo "Rollback manifest missing: ${manifest}"
    return 1
  fi
  echo "Rolling back from ${bdir} ..."
  while IFS=' ' read -r action rel; do
    [[ -z "${action}" || -z "${rel}" ]] && continue
    if [[ "${action}" == "REPLACED" ]]; then
      if [[ -f "${bdir}/files/${rel}" ]]; then
        mkdir -p "${APP_DIR}/$(dirname "${rel}")"
        cp -p "${bdir}/files/${rel}" "${APP_DIR}/${rel}"
        if [[ "${TEST_MODE}" -eq 0 ]]; then
          chown "${APP_USER}:${APP_USER}" "${APP_DIR}/${rel}"
          chmod 0644 "${APP_DIR}/${rel}"
        fi
        echo "RESTORED ${rel}"
      fi
    elif [[ "${action}" == "ADDED" ]]; then
      if [[ -f "${APP_DIR}/${rel}" ]]; then
        rm -f "${APP_DIR}/${rel}"
        echo "REMOVED_ADDED ${rel}"
      fi
    fi
  done < "${manifest}"

  if [[ -f "${bdir}/Caddyfile" ]]; then
    if [[ "${TEST_MODE}" -eq 1 ]]; then
      cp -p "${bdir}/Caddyfile" "${CADDYFILE_PATH}"
    else
      install -m 0644 "${bdir}/Caddyfile" "${CADDYFILE_PATH}"
    fi
    echo "RESTORED Caddyfile"
  fi
  if [[ "${TEST_MODE}" -eq 0 ]]; then
    systemctl restart language-guard.service || true
    systemctl reload caddy || systemctl restart caddy || true
  fi
  echo "ROLLBACK_COMPLETE ${bdir}"
}

if [[ "${MODE}" == "rollback" ]]; then
  if [[ -z "${ROLLBACK_DIR}" || ! -d "${ROLLBACK_DIR}" ]]; then
    echo "Usage: sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback <backup_dir>"
    exit 1
  fi
  restore_from_backup "${ROLLBACK_DIR}"
  exit 0
fi

if [[ -z "${DOMAIN}" || "${DOMAIN}" == *" "* ]]; then
  echo "Usage: sudo bash deploy/hetzner/deploy_lemmatize_update.sh <domain>"
  exit 1
fi

if [[ ! -d "${APP_DIR}" ]]; then
  echo "Existing installation not found under ${APP_DIR}. Use setup.sh for fresh provisioning."
  exit 1
fi
if [[ "${TEST_MODE}" -eq 0 && ! -x "${PY_BIN}" ]]; then
  echo "Python virtualenv not found at ${PY_BIN}."
  exit 1
fi

# 1. Verify all source files and required existing peers before touching anything.
for rel in "${FILES[@]}"; do
  if [[ ! -f "${SRC}/app/${rel}" ]]; then
    echo "Missing source file: ${SRC}/app/${rel}"
    exit 1
  fi
done
for peer in "${REQUIRED_EXISTING_PEERS[@]}"; do
  if [[ ! -f "${APP_DIR}/${peer}" ]]; then
    echo "Missing required peer module in ${APP_DIR}: ${peer}"
    exit 1
  fi
done

STAGE_DIR="$(mktemp -d)"
TMP_CADDY="$(mktemp)"
LIVE_MODIFIED=0
BACKUP_DIR=""

cleanup_and_maybe_rollback() {
  local exit_code="$?"
  rm -rf "${STAGE_DIR}" "${TMP_CADDY}"
  if [[ "${exit_code}" -ne 0 && "${LIVE_MODIFIED}" -eq 1 && -n "${BACKUP_DIR}" ]]; then
    echo "ERROR: Deployment failed (exit=${exit_code}); invoking automatic rollback..."
    restore_from_backup "${BACKUP_DIR}" || echo "WARNING: Automatic rollback reported an error!"
  fi
  exit "${exit_code}"
}
trap cleanup_and_maybe_rollback EXIT

# 2. Validate candidate Caddyfile BEFORE modifying production.
sed "s/TEN_MIEN/${DOMAIN}/g" "${SRC}/deploy/hetzner/Caddyfile" > "${TMP_CADDY}"
validate_caddyfile "${TMP_CADDY}"
echo "PREFLIGHT_CADDY_OK"

# 3. Validate staged imports on a synthetic copy of the live .py tree BEFORE modifying APP_DIR.
# Copies .py files only (never .env or SQLite databases).
chmod 0755 "${STAGE_DIR}"
(
  cd "${APP_DIR}"
  find . -maxdepth 2 -type f -name '*.py' | while read -r rel_py; do
    clean_rel="${rel_py#./}"
    mkdir -p "${STAGE_DIR}/$(dirname "${clean_rel}")"
    cp "${APP_DIR}/${clean_rel}" "${STAGE_DIR}/${clean_rel}"
  done
)
for rel in "${FILES[@]}"; do
  mkdir -p "${STAGE_DIR}/$(dirname "${rel}")"
  cp "${SRC}/app/${rel}" "${STAGE_DIR}/${rel}"
done
find "${STAGE_DIR}" -type d -exec chmod 0755 {} \;
find "${STAGE_DIR}" -type f -exec chmod 0644 {} \;

STAGED_VERIFY_PY="import pathlib, account_server, app_environment, config, languages, lemmatize_quota, ai_teacher, sync_http, sync_store; from ai.base import LemmatizeAuthContext, sanitize_lemmatize_ai_payload; assert callable(account_server._lemmatize) and callable(account_server._grade) and callable(account_server._reading) and callable(account_server._listening) and callable(account_server._enrich); assert list(pathlib.Path('.').rglob('study_sync.db')) == []; assert list(pathlib.Path('.').rglob('lemmatize_quota.db')) == []; print('STAGED_IMPORT_OK')"
run_as_app_user "${STAGE_DIR}" "${STAGED_VERIFY_PY}"

# 4. Create backup + manifest covering BOTH replaced and newly added files.
STAMP="$(date -u +%Y%m%d-%H%M%S)"
BACKUP_DIR="${BACKUP_ROOT}/${STAMP}"
mkdir -p "${BACKUP_DIR}/files"
MANIFEST="${BACKUP_DIR}/manifest.txt"
: > "${MANIFEST}"

for rel in "${FILES[@]}"; do
  if [[ -f "${APP_DIR}/${rel}" ]]; then
    mkdir -p "${BACKUP_DIR}/files/$(dirname "${rel}")"
    cp -p "${APP_DIR}/${rel}" "${BACKUP_DIR}/files/${rel}"
    echo "REPLACED ${rel}" >> "${MANIFEST}"
  else
    echo "ADDED ${rel}" >> "${MANIFEST}"
  fi
done
if [[ -f "${CADDYFILE_PATH}" ]]; then
  cp -p "${CADDYFILE_PATH}" "${BACKUP_DIR}/Caddyfile"
fi

# 5. Copy verified closure into APP_DIR (automatic rollback armed from this point).
LIVE_MODIFIED=1
for rel in "${FILES[@]}"; do
  mkdir -p "${APP_DIR}/$(dirname "${rel}")"
  cp "${SRC}/app/${rel}" "${APP_DIR}/${rel}"
  if [[ "${TEST_MODE}" -eq 0 ]]; then
    chown "${APP_USER}:${APP_USER}" "${APP_DIR}/${rel}"
    chmod 0644 "${APP_DIR}/${rel}"
  fi
  src_sum="$(sha256sum "${SRC}/app/${rel}" | awk '{print $1}')"
  dst_sum="$(sha256sum "${APP_DIR}/${rel}" | awk '{print $1}')"
  if [[ "${src_sum}" != "${dst_sum}" ]]; then
    echo "Checksum mismatch for ${rel}"
    exit 1
  fi
  echo "VERIFIED ${rel} ${dst_sum}"
  if [[ "${FAIL_STAGE}" == "copy" && "${rel}" == "app_environment.py" ]]; then
    echo "Injected mid-copy failure"
    exit 1
  fi
done

# 6. Post-copy import check on live APP_DIR before restarting services.
run_as_app_user "${APP_DIR}" "import account_server, app_environment, lemmatize_quota; print('LIVE_IMPORT_OK')"

# 7. Install validated Caddyfile.
if [[ "${TEST_MODE}" -eq 1 ]]; then
  cp "${TMP_CADDY}" "${CADDYFILE_PATH}"
else
  install -m 0644 "${TMP_CADDY}" "${CADDYFILE_PATH}"
fi

# 8. Restart services and verify live health + existing API compatibility.
restart_services
check_live_health

LIVE_MODIFIED=0
echo "POST_DEPLOY_OK: domain=${DOMAIN} backup=${BACKUP_DIR}"
