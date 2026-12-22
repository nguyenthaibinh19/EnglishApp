#!/bin/bash
# Safe, bounded production updater for LangStudyGuard Hetzner backend.
# Preserves accounts.db, study_sync.db, STUDY_SYNC_ENABLED, historical backups
# under /var/backups/language-guard, all systemd backup/health timers, and
# /opt/language-guard-offbox untouched.
#
# Trust-boundary invariants:
# - Never executes guard-writable APP_DIR/venv Python code as root; all root-side
#   operations use root-owned system Python (/usr/bin/python3 -I, stdlib-only).
# - Never performs privileged path-based cp/chown/chmod/rm/mv on guard-writable
#   APP_DIR: all APP_DIR reads/writes/unlinks drop privileges to APP_USER and use
#   descriptor-based dir_fd + O_NOFOLLOW traversal + lstat leaf-symlink rejection
#   + atomic O_CREAT|O_EXCL|O_NOFOLLOW temp replacement.
# - Stores migration backups under a separately trusted root-owned 0700 hierarchy
#   (/var/backups/language-guard-admin/updates), validating every parent ancestor.
# - Verifies the effective runtime provider model against the actual running
#   systemd service process (/proc/<MainPID>/environ allowlisted non-secret keys
#   + settings.json + .env) without querying systemd Environment/EnvironmentFiles
#   or passing/printing secrets.
#
# Production usage on the Hetzner VPS (from a clean checkout of canonical main):
#   # 1. Public-beta backend deployment (accounts, OTP email, quotas; preserves /etc/caddy/Caddyfile byte-for-byte;
#   #    production already runs gpt-6-luna, so omit --set-model unless explicitly changing OPENAI_MODEL):
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --public-beta
#
#   # 2. Isolated AI/model migration ONLY (preserves /etc/caddy/Caddyfile & website routing byte-for-byte):
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --ai-only --set-model gpt-6-luna
#
#   # 3. Full /api/lemmatize + AI closure while preserving existing /etc/caddy/Caddyfile:
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --skip-caddy --set-model gpt-6-luna
#
#   # 4. Full /api/lemmatize + Caddy edge-timeout update:
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh langstudyguard.com
#
# Record durable root-owned Public Beta activation marker BEFORE first authorized activation
# (including Owner-authorized private live smoke):
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --record-public-beta-activation --reason private-live-smoke
#
# Manual rollback to a previously recorded backup directory (scoped strictly to changed files):
#   sudo bash deploy/hetzner/deploy_lemmatize_update.sh --rollback /var/backups/language-guard-admin/updates/<backup-id>
#   # Note: once the durable activation marker exists or Public Beta state is detected, downgrading to a
#   # pre-Public-Beta backend is permanently refused (fail closed), even after pausing or clearing the DB.
#   # After activation, prefer PUBLIC_REGISTRATION_ENABLED=0, AI_EMERGENCY_DISABLE=1, or forward recovery.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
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
PUBLIC_BETA=0
SKIP_CADDY=0
ACTIVATION_MARKER_PATH=""
ACTIVATION_REASON="authorized-activation"

# Exact bounded Python closure updated for full / public-beta backend deployment:
# covers /api/lemmatize, persistent quotas, GPT-6 Luna, self-registration, OTP email,
# scrypt auth, session revocation, consent/data-request, auth abuse limits, and sync entitlements.
FILES=(
  account_server.py
  account_store.py
  ai_quota.py
  ai_teacher.py
  app_environment.py
  auth_limits.py
  config.py
  email_sender.py
  languages.py
  lemmatize_quota.py
  sync_http.py
  ai/__init__.py
  ai/base.py
  ai/service.py
  ai/openai_provider.py
)

# Minimal bounded Python closure for isolated AI/model migration (--ai-only).
# Preserves account_server.py, account_store.py, sync_http.py, ai_teacher.py, ai/service.py, Caddyfile, and website routing untouched.
AI_ONLY_FILES=(
  app_environment.py
  config.py
  languages.py
  ai/base.py
  ai/openai_provider.py
)

# Explicit alias for Public Beta backend deployment (--public-beta, SKIP_CADDY=1 + accounts.db pre-migration snapshot).
PUBLIC_BETA_FILES=(
  account_server.py
  account_store.py
  ai_quota.py
  ai_teacher.py
  app_environment.py
  auth_limits.py
  config.py
  email_sender.py
  languages.py
  lemmatize_quota.py
  sync_http.py
  ai/__init__.py
  ai/base.py
  ai/service.py
  ai/openai_provider.py
)

# Pre-existing peer modules expected to remain in APP_DIR during --ai-only (never overwritten by --ai-only).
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

# Pre-existing peer modules expected to remain in APP_DIR during full / --public-beta (account_store.py and sync_http.py are updated).
PUBLIC_BETA_REQUIRED_PEERS=(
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

# Descriptor-safe, drop-privilege filesystem helper for all operations on guard-writable APP_DIR.
# Subcommands:
#   stage-py                 <app_dir> <stage_dir> <app_user> <drop_privs>
#   backup-file              <app_dir> <rel> <dest_file> <dest_mode_oct> <app_user> <drop_privs>
#   backup-sqlite            <app_dir> <rel> <dest_file> <app_user> <drop_privs>
#   inspect-public-beta-state <app_dir> <allow_stub_non_sqlite> <app_user> <drop_privs>
#   write-file               <src_file> <app_dir> <rel> <dest_mode_oct> <app_user> <drop_privs>
#   remove-file              <app_dir> <rel> <app_user> <drop_privs>
safe_app_fs() {
  local subcmd="$1"
  shift
  local drop_privs="0"
  if [[ "${TEST_MODE}" -eq 0 && "$(uname -s)" == "Linux" ]]; then
    drop_privs="1"
  fi
  run_root_python - "${subcmd}" "${APP_USER}" "${drop_privs}" "$@" <<'PY' || return 1
import errno
import hashlib
import os
import secrets
import shutil
import sqlite3
import stat
import sys
import tempfile

subcmd = sys.argv[1]
app_user = sys.argv[2]
drop_privs = sys.argv[3] == "1"
args = sys.argv[4:]

IS_POSIX = os.name == "posix"


def _fail(msg: str) -> None:
    print(f"SAFE_FS_FAILED: {msg}", file=sys.stderr)
    sys.exit(1)


def _lookup_app_ids() -> tuple[int, int]:
    import pwd

    pw = pwd.getpwnam(app_user)
    if pw.pw_uid == 0:
        _fail(f"refusing root uid for APP_USER={app_user}")
    return pw.pw_uid, pw.pw_gid


def _drop_permanently() -> None:
    if not (IS_POSIX and drop_privs and os.geteuid() == 0):
        return
    uid, gid = _lookup_app_ids()
    os.setgroups([])
    os.setgid(gid)
    os.setuid(uid)
    if os.geteuid() != uid or os.getuid() != uid:
        _fail("failed to drop privileges permanently")


def _split_rel(rel: str) -> tuple[list[str], str]:
    clean = rel.replace("\\", "/")
    if not clean or clean.startswith("/") or ".." in clean.split("/"):
        _fail(f"unsafe relative path: {rel}")
    parts = [p for p in clean.split("/") if p and p != "."]
    if not parts:
        _fail(f"empty relative path: {rel}")
    return parts[:-1], parts[-1]


def _open_dir_chain_posix(base_dir: str, dir_parts: list[str], *, create: bool) -> int:
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        dfd = os.open(base_dir, flags)
    except OSError as err:
        _fail(f"cannot open base dir {base_dir} without following symlinks: {err}")
    try:
        st = os.fstat(dfd)
        if not stat.S_ISDIR(st.st_mode):
            _fail(f"base path is not a directory: {base_dir}")
        for part in dir_parts:
            try:
                next_fd = os.open(part, flags, dir_fd=dfd)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(part, 0o755, dir_fd=dfd)
                except FileExistsError:
                    pass
                try:
                    next_fd = os.open(part, flags, dir_fd=dfd)
                except OSError as err:
                    _fail(f"refusing non-directory/symlink parent '{part}': {err}")
            except OSError as err:
                _fail(f"refusing symlink/unsafe parent directory '{part}': {err}")
            os.close(dfd)
            dfd = next_fd
        return dfd
    except Exception:
        os.close(dfd)
        raise


def _read_regular_file_nofollow(path: str) -> bytes:
    if IS_POSIX:
        flags = os.O_RDONLY | os.O_NOFOLLOW
        try:
            fd = os.open(path, flags)
        except OSError as err:
            _fail(f"cannot open source file {path}: {err}")
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                _fail(f"source is not a regular file: {path}")
            chunks = []
            while True:
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                chunks.append(chunk)
            return b"".join(chunks)
        finally:
            os.close(fd)
    if os.path.islink(path) or not os.path.isfile(path):
        _fail(f"source is not a regular file: {path}")
    with open(path, "rb") as f:
        return f.read()


def _read_app_file_nofollow(app_dir: str, rel: str) -> bytes | None:
    """Read a regular file inside app_dir without following any symlinks.
    Returns None ONLY if the file or its parent directory does not exist.
    Fails closed on any symlink (parent or leaf) or non-regular file."""
    dir_parts, leaf = _split_rel(rel)
    if IS_POSIX:
        try:
            dfd = _open_dir_chain_posix(app_dir, dir_parts, create=False)
        except FileNotFoundError:
            return None
        try:
            try:
                st_leaf = os.lstat(leaf, dir_fd=dfd)
            except FileNotFoundError:
                return None
            if stat.S_ISLNK(st_leaf.st_mode):
                _fail(f"refusing symlink in APP_DIR: {rel}")
            if not stat.S_ISREG(st_leaf.st_mode):
                _fail(f"refusing non-regular file in APP_DIR: {rel}")
            fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dfd)
            try:
                st = os.fstat(fd)
                if not stat.S_ISREG(st.st_mode):
                    _fail(f"refusing non-regular file in APP_DIR: {rel}")
                chunks = []
                while True:
                    chunk = os.read(fd, 65536)
                    if not chunk:
                        break
                    chunks.append(chunk)
                return b"".join(chunks)
            finally:
                os.close(fd)
        finally:
            os.close(dfd)
    # Windows synthetic-test fallback
    cur = app_dir
    if os.path.islink(cur):
        _fail(f"refusing symlink APP_DIR: {cur}")
    for part in dir_parts:
        cur = os.path.join(cur, part)
        if os.path.islink(cur):
            _fail(f"refusing symlink parent directory: {part}")
        if not os.path.exists(cur):
            return None
        if not os.path.isdir(cur):
            _fail(f"parent is not a directory: {part}")
    target = os.path.join(cur, leaf)
    if os.path.islink(target):
        _fail(f"refusing symlink in APP_DIR: {rel}")
    if not os.path.exists(target):
        return None
    if not os.path.isfile(target):
        _fail(f"refusing non-regular file in APP_DIR: {rel}")
    with open(target, "rb") as f:
        return f.read()


def _write_root_backup_file(dest_file: str, data: bytes, mode: int) -> None:
    parent = os.path.dirname(dest_file)
    if parent:
        os.makedirs(parent, mode=0o700, exist_ok=True)
    if IS_POSIX:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        fd = os.open(dest_file, flags, mode)
        try:
            os.fchmod(fd, mode)
            view = memoryview(data)
            written = 0
            while written < len(view):
                written += os.write(fd, view[written:])
            os.fsync(fd)
        finally:
            os.close(fd)
        if drop_privs and os.geteuid() == 0:
            os.lchown(dest_file, 0, 0)
            os.chmod(dest_file, mode)
    else:
        with open(dest_file, "wb") as f:
            f.write(data)
        try:
            os.chmod(dest_file, mode)
        except OSError:
            pass


def _write_app_file_atomic(app_dir: str, rel: str, data: bytes, mode: int) -> str:
    """Write data into app_dir/rel after permanent privilege drop, rejecting any
    parent symlink, destination symlink, or dangling destination symlink."""
    dir_parts, leaf = _split_rel(rel)
    expected_sha = hashlib.sha256(data).hexdigest()

    if IS_POSIX:
        dfd = _open_dir_chain_posix(app_dir, dir_parts, create=True)
        tmp_name = f".{leaf}.tmp.{secrets.token_hex(8)}"
        tmp_created = False
        try:
            # Explicitly reject pre-existing destination symlink (including dangling symlinks).
            try:
                st_existing = os.lstat(leaf, dir_fd=dfd)
                if stat.S_ISLNK(st_existing.st_mode):
                    _fail(f"refusing destination symlink: {rel}")
                if not stat.S_ISREG(st_existing.st_mode):
                    _fail(f"refusing non-regular destination: {rel}")
            except FileNotFoundError:
                pass

            fd = os.open(
                tmp_name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                mode,
                dir_fd=dfd,
            )
            tmp_created = True
            try:
                os.fchmod(fd, mode)
                view = memoryview(data)
                written = 0
                while written < len(view):
                    written += os.write(fd, view[written:])
                os.fsync(fd)
            finally:
                os.close(fd)

            # Re-check leaf right before renameat (and renameat itself never follows leaf symlinks).
            try:
                st_again = os.lstat(leaf, dir_fd=dfd)
                if stat.S_ISLNK(st_again.st_mode):
                    _fail(f"refusing destination symlink: {rel}")
            except FileNotFoundError:
                pass

            os.replace(tmp_name, leaf, src_dir_fd=dfd, dst_dir_fd=dfd)
            tmp_created = False

            # Verify checksum by reopening leaf with O_NOFOLLOW via dir_fd.
            vfd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dfd)
            try:
                vst = os.fstat(vfd)
                if not stat.S_ISREG(vst.st_mode):
                    _fail(f"post-write destination is not regular file: {rel}")
                h = hashlib.sha256()
                while True:
                    chunk = os.read(vfd, 65536)
                    if not chunk:
                        break
                    h.update(chunk)
                actual_sha = h.hexdigest()
            finally:
                os.close(vfd)
            if actual_sha != expected_sha:
                _fail(f"checksum mismatch writing {rel}")
            return actual_sha
        except BaseException:
            if tmp_created:
                try:
                    os.unlink(tmp_name, dir_fd=dfd)
                except OSError:
                    pass
            raise
        finally:
            os.close(dfd)

    # Windows synthetic-test fallback
    cur = app_dir
    if os.path.islink(cur):
        _fail(f"refusing symlink APP_DIR: {cur}")
    for part in dir_parts:
        cur = os.path.join(cur, part)
        if os.path.islink(cur):
            _fail(f"refusing symlink parent directory: {part}")
        os.makedirs(cur, exist_ok=True)
    target = os.path.join(cur, leaf)
    if os.path.islink(target):
        _fail(f"refusing destination symlink: {rel}")
    tmp_path = os.path.join(cur, f".{leaf}.tmp.{secrets.token_hex(8)}")
    try:
        with open(tmp_path, "wb") as f:
            f.write(data)
        try:
            os.chmod(tmp_path, mode)
        except OSError:
            pass
        os.replace(tmp_path, target)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
        except OSError:
            pass
        raise
    with open(target, "rb") as f:
        actual_sha = hashlib.sha256(f.read()).hexdigest()
    if actual_sha != expected_sha:
        _fail(f"checksum mismatch writing {rel}")
    return actual_sha


def _validate_sqlite_target_nofollow(app_dir: str, rel: str) -> str | None:
    """Validate that app_dir/rel (and any -wal/-shm sidecars) are regular non-symlink files.
    Returns the normalized full path if present, or None if the DB file does not exist."""
    dir_parts, leaf = _split_rel(rel)
    if IS_POSIX:
        try:
            dfd = _open_dir_chain_posix(app_dir, dir_parts, create=False)
        except FileNotFoundError:
            return None
        try:
            try:
                st_leaf = os.lstat(leaf, dir_fd=dfd)
            except FileNotFoundError:
                return None
            if stat.S_ISLNK(st_leaf.st_mode):
                _fail(f"refusing symlink sqlite db in APP_DIR: {rel}")
            if not stat.S_ISREG(st_leaf.st_mode):
                _fail(f"refusing non-regular sqlite db in APP_DIR: {rel}")
            for sidecar in (f"{leaf}-wal", f"{leaf}-shm", f"{leaf}-journal"):
                try:
                    st_sc = os.lstat(sidecar, dir_fd=dfd)
                except FileNotFoundError:
                    continue
                if stat.S_ISLNK(st_sc.st_mode) or not stat.S_ISREG(st_sc.st_mode):
                    _fail(f"refusing symlink/non-regular sqlite sidecar in APP_DIR: {sidecar}")
            return os.path.join(app_dir, *dir_parts, leaf)
        finally:
            os.close(dfd)
    cur = app_dir
    if os.path.islink(cur):
        _fail(f"refusing symlink APP_DIR: {cur}")
    for part in dir_parts:
        cur = os.path.join(cur, part)
        if os.path.islink(cur):
            _fail(f"refusing symlink parent directory: {part}")
        if not os.path.exists(cur):
            return None
        if not os.path.isdir(cur):
            _fail(f"parent is not a directory: {part}")
    target = os.path.join(cur, leaf)
    if os.path.islink(target):
        _fail(f"refusing symlink sqlite db in APP_DIR: {rel}")
    if not os.path.exists(target):
        return None
    if not os.path.isfile(target):
        _fail(f"refusing non-regular sqlite db in APP_DIR: {rel}")
    for sidecar in (f"{target}-wal", f"{target}-shm", f"{target}-journal"):
        if os.path.islink(sidecar):
            _fail(f"refusing symlink sqlite sidecar in APP_DIR: {sidecar}")
    return target


def _open_sqlite_readonly_safe(db_path: str) -> sqlite3.Connection:
    """Open SQLite DB read-only when possible; fall back to normal connect under APP_USER for WAL without -shm."""
    uri = "file:" + db_path.replace("\\", "/") + "?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=5.0)
        conn.execute("SELECT name FROM sqlite_master LIMIT 1").fetchall()
        return conn
    except sqlite3.OperationalError:
        try:
            conn.close()
        except Exception:
            pass
        return sqlite3.connect(db_path, timeout=5.0)


def _snapshot_sqlite_bytes(db_path: str) -> bytes:
    """Create a WAL-consistent SQLite backup snapshot as bytes while running as APP_USER."""
    src = _open_sqlite_readonly_safe(db_path)
    try:
        mem = sqlite3.connect(":memory:")
        try:
            src.backup(mem)
            if hasattr(mem, "serialize"):
                return mem.serialize()
        finally:
            mem.close()
        # Fallback for Python < 3.11 without Connection.serialize()
        tmp_dir = tempfile.mkdtemp(prefix="lg-sqlite-bak-")
        try:
            os.chmod(tmp_dir, 0o700)
            tmp_file = os.path.join(tmp_dir, "snapshot.db")
            dst = sqlite3.connect(tmp_file)
            try:
                src.backup(dst)
            finally:
                dst.close()
            with open(tmp_file, "rb") as f:
                return f.read()
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    finally:
        src.close()


if subcmd == "backup-file":
    app_dir, rel, dest_file, mode_oct = args
    mode = int(mode_oct, 8)
    # Drop effective privileges to APP_USER while reading from guard-writable APP_DIR,
    # then restore euid=0 to write into root-owned 0700 BACKUP_DIR.
    if IS_POSIX and drop_privs and os.geteuid() == 0:
        uid, gid = _lookup_app_ids()
        os.setegid(gid)
        os.seteuid(uid)
        try:
            data = _read_app_file_nofollow(app_dir, rel)
        finally:
            os.seteuid(0)
            os.setegid(0)
    else:
        data = _read_app_file_nofollow(app_dir, rel)
    if data is None:
        print("ABSENT")
    else:
        _write_root_backup_file(dest_file, data, mode)
        print("BACKED_UP")

elif subcmd == "backup-sqlite":
    app_dir, rel, dest_file = args
    # Drop effective privileges to APP_USER while validating & snapshotting APP_DIR/rel
    # via SQLite online backup API (WAL-safe), then restore euid=0 to write root-only 0600 archive.
    if IS_POSIX and drop_privs and os.geteuid() == 0:
        uid, gid = _lookup_app_ids()
        os.setegid(gid)
        os.seteuid(uid)
        try:
            db_path = _validate_sqlite_target_nofollow(app_dir, rel)
            data = _snapshot_sqlite_bytes(db_path) if db_path is not None else None
        finally:
            os.seteuid(0)
            os.setegid(0)
    else:
        db_path = _validate_sqlite_target_nofollow(app_dir, rel)
        data = _snapshot_sqlite_bytes(db_path) if db_path is not None else None
    if data is None:
        print("ABSENT")
    else:
        _write_root_backup_file(dest_file, data, 0o600)
        print("BACKED_UP")

elif subcmd == "inspect-public-beta-state":
    app_dir, allow_stub_flag = args
    allow_stub = allow_stub_flag == "1"
    _drop_permanently()

    # 1. Inspect live .env (O_NOFOLLOW) for PUBLIC_REGISTRATION_ENABLED=1|true
    reg_enabled = 0
    env_bytes = _read_app_file_nofollow(app_dir, ".env")
    if env_bytes is not None:
        import re as _re
        kv_pat = _re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")
        for raw_line in env_bytes.decode("utf-8", errors="replace").splitlines():
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            m = kv_pat.match(raw_line)
            if m and m.group(1) == "PUBLIC_REGISTRATION_ENABLED":
                val = m.group(2).strip().strip("'\"").strip().lower()
                reg_enabled = 1 if val in ("1", "true") else 0

    scrypt_users = 0
    verified_email_users = 0
    pending_regs = 0
    reset_codes = 0
    data_requests = 0

    # 2. Inspect live accounts.db (O_NOFOLLOW, rejecting symlink DB/WAL/SHM)
    db_path = _validate_sqlite_target_nofollow(app_dir, "accounts.db")
    if db_path is not None:
        header = b""
        with open(db_path, "rb") as _fh:
            header = _fh.read(16)
        if header != b"SQLite format 3\x00":
            if not allow_stub:
                _fail("live accounts.db is not a valid SQLite database")
        else:
            conn = _open_sqlite_readonly_safe(db_path)
            try:
                tables = {
                    r[0]
                    for r in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                if "users" in tables:
                    cols = {
                        r[1]
                        for r in conn.execute("PRAGMA table_info(users)").fetchall()
                    }
                    row = conn.execute(
                        "SELECT COUNT(*) FROM users WHERE password_hash LIKE 'scrypt$%'"
                    ).fetchone()
                    scrypt_users = int(row[0] if row else 0)
                    if "email_verified" in cols:
                        row2 = conn.execute(
                            "SELECT COUNT(*) FROM users WHERE email_verified = 1"
                        ).fetchone()
                        verified_email_users = int(row2[0] if row2 else 0)
                if "pending_registrations" in tables:
                    pending_regs = int(
                        conn.execute("SELECT COUNT(*) FROM pending_registrations").fetchone()[0]
                    )
                if "password_reset_codes" in tables:
                    reset_codes = int(
                        conn.execute("SELECT COUNT(*) FROM password_reset_codes").fetchone()[0]
                    )
                if "data_requests" in tables:
                    data_requests = int(
                        conn.execute("SELECT COUNT(*) FROM data_requests").fetchone()[0]
                    )
            finally:
                conn.close()

    active = int(
        reg_enabled > 0
        or scrypt_users > 0
        or verified_email_users > 0
        or pending_regs > 0
        or reset_codes > 0
        or data_requests > 0
    )
    print(
        f"ACTIVE={active} reg_enabled={reg_enabled} scrypt_users={scrypt_users} "
        f"verified_email_users={verified_email_users} pending_regs={pending_regs} "
        f"reset_codes={reset_codes} data_requests={data_requests}"
    )

elif subcmd == "write-file":
    src_file, app_dir, rel, mode_oct = args
    mode = int(mode_oct, 8)
    # Read trusted source/backup bytes as root BEFORE permanently dropping to APP_USER
    # so guard never gains read access to root-only BACKUP_DIR.
    data = _read_regular_file_nofollow(src_file)
    _drop_permanently()
    digest = _write_app_file_atomic(app_dir, rel, data, mode)
    print(digest)

elif subcmd == "remove-file":
    app_dir, rel = args
    _drop_permanently()
    dir_parts, leaf = _split_rel(rel)
    if IS_POSIX:
        try:
            dfd = _open_dir_chain_posix(app_dir, dir_parts, create=False)
        except FileNotFoundError:
            print("ABSENT")
            sys.exit(0)
        try:
            try:
                st = os.lstat(leaf, dir_fd=dfd)
            except FileNotFoundError:
                print("ABSENT")
                sys.exit(0)
            if stat.S_ISLNK(st.st_mode):
                _fail(f"refusing to unlink symlink during rollback: {rel}")
            if not stat.S_ISREG(st.st_mode):
                _fail(f"refusing to unlink non-regular file during rollback: {rel}")
            os.unlink(leaf, dir_fd=dfd)
            print("REMOVED")
        finally:
            os.close(dfd)
    else:
        cur = app_dir
        for part in dir_parts:
            cur = os.path.join(cur, part)
            if os.path.islink(cur):
                _fail(f"refusing symlink parent directory: {part}")
            if not os.path.exists(cur):
                print("ABSENT")
                sys.exit(0)
        target = os.path.join(cur, leaf)
        if os.path.islink(target):
            _fail(f"refusing to unlink symlink during rollback: {rel}")
        if not os.path.exists(target):
            print("ABSENT")
            sys.exit(0)
        os.unlink(target)
        print("REMOVED")

elif subcmd == "stage-py":
    app_dir, stage_dir = args
    # Collect .py files up to depth 2 from APP_DIR using APP_USER euid + O_NOFOLLOW,
    # then write read-only copies into root-owned STAGE_DIR.
    collected: list[tuple[str, bytes]] = []

    def _collect_posix() -> None:
        base_fd = _open_dir_chain_posix(app_dir, [], create=False)
        try:
            for entry in os.listdir(base_fd):
                st = os.lstat(entry, dir_fd=base_fd)
                if stat.S_ISLNK(st.st_mode):
                    if entry.endswith(".py") or entry == "ai":
                        _fail(f"refusing symlink in APP_DIR during staging: {entry}")
                    continue
                if stat.S_ISREG(st.st_mode) and entry.endswith(".py"):
                    fd = os.open(entry, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=base_fd)
                    try:
                        if not stat.S_ISREG(os.fstat(fd).st_mode):
                            _fail(f"non-regular file during staging: {entry}")
                        chunks = []
                        while True:
                            c = os.read(fd, 65536)
                            if not c:
                                break
                            chunks.append(c)
                        collected.append((entry, b"".join(chunks)))
                    finally:
                        os.close(fd)
                elif stat.S_ISDIR(st.st_mode) and entry not in ("venv", "__pycache__", ".git"):
                    sub_fd = os.open(entry, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=base_fd)
                    try:
                        for sub_entry in os.listdir(sub_fd):
                            sst = os.lstat(sub_entry, dir_fd=sub_fd)
                            if stat.S_ISLNK(sst.st_mode):
                                if sub_entry.endswith(".py"):
                                    _fail(f"refusing symlink in APP_DIR during staging: {entry}/{sub_entry}")
                                continue
                            if stat.S_ISREG(sst.st_mode) and sub_entry.endswith(".py"):
                                sfd = os.open(sub_entry, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=sub_fd)
                                try:
                                    if not stat.S_ISREG(os.fstat(sfd).st_mode):
                                        _fail(f"non-regular file during staging: {entry}/{sub_entry}")
                                    chunks = []
                                    while True:
                                        c = os.read(sfd, 65536)
                                        if not c:
                                            break
                                        chunks.append(c)
                                    collected.append((f"{entry}/{sub_entry}", b"".join(chunks)))
                                finally:
                                    os.close(sfd)
                    finally:
                        os.close(sub_fd)
        finally:
            os.close(base_fd)

    if IS_POSIX:
        if drop_privs and os.geteuid() == 0:
            uid, gid = _lookup_app_ids()
            os.setegid(gid)
            os.seteuid(uid)
            try:
                _collect_posix()
            finally:
                os.seteuid(0)
                os.setegid(0)
        else:
            _collect_posix()
    else:
        for entry in os.listdir(app_dir):
            p = os.path.join(app_dir, entry)
            if os.path.islink(p):
                if entry.endswith(".py") or entry == "ai":
                    _fail(f"refusing symlink in APP_DIR during staging: {entry}")
                continue
            if os.path.isfile(p) and entry.endswith(".py"):
                with open(p, "rb") as f:
                    collected.append((entry, f.read()))
            elif os.path.isdir(p) and entry not in ("venv", "__pycache__", ".git"):
                for sub_entry in os.listdir(p):
                    sp = os.path.join(p, sub_entry)
                    if os.path.islink(sp):
                        if sub_entry.endswith(".py"):
                            _fail(f"refusing symlink in APP_DIR during staging: {entry}/{sub_entry}")
                        continue
                    if os.path.isfile(sp) and sub_entry.endswith(".py"):
                        with open(sp, "rb") as f:
                            collected.append((f"{entry}/{sub_entry}", f.read()))

    for rel, data in collected:
        dst = os.path.join(stage_dir, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), mode=0o755, exist_ok=True)
        with open(dst, "wb") as f:
            f.write(data)
        try:
            os.chmod(dst, 0o644)
        except OSError:
            pass
    print(f"STAGED_COUNT={len(collected)}")

else:
    _fail(f"unknown subcommand: {subcmd}")
PY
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
    for secret_name in (".env", "accounts-pre-migration.db"):
        secret_bak = os.path.join(norm, secret_name)
        if os.path.lexists(secret_bak):
            st_sec = os.lstat(secret_bak)
            if stat.S_ISLNK(st_sec.st_mode) or not stat.S_ISREG(st_sec.st_mode):
                print(f"BACKUP_TRUST_FAILED: backup {secret_name} is not a regular file: {secret_bak}")
                sys.exit(1)
            if st_sec.st_uid != 0:
                print(f"BACKUP_TRUST_FAILED: backup {secret_name} not root-owned (uid={st_sec.st_uid})")
                sys.exit(1)
            if stat.S_IMODE(st_sec.st_mode) & 0o077:
                print(f"BACKUP_TRUST_FAILED: backup {secret_name} must be mode 0600 (got {oct(stat.S_IMODE(st_sec.st_mode))})")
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

stop_account_service_for_inspection() {
  # Stop language-guard.service BEFORE inspecting accounts.db / .env for pre-Public-Beta
  # downgrade eligibility so no concurrent registration or password write can race with inspection.
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    if [[ "${FAIL_STAGE}" == "rollback_stop" ]]; then
      echo "Injected rollback service stop failure"
      return 1
    fi
    echo "STOPPED_SERVICE_FOR_INSPECTION"
    return 0
  fi
  systemctl stop language-guard.service || return 1
  echo "STOPPED_SERVICE_FOR_INSPECTION"
  return 0
}

start_account_service_after_blocked_rollback() {
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    echo "RESTARTED_SERVICE_AFTER_BLOCKED_ROLLBACK"
    return 0
  fi
  systemctl start language-guard.service || {
    echo "WARNING: failed to restart language-guard.service after refusing unsafe rollback" >&2
    return 1
  }
  echo "RESTARTED_SERVICE_AFTER_BLOCKED_ROLLBACK"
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
  local check_public_beta="${3:-0}"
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
  if [[ "${check_public_beta}" -eq 1 ]]; then
    routes+=(/api/logout /api/password /api/preferences/consent /api/account/data-request)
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

get_activation_marker_path() {
  if [[ -n "${ACTIVATION_MARKER_PATH}" ]]; then
    printf '%s\n' "${ACTIVATION_MARKER_PATH}"
    return 0
  fi
  if [[ "${TEST_MODE}" -eq 1 && -n "${TEST_ROOT:-}" ]]; then
    printf '%s/admin/public-beta-activated.marker\n' "${TEST_ROOT}"
    return 0
  fi
  printf '%s/public-beta-activated.marker\n' "$(dirname "${BACKUP_ROOT}")"
  return 0
}

record_public_beta_activation_marker() {
  local reason="${1:-authorized-activation}"
  if ! is_safe_model_name "${reason}"; then
    echo "ACTIVATION_MARKER_FAILED: invalid reason ${reason}"
    return 1
  fi
  local marker marker_dir
  marker="$(get_activation_marker_path)"
  marker_dir="$(dirname "${marker}")"

  # Validate parent hierarchy before creating admin dir.
  validate_root_backup_hierarchy "${marker_dir}" 0 || return 1
  if [[ "${TEST_MODE}" -eq 0 ]]; then
    install -d -o root -g root -m 0700 "${marker_dir}" || return 1
  else
    mkdir -p "${marker_dir}" || return 1
    chmod 0700 "${marker_dir}" || return 1
  fi
  validate_root_backup_hierarchy "${marker_dir}" 1 || return 1

  local enforce_root_uid="0"
  if [[ "${TEST_MODE}" -eq 0 && "$(uname -s)" == "Linux" ]]; then
    enforce_root_uid="1"
  fi
  local py_marker
  py_marker="$(to_py_path "${marker}")"
  run_root_python - "${py_marker}" "${reason}" "${enforce_root_uid}" <<'PY' || return 1
import datetime
import os
import stat
import sys

marker_path = sys.argv[1]
reason = sys.argv[2]
enforce_root = sys.argv[3] == "1"

if os.path.lexists(marker_path):
    st = os.lstat(marker_path)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        print(f"ACTIVATION_MARKER_FAILED: marker is symlink or non-regular file: {marker_path}")
        sys.exit(1)
    if enforce_root:
        if st.st_uid != 0:
            print(f"ACTIVATION_MARKER_FAILED: marker not root-owned (uid={st.st_uid})")
            sys.exit(1)
        if stat.S_IMODE(st.st_mode) & 0o077:
            print(f"ACTIVATION_MARKER_FAILED: marker must be mode 0600 (got {oct(stat.S_IMODE(st.st_mode))})")
            sys.exit(1)
    print(f"ACTIVATION_MARKER_PRESENT {marker_path}")
    sys.exit(0)

now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
payload = f"activated_at={now_iso}\nreason={reason}\nschema_version=2\n".encode("utf-8")

if os.name == "posix":
    fd = os.open(marker_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        os.fchmod(fd, 0o600)
        view = memoryview(payload)
        written = 0
        while written < len(view):
            written += os.write(fd, view[written:])
        os.fsync(fd)
    finally:
        os.close(fd)
    if enforce_root and os.geteuid() == 0:
        os.lchown(marker_path, 0, 0)
        os.chmod(marker_path, 0o600)
else:
    with open(marker_path, "wb") as f:
        f.write(payload)
    try:
        os.chmod(marker_path, 0o600)
    except OSError:
        pass
print(f"ACTIVATION_MARKER_RECORDED {marker_path}")
PY
  return 0
}

check_public_beta_activation_marker() {
  local marker marker_dir
  marker="$(get_activation_marker_path)"
  marker_dir="$(dirname "${marker}")"
  if [[ -e "${marker_dir}" || -L "${marker_dir}" ]]; then
    validate_root_backup_hierarchy "${marker_dir}" 1 || {
      echo "MARKER_INVALID"
      return 1
    }
  fi
  local enforce_root_uid="0"
  if [[ "${TEST_MODE}" -eq 0 && "$(uname -s)" == "Linux" ]]; then
    enforce_root_uid="1"
  fi
  local py_marker
  py_marker="$(to_py_path "${marker}")"
  run_root_python - "${py_marker}" "${enforce_root_uid}" <<'PY' || return 1
import os
import stat
import sys

marker_path = sys.argv[1]
enforce_root = sys.argv[2] == "1"

if not os.path.lexists(marker_path):
    print("MARKER_ABSENT")
    sys.exit(0)
st = os.lstat(marker_path)
if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
    print("MARKER_INVALID")
    sys.exit(1)
if enforce_root:
    if st.st_uid != 0 or (stat.S_IMODE(st.st_mode) & 0o077):
        print("MARKER_INVALID")
        sys.exit(1)
print("MARKER_ACTIVE")
PY
  return 0
}

validate_env_model_file() {
  # Drops privileges permanently to APP_USER on Linux and opens APP_DIR/.env via
  # dir_fd + O_NOFOLLOW (never follows symlinks, never executes guard venv).
  local env_dir="$1"
  local drop_privs="0"
  if [[ "${TEST_MODE}" -eq 0 && "$(uname -s)" == "Linux" ]]; then
    drop_privs="1"
  fi
  local py_env_dir
  py_env_dir="$(to_py_path "${env_dir}")"
  run_root_python - "${py_env_dir}" "${APP_USER}" "${drop_privs}" <<'PY' || return 1
import os
import re
import stat
import sys

env_dir = sys.argv[1]
app_user = sys.argv[2]
drop_privs = sys.argv[3] == "1"

if os.name == "posix" and drop_privs and os.geteuid() == 0:
    import pwd

    pw = pwd.getpwnam(app_user)
    if pw.pw_uid == 0:
        print("ENV_VALIDATION_FAILED: refusing root APP_USER")
        sys.exit(1)
    os.setgroups([])
    os.setgid(pw.pw_gid)
    os.setuid(pw.pw_uid)

if os.name == "posix":
    try:
        dfd = os.open(env_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as err:
        print(f"ENV_VALIDATION_FAILED: cannot open {env_dir}: {err}")
        sys.exit(1)
    try:
        try:
            st_l = os.lstat(".env", dir_fd=dfd)
        except FileNotFoundError:
            print(f"ENV_VALIDATION_FAILED: .env not found in {env_dir}")
            sys.exit(1)
        if stat.S_ISLNK(st_l.st_mode) or not stat.S_ISREG(st_l.st_mode):
            print("ENV_VALIDATION_FAILED: .env must be a regular file (refusing symlink)")
            sys.exit(1)
        fd = os.open(".env", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dfd)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                print("ENV_VALIDATION_FAILED: .env must be a regular file")
                sys.exit(1)
            chunks = []
            while True:
                c = os.read(fd, 65536)
                if not c:
                    break
                chunks.append(c)
            text = b"".join(chunks).decode("utf-8")
        finally:
            os.close(fd)
    finally:
        os.close(dfd)
else:
    env_path = os.path.join(env_dir, ".env")
    if os.path.islink(env_path) or not os.path.isfile(env_path):
        print("ENV_VALIDATION_FAILED: .env must be a regular file")
        sys.exit(1)
    with open(env_path, "r", encoding="utf-8") as f:
        text = f.read()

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
  return 0
}

read_dotenv_model() {
  # Root-side stdlib-only parser reading root-owned backup .env via O_NOFOLLOW
  # without invoking guard venv. Prints "SET:<model>" or "UNSET:"; exits non-zero on error.
  local env_dir="$1"
  local py_env_dir
  py_env_dir="$(to_py_path "${env_dir}")"
  run_root_python - "${py_env_dir}" <<'PY' || return 1
import os
import re
import stat
import sys

env_dir = sys.argv[1]
if os.name == "posix":
    try:
        dfd = os.open(env_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as err:
        print(f"ENV_READ_FAILED: cannot open {env_dir}: {err}", file=sys.stderr)
        sys.exit(1)
    try:
        try:
            st_l = os.lstat(".env", dir_fd=dfd)
        except FileNotFoundError:
            print(f"ENV_READ_FAILED: .env not found in {env_dir}", file=sys.stderr)
            sys.exit(1)
        if stat.S_ISLNK(st_l.st_mode) or not stat.S_ISREG(st_l.st_mode):
            print("ENV_READ_FAILED: .env must be a regular file", file=sys.stderr)
            sys.exit(1)
        fd = os.open(".env", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dfd)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                print("ENV_READ_FAILED: .env must be a regular file", file=sys.stderr)
                sys.exit(1)
            chunks = []
            while True:
                c = os.read(fd, 65536)
                if not c:
                    break
                chunks.append(c)
            text = b"".join(chunks).decode("utf-8")
        finally:
            os.close(fd)
    finally:
        os.close(dfd)
else:
    env_path = os.path.join(env_dir, ".env")
    if os.path.islink(env_path) or not os.path.isfile(env_path):
        print(f"ENV_READ_FAILED: regular .env not found in {env_dir}", file=sys.stderr)
        sys.exit(1)
    with open(env_path, "r", encoding="utf-8") as f:
        text = f.read()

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
    return re.sub(r"\s+#.*$", "", val).strip()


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

  # Permanently drop privileges to APP_USER before reading/replacing APP_DIR/.env via
  # dir_fd + O_NOFOLLOW + O_CREAT|O_EXCL|O_NOFOLLOW + fchmod(0600) + renameat.
  local drop_privs="0"
  if [[ "${TEST_MODE}" -eq 0 && "$(uname -s)" == "Linux" ]]; then
    drop_privs="1"
  fi
  local py_env_dir
  py_env_dir="$(to_py_path "${env_dir}")"

  run_root_python - "${py_env_dir}" "${new_model}" "${APP_USER}" "${drop_privs}" <<'PY' || return 1
import os
import re
import secrets
import stat
import sys

env_dir = sys.argv[1]
target_model = sys.argv[2].strip()
app_user = sys.argv[3]
drop_privs = sys.argv[4] == "1"

if os.name == "posix" and drop_privs and os.geteuid() == 0:
    import pwd

    pw = pwd.getpwnam(app_user)
    if pw.pw_uid == 0:
        print("ENV_UPDATE_FAILED: refusing root APP_USER", file=sys.stderr)
        sys.exit(1)
    os.setgroups([])
    os.setgid(pw.pw_gid)
    os.setuid(pw.pw_uid)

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


def _build_updated(orig_text: str) -> bytes:
    orig_map, matched_indices = _parse_map(orig_text)
    if len(matched_indices) > 1:
        raise ValueError(f"ambiguous OPENAI_MODEL lines {matched_indices}")
    lines = orig_text.splitlines(keepends=True)
    newline = "\r\n" if "\r\n" in orig_text else "\n"
    new_line = f"OPENAI_MODEL={target_model}{newline}"
    if len(matched_indices) == 1:
        lines[matched_indices[0]] = new_line
    else:
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] = lines[-1] + newline
        lines.append(new_line)
    new_text = "".join(lines)
    new_map, new_indices = _parse_map(new_text)
    if len(new_indices) != 1 or new_map.get("OPENAI_MODEL") != target_model:
        raise ValueError("updated .env did not resolve target OPENAI_MODEL")
    for k, v in orig_map.items():
        if k == "OPENAI_MODEL":
            continue
        if new_map.get(k) != v:
            raise ValueError(f"unrelated key mutated ({k})")
    return new_text.encode("utf-8")


if os.name == "posix":
    dfd = os.open(env_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    tmp_name = f".env.tmp.{secrets.token_hex(8)}"
    tmp_created = False
    try:
        st_l = os.lstat(".env", dir_fd=dfd)
        if stat.S_ISLNK(st_l.st_mode) or not stat.S_ISREG(st_l.st_mode):
            print("ENV_UPDATE_FAILED: refusing symlink .env", file=sys.stderr)
            sys.exit(1)
        rfd = os.open(".env", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dfd)
        try:
            chunks = []
            while True:
                c = os.read(rfd, 65536)
                if not c:
                    break
                chunks.append(c)
            orig_text = b"".join(chunks).decode("utf-8")
        finally:
            os.close(rfd)

        new_bytes = _build_updated(orig_text)
        wfd = os.open(
            tmp_name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=dfd,
        )
        tmp_created = True
        try:
            os.fchmod(wfd, 0o600)
            view = memoryview(new_bytes)
            written = 0
            while written < len(view):
                written += os.write(wfd, view[written:])
            os.fsync(wfd)
        finally:
            os.close(wfd)

        st_again = os.lstat(".env", dir_fd=dfd)
        if stat.S_ISLNK(st_again.st_mode):
            print("ENV_UPDATE_FAILED: refusing symlink .env", file=sys.stderr)
            sys.exit(1)
        os.replace(tmp_name, ".env", src_dir_fd=dfd, dst_dir_fd=dfd)
        tmp_created = False
    except BaseException as exc:
        if tmp_created:
            try:
                os.unlink(tmp_name, dir_fd=dfd)
            except OSError:
                pass
        if not isinstance(exc, SystemExit):
            print(f"ENV_UPDATE_FAILED: {exc}", file=sys.stderr)
            sys.exit(1)
        raise
    finally:
        os.close(dfd)
else:
    env_path = os.path.join(env_dir, ".env")
    if os.path.islink(env_path) or not os.path.isfile(env_path):
        print("ENV_UPDATE_FAILED: refusing symlink .env", file=sys.stderr)
        sys.exit(1)
    with open(env_path, "r", encoding="utf-8") as f:
        orig_text = f.read()
    new_bytes = _build_updated(orig_text)
    tmp_path = os.path.join(env_dir, f".env.tmp.{secrets.token_hex(8)}")
    try:
        with open(tmp_path, "wb") as f:
            f.write(new_bytes)
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        os.replace(tmp_path, env_path)
    except Exception as exc:
        try:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
        except OSError:
            pass
        print(f"ENV_UPDATE_FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
PY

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

  # In production mode (TEST_MODE=0), query ONLY non-secret process identity metadata from
  # systemd (never Environment or EnvironmentFiles) and inspect /proc/<MainPID>/environ
  # directly in memory using root-owned system python -I.
  # Extracts ONLY allowlisted non-secret keys (never reads/prints OPENAI_API_KEY or dumps environ).
  local -a proc_env_args=()
  if [[ "${TEST_MODE}" -eq 0 ]]; then
    local svc_info
    svc_info="$(systemctl show -p ActiveState -p SubState -p MainPID -p WorkingDirectory language-guard.service)" || {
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

  local py_app_dir
  py_app_dir="$(to_py_path "${APP_DIR}")"

  # Determine whether this backup target would downgrade away from Public Beta security,
  # spending, or scrypt authentication safeguards (e.g. removing ai_quota.py / auth_limits.py,
  # restoring a PBKDF2-only account_store.py, or restoring a pre-Public-Beta account_server.py).
  local downgrades_public_beta=0
  local downgrade_reasons=""
  if grep -Fxq "ADDED ai_quota.py" "${manifest}"; then
    downgrades_public_beta=1
    downgrade_reasons+=" removes_ai_quota"
  fi
  if grep -Fxq "ADDED auth_limits.py" "${manifest}"; then
    downgrades_public_beta=1
    downgrade_reasons+=" removes_auth_limits"
  fi
  if grep -Fxq "ADDED email_sender.py" "${manifest}"; then
    downgrades_public_beta=1
    downgrade_reasons+=" removes_email_sender"
  fi
  if grep -Fxq "REPLACED account_store.py" "${manifest}"; then
    if ! grep -q 'scrypt\$' "${bdir}/files/account_store.py"; then
      downgrades_public_beta=1
      downgrade_reasons+=" lacks_scrypt_account_store"
    fi
  fi
  if grep -Fxq "REPLACED account_server.py" "${manifest}"; then
    if ! grep -q '_AI_QUOTA_GUARD' "${bdir}/files/account_server.py" || ! grep -q '_AUTH_ABUSE_GUARD' "${bdir}/files/account_server.py"; then
      downgrades_public_beta=1
      downgrade_reasons+=" lacks_server_beta_guards"
    fi
  fi

  # If rolling back to a pre-Public-Beta target:
  # 1. Check the durable root-owned activation marker FIRST (survives pause, restart, and empty DB).
  # 2. If absent, stop language-guard.service FIRST so no concurrent credential writes can race with
  #    inspection, then inspect live .env / accounts.db (latching the marker if ACTIVE=1).
  if [[ "${downgrades_public_beta}" -eq 1 ]]; then
    local marker_status
    marker_status="$(check_public_beta_activation_marker)" || {
      echo "ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE: durable Public Beta activation marker invalid or untrusted (${downgrade_reasons# }). Refusing downgrade to pre-Public-Beta backend."
      return 1
    }
    if [[ "${marker_status}" == "MARKER_ACTIVE" ]]; then
      echo "ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE: durable Public Beta activation marker present ($(get_activation_marker_path); ${downgrade_reasons# }). Pre-Public-Beta downgrade is permanently refused after activation, even when paused or with an empty database. Use PUBLIC_REGISTRATION_ENABLED=0, AI_EMERGENCY_DISABLE=1, compatible Beta-to-Beta rollback, or forward recovery."
      return 1
    fi

    if ! stop_account_service_for_inspection; then
      echo "ROLLBACK_FAILED: unable to stop language-guard.service before downgrade safety inspection"
      return 1
    fi
    local pb_state
    pb_state="$(safe_app_fs inspect-public-beta-state "${py_app_dir}" "${TEST_MODE}")" || {
      echo "ROLLBACK_FAILED: unable to inspect live Public Beta state"
      start_account_service_after_blocked_rollback || true
      return 1
    }
    if [[ "${pb_state}" != ACTIVE=0* ]]; then
      # Permanently latch the durable root-owned marker so subsequent pauses or DB cleanups
      # cannot re-enable pre-Public-Beta downgrades.
      record_public_beta_activation_marker "latched-during-blocked-rollback" >/dev/null || true
      echo "ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE: refusing downgrade to pre-Public-Beta backend (${downgrade_reasons# }; ${pb_state}). After public activation, preserve authentication and AI spending safeguards by using PUBLIC_REGISTRATION_ENABLED=0, AI_EMERGENCY_DISABLE=1, or forward recovery."
      start_account_service_after_blocked_rollback || true
      return 1
    fi
  fi

  # An account_store.py without the ID-reservation guard (e.g. PR #50) can reuse erased user_ids and
  # has no 18+ check. The guard is a trigger inside accounts.db, but nothing in deploy or its health
  # probes opens that database, so make sure it is there while the outgoing code can still add it.
  # (Pre-Public-Beta targets are handled by the activation-marker block above.)
  if [[ "${downgrades_public_beta}" -eq 0 ]] \
    && grep -Fxq "REPLACED account_store.py" "${manifest}" \
    && ! grep -q 'trg_users_require_reserved_id' "${bdir}/files/account_store.py"; then
    run_as_app_user "${APP_DIR}" "import os, account_store as s; hasattr(s, 'IdentityRecoveryError') and os.path.isfile(s.db_path()) and s._open_accounts_db().close(); print('ACCOUNT_CREATION_GUARD_CHECKED')" || {
      echo "ROLLBACK_FAILED: could not confirm the account-creation guard in accounts.db; no files were changed"
      return 1
    }
  fi

  echo "Rolling back from ${bdir} ..."
  local line action rel py_bak_file rm_status
  while IFS= read -r line || [[ -n "${line}" ]]; do
    [[ -z "${line}" ]] && continue
    read -r action rel <<< "${line}"
    if [[ "${action}" == "REPLACED" ]]; then
      py_bak_file="$(to_py_path "${bdir}/files/${rel}")"
      safe_app_fs write-file "${py_bak_file}" "${py_app_dir}" "${rel}" "0644" >/dev/null || {
        echo "ROLLBACK_FAILED: safe restore failed for ${rel}"
        return 1
      }
      echo "RESTORED ${rel}"
    elif [[ "${action}" == "ADDED" ]]; then
      rm_status="$(safe_app_fs remove-file "${py_app_dir}" "${rel}")" || {
        echo "ROLLBACK_FAILED: safe remove failed for ${rel}"
        return 1
      }
      if [[ "${rm_status}" == "REMOVED" ]]; then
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
      py_bak_file="$(to_py_path "${bdir}/.env")"
      safe_app_fs write-file "${py_bak_file}" "${py_app_dir}" ".env" "0600" >/dev/null || {
        echo "ROLLBACK_FAILED: safe restore failed for .env"
        return 1
      }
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
    --record-public-beta-activation)
      MODE="record-activation"
      shift
      ;;
    --reason)
      ACTIVATION_REASON="${2:-}"
      if ! is_safe_model_name "${ACTIVATION_REASON}"; then
        echo "Invalid --reason value: ${ACTIVATION_REASON}"
        exit 1
      fi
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
    --public-beta)
      PUBLIC_BETA=1
      SKIP_CADDY=1
      shift
      ;;
    --keep-account-store)
      echo "ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE: --keep-account-store has been removed because partial rollback strips ai_quota.py/auth_limits.py safeguards. Use PUBLIC_REGISTRATION_ENABLED=0, AI_EMERGENCY_DISABLE=1, or forward recovery instead."
      exit 1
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

verify_trusted_system_python || exit 1

if [[ "${MODE}" == "record-activation" ]]; then
  record_public_beta_activation_marker "${ACTIVATION_REASON}"
  exit $?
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

if [[ ! -d "${APP_DIR}" || -L "${APP_DIR}" ]]; then
  echo "Existing installation directory not found or is a symlink: ${APP_DIR}"
  exit 1
fi
if [[ "${TEST_MODE}" -eq 0 && ! -x "${PY_BIN}" ]]; then
  echo "Python virtualenv not found at ${PY_BIN}."
  exit 1
fi

if [[ "${AI_ONLY}" -eq 1 && "${PUBLIC_BETA}" -eq 1 ]]; then
  echo "Cannot combine --ai-only and --public-beta."
  exit 1
fi

local -a ACTIVE_FILES ACTIVE_REQUIRED_PEERS
if [[ "${AI_ONLY}" -eq 1 ]]; then
  ACTIVE_FILES=("${AI_ONLY_FILES[@]}")
  ACTIVE_REQUIRED_PEERS=("${REQUIRED_EXISTING_PEERS[@]}")
elif [[ "${PUBLIC_BETA}" -eq 1 ]]; then
  ACTIVE_FILES=("${PUBLIC_BETA_FILES[@]}")
  ACTIVE_REQUIRED_PEERS=("${PUBLIC_BETA_REQUIRED_PEERS[@]}")
else
  ACTIVE_FILES=("${FILES[@]}")
  ACTIVE_REQUIRED_PEERS=("${REQUIRED_EXISTING_PEERS[@]}")
fi

# 1. Verify all source files, required peers, backup parent trust, and .env BEFORE touching anything.
for rel in "${ACTIVE_FILES[@]}"; do
  if [[ ! -f "${SRC}/app/${rel}" || -L "${SRC}/app/${rel}" ]]; then
    echo "Missing or invalid source file: ${SRC}/app/${rel}"
    exit 1
  fi
done
for peer in "${ACTIVE_REQUIRED_PEERS[@]}"; do
  if [[ ! -f "${APP_DIR}/${peer}" || -L "${APP_DIR}/${peer}" ]]; then
    echo "Missing or invalid required peer module in ${APP_DIR}: ${peer}"
    exit 1
  fi
done
validate_root_backup_hierarchy "${BACKUP_ROOT}" 0 || exit 1
if [[ -n "${TARGET_MODEL}" ]]; then
  validate_env_model_file "${APP_DIR}" || exit 1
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
  sed "s/TEN_MIEN/${DOMAIN}/g" "${SRC}/deploy/hetzner/Caddyfile" > "${TMP_CADDY}" || exit 1
  validate_caddyfile "${TMP_CADDY}" || exit 1
  echo "PREFLIGHT_CADDY_OK"
else
  echo "PREFLIGHT_CADDY_SKIPPED"
fi

# 3. Validate staged imports on a synthetic copy of the live .py tree BEFORE modifying APP_DIR.
# Reads APP_DIR via APP_USER euid + O_NOFOLLOW (never follows symlinks or copies .env/DBs).
chmod 0755 "${STAGE_DIR}" || exit 1
local py_app_dir py_stage_dir
py_app_dir="$(to_py_path "${APP_DIR}")"
py_stage_dir="$(to_py_path "${STAGE_DIR}")"
safe_app_fs stage-py "${py_app_dir}" "${py_stage_dir}" >/dev/null || exit 1
for rel in "${ACTIVE_FILES[@]}"; do
  mkdir -p "${STAGE_DIR}/$(dirname "${rel}")" || exit 1
  cp "${SRC}/app/${rel}" "${STAGE_DIR}/${rel}" || exit 1
done
find "${STAGE_DIR}" -type d -exec chmod 0755 {} \; || exit 1
find "${STAGE_DIR}" -type f -exec chmod 0644 {} \; || exit 1

local STAGED_VERIFY_PY
if [[ "${AI_ONLY}" -eq 1 ]]; then
  STAGED_VERIFY_PY="import pathlib, account_server, app_environment, config, languages, ai_teacher, sync_http, sync_store; from ai.openai_provider import OpenAIProvider; p = OpenAIProvider(model='gpt-6-luna'); kw = p._build_chat_kwargs('sys', 'usr', temperature=0.2, max_tokens=160); assert kw.get('reasoning_effort') == 'none' and 'temperature' not in kw and kw.get('max_completion_tokens') == 160; assert list(pathlib.Path('.').rglob('study_sync.db')) == []; assert list(pathlib.Path('.').rglob('lemmatize_quota.db')) == []; print('STAGED_IMPORT_OK')"
elif [[ "${PUBLIC_BETA}" -eq 1 ]]; then
  STAGED_VERIFY_PY="import pathlib, account_server, account_store, ai_quota, ai_teacher, app_environment, auth_limits, config, email_sender, languages, lemmatize_quota, sync_http, sync_store; from ai.base import LemmatizeAuthContext, sanitize_lemmatize_ai_payload; from ai.openai_provider import OpenAIProvider; assert account_store.SCHEMA_VERSION == 2; assert callable(account_store.start_registration) and callable(account_store.verify_registration) and callable(account_store.request_password_reset) and callable(account_store.confirm_password_reset); assert callable(account_server._public_registration_enabled) and hasattr(account_server, '_AI_QUOTA_GUARD') and hasattr(account_server, '_AUTH_ABUSE_GUARD') and callable(email_sender.build_sender_from_env); p = OpenAIProvider(model='gpt-6-luna'); kw = p._build_chat_kwargs('sys', 'usr', temperature=0.2, max_tokens=160); assert kw.get('reasoning_effort') == 'none' and 'temperature' not in kw and kw.get('max_completion_tokens') == 160; assert all(list(pathlib.Path('.').rglob(db)) == [] for db in ('accounts.db', 'study_sync.db', 'ai_quota.db', 'auth_limits.db', 'lemmatize_quota.db')); print('STAGED_IMPORT_OK')"
else
  STAGED_VERIFY_PY="import pathlib, account_server, app_environment, config, languages, lemmatize_quota, ai_teacher, sync_http, sync_store; from ai.base import LemmatizeAuthContext, sanitize_lemmatize_ai_payload; from ai.openai_provider import OpenAIProvider; assert callable(account_server._lemmatize) and callable(account_server._grade) and callable(account_server._reading) and callable(account_server._listening) and callable(account_server._enrich); assert list(pathlib.Path('.').rglob('study_sync.db')) == []; assert list(pathlib.Path('.').rglob('lemmatize_quota.db')) == []; print('STAGED_IMPORT_OK')"
fi
run_as_app_user "${STAGE_DIR}" "${STAGED_VERIFY_PY}" || exit 1

# 4. Create unique, root-controlled 0700 backup directory outside guard-owned /var/backups/language-guard.
if [[ "${TEST_MODE}" -eq 0 ]]; then
  install -d -o root -g root -m 0700 "$(dirname "${BACKUP_ROOT}")" || exit 1
  install -d -o root -g root -m 0700 "${BACKUP_ROOT}" || exit 1
else
  mkdir -p "${BACKUP_ROOT}" || exit 1
  chmod 0700 "${BACKUP_ROOT}" || exit 1
fi
BACKUP_DIR="$(mktemp -d "${BACKUP_ROOT}/$(date -u +%Y%m%d-%H%M%S)-XXXXXX")" || exit 1
chmod 0700 "${BACKUP_DIR}" || exit 1
if [[ "${TEST_MODE}" -eq 0 ]]; then
  chown root:root "${BACKUP_DIR}" || exit 1
fi
validate_root_backup_hierarchy "${BACKUP_DIR}" 1 || exit 1

mkdir -p "${BACKUP_DIR}/files" || exit 1
MANIFEST="${BACKUP_DIR}/manifest.txt"
: > "${MANIFEST}" || exit 1

local bak_status py_bak_dst
for rel in "${ACTIVE_FILES[@]}"; do
  py_bak_dst="$(to_py_path "${BACKUP_DIR}/files/${rel}")"
  bak_status="$(safe_app_fs backup-file "${py_app_dir}" "${rel}" "${py_bak_dst}" "0644")" || exit 1
  if [[ "${bak_status}" == "BACKED_UP" ]]; then
    echo "REPLACED ${rel}" >> "${MANIFEST}"
  else
    echo "ADDED ${rel}" >> "${MANIFEST}"
  fi
done
if [[ "${SKIP_CADDY}" -eq 0 && -f "${CADDYFILE_PATH}" ]]; then
  cp -p "${CADDYFILE_PATH}" "${BACKUP_DIR}/Caddyfile" || exit 1
  echo "REPLACED_CADDY Caddyfile" >> "${MANIFEST}"
fi
if [[ -n "${TARGET_MODEL}" ]]; then
  py_bak_dst="$(to_py_path "${BACKUP_DIR}/.env")"
  bak_status="$(safe_app_fs backup-file "${py_app_dir}" ".env" "${py_bak_dst}" "0600")" || exit 1
  if [[ "${bak_status}" != "BACKED_UP" ]]; then
    echo "Failed to back up .env from ${APP_DIR}"
    exit 1
  fi
  echo "REPLACED_ENV .env" >> "${MANIFEST}"
fi
if [[ "${PUBLIC_BETA}" -eq 1 ]]; then
  # WAL-safe online SQLite disaster archive of accounts.db BEFORE schema v2 migration.
  # Stored outside manifest.txt so ordinary --rollback NEVER overwrites live accounts.db or discards new users.
  py_bak_dst="$(to_py_path "${BACKUP_DIR}/accounts-pre-migration.db")"
  bak_status="$(safe_app_fs backup-sqlite "${py_app_dir}" "accounts.db" "${py_bak_dst}")" || exit 1
  if [[ "${bak_status}" == "BACKED_UP" ]]; then
    echo "ARCHIVED_ACCOUNTS_DB accounts-pre-migration.db"
  fi
fi

# Verify backup trust hierarchy & completeness before modifying any live file.
validate_root_backup_hierarchy "${BACKUP_DIR}" 1 || exit 1
validate_backup_manifest "${BACKUP_DIR}" || exit 1

# 5. Deploy verified closure into APP_DIR via drop-privilege dir_fd + O_NOFOLLOW (automatic rollback armed).
LIVE_MODIFIED=1
local py_src_file dst_sum
for rel in "${ACTIVE_FILES[@]}"; do
  py_src_file="$(to_py_path "${SRC}/app/${rel}")"
  dst_sum="$(safe_app_fs write-file "${py_src_file}" "${py_app_dir}" "${rel}" "0644")" || exit 1
  echo "VERIFIED ${rel} ${dst_sum}"
  if [[ "${FAIL_STAGE}" == "copy" && "${rel}" == "app_environment.py" ]]; then
    echo "Injected mid-copy failure"
    exit 1
  fi
done

# 6. Post-copy import check on live APP_DIR before restarting services (runs under APP_USER).
if [[ "${AI_ONLY}" -eq 1 ]]; then
  run_as_app_user "${APP_DIR}" "import account_server, app_environment, config; from ai.openai_provider import OpenAIProvider; print('LIVE_IMPORT_OK')" || exit 1
elif [[ "${PUBLIC_BETA}" -eq 1 ]]; then
  run_as_app_user "${APP_DIR}" "import account_server, account_store, ai_quota, auth_limits, email_sender, app_environment, lemmatize_quota, sync_http; from ai.openai_provider import OpenAIProvider; assert account_store.SCHEMA_VERSION == 2; print('LIVE_IMPORT_OK')" || exit 1
else
  run_as_app_user "${APP_DIR}" "import account_server, app_environment, lemmatize_quota; from ai.openai_provider import OpenAIProvider; print('LIVE_IMPORT_OK')" || exit 1
fi

# 7. Install validated Caddyfile (only if SKIP_CADDY=0) and optional OPENAI_MODEL update.
if [[ "${SKIP_CADDY}" -eq 0 ]]; then
  if [[ "${TEST_MODE}" -eq 1 ]]; then
    cp "${TMP_CADDY}" "${CADDYFILE_PATH}" || exit 1
  else
    install -m 0644 "${TMP_CADDY}" "${CADDYFILE_PATH}" || exit 1
  fi
fi
if [[ -n "${TARGET_MODEL}" ]]; then
  update_env_model "${APP_DIR}" "${TARGET_MODEL}" || exit 1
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
restart_services "deploy" "${touch_caddy}" || exit 1
check_live_health "${touch_caddy}" "${check_lemmatize}" "${PUBLIC_BETA}" || exit 1
if [[ -n "${TARGET_MODEL}" ]]; then
  verify_effective_runtime_model "${TARGET_MODEL}" || exit 1
fi

if [[ "${PUBLIC_BETA}" -eq 1 ]]; then
  local post_pb_state
  post_pb_state="$(safe_app_fs inspect-public-beta-state "${py_app_dir}" "${TEST_MODE}")" || exit 1
  if [[ "${post_pb_state}" != ACTIVE=0* ]]; then
    record_public_beta_activation_marker "observed-active-public-beta" || exit 1
  fi
fi

LIVE_MODIFIED=0
local deploy_mode="full"
if [[ "${AI_ONLY}" -eq 1 ]]; then
  deploy_mode="ai-only"
elif [[ "${PUBLIC_BETA}" -eq 1 ]]; then
  deploy_mode="public-beta"
fi
echo "POST_DEPLOY_OK: mode=${deploy_mode} skip_caddy=${SKIP_CADDY} backup=${BACKUP_DIR}"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi
