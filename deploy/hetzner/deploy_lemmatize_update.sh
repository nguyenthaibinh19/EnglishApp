#!/bin/bash
# Safe, bounded production updater for LangStudyGuard Hetzner backend.
# Preserves accounts.db, study_sync.db, STUDY_SYNC_ENABLED, all systemd
# backup/health timers, and /opt/language-guard-offbox untouched.
#
# Production usage on the Hetzner VPS (from a clean checkout of canonical main):
#   # 1. Isolated AI/model migration ONLY (preserves /etc/caddy/Caddyfile & website routing byte-for-byte):
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --ai-only --set-model gpt-6-luna
#
#   # 2. Full /api/lemmatize + AI closure while preserving existing /etc/caddy/Caddyfile:
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --skip-caddy --set-model gpt-6-luna
#
#   # 3. Full /api/lemmatize + Caddy edge-timeout update:
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh langstudyguard.com
#
# Manual rollback to a previously recorded backup directory (scoped strictly to changed files):
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback /var/backups/language-guard/server-updates/<backup-id>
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
AI_ONLY=0
SKIP_CADDY=0

# Exact bounded Python closure updated for /api/lemmatize + persistent quota + GPT-6 Luna.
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

# Minimal bounded Python closure for isolated AI/model migration (--ai-only).
# Preserves account_server.py, ai_teacher.py, ai/service.py, Caddyfile, and website routing untouched.
AI_ONLY_FILES=(
  app_environment.py
  config.py
  languages.py
  ai/base.py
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
  local extra_model_env="${3:-}"
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    (
      cd "${workdir}" || exit 1
      if [[ -n "${extra_model_env}" ]]; then
        env -u STUDY_SYNC_ENABLED -u STUDY_SYNC_DIR -u OPENAI_REASONING_EFFORT \
          OPENAI_MODEL="${extra_model_env}" PYTHONPATH="${workdir}" PYTHONDONTWRITEBYTECODE=1 \
          "${PY_BIN}" -c "${py_code}"
      else
        env -u STUDY_SYNC_ENABLED -u STUDY_SYNC_DIR -u OPENAI_MODEL -u OPENAI_REASONING_EFFORT \
          PYTHONPATH="${workdir}" PYTHONDONTWRITEBYTECODE=1 \
          "${PY_BIN}" -c "${py_code}"
      fi
    ) || return 1
  else
    if [[ -n "${extra_model_env}" ]]; then
      su -s /bin/bash "${APP_USER}" -c \
        "cd '${workdir}' && env -u STUDY_SYNC_ENABLED -u STUDY_SYNC_DIR -u OPENAI_REASONING_EFFORT OPENAI_MODEL='${extra_model_env}' PYTHONPATH='${workdir}' PYTHONDONTWRITEBYTECODE=1 '${PY_BIN}' -c \"${py_code}\"" || return 1
    else
      su -s /bin/bash "${APP_USER}" -c \
        "cd '${workdir}' && env -u STUDY_SYNC_ENABLED -u STUDY_SYNC_DIR -u OPENAI_MODEL -u OPENAI_REASONING_EFFORT PYTHONPATH='${workdir}' PYTHONDONTWRITEBYTECODE=1 '${PY_BIN}' -c \"${py_code}\"" || return 1
    fi
  fi
  return 0
}

validate_caddyfile() {
  local candidate="$1"
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    if [[ "${FAIL_STAGE}" == "caddy_validate" ]]; then
      echo "Injected caddy validate failure"
      return 1
    fi
    grep -q "reverse_proxy 127.0.0.1:8765" "${candidate}" || return 1
    grep -q "read_body" "${candidate}" || return 1
    return 0
  fi
  caddy validate --config "${candidate}" --adapter caddyfile || return 1
  return 0
}

restart_services() {
  local phase="${1:-deploy}"
  local touch_caddy="${2:-1}"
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
  if [[ "${touch_caddy}" -eq 1 ]]; then
    if ! systemctl reload caddy; then
      systemctl restart caddy || return 1
    fi
  fi
  return 0
}

check_live_health() {
  local touch_caddy="${1:-1}"
  local check_lemmatize_route="${2:-1}"
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    if [[ "${FAIL_STAGE}" == "health" ]]; then
      echo "Injected health check failure"
      return 1
    fi
    return 0
  fi
  sleep 1
  systemctl is-active --quiet language-guard.service || return 1
  if [[ "${touch_caddy}" -eq 1 ]]; then
    systemctl is-active --quiet caddy.service || return 1
  fi

  curl --connect-timeout 5 --max-time 10 -fsS http://127.0.0.1:8765/ || return 1
  echo ""

  local routes=(/api/session /api/grade /api/reading /api/listening /api/enrich)
  if [[ "${check_lemmatize_route}" -eq 1 ]]; then
    routes=(/api/lemmatize "${routes[@]}")
  fi

  local route code
  for route in "${routes[@]}"; do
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
  local touch_caddy="${1:-1}"
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    if [[ "${FAIL_STAGE}" == "rollback_health" ]]; then
      echo "Injected rollback health check failure"
      return 1
    fi
    return 0
  fi
  sleep 1
  systemctl is-active --quiet language-guard.service || return 1
  if [[ "${touch_caddy}" -eq 1 ]]; then
    systemctl is-active --quiet caddy.service || return 1
  fi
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

validate_env_model_file() {
  local env_dir="$1"
  if [[ ! -f "${env_dir}/.env" || -L "${env_dir}/.env" ]]; then
    echo "Refusing .env validation: regular file not found at ${env_dir}/.env"
    return 1
  fi
  (
    cd "${env_dir}" || exit 1
    "${PY_BIN}" - <<'PY'
import re
import sys
from pathlib import Path
from dotenv import dotenv_values

env_path = Path(".env")
text = env_path.read_text(encoding="utf-8")
decl_pat = re.compile(r"^\s*(?:export\s+)?OPENAI_MODEL\s*=")
matches = [
    idx + 1
    for idx, line in enumerate(text.splitlines())
    if decl_pat.match(line)
]
if len(matches) > 1:
    print(
        f"ENV_VALIDATION_FAILED: ambiguous/conflicting OPENAI_MODEL declarations on lines {matches}"
    )
    sys.exit(1)

parsed = dotenv_values(env_path)
if parsed is None:
    print("ENV_VALIDATION_FAILED: unable to parse .env")
    sys.exit(1)
print(f"ENV_PREFLIGHT_OK declarations={len(matches)}")
PY
  ) || return 1
  return 0
}

read_dotenv_model() {
  local env_dir="$1"
  if [[ ! -f "${env_dir}/.env" || -L "${env_dir}/.env" ]]; then
    return 1
  fi
  (
    cd "${env_dir}" || exit 1
    "${PY_BIN}" - <<'PY'
from pathlib import Path
from dotenv import dotenv_values

val = str(dotenv_values(Path(".env")).get("OPENAI_MODEL") or "").strip()
print(val)
PY
  ) || return 1
  return 0
}

update_env_model() {
  local env_dir="$1"
  local new_model="$2"
  if ! is_safe_model_name "${new_model}"; then
    echo "ENV_UPDATE_FAILED: unsafe model name ${new_model}"
    return 1
  fi
  validate_env_model_file "${env_dir}" || return 1

  local tmp_name
  tmp_name="$(
    cd "${env_dir}" || exit 1
    TARGET_MODEL_VALUE="${new_model}" "${PY_BIN}" - <<'PY'
import os
import re
import sys
import tempfile
from pathlib import Path
from dotenv import dotenv_values

target_model = os.environ["TARGET_MODEL_VALUE"].strip()
env_path = Path(".env")
orig_text = env_path.read_text(encoding="utf-8")
orig_parsed = dict(dotenv_values(env_path))

decl_pat = re.compile(r"^\s*(?:export\s+)?OPENAI_MODEL\s*=")
lines = orig_text.splitlines(keepends=True)
matched_indices = [i for i, line in enumerate(lines) if decl_pat.match(line)]
if len(matched_indices) > 1:
    print(f"ENV_UPDATE_FAILED: ambiguous OPENAI_MODEL lines {matched_indices}", file=sys.stderr)
    sys.exit(1)

newline = "\r\n" if "\r\n" in orig_text else "\n"
new_line = f"OPENAI_MODEL={target_model}{newline}"
if len(matched_indices) == 1:
    idx = matched_indices[0]
    lines[idx] = new_line
else:
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] = lines[-1] + newline
    lines.append(new_line)

fd, tmp_path = tempfile.mkstemp(prefix=".env.tmp.", dir=".")
try:
    os.chmod(tmp_path, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
        handle.write("".join(lines))
    new_parsed = dict(dotenv_values(Path(tmp_path)))
    if str(new_parsed.get("OPENAI_MODEL") or "").strip() != target_model:
        print("ENV_UPDATE_FAILED: python-dotenv did not resolve updated OPENAI_MODEL", file=sys.stderr)
        sys.exit(1)
    for k, v in orig_parsed.items():
        if k == "OPENAI_MODEL":
            continue
        if new_parsed.get(k) != v:
            print(f"ENV_UPDATE_FAILED: unrelated key mutated ({k})", file=sys.stderr)
            sys.exit(1)
    print(Path(tmp_path).name)
except Exception:
    try:
        os.unlink(tmp_path)
    except OSError:
        pass
    raise
PY
  )" || return 1

  if [[ -z "${tmp_name}" || ! -f "${env_dir}/${tmp_name}" ]]; then
    echo "ENV_UPDATE_FAILED: temporary .env file missing"
    return 1
  fi

  if [[ "${TEST_MODE}" -eq 0 ]]; then
    chown "${APP_USER}:${APP_USER}" "${env_dir}/${tmp_name}" || { rm -f "${env_dir}/${tmp_name}"; return 1; }
    chmod 0600 "${env_dir}/${tmp_name}" || { rm -f "${env_dir}/${tmp_name}"; return 1; }
  else
    chmod 0600 "${env_dir}/${tmp_name}" || { rm -f "${env_dir}/${tmp_name}"; return 1; }
  fi
  mv -f "${env_dir}/${tmp_name}" "${env_dir}/.env" || { rm -f "${env_dir}/${tmp_name}"; return 1; }
  return 0
}

verify_effective_runtime_model() {
  local expected_model="$1"
  if [[ -z "${expected_model}" ]]; then
    return 0
  fi
  if ! is_safe_model_name "${expected_model}"; then
    echo "EFFECTIVE_MODEL_FAILED: unsafe expected model ${expected_model}"
    return 1
  fi
  if [[ "${TEST_MODE}" -eq 1 && "${FAIL_STAGE}" == "effective_model" ]]; then
    echo "Injected effective runtime model verification failure"
    return 1
  fi

  # Check systemd service environment precedence in production mode (TEST_MODE=0):
  # process Environment= overrides .env because python-dotenv uses override=False.
  local systemd_model=""
  if [[ "${TEST_MODE}" -eq 0 ]]; then
    local env_line token
    env_line="$(systemctl show -p Environment --value language-guard.service)" || {
      echo "EFFECTIVE_MODEL_FAILED: unable to inspect language-guard.service Environment"
      return 1
    }
    for token in ${env_line}; do
      if [[ "${token}" == OPENAI_MODEL=* ]]; then
        systemd_model="${token#OPENAI_MODEL=}"
        if [[ "${systemd_model}" != "${expected_model}" ]]; then
          echo "EFFECTIVE_MODEL_FAILED: systemd Environment overrides OPENAI_MODEL=${systemd_model} (expected ${expected_model})"
          return 1
        fi
      fi
    done
  fi

  # Execute under actual service user & APP_DIR to verify real config + settings.json +
  # python-dotenv + OpenAIProvider effective resolution without printing any secrets.
  # Uses single quotes only inside verify_py for safe quoting across su -c and bash.
  local verify_py
  verify_py="import config, ai.openai_provider as mod; r = getattr(config, 'reload', None); r() if callable(r) else None; p = mod.OpenAIProvider(); eff = p._model_name(); assert eff == '${expected_model}', (eff, '${expected_model}'); fn = getattr(p, '_build_chat_kwargs', None); kw = fn('sys', 'usr', temperature=0.2, max_tokens=160) if callable(fn) else {}; assert (not eff.lower().startswith('gpt-6-luna')) or (callable(fn) and 'temperature' not in kw and 'max_completion_tokens' in kw), sorted(kw); print('EFFECTIVE_MODEL_OK model=' + eff + ' reasoning_effort=' + str(kw.get('reasoning_effort')))"
  run_as_app_user "${APP_DIR}" "${verify_py}" "${systemd_model}" || {
    echo "EFFECTIVE_MODEL_FAILED: runtime provider model did not resolve to ${expected_model}"
    return 1
  }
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

  local has_caddy=0
  local has_env=0
  local restored_env_model=""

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
      has_caddy=1
      if [[ "${TEST_MODE}" -eq 1 ]]; then
        cp -p "${bdir}/Caddyfile" "${CADDYFILE_PATH}" || { echo "ROLLBACK_FAILED: cp Caddyfile failed"; return 1; }
      else
        caddy validate --config "${bdir}/Caddyfile" --adapter caddyfile || { echo "ROLLBACK_FAILED: backup Caddyfile invalid"; return 1; }
        install -m 0644 "${bdir}/Caddyfile" "${CADDYFILE_PATH}" || { echo "ROLLBACK_FAILED: install Caddyfile failed"; return 1; }
      fi
      echo "RESTORED Caddyfile"
    elif [[ "${action}" == "REPLACED_ENV" ]]; then
      has_env=1
      local env_tmp
      env_tmp="$(mktemp "${APP_DIR}/.env.restore.XXXXXX")" || { echo "ROLLBACK_FAILED: mktemp .env failed"; return 1; }
      chmod 0600 "${env_tmp}" || { rm -f "${env_tmp}"; echo "ROLLBACK_FAILED: chmod tmp .env failed"; return 1; }
      cp -p "${bdir}/.env" "${env_tmp}" || { rm -f "${env_tmp}"; echo "ROLLBACK_FAILED: cp .env failed"; return 1; }
      if [[ "${TEST_MODE}" -eq 0 ]]; then
        chown "${APP_USER}:${APP_USER}" "${env_tmp}" || { rm -f "${env_tmp}"; echo "ROLLBACK_FAILED: chown .env failed"; return 1; }
      fi
      chmod 0600 "${env_tmp}" || { rm -f "${env_tmp}"; echo "ROLLBACK_FAILED: chmod .env failed"; return 1; }
      mv -f "${env_tmp}" "${APP_DIR}/.env" || { rm -f "${env_tmp}"; echo "ROLLBACK_FAILED: mv .env failed"; return 1; }
      local env_bak_sum env_dst_sum
      env_bak_sum="$(sha256sum "${bdir}/.env" | awk '{print $1}')" || { echo "ROLLBACK_FAILED: sha256sum backup .env failed"; return 1; }
      env_dst_sum="$(sha256sum "${APP_DIR}/.env" | awk '{print $1}')" || { echo "ROLLBACK_FAILED: sha256sum target .env failed"; return 1; }
      if [[ -z "${env_bak_sum}" || "${env_bak_sum}" != "${env_dst_sum}" ]]; then
        echo "ROLLBACK_FAILED: checksum mismatch restoring .env"
        return 1
      fi
      restored_env_model="$(read_dotenv_model "${bdir}" 2>/dev/null || true)"
      echo "RESTORED .env"
    fi
  done < "${manifest}"

  # 2. Restart ONLY services scoped to what changed, and verify backend health.
  if ! restart_services "rollback" "${has_caddy}"; then
    echo "ROLLBACK_FAILED: service restart failed after restoring files"
    return 1
  fi
  if ! check_rollback_health "${has_caddy}"; then
    echo "ROLLBACK_FAILED: backend health verification failed after rollback"
    return 1
  fi
  if [[ "${has_env}" -eq 1 && -n "${restored_env_model}" ]]; then
    if ! verify_effective_runtime_model "${restored_env_model}"; then
      echo "ROLLBACK_FAILED: effective runtime model mismatch after restoring .env"
      return 1
    fi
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
    --ai-only)
      AI_ONLY=1
      SKIP_CADDY=1
      shift
      ;;
    --skip-caddy)
      SKIP_CADDY=1
      shift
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

if [[ "${SKIP_CADDY}" -eq 0 ]]; then
  if [[ -z "${DOMAIN}" || "${DOMAIN}" == *" "* ]]; then
    echo "Usage: sudo bash deploy/hetzner/deploy_lemmatize_update.sh <domain>"
    exit 1
  fi
fi

if [[ ! -d "${APP_DIR}" ]]; then
  echo "Existing installation not found under ${APP_DIR}. Use setup.sh for fresh provisioning."
  exit 1
fi
if [[ "${TEST_MODE}" -eq 0 && ! -x "${PY_BIN}" ]]; then
  echo "Python virtualenv not found at ${PY_BIN}."
  exit 1
fi

local -a ACTIVE_FILES
if [[ "${AI_ONLY}" -eq 1 ]]; then
  ACTIVE_FILES=("${AI_ONLY_FILES[@]}")
else
  ACTIVE_FILES=("${FILES[@]}")
fi

# 1. Verify all source files, required existing peers, and .env (if --set-model) BEFORE touching anything.
for rel in "${ACTIVE_FILES[@]}"; do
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
if [[ -n "${TARGET_MODEL}" ]]; then
  validate_env_model_file "${APP_DIR}"
fi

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

# 2. Validate candidate Caddyfile BEFORE modifying production (skipped in --ai-only / --skip-caddy).
if [[ "${SKIP_CADDY}" -eq 0 ]]; then
  sed "s/TEN_MIEN/${DOMAIN}/g" "${SRC}/deploy/hetzner/Caddyfile" > "${TMP_CADDY}"
  validate_caddyfile "${TMP_CADDY}"
  echo "PREFLIGHT_CADDY_OK"
else
  echo "PREFLIGHT_CADDY_SKIPPED"
fi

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
for rel in "${ACTIVE_FILES[@]}"; do
  mkdir -p "${STAGE_DIR}/$(dirname "${rel}")"
  cp "${SRC}/app/${rel}" "${STAGE_DIR}/${rel}"
done
find "${STAGE_DIR}" -type d -exec chmod 0755 {} \;
find "${STAGE_DIR}" -type f -exec chmod 0644 {} \;

local STAGED_VERIFY_PY
if [[ "${AI_ONLY}" -eq 1 ]]; then
  STAGED_VERIFY_PY="import pathlib, account_server, app_environment, config, languages, ai_teacher, sync_http, sync_store; from ai.openai_provider import OpenAIProvider; p = OpenAIProvider(model='gpt-6-luna'); kw = p._build_chat_kwargs('sys', 'usr', temperature=0.2, max_tokens=160); assert kw.get('reasoning_effort') == 'none' and 'temperature' not in kw and kw.get('max_completion_tokens') == 160; assert list(pathlib.Path('.').rglob('study_sync.db')) == []; assert list(pathlib.Path('.').rglob('lemmatize_quota.db')) == []; print('STAGED_IMPORT_OK')"
else
  STAGED_VERIFY_PY="import pathlib, account_server, app_environment, config, languages, lemmatize_quota, ai_teacher, sync_http, sync_store; from ai.base import LemmatizeAuthContext, sanitize_lemmatize_ai_payload; from ai.openai_provider import OpenAIProvider; assert callable(account_server._lemmatize) and callable(account_server._grade) and callable(account_server._reading) and callable(account_server._listening) and callable(account_server._enrich); assert list(pathlib.Path('.').rglob('study_sync.db')) == []; assert list(pathlib.Path('.').rglob('lemmatize_quota.db')) == []; print('STAGED_IMPORT_OK')"
fi
run_as_app_user "${STAGE_DIR}" "${STAGED_VERIFY_PY}"

# 4. Create unique, root-controlled backup directory + manifest scoped strictly to changed files.
mkdir -p "${BACKUP_ROOT}"
BACKUP_DIR="$(mktemp -d "${BACKUP_ROOT}/$(date -u +%Y%m%d-%H%M%S)-XXXXXX")"
chmod 0700 "${BACKUP_DIR}"
if [[ "${TEST_MODE}" -eq 0 ]]; then
  chown root:root "${BACKUP_DIR}"
fi
mkdir -p "${BACKUP_DIR}/files"
MANIFEST="${BACKUP_DIR}/manifest.txt"
: > "${MANIFEST}"

for rel in "${ACTIVE_FILES[@]}"; do
  if [[ -f "${APP_DIR}/${rel}" ]]; then
    mkdir -p "${BACKUP_DIR}/files/$(dirname "${rel}")"
    cp -p "${APP_DIR}/${rel}" "${BACKUP_DIR}/files/${rel}"
    echo "REPLACED ${rel}" >> "${MANIFEST}"
  else
    echo "ADDED ${rel}" >> "${MANIFEST}"
  fi
done
if [[ "${SKIP_CADDY}" -eq 0 && -f "${CADDYFILE_PATH}" ]]; then
  cp -p "${CADDYFILE_PATH}" "${BACKUP_DIR}/Caddyfile"
  echo "REPLACED_CADDY Caddyfile" >> "${MANIFEST}"
fi
if [[ -n "${TARGET_MODEL}" ]]; then
  cp -p "${APP_DIR}/.env" "${BACKUP_DIR}/.env"
  chmod 0600 "${BACKUP_DIR}/.env"
  if [[ "${TEST_MODE}" -eq 0 ]]; then
    chown root:root "${BACKUP_DIR}/.env"
  fi
  echo "REPLACED_ENV .env" >> "${MANIFEST}"
fi

# Verify backup completeness before modifying any live file.
validate_backup_manifest "${BACKUP_DIR}"

# 5. Copy verified closure into APP_DIR (automatic rollback armed from this point).
LIVE_MODIFIED=1
for rel in "${ACTIVE_FILES[@]}"; do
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
if [[ "${AI_ONLY}" -eq 1 ]]; then
  run_as_app_user "${APP_DIR}" "import account_server, app_environment, config; from ai.openai_provider import OpenAIProvider; print('LIVE_IMPORT_OK')"
else
  run_as_app_user "${APP_DIR}" "import account_server, app_environment, lemmatize_quota; from ai.openai_provider import OpenAIProvider; print('LIVE_IMPORT_OK')"
fi

# 7. Install validated Caddyfile (only if SKIP_CADDY=0) and optional OPENAI_MODEL update.
if [[ "${SKIP_CADDY}" -eq 0 ]]; then
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    cp "${TMP_CADDY}" "${CADDYFILE_PATH}"
  else
    install -m 0644 "${TMP_CADDY}" "${CADDYFILE_PATH}"
  fi
fi
if [[ -n "${TARGET_MODEL}" ]]; then
  update_env_model "${APP_DIR}" "${TARGET_MODEL}"
  echo "UPDATED_ENV_MODEL ${TARGET_MODEL}"
fi

# 8. Restart scoped services, verify live health, and verify effective runtime model.
local touch_caddy=1
local check_lemmatize=1
if [[ "${SKIP_CADDY}" -eq 1 ]]; then
  touch_caddy=0
fi
if [[ "${AI_ONLY}" -eq 1 ]]; then
  check_lemmatize=0
fi
restart_services "deploy" "${touch_caddy}"
check_live_health "${touch_caddy}" "${check_lemmatize}"
if [[ -n "${TARGET_MODEL}" ]]; then
  verify_effective_runtime_model "${TARGET_MODEL}"
fi

LIVE_MODIFIED=0
echo "POST_DEPLOY_OK: mode=$( [[ "${AI_ONLY}" -eq 1 ]] && echo ai-only || echo full ) skip_caddy=${SKIP_CADDY} backup=${BACKUP_DIR}"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi
