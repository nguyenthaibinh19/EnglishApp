#!/bin/bash
# Safe, bounded production update for /api/lemmatize + persistent quota + Caddy edge timeouts.
# Preserves /opt/language-guard/.env, accounts.db, study_sync.db, STUDY_SYNC_ENABLED,
# all systemd backup/health timers, and /opt/language-guard-offbox untouched.
#
# Production usage on the Hetzner VPS (from a clean checkout of canonical main):
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh langstudyguard.com
#   # Optional atomic OPENAI_MODEL switch with .env backup & rollback:
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --set-model gpt-6-luna langstudyguard.com
#
# Manual rollback to a previously recorded backup directory (restores code, Caddyfile, and .env if modified):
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
TARGET_MODEL=""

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
  local phase="${1:-deploy}"
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    if [[ "${phase}" == "deploy" && "${FAIL_STAGE}" == "restart" ]]; then
      echo "Injected service restart failure"
      return 1
    fi
    if [[ "${phase}" == "rollback" && "${FAIL_STAGE}" == "rollback_restart" ]]; then
      echo "Injected rollback service restart failure"
      return 1
    fi
    return 0
  fi
  systemctl restart language-guard.service || return 1
  if ! systemctl reload caddy; then
    systemctl restart caddy || return 1
  fi
  return 0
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
  systemctl is-active --quiet language-guard.service || return 1
  systemctl is-active --quiet caddy.service || return 1

  curl --connect-timeout 5 --max-time 10 -fsS http://127.0.0.1:8765/ || return 1
  echo ""

  local route code
  for route in /api/lemmatize /api/session /api/grade /api/reading /api/listening /api/enrich; do
    code="$(curl --connect-timeout 5 --max-time 10 -s -o /dev/null -w '%{http_code}' \
      -X POST "http://127.0.0.1:8765${route}" \
      -H 'Content-Type: application/json' \
      -d '{"word":"huis","sentence":"","language":"nl","native":"vi"}')" || return 1
    if [[ "${code}" != "401" ]]; then
      echo "Expected 401 for unauthenticated ${route}, got ${code}"
      return 1
    fi
  done
  return 0
}

check_rollback_health() {
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    if [[ "${FAIL_STAGE}" == "rollback_health" ]]; then
      echo "Injected rollback health check failure"
      return 1
    fi
    return 0
  fi
  sleep 1
  systemctl is-active --quiet language-guard.service || return 1
  systemctl is-active --quiet caddy.service || return 1
  curl --connect-timeout 5 --max-time 10 -fsS http://127.0.0.1:8765/ || return 1
  echo ""
  return 0
}

is_safe_model_name() {
  local m="$1"
  [[ -n "${m}" ]] || return 1
  [[ "${m}" =~ ^[A-Za-z0-9._:/-]+$ ]] || return 1
  return 0
}

update_env_model() {
  local env_file="$1"
  local new_model="$2"
  local tmp_env
  tmp_env="$(mktemp)" || return 1
  chmod 0600 "${tmp_env}" || { rm -f "${tmp_env}"; return 1; }
  awk -v model="${new_model}" '
    BEGIN { updated = 0 }
    /^OPENAI_MODEL=/ {
      if (!updated) {
        print "OPENAI_MODEL=" model
        updated = 1
      }
      next
    }
    { print }
    END {
      if (!updated) {
        print "OPENAI_MODEL=" model
      }
    }
  ' "${env_file}" > "${tmp_env}" || { rm -f "${tmp_env}"; return 1; }
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    mv -f "${tmp_env}" "${env_file}" || { rm -f "${tmp_env}"; return 1; }
    chmod 0600 "${env_file}" || return 1
  else
    install -o "${APP_USER}" -g "${APP_USER}" -m 0600 "${tmp_env}" "${env_file}" || { rm -f "${tmp_env}"; return 1; }
    rm -f "${tmp_env}"
  fi
  grep -Fxq "OPENAI_MODEL=${new_model}" "${env_file}" || return 1
  return 0
}

is_safe_manifest_py_relpath() {
  local rel="$1"
  [[ -n "${rel}" ]] || return 1
  [[ "${rel}" != /* ]] || return 1
  [[ "${rel}" != *".."* ]] || return 1
  [[ "${rel}" =~ ^[A-Za-z0-9_./-]+\.py$ ]] || return 1
  return 0
}

validate_backup_manifest() {
  local bdir="$1"
  local manifest="${bdir}/manifest.txt"
  if [[ ! -f "${manifest}" || -L "${manifest}" ]]; then
    echo "Rollback manifest missing or invalid: ${manifest}"
    return 1
  fi

  local entry_count=0
  local line action rel extra
  while IFS= read -r line || [[ -n "${line}" ]]; do
    [[ -z "${line}" ]] && continue
    read -r action rel extra <<< "${line}"
    if [[ -n "${extra:-}" || -z "${action:-}" || -z "${rel:-}" ]]; then
      echo "Invalid rollback manifest line: ${line}"
      return 1
    fi
    case "${action}" in
      REPLACED)
        if ! is_safe_manifest_py_relpath "${rel}"; then
          echo "Unsafe REPLACED manifest path: ${rel}"
          return 1
        fi
        if [[ ! -f "${bdir}/files/${rel}" || -L "${bdir}/files/${rel}" ]]; then
          echo "Missing backup file for REPLACED entry: ${bdir}/files/${rel}"
          return 1
        fi
        entry_count=$((entry_count + 1))
        ;;
      ADDED)
        if ! is_safe_manifest_py_relpath "${rel}"; then
          echo "Unsafe ADDED manifest path: ${rel}"
          return 1
        fi
        entry_count=$((entry_count + 1))
        ;;
      REPLACED_CADDY)
        if [[ "${rel}" != "Caddyfile" ]]; then
          echo "Invalid REPLACED_CADDY target: ${rel}"
          return 1
        fi
        if [[ ! -f "${bdir}/Caddyfile" || -L "${bdir}/Caddyfile" ]]; then
          echo "Missing backup Caddyfile: ${bdir}/Caddyfile"
          return 1
        fi
        entry_count=$((entry_count + 1))
        ;;
      REPLACED_ENV)
        if [[ "${rel}" != ".env" ]]; then
          echo "Invalid REPLACED_ENV target: ${rel}"
          return 1
        fi
        if [[ ! -f "${bdir}/.env" || -L "${bdir}/.env" ]]; then
          echo "Missing backup .env: ${bdir}/.env"
          return 1
        fi
        entry_count=$((entry_count + 1))
        ;;
      *)
        echo "Unknown rollback manifest action: ${action}"
        return 1
        ;;
    esac
  done < "${manifest}"

  if [[ "${entry_count}" -lt 1 ]]; then
    echo "Rollback manifest is empty: ${manifest}"
    return 1
  fi
  return 0
}

restore_from_backup() {
  local bdir="$1"
  local manifest="${bdir}/manifest.txt"

  # 1. Validate EVERY manifest entry and backup file BEFORE modifying anything.
  if ! validate_backup_manifest "${bdir}"; then
    echo "ROLLBACK_FAILED: backup validation failed for ${bdir}"
    return 1
  fi

  echo "Rolling back from ${bdir} ..."
  local line action rel
  while IFS= read -r line || [[ -n "${line}" ]]; do
    [[ -z "${line}" ]] && continue
    read -r action rel <<< "${line}"
    if [[ "${action}" == "REPLACED" ]]; then
      mkdir -p "${APP_DIR}/$(dirname "${rel}")" || { echo "ROLLBACK_FAILED: mkdir failed for ${rel}"; return 1; }
      cp -p "${bdir}/files/${rel}" "${APP_DIR}/${rel}" || { echo "ROLLBACK_FAILED: cp failed for ${rel}"; return 1; }
      if [[ "${TEST_MODE}" -eq 0 ]]; then
        chown "${APP_USER}:${APP_USER}" "${APP_DIR}/${rel}" || { echo "ROLLBACK_FAILED: chown failed for ${rel}"; return 1; }
        chmod 0644 "${APP_DIR}/${rel}" || { echo "ROLLBACK_FAILED: chmod failed for ${rel}"; return 1; }
      fi
      local bak_sum dst_sum
      bak_sum="$(sha256sum "${bdir}/files/${rel}" | awk '{print $1}')" || { echo "ROLLBACK_FAILED: sha256sum backup failed for ${rel}"; return 1; }
      dst_sum="$(sha256sum "${APP_DIR}/${rel}" | awk '{print $1}')" || { echo "ROLLBACK_FAILED: sha256sum target failed for ${rel}"; return 1; }
      if [[ -z "${bak_sum}" || "${bak_sum}" != "${dst_sum}" ]]; then
        echo "ROLLBACK_FAILED: checksum mismatch restoring ${rel}"
        return 1
      fi
      echo "RESTORED ${rel}"
    elif [[ "${action}" == "ADDED" ]]; then
      if [[ -e "${APP_DIR}/${rel}" || -L "${APP_DIR}/${rel}" ]]; then
        rm -f "${APP_DIR}/${rel}" || { echo "ROLLBACK_FAILED: rm failed for ${rel}"; return 1; }
        if [[ -e "${APP_DIR}/${rel}" || -L "${APP_DIR}/${rel}" ]]; then
          echo "ROLLBACK_FAILED: could not remove added file ${rel}"
          return 1
        fi
        echo "REMOVED_ADDED ${rel}"
      fi
    elif [[ "${action}" == "REPLACED_CADDY" ]]; then
      if [[ "${TEST_MODE}" -eq 1 ]]; then
        cp -p "${bdir}/Caddyfile" "${CADDYFILE_PATH}" || { echo "ROLLBACK_FAILED: cp Caddyfile failed"; return 1; }
      else
        caddy validate --config "${bdir}/Caddyfile" --adapter caddyfile || { echo "ROLLBACK_FAILED: backup Caddyfile invalid"; return 1; }
        install -m 0644 "${bdir}/Caddyfile" "${CADDYFILE_PATH}" || { echo "ROLLBACK_FAILED: install Caddyfile failed"; return 1; }
      fi
      echo "RESTORED Caddyfile"
    elif [[ "${action}" == "REPLACED_ENV" ]]; then
      cp -p "${bdir}/.env" "${APP_DIR}/.env" || { echo "ROLLBACK_FAILED: cp .env failed"; return 1; }
      if [[ "${TEST_MODE}" -eq 0 ]]; then
        chown "${APP_USER}:${APP_USER}" "${APP_DIR}/.env" || { echo "ROLLBACK_FAILED: chown .env failed"; return 1; }
        chmod 0600 "${APP_DIR}/.env" || { echo "ROLLBACK_FAILED: chmod .env failed"; return 1; }
      else
        chmod 0600 "${APP_DIR}/.env" || { echo "ROLLBACK_FAILED: chmod .env failed"; return 1; }
      fi
      local env_bak_sum env_dst_sum
      env_bak_sum="$(sha256sum "${bdir}/.env" | awk '{print $1}')" || { echo "ROLLBACK_FAILED: sha256sum backup .env failed"; return 1; }
      env_dst_sum="$(sha256sum "${APP_DIR}/.env" | awk '{print $1}')" || { echo "ROLLBACK_FAILED: sha256sum target .env failed"; return 1; }
      if [[ -z "${env_bak_sum}" || "${env_bak_sum}" != "${env_dst_sum}" ]]; then
        echo "ROLLBACK_FAILED: checksum mismatch restoring .env"
        return 1
      fi
      echo "RESTORED .env"
    fi
  done < "${manifest}"

  # 2. Restart services and verify backend health — NEVER silently ignore failures.
  if ! restart_services "rollback"; then
    echo "ROLLBACK_FAILED: service restart failed after restoring files"
    return 1
  fi
  if ! check_rollback_health; then
    echo "ROLLBACK_FAILED: backend health verification failed after rollback"
    return 1
  fi

  echo "ROLLBACK_COMPLETE ${bdir}"
  return 0
}

main() {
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
    --set-model)
      TARGET_MODEL="${2:-}"
      if ! is_safe_model_name "${TARGET_MODEL}"; then
        echo "Invalid --set-model value: ${TARGET_MODEL}"
        exit 1
      fi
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

if [[ "${MODE}" == "rollback" ]]; then
  if [[ -z "${ROLLBACK_DIR}" || ! -d "${ROLLBACK_DIR}" ]]; then
    echo "Usage: sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback <backup_dir>"
    exit 1
  fi
  restore_from_backup "${ROLLBACK_DIR}"
  exit $?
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
if [[ -n "${TARGET_MODEL}" ]]; then
  if [[ ! -f "${APP_DIR}/.env" || -L "${APP_DIR}/.env" ]]; then
    echo "Refusing --set-model: regular .env file not found at ${APP_DIR}/.env"
    exit 1
  fi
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
    restore_from_backup "${BACKUP_DIR}" || echo "ERROR: Automatic rollback failed!"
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
  echo "REPLACED_CADDY Caddyfile" >> "${MANIFEST}"
fi
if [[ -n "${TARGET_MODEL}" ]]; then
  cp -p "${APP_DIR}/.env" "${BACKUP_DIR}/.env"
  chmod 0600 "${BACKUP_DIR}/.env"
  echo "REPLACED_ENV .env" >> "${MANIFEST}"
fi

# Verify backup completeness before modifying any live file.
validate_backup_manifest "${BACKUP_DIR}"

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

# 7. Install validated Caddyfile (and optional OPENAI_MODEL update with .env rollback).
if [[ "${TEST_MODE}" -eq 1 ]]; then
  cp "${TMP_CADDY}" "${CADDYFILE_PATH}"
else
  install -m 0644 "${TMP_CADDY}" "${CADDYFILE_PATH}"
fi
if [[ -n "${TARGET_MODEL}" ]]; then
  update_env_model "${APP_DIR}/.env" "${TARGET_MODEL}"
  echo "UPDATED_ENV_MODEL ${TARGET_MODEL}"
fi

# 8. Restart services and verify live health + existing API compatibility.
restart_services "deploy"
check_live_health

LIVE_MODIFIED=0
echo "POST_DEPLOY_OK: domain=${DOMAIN} backup=${BACKUP_DIR}"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi
