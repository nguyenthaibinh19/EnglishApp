"""Phase 20.3 learning runtime modes — fail-closed, mutually exclusive.

Genuine production Adaptive (v1.6.0) is authorized by verified production
identity — not by synthetic readiness env vars (``LG_PRODUCTION_ADAPTIVE_READY``)
or ``20d2-readiness`` path segments.

Modes remain separate. Conflicting markers → UNSUPPORTED (no fallback).
"""

from __future__ import annotations

import os
import sys
from enum import Enum
from typing import Optional


class LearningRuntimeMode(str, Enum):
    DEVELOPMENT_PREVIEW = "development_preview"
    LOCAL_CANDIDATE = "local_candidate"
    PRODUCTION_RC = "production_rc"  # ADR-025 production-connected RC smoke
    ISOLATED_RC = "isolated_rc"  # network-disabled 20d2 readiness RC
    PRODUCTION_READY = "production_ready"  # 20d2 synthetic capability fixtures
    PRODUCTION = "production"  # genuine installed production application
    LEGACY_LOCKED = "legacy_locked"  # retained label for locked-study default docs
    UNSUPPORTED = "unsupported"


AUTHORIZED_READINESS_SEGMENT = "20d2-readiness"
AUTHORIZED_RELEASE_SEGMENT = "20d3-release"
AUTHORIZED_CANDIDATE_SEGMENT = "20d1-candidate"
ISOLATED_RC_EXE_PREFIX = "langstudyguard-20d2-rc"
ENV_PRODUCTION_ADAPTIVE = "LG_PRODUCTION_ADAPTIVE_READY"
ENV_LOCKED_ADAPTIVE_READY = "LG_LOCKED_ADAPTIVE_READY"
ENV_ISOLATED_RC = "LG_20D2_ISOLATED_RC"
ENV_20D3_NETWORK_REFUSED = "LG_20D3_NETWORK_REFUSED"
# Owner launcher confirmation of the exact ``20d3-release`` base (must match
# the independent frozen-EXE anchor). Never bake a personal workstation path
# into portable production code.
ENV_AUTHORIZED_RC_ROOT = "LG_AUTHORIZED_RC_ROOT"
# Synthetic non-frozen test seam only — ignored when ``sys.frozen`` is true.
ENV_TEST_RC_ANCHOR = "LG_TEST_RC_ANCHOR"
CLI_ISOLATED_RC = "--20d2-isolated-rc"
CLI_RC_SMOKE = "--rc-smoke"
REQUIRED_FROZEN_CHANNEL = "development"
PRODUCTION_RC_EXE_PREFIX = "langstudyguard-rc"
RELEASE_RC_DIST_DIR = "dist"
RELEASE_RC_NETWORK_DATA = "data"
RELEASE_RC_CONNECTED_DATA = "data-connected"
# Product feature gate for unlocked Adaptive on production / production RC.
PRODUCTION_ADAPTIVE_PRODUCT_ENABLED = True
# Forbidden ancestry for Phase 20.3 release trees (checklist / ADR-025).
FORBIDDEN_RELEASE_ANCESTRY_SEGMENTS = (
    AUTHORIZED_CANDIDATE_SEGMENT,
    AUTHORIZED_READINESS_SEGMENT,
    "LanguageGuard-Recovery",
    "langstudyguard-rc",
)


def _env_flag(name: str) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    return raw in ("1", "true", "yes", "y", "on")


def _path_has_segment(path: str, segment: str) -> bool:
    parts = os.path.normpath(path).replace("/", os.sep).split(os.sep)
    needle = segment.lower()
    return any(part.lower() == needle for part in parts if part)


def _path_equal(left: str, right: str) -> bool:
    a = os.path.normcase(left).rstrip("\\/")
    b = os.path.normcase(right).rstrip("\\/")
    return bool(a) and a == b


# Optional filesystem seams for synthetic tests (None → real OS).
_ACTIVATION_LSTAT = None
_ACTIVATION_REALPATH = None
_ACTIVATION_ISLINK = None
_ACTIVATION_GET_FILE_ATTRIBUTES = None


def _activation_lstat(path: str):
    fn = _ACTIVATION_LSTAT or os.lstat
    return fn(path)


def _activation_realpath(path: str, *, strict: bool = True) -> str:
    """Resolve path. Existing paths/parents use strict OS resolution by default."""
    if _ACTIVATION_REALPATH is not None:
        return _ACTIVATION_REALPATH(path)
    if strict:
        return os.path.realpath(path, strict=True)
    return os.path.realpath(path)


def _activation_islink(path: str) -> bool:
    fn = _ACTIVATION_ISLINK or os.path.islink
    return bool(fn(path))


def _activation_get_file_attributes(path: str) -> int:
    if _ACTIVATION_GET_FILE_ATTRIBUTES is not None:
        return int(_ACTIVATION_GET_FILE_ATTRIBUTES(path))
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.windll.kernel32
    kernel.GetFileAttributesW.restype = wintypes.DWORD
    kernel.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
    return int(kernel.GetFileAttributesW(str(path)))


def _inspect_path_component(current: str, *, require_directory: bool) -> Optional[str]:
    """Inspect an existing filesystem entry. Fail closed on inspection errors."""
    try:
        if _activation_islink(current):
            return f"refused symlink/junction/dangling-link component: {current}"
    except OSError as error:
        return f"symlink inspection failed: {error}"
    if os.name == "nt":
        try:
            attrs = _activation_get_file_attributes(current)
            invalid = 0xFFFFFFFF
            if attrs == invalid:
                # Entry is known to exist (caller used lstat). INVALID ⇒ refuse.
                return f"GetFileAttributesW failed for existing path: {current}"
            if attrs & 0x400:  # FILE_ATTRIBUTE_REPARSE_POINT
                return f"refused reparse-point component: {current}"
            if require_directory and not (attrs & 0x10):  # FILE_ATTRIBUTE_DIRECTORY
                return f"refused non-directory component where directory required: {current}"
        except OSError as error:
            return f"reparse-point inspection failed: {error}"
        except Exception as error:
            return f"reparse-point inspection failed: {error}"
    else:
        try:
            if require_directory and not os.path.isdir(current):
                return f"refused non-directory component where directory required: {current}"
        except OSError as error:
            return f"directory inspection failed: {error}"
    return None


def resolve_activation_path(
    path: str,
    *,
    allow_missing_final: bool = False,
    require_directory: bool = True,
) -> tuple[bool, str]:
    """Strict activation path resolution (fail closed; no soft realpath fallback).

    ``lstat`` is authoritative: success means an entry exists and must be inspected
    (including dangling symlinks). ``exists=False`` alone never authorizes a skip.
    A missing final leaf is allowed only after ``FileNotFoundError`` and a strictly
    resolved parent.
    """
    raw = str(path or "").strip()
    if not raw:
        return False, "empty path"
    try:
        expanded = os.path.expandvars(os.path.expanduser(raw))
        absolute = os.path.abspath(expanded)
    except OSError as error:
        return False, f"path resolution failed: {error}"
    drive, tail = os.path.splitdrive(absolute)
    parts = [part for part in tail.replace("/", os.sep).split(os.sep) if part]
    if drive:
        current = drive + os.sep
    elif absolute.startswith(os.sep):
        current = os.sep
    else:
        current = ""
    missing_final = False
    try:
        for index, part in enumerate(parts):
            current = os.path.join(current, part) if current else part
            is_final = index == len(parts) - 1
            try:
                _activation_lstat(current)
            except FileNotFoundError:
                if is_final and allow_missing_final:
                    # Parent (if any) was already inspected; resolve parent strictly.
                    parent = os.path.dirname(current.rstrip("\\/"))
                    if parent and parent != current:
                        try:
                            parent_resolved = _activation_realpath(parent, strict=True)
                        except OSError as error:
                            return False, f"parent realpath failed: {error}"
                        if not parent_resolved:
                            return False, "parent path resolution failed"
                        try:
                            _activation_lstat(parent_resolved)
                        except OSError as error:
                            return False, f"parent inspection failed: {error}"
                        problem = _inspect_path_component(
                            parent_resolved, require_directory=True
                        )
                        if problem:
                            return False, problem
                        return True, os.path.join(parent_resolved, os.path.basename(current))
                    missing_final = True
                    break
                return False, f"activation path component missing: {current}"
            except OSError as error:
                return False, f"path component inspection failed: {error}"
            # lstat succeeded ⇒ entry exists (may be dangling link) ⇒ inspect.
            problem = _inspect_path_component(
                current,
                require_directory=require_directory if is_final else True,
            )
            if problem:
                return False, problem
        if missing_final:
            return True, absolute
        try:
            resolved = _activation_realpath(absolute, strict=True)
        except OSError as error:
            return False, f"realpath failed: {error}"
        if not resolved:
            return False, "path resolution failed"
        try:
            _activation_lstat(resolved)
        except FileNotFoundError:
            return False, f"resolved activation path missing: {resolved}"
        except OSError as error:
            return False, f"resolved path inspection failed: {error}"
        problem = _inspect_path_component(resolved, require_directory=require_directory)
        if problem:
            return False, problem
        return True, resolved
    except OSError as error:
        return False, f"path component inspection failed: {error}"


def refuse_forbidden_release_ancestry(path: str) -> Optional[str]:
    """Refuse release trees under retired/protected ancestry segments."""
    raw = str(path or "").strip()
    if not raw:
        return "empty activation path"
    parts = [part for part in raw.replace("/", os.sep).split(os.sep) if part]
    lowered = [part.lower() for part in parts]
    for segment in FORBIDDEN_RELEASE_ANCESTRY_SEGMENTS:
        needle = segment.lower()
        if any(part == needle for part in lowered):
            return f"refused forbidden release ancestry segment {segment!r}: {raw}"
    return None

def production_rc_markers_present(*, frozen: Optional[bool] = None) -> bool:
    """Raw RC smoke claims (env/argv/exe) — independent of identity.rc_smoke overlay."""
    if CLI_RC_SMOKE in sys.argv:
        return True
    if (os.environ.get("LG_RC_SMOKE") or "").strip() == "1":
        return True
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if not frozen:
        return False
    name = os.path.basename(sys.executable).lower()
    return name.startswith(PRODUCTION_RC_EXE_PREFIX)


def independent_release_rc_anchor(*, frozen: Optional[bool] = None) -> tuple[bool, str]:
    """Independent Phase 20.3 RC base anchor (not derived from LG_DATA_DIR alone).

    Frozen layout (portable): ``<20d3-release>/dist/<langstudyguard-rc*.exe>``.
    Validates the complete executable path (existing regular file), ``dist``, and
    release-base ancestors. Anchor is derived only after that layout validates.
    ``LG_AUTHORIZED_RC_ROOT`` must match.

    Non-frozen synthetic tests may set ``LG_TEST_RC_ANCHOR``; that seam is
    ignored for frozen activation. Two freely rewritten env vars alone never
    authorize. Does not claim protection against a fully compromised host admin.
    """
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if frozen:
        try:
            exe = os.path.abspath(sys.executable)
        except OSError as error:
            return False, f"frozen RC executable path unavailable: {error}"
        # Full EXE path first — missing EXE / redirected dist must refuse here.
        ok_exe, exe_resolved = resolve_activation_path(
            exe, allow_missing_final=False, require_directory=False
        )
        if not ok_exe:
            return False, f"frozen RC executable invalid: {exe_resolved}"
        if not os.path.isfile(exe_resolved):
            return False, f"frozen RC executable is not a regular file: {exe_resolved}"
        dist_dir = os.path.dirname(exe_resolved)
        if os.path.normcase(os.path.basename(dist_dir)) != os.path.normcase(
            RELEASE_RC_DIST_DIR
        ):
            return False, (
                "frozen RC executable must live under "
                f".../{AUTHORIZED_RELEASE_SEGMENT}/{RELEASE_RC_DIST_DIR}/"
            )
        ok_dist, dist_resolved = resolve_activation_path(
            dist_dir, allow_missing_final=False, require_directory=True
        )
        if not ok_dist:
            return False, f"frozen RC dist directory invalid: {dist_resolved}"
        candidate = os.path.dirname(dist_resolved)
        ok, resolved = resolve_activation_path(candidate, allow_missing_final=False)
        if not ok:
            return False, f"independent RC anchor invalid: {resolved}"
        base_name = os.path.basename(resolved.rstrip("\\/"))
        if os.path.normcase(base_name) != os.path.normcase(AUTHORIZED_RELEASE_SEGMENT):
            return False, (
                f"independent RC anchor basename must be {AUTHORIZED_RELEASE_SEGMENT!r} "
                f"(got {base_name!r}): {resolved}"
            )
        forbidden = refuse_forbidden_release_ancestry(resolved)
        if forbidden:
            return False, forbidden
        return True, resolved

    raw = (os.environ.get(ENV_TEST_RC_ANCHOR) or "").strip()
    if not raw:
        return False, (
            "non-frozen production RC requires LG_TEST_RC_ANCHOR synthetic seam "
            f"(exact {AUTHORIZED_RELEASE_SEGMENT} base); frozen activation ignores this seam"
        )
    ok, resolved = resolve_activation_path(raw, allow_missing_final=False)
    if not ok:
        return False, f"LG_TEST_RC_ANCHOR invalid: {resolved}"
    base_name = os.path.basename(resolved.rstrip("\\/"))
    if os.path.normcase(base_name) != os.path.normcase(AUTHORIZED_RELEASE_SEGMENT):
        return False, (
            f"LG_TEST_RC_ANCHOR basename must be {AUTHORIZED_RELEASE_SEGMENT!r} "
            f"(got {base_name!r}): {resolved}"
        )
    forbidden = refuse_forbidden_release_ancestry(resolved)
    if forbidden:
        return False, forbidden
    return True, resolved


def authorized_release_rc_base(*, frozen: Optional[bool] = None) -> tuple[bool, str]:
    """Reconcile independent RC anchor with launcher ``LG_AUTHORIZED_RC_ROOT``."""
    ok_anchor, anchor = independent_release_rc_anchor(frozen=frozen)
    if not ok_anchor:
        return False, anchor
    forbidden = refuse_forbidden_release_ancestry(anchor)
    if forbidden:
        return False, forbidden
    raw = (os.environ.get(ENV_AUTHORIZED_RC_ROOT) or "").strip()
    if not raw:
        return False, (
            "Production RC requires LG_AUTHORIZED_RC_ROOT confirming the independent "
            f"{AUTHORIZED_RELEASE_SEGMENT} anchor (launcher-supplied)."
        )
    ok_env, env_base = resolve_activation_path(raw, allow_missing_final=False)
    if not ok_env:
        return False, f"LG_AUTHORIZED_RC_ROOT invalid: {env_base}"
    forbidden_env = refuse_forbidden_release_ancestry(env_base)
    if forbidden_env:
        return False, forbidden_env
    if not _path_equal(env_base, anchor):
        return False, (
            "LG_AUTHORIZED_RC_ROOT does not match the independent RC anchor "
            f"(env={env_base!r}, anchor={anchor!r}). Redirecting both env vars to a "
            "decoy tree cannot authorize activation."
        )
    return True, anchor

def expected_release_rc_data_root(base: str) -> str:
    """Exact mode-specific data root under the authorized RC base."""
    leaf = (
        RELEASE_RC_NETWORK_DATA
        if network_refused_for_20d3_trial()
        else RELEASE_RC_CONNECTED_DATA
    )
    return os.path.join(base, leaf)


def isolated_rc_markers_present(*, frozen: Optional[bool] = None) -> bool:
    """True when the process *claims* to be an isolated 20d2 RC (not yet authorized)."""
    if CLI_ISOLATED_RC in sys.argv:
        return True
    if _env_flag(ENV_ISOLATED_RC):
        return True
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if not frozen:
        return False
    name = os.path.basename(sys.executable).lower()
    return name.startswith(ISOLATED_RC_EXE_PREFIX)


def validate_isolated_rc_data_root(path: str = None) -> tuple[bool, str]:
    """Validate LG_DATA_DIR without calling config.data_dir() (avoids identity recursion)."""
    explicit = (os.environ.get("LG_DATA_DIR") or "").strip()
    root = str(path if path is not None else explicit).strip()
    if not root:
        return False, (
            "Isolated 20d2 RC requires LG_DATA_DIR under an isolated "
            f"{AUTHORIZED_READINESS_SEGMENT} directory."
        )
    if not explicit and path is None:
        return False, (
            "Isolated 20d2 RC requires LG_DATA_DIR under an isolated "
            f"{AUTHORIZED_READINESS_SEGMENT} directory."
        )
    resolved = os.path.abspath(root)
    if not _path_has_segment(resolved, AUTHORIZED_READINESS_SEGMENT):
        return False, (
            f"Isolated 20d2 RC data root must include path segment "
            f"{AUTHORIZED_READINESS_SEGMENT!r}: {resolved}"
        )
    try:
        from practice_store import refuse_practice_data_root

        problem = refuse_practice_data_root(resolved)
        if problem:
            return False, problem
    except Exception as error:
        return False, str(error)
    return True, resolved


def validate_release_rc_data_root(path: str = None) -> tuple[bool, str]:
    """Authorize Phase 20.3 RC data as the exact mode-specific root under the anchor.

    Independent frozen-EXE (or synthetic) anchor + matching ``LG_AUTHORIZED_RC_ROOT``.
    ``LG_DATA_DIR`` must equal ``<base>/data`` (network-refused) or
    ``<base>/data-connected`` (connected). Containment alone is insufficient.
    """
    explicit = (os.environ.get("LG_DATA_DIR") or "").strip()
    root = str(path if path is not None else explicit).strip()
    if not root:
        return False, (
            "Production RC requires LG_DATA_DIR set to the exact mode-specific "
            f"root under {AUTHORIZED_RELEASE_SEGMENT} "
            f"({RELEASE_RC_NETWORK_DATA!r} or {RELEASE_RC_CONNECTED_DATA!r})."
        )
    if path is None and not explicit:
        return False, (
            "Production RC requires LG_DATA_DIR set to the exact mode-specific "
            f"root under {AUTHORIZED_RELEASE_SEGMENT}."
        )
    ok_base, base = authorized_release_rc_base()
    if not ok_base:
        return False, base
    forbidden_base = refuse_forbidden_release_ancestry(base)
    if forbidden_base:
        return False, forbidden_base
    expected = expected_release_rc_data_root(base)
    ok_expected, expected_resolved = resolve_activation_path(
        expected, allow_missing_final=True
    )
    if not ok_expected:
        return False, f"expected RC data root invalid: {expected_resolved}"
    ok_path, resolved = resolve_activation_path(root, allow_missing_final=True)
    if not ok_path:
        return False, resolved
    forbidden_data = refuse_forbidden_release_ancestry(resolved)
    if forbidden_data:
        return False, forbidden_data
    if not _path_equal(resolved, expected_resolved):
        mode = (
            "network-refused"
            if network_refused_for_20d3_trial()
            else "production-connected"
        )
        return False, (
            f"Production RC ({mode}) requires exact data root {expected_resolved!r} "
            f"(got {resolved!r}). Base, dist, other children, and cross-mode roots "
            "are refused."
        )
    try:
        from practice_store import refuse_practice_data_root

        problem = refuse_practice_data_root(resolved)
        if problem:
            return False, problem
    except Exception as error:
        return False, str(error)
    return True, resolved


def validate_genuine_production_data_root(path: str = None) -> tuple[bool, str]:
    """Require the exact resolved production AppData location (ADR-025 / 20.3B)."""
    try:
        from app_environment import production_data_dir
    except Exception as error:
        return False, f"production AppData location unavailable: {error}"
    try:
        expected_raw = production_data_dir()
    except Exception as error:
        return False, f"production AppData location unavailable: {error}"
    ok_expected, expected = resolve_activation_path(
        expected_raw, allow_missing_final=True
    )
    if not ok_expected:
        return False, f"production AppData resolution failed: {expected}"
    explicit = (os.environ.get("LG_DATA_DIR") or "").strip()
    root = str(path if path is not None else (explicit or expected_raw)).strip()
    ok_path, resolved = resolve_activation_path(root, allow_missing_final=True)
    if not ok_path:
        return False, resolved
    if not _path_equal(resolved, expected):
        return False, (
            "genuine production requires the exact resolved AppData root "
            f"{expected!r} (got {resolved!r})"
        )
    return True, resolved


def _verified_frozen_development_channel() -> tuple[bool, str]:
    try:
        from app_environment import ENV_DEVELOPMENT, load_build_manifest

        manifest = load_build_manifest()
    except Exception as error:
        return False, f"isolated RC refused: cannot read build manifest ({error})"
    if manifest is None:
        return False, "isolated RC refused: missing build manifest"
    channel = str(getattr(manifest, "channel", "") or "").strip().lower()
    if channel != ENV_DEVELOPMENT:
        shown = channel if channel else "missing"
        return False, (
            "isolated RC refused: frozen build channel must be "
            f"{REQUIRED_FROZEN_CHANNEL!r} (got {shown!r})"
        )
    return True, channel


def authorize_isolated_rc(*, frozen: Optional[bool] = None) -> tuple[bool, str]:
    """Full privilege gate. Markers alone never authorize a mismatched build."""
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if not isolated_rc_markers_present(frozen=frozen):
        return False, "isolated RC markers absent"
    if frozen:
        ok_channel, channel_detail = _verified_frozen_development_channel()
        if not ok_channel:
            return False, channel_detail
    ok_root, root_detail = validate_isolated_rc_data_root()
    if not ok_root:
        return False, root_detail
    return True, root_detail


def is_isolated_rc(*, frozen: Optional[bool] = None) -> bool:
    ok, _detail = authorize_isolated_rc(frozen=frozen)
    return ok


def isolated_rc_isolation_error() -> str:
    if not isolated_rc_markers_present():
        return ""
    ok, detail = authorize_isolated_rc()
    if ok:
        return ""
    return detail


def synthetic_readiness_root_ok(path: str = None) -> tuple[bool, str]:
    ok, detail = validate_isolated_rc_data_root(path)
    if not ok:
        return False, detail
    try:
        import config

        active = os.path.abspath(config.data_dir())
    except Exception as error:
        return False, str(error)
    if os.path.normcase(active) != os.path.normcase(detail):
        return False, "LG_DATA_DIR must match the active data directory."
    return True, detail


def network_refused_for_20d3_trial() -> bool:
    """Network-refused launch for Phase 20.3A RC testing (not a live smoke)."""
    return _env_flag(ENV_20D3_NETWORK_REFUSED)


def _conflicting_activation_claims(*, frozen: bool) -> Optional[str]:
    claims = []
    try:
        from local_candidate import candidate_markers_present

        if candidate_markers_present(frozen=frozen):
            claims.append("local_candidate")
    except Exception:
        pass
    if isolated_rc_markers_present(frozen=frozen):
        claims.append("isolated_rc")
    if _env_flag(ENV_PRODUCTION_ADAPTIVE):
        claims.append("production_adaptive")
    if production_rc_markers_present(frozen=frozen):
        claims.append("production_rc_smoke")

    exclusive = {
        "local_candidate",
        "isolated_rc",
        "production_rc_smoke",
        "production_adaptive",
    }
    hit = [c for c in claims if c in exclusive]
    if "production_adaptive" in hit and "isolated_rc" in hit:
        hit = [c for c in hit if c != "production_adaptive"]
    if len(set(hit)) > 1:
        return f"conflicting runtime activation markers: {sorted(set(hit))}"
    return None


def resolve_learning_runtime_mode(*, frozen: Optional[bool] = None) -> LearningRuntimeMode:
    """Classify the current process. Fail closed to UNSUPPORTED on conflict."""
    import config

    frozen = config.is_frozen() if frozen is None else bool(frozen)

    conflict = _conflicting_activation_claims(frozen=frozen)
    if conflict:
        return LearningRuntimeMode.UNSUPPORTED

    try:
        from local_candidate import authorize_local_candidate, candidate_markers_present

        if candidate_markers_present(frozen=frozen):
            ok, _detail = authorize_local_candidate(frozen=frozen)
            if ok:
                return LearningRuntimeMode.LOCAL_CANDIDATE
            return LearningRuntimeMode.UNSUPPORTED
    except Exception:
        pass

    # Raw RC markers must not fall through when identity clears rc_smoke on error.
    if production_rc_markers_present(frozen=frozen):
        ok_rc, _rc_detail = validate_release_rc_data_root()
        if not ok_rc:
            return LearningRuntimeMode.UNSUPPORTED
        try:
            identity = config.environment_identity()
        except Exception:
            return LearningRuntimeMode.UNSUPPORTED
        if str(getattr(identity, "identity_error", "") or "").strip():
            return LearningRuntimeMode.UNSUPPORTED
        if not getattr(identity, "rc_smoke", False):
            return LearningRuntimeMode.UNSUPPORTED
        return LearningRuntimeMode.PRODUCTION_RC

    if isolated_rc_markers_present(frozen=frozen):
        ok, _detail = authorize_isolated_rc(frozen=frozen)
        if ok:
            return LearningRuntimeMode.ISOLATED_RC
        return LearningRuntimeMode.UNSUPPORTED

    # Synthetic readiness fixtures — never authorize live production AppData.
    if _env_flag(ENV_PRODUCTION_ADAPTIVE):
        ok, _detail = synthetic_readiness_root_ok()
        if ok:
            return LearningRuntimeMode.PRODUCTION_READY
        return LearningRuntimeMode.UNSUPPORTED

    if not frozen and _env_flag("LG_ADAPTIVE_STUDY"):
        try:
            from adaptive_study import adaptive_data_root_allowed

            ok, _ = adaptive_data_root_allowed()
            if ok:
                return LearningRuntimeMode.DEVELOPMENT_PREVIEW
        except Exception:
            pass
        return LearningRuntimeMode.UNSUPPORTED

    # Genuine installed production — never via synthetic readiness / trial markers.
    ok_prod, _detail = authorize_genuine_production(frozen=frozen)
    if ok_prod:
        if PRODUCTION_ADAPTIVE_PRODUCT_ENABLED:
            return LearningRuntimeMode.PRODUCTION
        return LearningRuntimeMode.LEGACY_LOCKED

    return LearningRuntimeMode.UNSUPPORTED


def authorize_genuine_production(*, frozen: Optional[bool] = None) -> tuple[bool, str]:
    """Verified frozen production install — not RC, candidate, or synthetic readiness.

    ``identity.is_production`` alone is insufficient: also require no identity
    error, frozen process, production build channel, and no trial markers.
    Does not call ``config.data_dir()`` (avoids authorization recursion).
    """
    import config

    if frozen is None:
        frozen = config.is_frozen()
    if not frozen:
        return False, "genuine production requires a frozen build"
    if production_rc_markers_present(frozen=frozen):
        return False, "production RC markers refuse genuine production privileges"
    if isolated_rc_markers_present(frozen=frozen):
        return False, "isolated RC markers refuse genuine production privileges"
    if _env_flag(ENV_PRODUCTION_ADAPTIVE) or _env_flag(ENV_20D3_NETWORK_REFUSED):
        return False, "synthetic/trial activation markers refuse genuine production privileges"
    try:
        from local_candidate import candidate_markers_present

        if candidate_markers_present(frozen=frozen):
            return False, "local-candidate markers refuse genuine production privileges"
    except Exception:
        pass
    try:
        identity = config.environment_identity()
    except Exception as error:
        return False, f"production identity unavailable: {error}"
    if str(getattr(identity, "identity_error", "") or "").strip():
        return False, f"production identity error: {identity.identity_error}"
    if getattr(identity, "rc_smoke", False):
        return False, "production RC smoke is not installed production"
    if getattr(identity, "local_candidate", False) or getattr(identity, "isolated_rc", False):
        return False, "trial identity refuses genuine production privileges"
    if not getattr(identity, "is_production", False):
        return False, "identity is not verified production"
    channel = str(getattr(identity, "build_channel", "") or "").strip().lower()
    runtime = str(getattr(identity, "runtime_environment", "") or "").strip().lower()
    if channel != "production" or runtime != "production":
        return False, (
            f"production requires build_channel=production and "
            f"runtime_environment=production (got {channel!r}/{runtime!r})"
        )
    ok_root, root_detail = validate_genuine_production_data_root()
    if not ok_root:
        return False, root_detail
    return True, root_detail


def production_rc_isolation_error() -> str:
    """Complete production-RC activation refusal for startup boundaries.

    Aligns with ``resolve_learning_runtime_mode`` conflict checks. Uses raw
    markers (env/argv/exe), not only ``identity.rc_smoke``, because identity
    resolution can clear the overlay on error. Network-refused outside an
    authorized RC runtime is also refused here so it cannot fall through.
    """
    frozen = bool(getattr(sys, "frozen", False))
    try:
        import config

        has_rc = production_rc_markers_present(frozen=frozen)
        try:
            identity_probe = config.environment_identity()
            identity_rc = bool(getattr(identity_probe, "rc_smoke", False))
        except Exception:
            identity_probe = None
            identity_rc = False
        # Network-refused only with raw RC markers or an identity.rc_smoke fixture.
        if network_refused_for_20d3_trial() and not has_rc and not identity_rc:
            return (
                "LG_20D3_NETWORK_REFUSED is only valid with production RC markers "
                "inside an authorized RC runtime"
            )
        conflict = _conflicting_activation_claims(frozen=frozen)
        if conflict and (
            has_rc
            or identity_rc
            or network_refused_for_20d3_trial()
            or "production_rc_smoke" in conflict
        ):
            return conflict
        if not has_rc:
            return ""
        if conflict:
            return conflict
        ok, detail = validate_release_rc_data_root()
        if not ok:
            return detail
        identity = (
            identity_probe
            if identity_probe is not None
            else config.environment_identity()
        )
    except Exception as error:
        return f"production RC activation inspection failed: {error}"
    if str(getattr(identity, "identity_error", "") or "").strip():
        return f"production RC refused identity error: {identity.identity_error}"
    channel = str(getattr(identity, "build_channel", "") or "").strip().lower()
    runtime = str(getattr(identity, "runtime_environment", "") or "").strip().lower()
    if channel != "production" or runtime != "production":
        return (
            "production RC refused invalid build/runtime identity "
            f"(got {channel!r}/{runtime!r})"
        )
    if not getattr(identity, "rc_smoke", False):
        return (
            "production RC markers present but identity.rc_smoke is cleared; "
            "refusing fallthrough to ordinary startup"
        )
    return ""


def startup_activation_refusal() -> str:
    """Unified early-startup refusal (conflicts + RC isolation). Empty when clear."""
    frozen = bool(getattr(sys, "frozen", False))
    try:
        conflict = _conflicting_activation_claims(frozen=frozen)
    except Exception as error:
        return f"activation claim inspection failed: {error}"
    if conflict:
        return conflict
    try:
        return production_rc_isolation_error() or ""
    except Exception as error:
        if production_rc_markers_present(frozen=frozen) or network_refused_for_20d3_trial():
            return f"production RC activation inspection failed: {error}"
        return ""

def production_connected_rc_active() -> bool:
    """ADR-025 production-connected RC (account allowed) — not network-refused trial."""
    if network_refused_for_20d3_trial():
        return False
    try:
        import config

        identity = config.environment_identity()
        return bool(getattr(identity, "rc_smoke", False))
    except Exception:
        return False


def screen_lock_activation_allowed() -> bool:
    """Actual ScreenGuard lock / emergency enrollment for locking.

    Forbidden for local-candidate, isolated 20d2, network-refused 20d3, and
    production-connected RC smoke. Ordinary installed production may lock.
    """
    if trial_guest_boundary_active():
        return False
    if production_connected_rc_active():
        return False
    return True


def production_adaptive_enabled() -> bool:
    """Unlocked Adaptive authorized for genuine production or production RC."""
    if not PRODUCTION_ADAPTIVE_PRODUCT_ENABLED:
        return False
    mode = resolve_learning_runtime_mode()
    return mode in (
        LearningRuntimeMode.PRODUCTION,
        LearningRuntimeMode.PRODUCTION_RC,
    )


def production_capable_adaptive_enabled() -> bool:
    """Synthetic readiness Adaptive (20d2) — not live production AppData."""
    mode = resolve_learning_runtime_mode()
    return mode in (
        LearningRuntimeMode.PRODUCTION_READY,
        LearningRuntimeMode.ISOLATED_RC,
    )


def locked_adaptive_readiness_enabled() -> bool:
    """Locked adaptive only under readiness fixtures + flag — never production default."""
    if not _env_flag(ENV_LOCKED_ADAPTIVE_READY):
        return False
    return production_capable_adaptive_enabled()


def trial_guest_boundary_active() -> bool:
    try:
        from local_candidate import is_local_candidate

        if is_local_candidate():
            return True
    except Exception:
        pass
    if is_isolated_rc():
        return True
    return network_refused_for_20d3_trial()


def refuse_isolated_rc_network_access(action: str = "network") -> None:
    if not is_isolated_rc():
        return
    raise RuntimeError(
        f"Isolated 20d2 RC refuses {action}: synthetic trial only "
        "(no production credentials, Cloud Sync, or live AI)."
    )


def refuse_20d3_network_access(action: str = "network") -> None:
    """Phase 20.3A network-refused RC trial — not a successful live smoke."""
    if not network_refused_for_20d3_trial():
        return
    raise RuntimeError(
        f"20d3 network-refused RC trial refuses {action}: "
        "not a live production-connected smoke."
    )


def refuse_trial_network_access(action: str = "network") -> None:
    try:
        from local_candidate import refuse_candidate_network_access

        refuse_candidate_network_access(action=action)
    except RuntimeError:
        raise
    refuse_isolated_rc_network_access(action=action)
    refuse_20d3_network_access(action=action)


def remaining_production_activation_requirements() -> tuple[str, ...]:
    return (
        "Owner-authorized live production-connected RC smoke (without LG_20D3_NETWORK_REFUSED).",
        "Real-data upgrade authorization with backup/rollback on Owner-controlled machines.",
        "Final Owner acceptance and public release brief (installed EXE / Startup).",
        "Optional later: adaptive locked-study replacement; C-APP-AI-001 contract extension.",
    )
