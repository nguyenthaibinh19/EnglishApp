#!/bin/bash
# Safe, bounded production updater for LangStudyGuard Hetzner backend.
# Preserves accounts.db, study_sync.db, STUDY_SYNC_ENABLED, historical backups
# under /var/backups/language-guard, all systemd backup/health timers, and
# /opt/language-guard-offbox untouched.
#
# Trust-boundary invariants:
# - Never executes guard-writable APP_DIR/venv Python code as root; all root-side
#   operations use root-owned system Python (/usr/bin/python3 -I, stdlib-only).
# - Stores migration backups under a separately trusted root-owned 0700 hierarchy
#   (/var/backups/language-guard-admin/updates), validating every parent ancestor.
# - Verifies the effective runtime provider model against the actual running
#   systemd service process context (/proc/<MainPID>/environ + settings.json + .env)
#   without printing secrets or dumping the process environment.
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
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback /var/backups/language-guard-admin/updates/<backup-id>
set -euo pipefail

SRC="$(cd "$(dirname "$0")/../.." && pwd)"
APP_DIR="/opt/language-guard"
BACKUP_ROOT="/var/backups/language-guard-admin/updates"
LEGACY_GUARD_BACKUP_DIR="/var/backups/language-guard"
CADDYFILE_PATH="/etc/caddy/Caddyfile"
APP_USER="guard"
PY_BIN="${APP_DIR}/venv/bin/python"
SYSTEM_PY_BIN="${SYSTEM_PY_BIN:-/usr/bin/python3}"
PROC_ROOT="${PROC_ROOT:-/proc}"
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

to_py_path() {
  local p="$1"
  if command -v cygpath >/dev/null 2>&1; then
    cygpath -m "${p}"
  else
    printf '%s\n' "${p}"
  fi
}

verify_trusted_system_python() {
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    [[ -n "${SYSTEM_PY_BIN}" ]] || return 1
    return 0
  fi
  if [[ -z "${SYSTEM_PY_BIN}" || ! -x "${SYSTEM_PY_BIN}" ]]; then
    echo "TRUST_BOUNDARY_FAILED: trusted system python not executable at ${SYSTEM_PY_BIN}"
    return 1
  fi
  local real_py
  real_py="$(readlink -f "${SYSTEM_PY_BIN}")" || {
    echo "TRUST_BOUNDARY_FAILED: cannot resolve system python ${SYSTEM_PY_BIN}"
    return 1
  }
  if [[ "${real_py}" == "${APP_DIR}" || "${real_py}" == "${APP_DIR}/"* ]]; then
    echo "TRUST_BOUNDARY_FAILED: refusing guard-owned python as root (${real_py})"
    return 1
  fi
  if [[ "$(uname -s)" == "Linux" ]]; then
    local py_uid py_perm
    py_uid="$(stat -c '%u' "${real_py}")" || return 1
    py_perm="$(stat -c '%a' "${real_py}")" || return 1
    if [[ "${py_uid}" != "0" ]]; then
      echo "TRUST_BOUNDARY_FAILED: system python ${real_py} is not root-owned (uid=${py_uid})"
      return 1
    fi
    # Reject group-writable or world-writable system python binary (octal 022).
    if (( (8#${py_perm} & 8#022) != 0 )); then
      echo "TRUST_BOUNDARY_FAILED: system python ${real_py} is group/world writable (mode=${py_perm})"
      return 1
    fi
  fi
  return 0
}

run_root_python() {
  # Execute stdlib-only Python as root using -I (isolated mode: ignores PYTHONPATH,
  # PYTHON*, user site-packages, and CWD). Never uses guard-owned PY_BIN.
  verify_trusted_system_python || return 1
  "${SYSTEM_PY_BIN}" -I "$@" || return 1
  return 0
}

run_as_app_user() {
  # The ONLY function permitted to invoke guard-owned PY_BIN.
  # In TEST_MODE=0, ALWAYS drops privileges to APP_USER via su before invoking PY_BIN.
  local workdir="$1"
  local py_code="$2"
  shift 2
  local -a extra_env=("$@")

  if [[ "${TEST_MODE}" -eq 1 ]]; then
    (
      cd "${workdir}" || exit 1
      env -u STUDY_SYNC_ENABLED -u STUDY_SYNC_DIR -u OPENAI_MODEL -u OPENAI_REASONING_EFFORT -u OPENAI_BASE_URL \
        ${extra_env[@]+"${extra_env[@]}"} PYTHONPATH="${workdir}" PYTHONDONTWRITEBYTECODE=1 \
        "${PY_BIN}" -c "${py_code}"
    ) || return 1
  else
    local env_assigns=""
    local kv
    for kv in ${extra_env[@]+"${extra_env[@]}"}; do
      [[ -z "${kv}" ]] && continue
      # Only allowlisted safe env vars (no single quotes) are passed here.
      if [[ "${kv}" == *"'"* ]]; then
        echo "TRUST_BOUNDARY_FAILED: unsafe character in app-user env assignment"
        return 1
      fi
      env_assigns+=" '${kv}'"
    done
    su -s /bin/bash "${APP_USER}" -c \
      "cd '${workdir}' && env -u STUDY_SYNC_ENABLED -u STUDY_SYNC_DIR -u OPENAI_MODEL -u OPENAI_REASONING_EFFORT -u OPENAI_BASE_URL${env_assigns} PYTHONPATH='${workdir}' PYTHONDONTWRITEBYTECODE=1 '${PY_BIN}' -c \"${py_code}\"" || return 1
  fi
  return 0
}

validate_root_backup_hierarchy() {
  local target_dir="$1"
  local require_target_exists="${2:-1}"
  local enforce_root_uid="0"
  if [[ "${TEST_MODE}" -eq 0 && "$(uname -s)" == "Linux" ]]; then
    enforce_root_uid="1"
  fi
  local py_target py_app py_legacy py_broot
  py_target="$(to_py_path "${target_dir}")"
  py_app="$(to_py_path "${APP_DIR}")"
  py_legacy="$(to_py_path "${LEGACY_GUARD_BACKUP_DIR}")"
  py_broot="$(to_py_path "${BACKUP_ROOT}")"

  run_root_python - "${py_target}" "${require_target_exists}" "${enforce_root_uid}" "${py_app}" "${py_legacy}" "${py_broot}" <<'PY' || return 1
import os
import stat
import sys

target_raw = sys.argv[1]
require_exists = sys.argv[2] == "1"
enforce_root_uid = sys.argv[3] == "1"
app_dir = os.path.normpath(sys.argv[4])
legacy_guard_dir = os.path.normpath(sys.argv[5])
backup_root = os.path.normpath(sys.argv[6])

if not target_raw or not os.path.isabs(target_raw):
    print(f"BACKUP_TRUST_FAILED: backup path must be absolute: {target_raw}")
    sys.exit(1)

norm = os.path.normpath(target_raw)
for forbidden in (app_dir, legacy_guard_dir):
    if norm == forbidden or norm.startswith(forbidden + os.sep):
        print(f"BACKUP_TRUST_FAILED: refusing guard-owned path {norm} (under {forbidden})")
        sys.exit(1)

# Walk every ancestor component from root down to target without following symlinks.
parts = []
cur = norm
while True:
    parts.append(cur)
    parent = os.path.dirname(cur)
    if parent == cur:
        break
    cur = parent
parts.reverse()

backup_admin_parent = os.path.dirname(backup_root)

for idx, comp in enumerate(parts):
    try:
        st = os.lstat(comp)
    except FileNotFoundError:
        if require_exists:
            print(f"BACKUP_TRUST_FAILED: path component missing: {comp}")
            sys.exit(1)
        # Allow missing leaf components only during pre-creation check of BACKUP_ROOT
        # (their existing ancestors must still be verified above).
        if idx == 0:
            print(f"BACKUP_TRUST_FAILED: root missing: {comp}")
            sys.exit(1)
        break
    if stat.S_ISLNK(st.st_mode):
        print(f"BACKUP_TRUST_FAILED: refusing symlink in backup hierarchy: {comp}")
        sys.exit(1)
    if not stat.S_ISDIR(st.st_mode):
        print(f"BACKUP_TRUST_FAILED: non-directory in backup hierarchy: {comp}")
        sys.exit(1)
    if enforce_root_uid:
        if st.st_uid != 0:
            print(f"BACKUP_TRUST_FAILED: component not root-owned (uid={st.st_uid}): {comp}")
            sys.exit(1)
        mode = stat.S_IMODE(st.st_mode)
        if mode & 0o022:
            print(f"BACKUP_TRUST_FAILED: component is group/world writable (mode={oct(mode)}): {comp}")
            sys.exit(1)
        # Admin backup parent, BACKUP_ROOT, and backup-id dir must be strictly 0700 (no group/other access).
        is_private_dir = (
            comp == backup_admin_parent
            or comp == backup_root
            or comp.startswith(backup_root + os.sep)
            or (require_exists and comp == norm)
        )
        if is_private_dir and (mode & 0o077):
            print(f"BACKUP_TRUST_FAILED: backup dir must be mode 0700 (got {oct(mode)}): {comp}")
            sys.exit(1)

if require_exists and enforce_root_uid:
    env_bak = os.path.join(norm, ".env")
    if os.path.lexists(env_bak):
        st_env = os.lstat(env_bak)
        if stat.S_ISLNK(st_env.st_mode) or not stat.S_ISREG(st_env.st_mode):
            print(f"BACKUP_TRUST_FAILED: backup .env is not a regular file: {env_bak}")
            sys.exit(1)
        if st_env.st_uid != 0:
            print(f"BACKUP_TRUST_FAILED: backup .env not root-owned (uid={st_env.st_uid})")
            sys.exit(1)
        if stat.S_IMODE(st_env.st_mode) & 0o077:
            print(f"BACKUP_TRUST_FAILED: backup .env must be mode 0600 (got {oct(stat.S_IMODE(st_env.st_mode))})")
            sys.exit(1)
PY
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
  # Root-side stdlib-only validation (never runs guard-writable Python as root).
  (
    cd "${env_dir}" || exit 1
    run_root_python - <<'PY'
import re
import sys
from pathlib import Path

env_path = Path(".env")
if env_path.is_symlink() or not env_path.is_file():
    print("ENV_VALIDATION_FAILED: .env must be a regular file")
    sys.exit(1)

text = env_path.read_text(encoding="utf-8")
kv_pat = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")
model_lines = []
for idx, raw_line in enumerate(text.splitlines(), start=1):
    stripped = raw_line.strip()
    if not stripped or stripped.startswith("#"):
        continue
    m = kv_pat.match(raw_line)
    if not m:
        print(f"ENV_VALIDATION_FAILED: malformed .env entry on line {idx}")
        sys.exit(1)
    key, raw_val = m.group(1), m.group(2).strip()
    if raw_val.startswith("'") and (len(raw_val) < 2 or not raw_val.endswith("'")):
        print(f"ENV_VALIDATION_FAILED: unclosed single quote on line {idx}")
        sys.exit(1)
    if raw_val.startswith('"') and (len(raw_val) < 2 or not raw_val.endswith('"')):
        print(f"ENV_VALIDATION_FAILED: unclosed double quote on line {idx}")
        sys.exit(1)
    if key == "OPENAI_MODEL":
        model_lines.append(idx)

if len(model_lines) > 1:
    print(
        f"ENV_VALIDATION_FAILED: ambiguous/conflicting OPENAI_MODEL declarations on lines {model_lines}"
    )
    sys.exit(1)
print(f"ENV_PREFLIGHT_OK declarations={len(model_lines)}")
PY
  ) || return 1
  return 0
}

read_dotenv_model() {
  # Root-side stdlib-only parser reading backup or live .env without invoking guard venv.
  # Prints "SET:<model>" or "UNSET:"; exits non-zero on missing/malformed/ambiguous .env.
  local env_dir="$1"
  if [[ ! -f "${env_dir}/.env" || -L "${env_dir}/.env" ]]; then
    echo "ENV_READ_FAILED: regular .env not found in ${env_dir}" >&2
    return 1
  fi
  (
    cd "${env_dir}" || exit 1
    run_root_python - <<'PY'
import re
import sys
from pathlib import Path

env_path = Path(".env")
if env_path.is_symlink() or not env_path.is_file():
    print("ENV_READ_FAILED: .env must be a regular file", file=sys.stderr)
    sys.exit(1)

text = env_path.read_text(encoding="utf-8")
kv_pat = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")
found = []

def _unquote(val: str) -> str:
    val = val.strip()
    if not val:
        return ""
    if val[0] == "'":
        if len(val) < 2 or val[-1] != "'":
            raise ValueError("unclosed single quote")
        return val[1:-1]
    if val[0] == '"':
        if len(val) < 2 or val[-1] != '"':
            raise ValueError("unclosed double quote")
        return val[1:-1]
    # Unquoted: strip inline comment preceded by whitespace.
    val = re.sub(r"\s+#.*$", "", val).strip()
    return val

for idx, raw_line in enumerate(text.splitlines(), start=1):
    stripped = raw_line.strip()
    if not stripped or stripped.startswith("#"):
        continue
    m = kv_pat.match(raw_line)
    if not m:
        print(f"ENV_READ_FAILED: malformed line {idx}", file=sys.stderr)
        sys.exit(1)
    if m.group(1) == "OPENAI_MODEL":
        try:
            found.append(_unquote(m.group(2)).strip())
        except ValueError as err:
            print(f"ENV_READ_FAILED: {err} on line {idx}", file=sys.stderr)
            sys.exit(1)

if len(found) > 1:
    print("ENV_READ_FAILED: ambiguous OPENAI_MODEL declarations", file=sys.stderr)
    sys.exit(1)
if len(found) == 1 and found[0]:
    print("SET:" + found[0])
else:
    print("UNSET:")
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

  # Perform deterministic .env mutation with root-owned system python -I (stdlib-only).
  local tmp_name
  tmp_name="$(
    cd "${env_dir}" || exit 1
    run_root_python - "${new_model}" <<'PY'
import os
import re
import sys
import tempfile
from pathlib import Path

target_model = sys.argv[1].strip()
env_path = Path(".env")
orig_text = env_path.read_text(encoding="utf-8")

kv_pat = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")

def _parse_map(content: str) -> tuple[dict[str, str], list[int]]:
    parsed: dict[str, str] = {}
    model_indices: list[int] = []
    for idx, line in enumerate(content.splitlines()):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = kv_pat.match(line)
        if not m:
            raise ValueError(f"malformed line {idx + 1}")
        k, raw_v = m.group(1), m.group(2).strip()
        if k == "OPENAI_MODEL":
            model_indices.append(idx)
        parsed[k] = raw_v
    return parsed, model_indices

orig_map, matched_indices = _parse_map(orig_text)
if len(matched_indices) > 1:
    print(f"ENV_UPDATE_FAILED: ambiguous OPENAI_MODEL lines {matched_indices}", file=sys.stderr)
    sys.exit(1)

lines = orig_text.splitlines(keepends=True)
newline = "\r\n" if "\r\n" in orig_text else "\n"
new_line = f"OPENAI_MODEL={target_model}{newline}"
if len(matched_indices) == 1:
    lines[matched_indices[0]] = new_line
else:
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] = lines[-1] + newline
    lines.append(new_line)

fd, tmp_path = tempfile.mkstemp(prefix=".env.tmp.", dir=".")
try:
    os.chmod(tmp_path, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
        handle.write("".join(lines))
    new_text = Path(tmp_path).read_text(encoding="utf-8")
    new_map, new_indices = _parse_map(new_text)
    if len(new_indices) != 1 or new_map.get("OPENAI_MODEL") != target_model:
        print("ENV_UPDATE_FAILED: updated .env did not resolve target OPENAI_MODEL", file=sys.stderr)
        sys.exit(1)
    for k, v in orig_map.items():
        if k == "OPENAI_MODEL":
            continue
        if new_map.get(k) != v:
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

  # Cross-check updated .env using python-dotenv ONLY under APP_USER (never as root).
  run_as_app_user "${env_dir}" \
    "from pathlib import Path; from dotenv import dotenv_values; val = str(dotenv_values(Path('.env')).get('OPENAI_MODEL') or '').strip(); assert val == '${new_model}', val" || {
    echo "ENV_UPDATE_FAILED: app python-dotenv did not resolve OPENAI_MODEL=${new_model}"
    return 1
  }
  return 0
}

verify_effective_runtime_model() {
  local expected_model="$1"
  local allow_unset="${2:-0}"

  if [[ -z "${expected_model}" && "${allow_unset}" != "allow_unset" ]]; then
    echo "EFFECTIVE_MODEL_FAILED: expected model is empty"
    return 1
  fi
  if [[ -n "${expected_model}" ]] && ! is_safe_model_name "${expected_model}"; then
    echo "EFFECTIVE_MODEL_FAILED: unsafe expected model ${expected_model}"
    return 1
  fi
  if [[ "${TEST_MODE}" -eq 1 && "${FAIL_STAGE}" == "effective_model" ]]; then
    echo "Injected effective runtime model verification failure"
    return 1
  fi

  # In production mode (TEST_MODE=0), inspect the ACTUAL running systemd service process
  # (ActiveState, SubState, MainPID, WorkingDirectory, Environment, EnvironmentFiles,
  # and /proc/<MainPID>/environ) using root-owned system python -I.
  # Extracts ONLY allowlisted non-secret keys (never reads/prints OPENAI_API_KEY or dumps environ).
  local -a proc_env_args=()
  if [[ "${TEST_MODE}" -eq 0 ]]; then
    local svc_info
    svc_info="$(systemctl show -p ActiveState -p SubState -p MainPID -p WorkingDirectory -p Environment -p EnvironmentFiles language-guard.service)" || {
      echo "EFFECTIVE_MODEL_FAILED: unable to inspect language-guard.service via systemctl show"
      return 1
    }

    local extracted_lines py_app_dir py_proc_root
    py_app_dir="$(to_py_path "${APP_DIR}")"
    py_proc_root="$(to_py_path "${PROC_ROOT}")"
    extracted_lines="$(
      run_root_python - "${py_app_dir}" "${py_proc_root}" "${svc_info}" <<'PY'
import os
import sys
from pathlib import Path

expected_app_dir = os.path.normpath(sys.argv[1])
proc_root = Path(sys.argv[2])
svc_text = sys.argv[3]
props: dict[str, str] = {}
for line in svc_text.splitlines():
    if "=" in line:
        k, v = line.split("=", 1)
        props[k.strip()] = v.strip()

active = props.get("ActiveState", "")
sub = props.get("SubState", "")
if active != "active" or sub != "running":
    print(f"EFFECTIVE_MODEL_FAILED: service not active/running (ActiveState={active} SubState={sub})", file=sys.stderr)
    sys.exit(1)

raw_pid = props.get("MainPID", "")
if not raw_pid.isdigit() or int(raw_pid) <= 1:
    print(f"EFFECTIVE_MODEL_FAILED: unverifiable MainPID={raw_pid}", file=sys.stderr)
    sys.exit(1)
pid = int(raw_pid)

wd = props.get("WorkingDirectory", "")
if wd and os.path.normpath(wd) != expected_app_dir:
    print(f"EFFECTIVE_MODEL_FAILED: unexpected WorkingDirectory={wd}", file=sys.stderr)
    sys.exit(1)

# Inspect actual running process /proc/<MainPID>/environ in memory; retain ONLY allowlisted
# non-secret runtime-affecting keys (captures Environment=, EnvironmentFile=, and drop-ins).
environ_path = proc_root / str(pid) / "environ"
try:
    raw_environ = environ_path.read_bytes()
except OSError as err:
    print(f"EFFECTIVE_MODEL_FAILED: cannot read running service process environ ({err.strerror or err})", file=sys.stderr)
    sys.exit(1)

cmdline_path = proc_root / str(pid) / "cmdline"
if cmdline_path.exists():
    try:
        cmdline_parts = [p.decode("utf-8", errors="replace") for p in cmdline_path.read_bytes().split(b"\x00") if p]
        if not any("account_server.py" in part for part in cmdline_parts):
            print("EFFECTIVE_MODEL_FAILED: running MainPID cmdline does not reference account_server.py", file=sys.stderr)
            sys.exit(1)
    except OSError as err:
        print(f"EFFECTIVE_MODEL_FAILED: cannot read running service cmdline ({err.strerror or err})", file=sys.stderr)
        sys.exit(1)

ALLOWLIST = (
    "OPENAI_MODEL",
    "OPENAI_REASONING_EFFORT",
    "OPENAI_BASE_URL",
    "LG_DATA_DIR",
    "XDG_CONFIG_HOME",
    "HOME",
)
captured: dict[str, str] = {}
for item in raw_environ.split(b"\x00"):
    if not item or b"=" not in item:
        continue
    k_b, v_b = item.split(b"=", 1)
    k = k_b.decode("utf-8", errors="replace")
    if k in ALLOWLIST:
        v = v_b.decode("utf-8", errors="replace")
        if "\n" in v or "\r" in v or "'" in v:
            print(f"EFFECTIVE_MODEL_FAILED: unsafe character in running service env key {k}", file=sys.stderr)
            sys.exit(1)
        captured[k] = v

for k in ALLOWLIST:
    if k in captured:
        print(f"{k}={captured[k]}")
PY
    )" || {
      echo "EFFECTIVE_MODEL_FAILED: unable to verify running service process context"
      return 1
    }

    local kv
    while IFS= read -r kv; do
      [[ -z "${kv}" ]] && continue
      proc_env_args+=("${kv}")
    done <<< "${extracted_lines}"
  fi

  # Execute under actual APP_USER & APP_DIR with the exact allowlisted running-service
  # process env vars to verify real settings.json > process env > .env > default precedence.
  local verify_py
  if [[ -n "${expected_model}" ]]; then
    verify_py="import config, ai.openai_provider as mod; r = getattr(config, 'reload', None); r() if callable(r) else None; p = mod.OpenAIProvider(); eff = p._model_name(); assert eff == '${expected_model}', (eff, '${expected_model}'); fn = getattr(p, '_build_chat_kwargs', None); kw = fn('sys', 'usr', temperature=0.2, max_tokens=160) if callable(fn) else {}; assert (not eff.lower().startswith('gpt-6-luna')) or (callable(fn) and 'temperature' not in kw and 'max_completion_tokens' in kw), sorted(kw); print('EFFECTIVE_MODEL_OK model=' + eff + ' reasoning_effort=' + str(kw.get('reasoning_effort')))"
  else
    verify_py="import config, ai.openai_provider as mod; r = getattr(config, 'reload', None); r() if callable(r) else None; p = mod.OpenAIProvider(); eff = p._model_name(); assert bool(eff), 'empty effective model'; fn = getattr(p, '_build_chat_kwargs', None); kw = fn('sys', 'usr', temperature=0.2, max_tokens=160) if callable(fn) else {}; print('EFFECTIVE_MODEL_OK model=' + eff + ' reasoning_effort=' + str(kw.get('reasoning_effort')))"
  fi
  run_as_app_user "${APP_DIR}" "${verify_py}" ${proc_env_args[@]+"${proc_env_args[@]}"} || {
    echo "EFFECTIVE_MODEL_FAILED: runtime provider model did not resolve to ${expected_model:-<default>}"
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

  # 1. Validate backup trust hierarchy AND every manifest entry BEFORE modifying anything.
  if ! validate_root_backup_hierarchy "${bdir}" 1; then
    echo "ROLLBACK_FAILED: untrusted backup directory hierarchy ${bdir}"
    return 1
  fi
  if ! validate_backup_manifest "${bdir}"; then
    echo "ROLLBACK_FAILED: backup validation failed for ${bdir}"
    return 1
  fi

  local has_caddy=0
  local has_env=0
  local restored_model_spec=""
  local restored_env_model=""

  # Pre-read rollback model from backup .env BEFORE mutating anything (never suppress errors!).
  if grep -Fxq "REPLACED_ENV .env" "${manifest}"; then
    restored_model_spec="$(read_dotenv_model "${bdir}")" || {
      echo "ROLLBACK_FAILED: unable to read rollback model from backup .env"
      return 1
    }
    if [[ "${restored_model_spec}" == SET:* ]]; then
      restored_env_model="${restored_model_spec#SET:}"
    elif [[ "${restored_model_spec}" == "UNSET:" ]]; then
      restored_env_model=""
    else
      echo "ROLLBACK_FAILED: unexpected rollback model parse output"
      return 1
    fi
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
      echo "RESTORED .env"
    fi
  done < "${manifest}"

  # 2. Restart ONLY services scoped to what changed, and verify backend health + effective model.
  if ! restart_services "rollback" "${has_caddy}"; then
    echo "ROLLBACK_FAILED: service restart failed after restoring files"
    return 1
  fi
  if ! check_rollback_health "${has_caddy}"; then
    echo "ROLLBACK_FAILED: backend health verification failed after rollback"
    return 1
  fi
  if [[ "${has_env}" -eq 1 ]]; then
    if [[ -n "${restored_env_model}" ]]; then
      if ! verify_effective_runtime_model "${restored_env_model}"; then
        echo "ROLLBACK_FAILED: effective runtime model mismatch after restoring .env"
        return 1
      fi
    else
      if ! verify_effective_runtime_model "" "allow_unset"; then
        echo "ROLLBACK_FAILED: unverifiable effective runtime model after restoring .env"
        return 1
      fi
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
      SYSTEM_PY_BIN="${TEST_PYTHON:-python3}"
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

verify_trusted_system_python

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

# 1. Verify all source files, required peers, backup parent trust, and .env BEFORE touching anything.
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
validate_root_backup_hierarchy "${BACKUP_ROOT}" 0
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
# Copies .py files only (never .env or SQLite databases). Always executes under APP_USER.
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

# 4. Create unique, root-controlled 0700 backup directory outside guard-owned /var/backups/language-guard.
if [[ "${TEST_MODE}" -eq 0 ]]; then
  install -d -o root -g root -m 0700 "$(dirname "${BACKUP_ROOT}")"
  install -d -o root -g root -m 0700 "${BACKUP_ROOT}"
else
  mkdir -p "${BACKUP_ROOT}"
  chmod 0700 "${BACKUP_ROOT}"
fi
BACKUP_DIR="$(mktemp -d "${BACKUP_ROOT}/$(date -u +%Y%m%d-%H%M%S)-XXXXXX")"
chmod 0700 "${BACKUP_DIR}"
if [[ "${TEST_MODE}" -eq 0 ]]; then
  chown root:root "${BACKUP_DIR}"
fi
validate_root_backup_hierarchy "${BACKUP_DIR}" 1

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

# Verify backup trust hierarchy & completeness before modifying any live file.
validate_root_backup_hierarchy "${BACKUP_DIR}" 1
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

# 6. Post-copy import check on live APP_DIR before restarting services (runs under APP_USER).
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
