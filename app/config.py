"""Cấu hình chung cho langstudyguard.

Khi chạy bằng Python (đang sửa code): dữ liệu và .env nằm cạnh source
(development). Staging / production frozen builds use isolated AppData folders
per ADR-025 — never infer environment from the EXE filename alone.
"""

import gc
import hashlib
import json
import os
import shutil
import sys
import threading
from contextlib import contextmanager

from dotenv import load_dotenv

import app_environment
import languages

# Code nằm trong app/. Dữ liệu người dùng và file mẫu nằm ở thư mục gốc của dự án.
_HERE = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(_HERE)


def is_frozen() -> bool:
    """True khi đang chạy file .exe do PyInstaller đóng gói."""
    return bool(getattr(sys, "frozen", False))


def resource_dir() -> str:
    """Thư mục chứa file đóng kèm (vocab mẫu, bài đọc)."""
    if is_frozen():
        return getattr(sys, "_MEIPASS", BASE_DIR)
    return os.path.join(BASE_DIR, "data")


def _is_unsafe_migration_entry(path: str) -> bool:
    """True for symlink / junction / reparse / uninspectable entries (no-follow)."""
    try:
        if os.path.islink(path):
            return True
    except OSError:
        return True
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            kernel = ctypes.windll.kernel32
            kernel.GetFileAttributesW.restype = wintypes.DWORD
            kernel.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
            attrs = int(kernel.GetFileAttributesW(str(path)))
            if attrs == 0xFFFFFFFF:
                return True
            if attrs & 0x400:  # FILE_ATTRIBUTE_REPARSE_POINT
                return True
        except Exception:
            return True
    return False


def _migrate_user_data(old: str, new: str) -> dict:
    """Bounded no-follow legacy migration. Never follows nested junctions/symlinks.

    Caller must already have completed genuine-production authorization.
    Inspects every source descendant. Skips unsafe / uninspectable entries and
    never overwrites existing canonical destinations (``lexists``). Returns a
    status dict; unsafe skips mean migration is incomplete, not silently OK.
    """
    status = {
        "complete": False,
        "copied_files": 0,
        "skipped_unsafe": [],
        "skipped_existing": 0,
        "refused": "",
    }
    if os.path.normcase(old) == os.path.normcase(new):
        status["complete"] = True
        return status
    if not os.path.isdir(old) or _is_unsafe_migration_entry(old):
        status["refused"] = "unsafe_or_missing_legacy_source"
        return status
    if os.path.lexists(new) and _is_unsafe_migration_entry(new):
        status["refused"] = "unsafe_canonical_destination"
        return status
    try:
        os.makedirs(new, exist_ok=True)
    except OSError:
        status["refused"] = "canonical_destination_create_failed"
        return status
    if _is_unsafe_migration_entry(new):
        status["refused"] = "canonical_destination_became_unsafe"
        return status

    def _rel_report(path: str) -> str:
        try:
            return os.path.relpath(path, old).replace("\\", "/")
        except Exception:
            return os.path.basename(path)

    stack = [(old, new)]
    while stack:
        src_dir, dst_dir = stack.pop()
        if _is_unsafe_migration_entry(src_dir) or _is_unsafe_migration_entry(dst_dir):
            status["skipped_unsafe"].append(_rel_report(src_dir))
            continue
        try:
            with os.scandir(src_dir) as entries:
                children = list(entries)
        except OSError:
            status["skipped_unsafe"].append(_rel_report(src_dir))
            continue
        for entry in children:
            source = entry.path
            dest = os.path.join(dst_dir, entry.name)
            try:
                if _is_unsafe_migration_entry(source):
                    status["skipped_unsafe"].append(_rel_report(source))
                    continue
                is_dir = entry.is_dir(follow_symlinks=False)
                is_file = entry.is_file(follow_symlinks=False)
            except OSError:
                status["skipped_unsafe"].append(_rel_report(source))
                continue
            if os.path.lexists(dest):
                if _is_unsafe_migration_entry(dest):
                    status["skipped_unsafe"].append(_rel_report(source))
                    continue
                status["skipped_existing"] += 1
                if is_dir and os.path.isdir(dest) and not _is_unsafe_migration_entry(dest):
                    stack.append((source, dest))
                continue
            try:
                if is_dir:
                    os.mkdir(dest)
                    if _is_unsafe_migration_entry(dest):
                        status["skipped_unsafe"].append(_rel_report(source))
                        try:
                            os.rmdir(dest)
                        except OSError:
                            pass
                        continue
                    stack.append((source, dest))
                elif is_file:
                    shutil.copy2(source, dest)
                    status["copied_files"] += 1
                else:
                    status["skipped_unsafe"].append(_rel_report(source))
            except OSError:
                status["skipped_unsafe"].append(_rel_report(source))
    status["complete"] = not status["skipped_unsafe"] and not status["refused"]
    return status

def environment_identity():
    """Resolved build/runtime identity (cached)."""
    return app_environment.get_identity()


def data_dir() -> str:
    """Thư mục người dùng ghi được: từ vựng, tiến độ, cài đặt.

    ``LG_DATA_DIR`` may point at an isolated synthetic directory for tests.
    Non-production builds refuse production AppData / install paths (ADR-025 F1).
    Local candidate (Phase 20.1) requires LG_DATA_DIR under ``20d1-candidate``.
    """
    identity = environment_identity()
    explicit = (os.environ.get("LG_DATA_DIR") or "").strip()
    if getattr(identity, "local_candidate", False):
        from local_candidate import validate_candidate_data_root

        if not explicit:
            raise app_environment.EnvironmentIdentityError(
                "Local candidate requires LG_DATA_DIR under an isolated "
                "20d1-candidate directory."
            )
        ok, detail = validate_candidate_data_root(explicit)
        if not ok:
            raise app_environment.EnvironmentIdentityError(detail)
        return app_environment.assert_data_root_allowed(detail, identity=identity)
    if getattr(identity, "isolated_rc", False):
        from learning_runtime import validate_isolated_rc_data_root

        if not explicit:
            raise app_environment.EnvironmentIdentityError(
                "Isolated 20d2 RC requires LG_DATA_DIR under an isolated "
                "20d2-readiness directory."
            )
        ok, detail = validate_isolated_rc_data_root(explicit)
        if not ok:
            raise app_environment.EnvironmentIdentityError(detail)
        return app_environment.assert_data_root_allowed(detail, identity=identity)
    if identity.rc_smoke:
        if not explicit:
            raise app_environment.EnvironmentIdentityError(
                "RC smoke requires LG_DATA_DIR under the exact Owner-authorized "
                "20d3-release root (LG_AUTHORIZED_RC_ROOT)."
            )
        # Phase 20.3 RC: exact authorized root only — no generic fallback.
        from learning_runtime import validate_release_rc_data_root

        ok, detail = validate_release_rc_data_root(explicit)
        if not ok:
            raise app_environment.EnvironmentIdentityError(detail)
        return app_environment.assert_data_root_allowed(detail, identity=identity)
    if explicit:
        # Genuine production requires the full authorization decision, not root-only.
        if (
            identity.runtime_environment == app_environment.ENV_PRODUCTION
            and not identity.identity_error
            and not identity.rc_smoke
        ):
            from learning_runtime import authorize_genuine_production

            ok, detail = authorize_genuine_production(frozen=is_frozen())
            if not ok:
                raise app_environment.EnvironmentIdentityError(detail)
            return detail
        return app_environment.assert_data_root_allowed(explicit, identity=identity)
    if is_frozen():
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
        current = os.path.join(root, identity.data_folder)
        # Legacy DutchGuard → genuine production only; never into RC/staging/dev.
        if (
            identity.runtime_environment == app_environment.ENV_PRODUCTION
            and not identity.identity_error
            and not identity.rc_smoke
        ):
            from learning_runtime import (
                authorize_genuine_production,
                resolve_activation_path,
            )

            # Full genuine-production authorization before migration or settings.
            ok, detail = authorize_genuine_production(frozen=True)
            if not ok:
                raise app_environment.EnvironmentIdentityError(detail)
            legacy = os.path.join(root, "DutchGuard")
            if not _may_change_data():
                return detail  # the running copy has already done this
            if os.path.isdir(legacy) or os.path.lexists(legacy):
                ok_legacy, legacy_detail = resolve_activation_path(
                    legacy, allow_missing_final=False, require_directory=True
                )
                if not ok_legacy:
                    raise app_environment.EnvironmentIdentityError(
                        f"legacy DutchGuard migration source refused: {legacy_detail}"
                    )
                migrate_status = _migrate_user_data(legacy_detail, detail)
                if migrate_status.get("refused") or not migrate_status.get(
                    "complete", True
                ):
                    # Incomplete/refused migration is not silent success.
                    # Never return the authorized production root. Direct callers
                    # observe a non-root refuse marker; reload()/main refuse via
                    # the existing EnvironmentIdentityError startup path.
                    return _refuse_incomplete_migration_root(detail, migrate_status)
            return detail
        # RC / non-production frozen paths must never touch production AppData.
        if identity.rc_smoke or identity.is_non_production or identity.identity_error:
            return app_environment.assert_data_root_allowed(current, identity=identity)
        return current
    # Source development keeps repo-root data. Staging from source uses AppData.
    if identity.runtime_environment == app_environment.ENV_DEVELOPMENT:
        return BASE_DIR
    root = os.environ.get("APPDATA") or os.path.expanduser("~")
    current = os.path.join(root, identity.data_folder)
    return app_environment.assert_data_root_allowed(current, identity=identity)


def _may_change_data() -> bool:
    """False when another running copy of the app owns the data folder.

    No import: the server uses this file without ``single_instance``.
    """
    instance = sys.modules.get("single_instance")
    return instance is None or instance.may_change_data()


_INCOMPLETE_MIGRATION_PREFIX = "__LG_INCOMPLETE_MIGRATION_REFUSED__:"


class IncompleteMigrationRoot:
    """Non-authorized refuse marker. Never equals the production data root.

    Direct callers observe ``result != authorized_root``. Path-like use
    (makedirs/open via ``os.fspath``) fail-closes via EnvironmentIdentityError.
    reload() maps this marker onto the existing startup-refusal path.
    """

    __slots__ = ("_message", "_marker")

    def __init__(self, message: str, authorized_root: str = "") -> None:
        self._message = str(message or "legacy DutchGuard migration incomplete")
        marker = f"{_INCOMPLETE_MIGRATION_PREFIX}{self._message}"
        if os.path.normcase(marker) == os.path.normcase(str(authorized_root or "")):
            marker = marker + ":refused"
        self._marker = marker

    def __str__(self) -> str:
        return self._marker

    def __repr__(self) -> str:
        return f"IncompleteMigrationRoot({self._message!r})"

    def __eq__(self, other: object) -> bool:
        # Never compare equal to an authorized filesystem root string.
        if isinstance(other, IncompleteMigrationRoot):
            return self._marker == other._marker
        return False

    def __hash__(self) -> int:
        return hash(self._marker)

    def __fspath__(self) -> str:
        raise app_environment.EnvironmentIdentityError(self._message)


def _refuse_incomplete_migration_root(
    authorized_root: str, migrate_status: dict
) -> IncompleteMigrationRoot:
    """Observable incomplete-migration outcome that is never the authorized root."""
    msg = (
        "legacy DutchGuard migration incomplete; "
        f"skipped_unsafe={migrate_status.get('skipped_unsafe')!r}; "
        f"refused={migrate_status.get('refused')!r}"
    )
    return IncompleteMigrationRoot(msg, authorized_root=authorized_root)


def incomplete_migration_refusal_message(path: object) -> str:
    """Return the incomplete-migration diagnostic when ``path`` is a refuse marker."""
    if isinstance(path, IncompleteMigrationRoot):
        return path._message
    raw = str(path or "")
    if raw.startswith(_INCOMPLETE_MIGRATION_PREFIX):
        return raw[len(_INCOMPLETE_MIGRATION_PREFIX) :] or (
            "legacy DutchGuard migration incomplete"
        )
    return ""


def install_dir() -> str:
    """Nơi bản .exe tự chép vào để shortcut Startup không bị gãy."""
    identity = environment_identity()
    root = os.environ.get("LOCALAPPDATA") or data_dir()
    return os.path.join(root, identity.install_folder)


def installed_exe() -> str:
    identity = environment_identity()
    return os.path.join(install_dir(), identity.exe_basename)


def _env_int(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = (os.getenv(name) or "").strip()
    try:
        return float(raw) if raw else default
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "y", "on")


# ---------- Nhận diện ứng dụng ----------

APP_NAME = "langstudyguard"
APP_VERSION = "1.7.0"
UPDATE_REPO = "nguyenthaibinh19/EnglishApp"

# ---------- Đường dẫn dữ liệu ----------

try:
    SETTINGS_FILE = os.path.join(data_dir(), "settings.json")
except Exception:
    # Activation refusal / identity errors must not leave a usable settings path.
    SETTINGS_FILE = ""
READING_DIR = os.path.join(resource_dir(), "Reading")
STARTER_VOCAB_FILE = os.path.join(resource_dir(), "vocab.json")


def _refresh_settings_path() -> None:
    """Keep SETTINGS_FILE aligned with the active environment data directory."""
    global SETTINGS_FILE
    # Tests may monkeypatch SETTINGS_FILE to a temp path; honor an explicit LG_DATA_DIR
    # or recompute from data_dir() when using the default layout.
    try:
        SETTINGS_FILE = os.path.join(data_dir(), "settings.json")
    except Exception:
        SETTINGS_FILE = ""

# .env chỉ dùng khi chạy source. Bản .exe đọc settings.json trong reload().
if not is_frozen():
    load_dotenv()

# ---------- Luyện từ vựng ----------

# Số câu đúng cần đạt trong một lần mở app. Lần mở sau tính lại từ đầu.
QUIZ_TARGET_CORRECT = _env_int("QUIZ_TARGET_CORRECT", 5)

# Sau bao nhiêu câu thì một từ trả lời sai được hỏi lại (kiểu Duolingo).
WRONG_REQUEUE_AFTER = _env_int("WRONG_REQUEUE_AFTER", 3)

# Trả lời sai có bị bắt đặt câu ví dụ (chấm bằng AI) hay không.
FORCE_SENTENCE_ON_WRONG = _env_bool("FORCE_SENTENCE_ON_WRONG", True)

# Khoảng cách Levenshtein tối đa để coi là "gõ sai chính tả" thay vì sai hẳn.
TYPO_TOLERANCE = _env_int("TYPO_TOLERANCE", 1)

# ---------- Luyện đọc ----------

# Số từ mục tiêu cho Listening (StudyGuard chọn; AI không chọn).
# Phase 17C hard-caps at LISTENING_MAX_TARGETS regardless of env override.
LISTENING_MAX_TARGETS = 2
LISTENING_WORD_COUNT = _env_int("LISTENING_WORD_COUNT", 2)


def listening_target_count(requested=None) -> int:
    """Effective Listening target count for Phase 17C: clamped to 1..LISTENING_MAX_TARGETS."""
    raw = LISTENING_WORD_COUNT if requested is None else requested
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = LISTENING_MAX_TARGETS
    return max(1, min(int(LISTENING_MAX_TARGETS), value))

# Số từ được đưa vào bài đọc do AI sinh ra.
READING_WORD_COUNT = _env_int("READING_WORD_COUNT", 12)

# Tỉ lệ đúng tối thiểu để qua phần reading (0.8 = 80%).
READING_PASS_RATIO = _env_float("READING_PASS_RATIO", 0.8)

# Trình độ CEFR dùng cho prompt sinh bài đọc: A1, A2, B1, B2...
READING_LEVEL = (os.getenv("DUTCH_LEVEL") or "A2").strip().upper()

# Độ dài bài đọc mong muốn (số từ).
READING_PASSAGE_WORDS = _env_int("READING_PASSAGE_WORDS", 220)

# ---------- OpenAI ----------

OPENAI_TIMEOUT = _env_float("OPENAI_TIMEOUT", 90.0)

# ---------- Chế độ khóa màn hình ----------

# Đặt LOCK_SCREEN=0 trong .env khi đang dev để cửa sổ không fullscreen/topmost.
LOCK_SCREEN = _env_bool("LOCK_SCREEN", True)

# Điền ở cuối file, sau khi reload() đọc .env hoặc settings.json.
DEFAULT_OPENAI_MODEL = "gpt-6-luna"
OPENAI_API_KEY = ""
OPENAI_MODEL = DEFAULT_OPENAI_MODEL
OPENAI_REASONING_EFFORT = ""
OPENAI_BASE_URL = None
ACCOUNT_SERVER_URL = "http://127.0.0.1:8765"
ACCOUNT_TOKEN = ""
EMERGENCY_PASSWORD = ""
_DATA_ROOT_ERROR = ""


# Các giá trị mẫu trong .env.example, coi như chưa cấu hình.
_PLACEHOLDER_KEYS = ("sk-...", "sk-xxx", "your-api-key", "<your-key>")


def looks_like_api_key(key: str) -> bool:
    key = (key or "").strip()
    if not key or key.lower() in _PLACEHOLDER_KEYS:
        return False
    return len(key) >= 20


def _settings_path() -> str:
    """Active settings.json path.

    Honors ``LG_DATA_DIR`` for isolation tests. Otherwise uses ``SETTINGS_FILE``
    so pytest monkeypatches keep working.
    """
    if (os.environ.get("LG_DATA_DIR") or "").strip():
        return os.path.join(data_dir(), "settings.json")
    return SETTINGS_FILE


# One thread at a time reads or changes settings.json: the window and the sync worker
# both do. Reading needs it too, because Windows cannot replace a file that is open.
# account_prefs holds its store lock while it changes settings, so never call into
# account_prefs, or wait for another thread, while holding this one.
_settings_lock = threading.RLock()


_gc_pause_lock = threading.Lock()
_gc_pauses = 0
_gc_was_enabled = True


@contextmanager
def pause_collection():
    """Pause garbage collection while a lock is held that the window thread also takes.

    Otherwise a collection in the sync worker can destroy a leftover Tk font. Tk then
    waits for the window thread, and that thread may be waiting for the lock: the app
    would freeze for good. Pauses are counted across threads, because collection is
    switched for the whole process: the last pause to end restores the state from
    before the first one. Start the pause before taking the lock.
    """
    global _gc_pauses, _gc_was_enabled
    # Create no objects while holding _gc_pause_lock: that could start a collection.
    with _gc_pause_lock:
        if not _gc_pauses:
            _gc_was_enabled = gc.isenabled()
            gc.disable()
        _gc_pauses += 1
    try:
        yield
    finally:
        with _gc_pause_lock:
            _gc_pauses -= 1
            if not _gc_pauses and _gc_was_enabled:
                gc.enable()


def collection_pauses() -> int:
    """How many pauses are active now, in all threads."""
    return _gc_pauses


@contextmanager
def _settings_access():
    with pause_collection(), _settings_lock:
        yield


@contextmanager
def edit_settings():
    """Change settings.json: yields its content and writes it back when the block ends.

    Every change goes through here, so that no other thread can write between the read
    and the write. If the file exists but cannot be read, this raises OSError instead
    of replacing all settings with one value.
    """
    with _settings_access():
        payload = _load_settings()
        if not payload:
            _note_damaged_file()
        yield payload
        _write_settings(payload)


class SettingsUnreadable(OSError):
    """settings.json is there, but what the learner chose cannot be read from it."""


class ChoiceInvalid(SettingsUnreadable):
    """The file is fine, but this one choice is damaged or was lost. It can be made again."""


def settings_document() -> dict:
    """The saved settings, for choices where a guess would do harm.

    ``{}`` when there is no file yet. Raises SettingsUnreadable when the file cannot be
    opened or is damaged, where ``_read_settings`` answers with an empty document.
    """
    try:
        with _settings_access(), open(_settings_path(), "r", encoding="utf-8") as handle:
            data = json.loads(handle.read())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise SettingsUnreadable("settings.json cannot be read") from error
    if not isinstance(data, dict):
        raise SettingsUnreadable("settings.json is damaged")
    return data


@contextmanager
def edit_readable_settings():
    """``edit_settings`` that leaves a damaged file alone and raises SettingsUnreadable."""
    with _settings_access():
        settings_document()
        with edit_settings() as payload:
            yield payload


def _rebuilt_mark() -> str:
    return _settings_path() + ".rebuilt"


def _note_damaged_file() -> None:
    """An ordinary change replaces a damaged file. Leave an empty file that says so.

    Without it, a choice lost with the damaged file would look like one never made.
    """
    try:
        settings_document()
    except SettingsUnreadable:
        with open(_rebuilt_mark(), "w", encoding="utf-8"):
            pass


def choices_were_lost() -> bool:
    """A damaged settings.json was replaced once, so an absent choice may have been made."""
    return os.path.exists(_rebuilt_mark())


def _read_settings() -> dict:
    path = _settings_path()
    try:
        return _load_settings(path)
    except OSError:
        return {}


def _load_settings(path: str = None) -> dict:
    path = _settings_path() if path is None else path
    try:
        with _settings_access(), open(path, "r", encoding="utf-8") as f:
            text = f.read()
        data = json.loads(text)
    except (json.JSONDecodeError, FileNotFoundError):
        return {}
    if not isinstance(data, dict):
        return {}
    if not text.endswith(_SETTINGS_END):
        _drop_unowned_native(data)
    return data


# v1.6.1 and earlier end settings.json without this line break, so it is gone once
# they have written the file. Any of their sign-ins writes it.
_SETTINGS_END = "\n"


def _write_settings(payload: dict):
    path = _settings_path()
    os.makedirs(os.path.dirname(path) or data_dir(), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write(_SETTINGS_END)
    os.replace(tmp, path)


# Trạng thái tài khoản trong phiên chạy: tăng đơn điệu mỗi khi phiên đăng nhập đổi.
_ACCOUNT_AUTH_EPOCH = 0
_LAST_AUTH_IDENTITY = ("", 0)


def account_auth_epoch() -> int:
    """Monotonic counter bumped on account login, logout, or identity change.

    Allows async callers to detect switch-away-and-back (A -> B -> A) transitions.
    """
    return _ACCOUNT_AUTH_EPOCH


def _bump_account_auth_epoch() -> int:
    global _ACCOUNT_AUTH_EPOCH
    with _settings_access():
        _ACCOUNT_AUTH_EPOCH += 1
        return _ACCOUNT_AUTH_EPOCH


def save_account(username: str, token: str, user_id: int = None):
    """Nhớ phiên đăng nhập. Không lưu API key trên máy người học."""
    identity = environment_identity()
    if getattr(identity, "local_candidate", False) or getattr(identity, "isolated_rc", False):
        raise app_environment.EnvironmentIdentityError(
            "Trial build refuses account authentication (guest synthetic trial only)."
        )
    if not identity.network_writes_allowed and identity.identity_error:
        raise app_environment.EnvironmentIdentityError(identity.identity_error)
    with edit_settings() as payload:
        payload.pop("openai_api_key", None)
        payload.pop("emergency_password", None)
        if user_id is None and username.strip().lower() != payload.get("account_username"):
            # Never pair a new person's token with the previous person's id.
            payload.pop("account_user_id", None)
        payload["account_username"] = username.strip().lower()
        payload["account_token"] = token.strip()
        payload["environment"] = app_environment.settings_environment_marker(identity)
        payload["build_channel"] = identity.build_channel
        if user_id is not None:
            payload["account_user_id"] = int(user_id)
        _bind_pending_native(payload)
    _bump_account_auth_epoch()
    reload()


def account_token() -> str:
    return ACCOUNT_TOKEN


def account_user_id() -> int:
    """Server user id for the signed-in account, or 0 when unknown."""
    raw = _read_settings().get("account_user_id")
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return 0
    return value if value > 0 else 0


def clear_account():
    """Xóa phiên đăng nhập đã hết hạn. Lần mở sau sẽ hỏi đăng nhập lại."""
    with edit_settings() as payload:
        payload.pop("account_token", None)
        payload.pop("account_username", None)
        payload.pop("account_user_id", None)
        payload.pop("openai_api_key", None)
    _bump_account_auth_epoch()
    reload()
    try:
        import account_sync_engine

        account_sync_engine.stop_active()
    except Exception:
        pass


def uses_account_server() -> bool:
    """Bản cài đặt luôn gọi AI qua tài khoản. Máy dev vẫn dùng key trong .env."""
    if is_frozen():
        return bool(ACCOUNT_TOKEN)
    return bool(ACCOUNT_TOKEN) and not looks_like_api_key(OPENAI_API_KEY)


def active_code() -> str:
    return _active_code(_read_settings())


def _active_code(payload: dict) -> str:
    code = str(payload.get("language") or languages.default_study_code()).strip().lower()
    return code if languages.is_supported_language(code) else languages.default_study_code()


def current_language() -> dict:
    lang = languages.resolve_language(active_code())
    return lang.as_profile(include_code=True)


def set_language(code: str) -> str:
    """Nhớ ngôn ngữ đang mở để luyện. Không đánh dấu lần mở máy này là đã xong."""
    chosen = (
        str(code).strip().lower()
        if languages.is_supported_language(code)
        else languages.default_study_code()
    )
    with edit_settings() as payload:
        payload["language"] = chosen
        payload.pop("emergency_password", None)
    return chosen


def study_codes() -> list:
    """Ngôn ngữ người dùng đã chọn để học. Chỉ những mã này mới bị bắt làm bài."""
    return _study_codes(_read_settings())


def _study_codes(payload: dict) -> list:
    raw = payload.get("study_languages")
    return _supported_codes(raw if isinstance(raw, list) else []) or [_active_code(payload)]


def _supported_codes(items) -> list:
    chosen = []
    for item in items:
        code = str(item).strip().lower()
        if languages.is_supported_language(code) and code not in chosen:
            chosen.append(code)
    return chosen


def native_code() -> str:
    """Ngôn ngữ gốc / UI (vi|en) — khác với study language."""
    code = str(_read_settings().get("native") or "vi").strip().lower()
    return "en" if code == "en" else "vi"


def native_label() -> str:
    return "English" if native_code() == "en" else "Tiếng Việt"


def ui(vi: str, en: str) -> str:
    """Chữ trên nút và thông báo, theo ngôn ngữ gốc của người học."""
    return en if native_code() == "en" else vi


def language_name(code: str) -> str:
    lang = languages.resolve_language(code)
    if native_code() == "en":
        return lang.name_en or lang.label or code
    return lang.label or code


def native_chosen() -> bool:
    return str(_read_settings().get("native") or "").strip().lower() in ("vi", "en")


def language_setup_done() -> bool:
    chosen = _read_settings().get("study_languages")
    return native_chosen() and isinstance(chosen, list) and bool(chosen)


def save_language_choices(native: str, codes) -> list:
    """Ghi ngôn ngữ gốc và danh sách tiếng cần học sau khi từ điển đã được kiểm tra."""
    chosen = []
    for item in codes:
        code = str(item).strip().lower()
        if languages.is_supported_language(code) and code not in chosen:
            chosen.append(code)
    if not chosen:
        chosen = [languages.default_study_code()]
    with edit_settings() as payload:
        payload["native"] = "en" if str(native).strip().lower() == "en" else "vi"
        _remember_native(payload)
        payload["study_languages"] = chosen
        if str(payload.get("language") or "").strip().lower() not in chosen:
            payload["language"] = chosen[0]
        payload.pop("emergency_password", None)
    return chosen


def set_native(code: str) -> str:
    chosen = "en" if str(code).strip().lower() == "en" else "vi"
    with edit_settings() as payload:
        payload["native"] = chosen
        _remember_native(payload)
        payload.pop("emergency_password", None)
    try:
        from account_prefs import mark_preferences_dirty

        if mark_preferences_dirty(edits={"native": chosen}):
            clear_pending_native(_account_id(payload), chosen)
    except Exception:
        pass
    return chosen


# A language picked explicitly but not yet in an account's store, by owner:
# "next" (nobody has signed in since), a user id, or "unresolved" (accounts that signed
# in while the server had not told us the id, by fingerprint of the name). A choice
# never moves from one owner to another. If it is not known who it belongs to, it is lost.
_PENDING_KEY = "native_pending"
_PENDING_NEXT = "next"
_PENDING_UNRESOLVED = "unresolved"


def choose_native_before_login(code: str) -> None:
    """Keep the language picked on the sign-in window for the first account that signs in."""
    with edit_settings() as payload:
        payload["native"] = "en" if str(code).strip().lower() == "en" else "vi"
        pending = _pending_natives(payload)
        pending[_PENDING_NEXT] = payload["native"]
        _store_pending_natives(payload, pending)
        payload.pop("emergency_password", None)


def pending_native(user_id: int) -> str:
    """The language this account still has to receive, or ""."""
    value = _pending_natives(_read_settings()).get(str(user_id))
    return value if value in ("vi", "en") else ""


def clear_pending_native(user_id: int, code: str) -> None:
    """Forget a choice that is now in the account's store, unless a newer one replaced it."""
    with _settings_access():
        if _pending_natives(_read_settings()).get(str(user_id)) != code:
            return
        with edit_settings() as payload:
            pending = _pending_natives(payload)
            pending.pop(str(user_id), None)
            _store_pending_natives(payload, pending)


def _pending_natives(payload: dict) -> dict:
    raw = payload.get(_PENDING_KEY)
    return dict(raw) if isinstance(raw, dict) else {}


def _store_pending_natives(payload: dict, pending: dict) -> None:
    payload.pop("native_chosen_by", None)  # written by unreleased test builds only
    if pending:
        payload[_PENDING_KEY] = pending
    else:
        payload.pop(_PENDING_KEY, None)


def _remember_native(payload: dict) -> None:
    """Keep ``payload["native"]`` until the store of the signed-in account has it.

    Otherwise the next sync would bring the account's older language back. A guest's
    choice stays on this PC, unless it corrects one made on the sign-in window.
    """
    pending = _pending_natives(payload)
    if _account_id(payload):
        pending[str(_account_id(payload))] = payload["native"]
    elif payload.get("account_token") or _PENDING_NEXT in pending:
        pending[_PENDING_NEXT] = payload["native"]
    _store_pending_natives(payload, pending)
    if payload.get("account_token"):
        _bind_pending_native(payload)


def _fingerprint(text) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()[:16]


def _drop_unowned_native(payload: dict) -> None:
    """Forget a choice waiting for the next sign-in: an older version wrote the file since.

    Someone may have signed in and out there, and nothing in the file says who.
    """
    pending = _pending_natives(payload)
    if pending.pop(_PENDING_NEXT, None) is not None:
        _store_pending_natives(payload, pending)


def _bind_pending_native(payload: dict) -> None:
    """Give a pre-login choice to the account in ``payload``, which has just signed in."""
    pending = _pending_natives(payload)
    user = _fingerprint(payload.get("account_username"))
    token = _fingerprint(payload.get("account_token"))
    waiting = pending.pop(_PENDING_UNRESOLVED, None)
    others = {}
    chosen = None
    for owner, choice in (waiting if isinstance(waiting, dict) else {}).items():
        if not isinstance(choice, dict):
            continue  # single-slot format of unreleased test builds
        if owner == user or choice.get("token") == token:
            chosen = choice.get("native")
        else:
            others[owner] = choice
    chosen = pending.pop(_PENDING_NEXT, None) or chosen
    if chosen and _account_id(payload):
        pending[str(_account_id(payload))] = chosen
    elif chosen:
        others[user] = {"native": chosen, "token": token}
    if others:
        pending[_PENDING_UNRESOLVED] = others
    _store_pending_natives(payload, pending)


def _account_id(payload: dict) -> int:
    try:
        return max(0, int(payload.get("account_user_id") or 0))
    except (TypeError, ValueError):
        return 0


# Phần ngoài từ vựng. Thêm mục vào đây khi có dạng bài mới.
OPTIONAL_ACTIVITIES = (
    {"id": "reading", "vi": "Đọc", "en": "Reading"},
    {"id": "listening", "vi": "Nghe", "en": "Listening"},
)


def activity_enabled(activity_id: str) -> bool:
    """True when the learner enables that optional activity.

    Missing settings: Reading defaults ON (historical). Listening defaults OFF
    until a production audio provider exists.
    """
    raw = _read_settings().get("activities")
    if not isinstance(raw, dict) or activity_id not in raw:
        return activity_id == "reading"
    return bool(raw.get(activity_id))


def set_activity_enabled(activity_id: str, enabled: bool) -> None:
    with edit_settings() as payload:
        activities = payload.get("activities")
        if not isinstance(activities, dict):
            activities = {}
        activities[str(activity_id)] = bool(enabled)
        payload["activities"] = activities
        payload.pop("emergency_password", None)
    try:
        from account_prefs import mark_preferences_dirty

        mark_preferences_dirty(edits={"activities": {str(activity_id): bool(enabled)}})
    except Exception:
        pass


def screen_lock_choice() -> bool | None:
    """The learner's choice for this PC, or None when nobody has chosen yet. Never synced.

    Raises SettingsUnreadable when the choice cannot be read.
    """
    payload = settings_document()
    if "screen_lock" not in payload:
        if choices_were_lost():
            raise ChoiceInvalid("screen_lock was lost with a damaged file")
        return None
    value = payload["screen_lock"]
    if not isinstance(value, bool):
        raise ChoiceInvalid("screen_lock is not true or false")
    return value


def screen_lock_on() -> bool:
    """Older versions always locked, so no choice means on. An unreadable one never locks.

    The Store app has no older version: there only a clear yes locks (ADR-031).
    """
    import distribution

    try:
        choice = screen_lock_choice()
        return choice is True if distribution.is_store() else choice is not False
    except SettingsUnreadable:
        return False


def screen_lock_declined() -> bool:
    """The learner is known to have turned the lock off."""
    try:
        return screen_lock_choice() is False
    except SettingsUnreadable:
        return False


def set_screen_lock(enabled: bool) -> None:
    """Raises OSError when the choice was not saved. A damaged file is left as it is."""
    with edit_readable_settings() as payload:
        payload["screen_lock"] = bool(enabled)
        payload.pop("emergency_password", None)


def set_study_codes(codes) -> list:
    """Ghi danh sách ngôn ngữ cần học. Luôn giữ ít nhất một ngôn ngữ."""
    return _change_study_codes(lambda current: codes)


def add_study_code(code: str) -> list:
    """Thêm một ngôn ngữ vào danh sách đang được lưu."""
    return _change_study_codes(lambda current: current + [code])


LANGUAGE_REMOVED = "removed"
LANGUAGE_NOT_SELECTED = "not selected"
LANGUAGE_IS_LAST = "last"


def remove_study_code(code: str) -> str:
    """Bỏ một ngôn ngữ khỏi danh sách đang được lưu, trừ khi đó là ngôn ngữ cuối cùng.

    Trả về một trong ba kết quả ở trên. Chỉ LANGUAGE_REMOVED là đã bỏ.
    """
    code = str(code or "").strip().lower()
    result = LANGUAGE_REMOVED
    with edit_settings() as payload:
        current = _study_codes(payload)
        if code not in current:
            result = LANGUAGE_NOT_SELECTED
        elif len(current) == 1:
            result = LANGUAGE_IS_LAST
        else:
            chosen = _store_study_codes(payload, [item for item in current if item != code])
    if result == LANGUAGE_REMOVED:
        _mark_study_codes(chosen)
    return result


def _change_study_codes(change) -> list:
    with edit_settings() as payload:
        chosen = _store_study_codes(payload, change(_study_codes(payload)))
    _mark_study_codes(chosen)
    return chosen


def _store_study_codes(payload: dict, codes) -> list:
    chosen = _supported_codes(codes) or [_active_code(payload)]
    payload["study_languages"] = chosen
    if str(payload.get("language") or "").strip().lower() not in chosen:
        payload["language"] = chosen[0]
    payload.pop("emergency_password", None)
    return chosen


def _mark_study_codes(chosen: list) -> None:
    try:
        from account_prefs import mark_preferences_dirty

        mark_preferences_dirty(edits={"study_languages": list(chosen)})
    except Exception:
        pass


def language_dir(code: str = None) -> str:
    return os.path.join(data_dir(), "languages", code or active_code())


def vocab_path(code: str = None) -> str:
    return os.path.join(language_dir(code), "vocab.json")


def progress_path(code: str = None) -> str:
    return os.path.join(language_dir(code), "progress.json")


def attempts_path(code: str = None) -> str:
    """Nhật ký từng lần trả lời từ vựng (JSONL), tách khỏi progress.json."""
    return os.path.join(language_dir(code), "attempts.jsonl")


def cache_dir(code: str = None) -> str:
    return os.path.join(language_dir(code), "cache")


def _starter_file(code: str):
    specific = os.path.join(resource_dir(), "starters", f"{code}.json")
    if os.path.isfile(specific):
        return specific
    # Legacy: starter Hà Lan từng nằm ở data/vocab.json thay vì starters/nl.json.
    if code == languages.default_study_code() and os.path.isfile(STARTER_VOCAB_FILE):
        return STARTER_VOCAB_FILE
    return None


def ensure_language_data():
    """Tạo thư mục từng ngôn ngữ học; chuyển dữ liệu root cũ sang languages/nl."""
    default = languages.default_study_code()
    os.makedirs(language_dir(default), exist_ok=True)

    legacy_vocab = os.path.join(data_dir(), "vocab.json")
    legacy_progress = os.path.join(data_dir(), "progress.json")
    legacy_cache = os.path.join(data_dir(), "cache")
    if os.path.isfile(legacy_vocab) and not os.path.isfile(vocab_path(default)):
        shutil.copy2(legacy_vocab, vocab_path(default))
    if os.path.isfile(legacy_progress) and not os.path.isfile(progress_path(default)):
        shutil.copy2(legacy_progress, progress_path(default))
    if os.path.isdir(legacy_cache) and not os.path.isdir(cache_dir(default)):
        shutil.copytree(legacy_cache, cache_dir(default))

    for code in languages.codes():
        dest = vocab_path(code)
        if os.path.isfile(dest):
            continue
        starter = _starter_file(code)
        os.makedirs(language_dir(code), exist_ok=True)
        if starter:
            shutil.copy2(starter, dest)


def bundled_password() -> str:
    """Release builds do not embed an emergency password."""
    return ""


def bundled_account_server() -> str:
    path = os.path.join(resource_dir(), "bundled_secrets.json")
    if not os.path.isfile(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return ""
    if not isinstance(data, dict):
        return ""
    return str(data.get("account_server_url") or "").strip()


def data_root_error() -> str:
    """Why RC smoke refused its data root, or empty when the root is usable."""
    return _DATA_ROOT_ERROR


def raw_activation_claim_present() -> bool:
    """Lightweight activation-claim detection without importing learning_runtime.

    Used so claimed RC/trial activation cannot fall through to settings when
    policy helpers are unavailable. Legitimate staging subsets with no claims
    remain compatible.
    """
    argv = sys.argv
    if "--rc-smoke" in argv or "--20d2-isolated-rc" in argv:
        return True
    for name in (
        "LG_RC_SMOKE",
        "LG_20D3_NETWORK_REFUSED",
        "LG_20D2_ISOLATED_RC",
        "LG_LOCAL_CANDIDATE",
        "LG_PRODUCTION_ADAPTIVE_READY",
        "LG_LOCKED_ADAPTIVE_READY",
    ):
        if _env_bool(name, False):
            return True
    if is_frozen():
        name = os.path.basename(sys.executable).lower()
        if name.startswith("langstudyguard-rc") or name.startswith(
            "langstudyguard-20d2-rc"
        ):
            return True
    return False


def _refuse_activation_before_settings(detail: str) -> None:
    global _DATA_ROOT_ERROR, ACCOUNT_TOKEN, OPENAI_API_KEY
    _DATA_ROOT_ERROR = str(detail or "activation refused")
    ACCOUNT_TOKEN = ""
    OPENAI_API_KEY = ""


def reload(*, must_read: bool = False):
    """Đọc API key từ settings.json (bản .exe) hoặc .env (lúc dev).

    Mật khẩu thoát khẩn cấp luôn là mật khẩu của dev: trong .env khi sửa code,
    hoặc đóng sẵn trong .exe. Người dùng không được chọn mật khẩu này.

    ``must_read``: raise OSError and change nothing when the file cannot be read now.
    Otherwise a file that is in use for a moment would look like a sign-out.
    """
    # Otherwise a reload that read the file before a sign-out could put the token back.
    with _settings_access():
        _reload(_load_settings() if must_read else None)


def _reload(settings: dict = None):
    global OPENAI_API_KEY, OPENAI_MODEL, OPENAI_REASONING_EFFORT, OPENAI_BASE_URL
    global ACCOUNT_SERVER_URL, ACCOUNT_TOKEN, APP_VERSION, SETTINGS_FILE
    global _DATA_ROOT_ERROR, _LAST_AUTH_IDENTITY

    app_environment.reset_identity_cache()
    identity = environment_identity()
    if identity.version and identity.version != "unknown":
        APP_VERSION = identity.version
    # Do not reassign SETTINGS_FILE here — tests monkeypatch it; data_dir() already
    # follows LG_DATA_DIR / environment folder for normal runs.

    if not is_frozen():
        load_dotenv()

    claimed = raw_activation_claim_present()

    # Candidate / isolated-RC markers with invalid isolation must fail before settings open.
    try:
        from local_candidate import candidate_isolation_error

        isolation = candidate_isolation_error()
        if isolation:
            _refuse_activation_before_settings(isolation)
            return
    except Exception as error:
        if claimed:
            _refuse_activation_before_settings(
                f"activation policy unavailable while activation claimed: {error}"
            )
            return
    try:
        from learning_runtime import isolated_rc_isolation_error

        isolation = isolated_rc_isolation_error()
        if isolation:
            _refuse_activation_before_settings(isolation)
            return
    except Exception as error:
        if claimed:
            _refuse_activation_before_settings(
                f"activation policy unavailable while activation claimed: {error}"
            )
            return
    try:
        from learning_runtime import production_rc_isolation_error

        isolation = production_rc_isolation_error()
        if isolation:
            _refuse_activation_before_settings(isolation)
            return
    except Exception as error:
        # Claimed activation + failed/missing policy must refuse before settings.
        # Legitimate no-claim staging subsets may omit learning_runtime.
        if claimed:
            _refuse_activation_before_settings(
                f"activation policy unavailable while activation claimed: {error}"
            )
            return

    raw_rc = claimed and (
        _env_bool("LG_RC_SMOKE", False)
        or "--rc-smoke" in sys.argv
        or (
            is_frozen()
            and os.path.basename(sys.executable).lower().startswith("langstudyguard-rc")
        )
    )
    try:
        from learning_runtime import production_rc_markers_present

        raw_rc = bool(production_rc_markers_present()) or raw_rc
    except Exception as error:
        if claimed:
            _refuse_activation_before_settings(
                f"activation marker probe unavailable while activation claimed: {error}"
            )
            return

    if (
        identity.rc_smoke
        or raw_rc
        or getattr(identity, "local_candidate", False)
        or getattr(identity, "isolated_rc", False)
    ):
        try:
            resolved_root = data_dir()
        except app_environment.EnvironmentIdentityError as error:
            _DATA_ROOT_ERROR = str(error)
            ACCOUNT_TOKEN = ""
            OPENAI_API_KEY = ""
            return
        except Exception as error:
            if raw_rc or identity.rc_smoke:
                _DATA_ROOT_ERROR = f"production RC data root check failed: {error}"
                ACCOUNT_TOKEN = ""
                OPENAI_API_KEY = ""
                return
            raise
        migrate_refuse = incomplete_migration_refusal_message(resolved_root)
        if migrate_refuse:
            _DATA_ROOT_ERROR = migrate_refuse
            ACCOUNT_TOKEN = ""
            OPENAI_API_KEY = ""
            return
    elif (
        identity.runtime_environment == app_environment.ENV_PRODUCTION
        and not identity.identity_error
        and not identity.rc_smoke
        and not raw_rc
        and is_frozen()
    ):
        try:
            resolved_root = data_dir()
        except app_environment.EnvironmentIdentityError as error:
            _DATA_ROOT_ERROR = str(error)
            ACCOUNT_TOKEN = ""
            OPENAI_API_KEY = ""
            return
        migrate_refuse = incomplete_migration_refusal_message(resolved_root)
        if migrate_refuse:
            _DATA_ROOT_ERROR = migrate_refuse
            ACCOUNT_TOKEN = ""
            OPENAI_API_KEY = ""
            return
    _DATA_ROOT_ERROR = ""

    if settings is None:
        settings = _read_settings()
    if (
        is_frozen()
        or getattr(identity, "local_candidate", False)
        or getattr(identity, "isolated_rc", False)
    ):
        OPENAI_API_KEY = ""
    else:
        OPENAI_API_KEY = str(
            os.getenv("OPENAI_API_KEY")
            or os.getenv("vocab_teacher_key")
            or ""
        ).strip()
    OPENAI_MODEL = str(
        settings.get("openai_model") or os.getenv("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL
    ).strip()
    OPENAI_REASONING_EFFORT = str(
        settings.get("openai_reasoning_effort")
        or os.getenv("OPENAI_REASONING_EFFORT")
        or ""
    ).strip().lower()
    base_url = str(settings.get("openai_base_url") or os.getenv("OPENAI_BASE_URL") or "").strip()
    OPENAI_BASE_URL = base_url or None
    ACCOUNT_SERVER_URL = (
        bundled_account_server()
        or str(os.getenv("ACCOUNT_SERVER_URL") or "").strip()
        or "http://127.0.0.1:8765"
    )
    # Guest trial boundary: never adopt a stored account session.
    # Covers local-candidate, isolated 20d2, and network-refused 20d3.
    try:
        from learning_runtime import trial_guest_boundary_active

        if trial_guest_boundary_active():
            ACCOUNT_TOKEN = ""
            return
    except Exception:
        if getattr(identity, "local_candidate", False) or getattr(
            identity, "isolated_rc", False
        ):
            ACCOUNT_TOKEN = ""
            return
    token = str(settings.get("account_token") or "").strip()
    # Staging/dev / RC must never adopt an incompatible session token.
    if token and not app_environment.settings_token_compatible(settings, identity):
        token = ""
    ACCOUNT_TOKEN = token
    new_identity = (ACCOUNT_TOKEN, account_user_id())
    if new_identity != _LAST_AUTH_IDENTITY:
        _LAST_AUTH_IDENTITY = new_identity
        _bump_account_auth_epoch()


def ai_is_configured() -> bool:
    """Có cách gọi AI: key trên máy dev, hoặc phiên đăng nhập của người học."""
    if uses_account_server():
        return True
    return looks_like_api_key(OPENAI_API_KEY)


def is_ready() -> bool:
    """Bản cài đặt cần đã đăng nhập. Máy dev cần key trong .env.

    Emergency-credential enrollment is separate. A missing local emergency
    code must not block account setup, and it must not count as ready for
    screen lock.
    """
    if is_frozen():
        return bool(ACCOUNT_TOKEN)
    return looks_like_api_key(OPENAI_API_KEY) or bool(ACCOUNT_TOKEN)


reload()
