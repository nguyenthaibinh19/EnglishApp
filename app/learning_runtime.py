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
ISOLATED_RC_EXE_PREFIX = "langstudyguard-20d2-rc"
ENV_PRODUCTION_ADAPTIVE = "LG_PRODUCTION_ADAPTIVE_READY"
ENV_LOCKED_ADAPTIVE_READY = "LG_LOCKED_ADAPTIVE_READY"
ENV_ISOLATED_RC = "LG_20D2_ISOLATED_RC"
ENV_20D3_NETWORK_REFUSED = "LG_20D3_NETWORK_REFUSED"
# Exact Owner-authorized Phase 20.3 RC base (the ``20d3-release`` directory).
# Set by Owner launchers only — never bake a personal workstation path into app code.
ENV_AUTHORIZED_RC_ROOT = "LG_AUTHORIZED_RC_ROOT"
CLI_ISOLATED_RC = "--20d2-isolated-rc"
REQUIRED_FROZEN_CHANNEL = "development"
# Product feature gate for unlocked Adaptive on production / production RC.
PRODUCTION_ADAPTIVE_PRODUCT_ENABLED = True


def _env_flag(name: str) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    return raw in ("1", "true", "yes", "y", "on")


def _path_has_segment(path: str, segment: str) -> bool:
    parts = os.path.normpath(path).replace("/", os.sep).split(os.sep)
    needle = segment.lower()
    return any(part.lower() == needle for part in parts if part)


def _path_equal_or_under(candidate: str, root: str) -> bool:
    left = os.path.normcase(candidate).rstrip("\\/")
    right = os.path.normcase(root).rstrip("\\/")
    if not left or not right:
        return False
    if left == right:
        return True
    return left.startswith(right + os.sep)


def _refuse_symlink_or_reparse_components(path: str) -> Optional[str]:
    """Refuse symlink/junction/reparse components, including ancestors (fail closed)."""
    raw = os.path.expandvars(os.path.expanduser((path or "").strip()))
    if not raw:
        return "empty path"
    try:
        absolute = os.path.abspath(raw)
    except OSError as error:
        return f"path resolution failed: {error}"
    drive, tail = os.path.splitdrive(absolute)
    parts = [part for part in tail.replace("/", os.sep).split(os.sep) if part]
    if drive:
        current = drive + os.sep
    elif absolute.startswith(os.sep):
        current = os.sep
    else:
        current = ""
    try:
        for part in parts:
            current = os.path.join(current, part) if current else part
            if not (os.path.lexists(current)):
                continue
            if os.path.islink(current):
                return f"refused symlink/junction component: {current}"
            if os.name == "nt":
                try:
                    import ctypes

                    attrs = ctypes.windll.kernel32.GetFileAttributesW(str(current))
                    # INVALID_FILE_ATTRIBUTES == -1
                    if attrs != -1 and (attrs & 0x400):  # FILE_ATTRIBUTE_REPARSE_POINT
                        return f"refused reparse-point component: {current}"
                except Exception as error:
                    return f"reparse-point inspection failed: {error}"
    except OSError as error:
        return f"path component inspection failed: {error}"
    return None


def resolve_activation_path(path: str) -> tuple[bool, str]:
    """Normalize/resolve an activation path. Fail closed on resolution errors."""
    raw = str(path or "").strip()
    if not raw:
        return False, "empty path"
    problem = _refuse_symlink_or_reparse_components(raw)
    if problem:
        return False, problem
    try:
        from app_environment import normalize_fs_path

        resolved = normalize_fs_path(raw)
    except Exception as error:
        return False, f"path resolution failed: {error}"
    if not resolved:
        return False, "path resolution failed"
    # Re-check after realpath in case resolution landed on a different tree.
    problem = _refuse_symlink_or_reparse_components(resolved)
    if problem:
        return False, problem
    return True, resolved


def authorized_release_rc_base() -> tuple[bool, str]:
    """Exact Owner-authorized ``20d3-release`` base from ``LG_AUTHORIZED_RC_ROOT``."""
    raw = (os.environ.get(ENV_AUTHORIZED_RC_ROOT) or "").strip()
    if not raw:
        return False, (
            "Production RC requires LG_AUTHORIZED_RC_ROOT set to the exact "
            f"Owner-authorized {AUTHORIZED_RELEASE_SEGMENT} directory "
            "(launcher-supplied; not a path-segment guess)."
        )
    ok, resolved = resolve_activation_path(raw)
    if not ok:
        return False, f"LG_AUTHORIZED_RC_ROOT invalid: {resolved}"
    base_name = os.path.basename(resolved.rstrip("\\/"))
    if os.path.normcase(base_name) != os.path.normcase(AUTHORIZED_RELEASE_SEGMENT):
        return False, (
            f"LG_AUTHORIZED_RC_ROOT basename must be {AUTHORIZED_RELEASE_SEGMENT!r} "
            f"(got {base_name!r}): {resolved}"
        )
    return True, resolved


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
    """Authorize Phase 20.3 RC data under the exact Owner-authorized RC base.

    ``LG_AUTHORIZED_RC_ROOT`` must resolve to the exact ``20d3-release`` directory
    supplied by the Owner launcher. ``LG_DATA_DIR`` must resolve to that base or a
    descendant (typically ``data`` or ``data-connected``). A directory merely
    *named* ``20d3-release`` under an unauthorized parent is refused.
    """
    explicit = (os.environ.get("LG_DATA_DIR") or "").strip()
    root = str(path if path is not None else explicit).strip()
    if not root:
        return False, (
            "Production RC requires LG_DATA_DIR under the exact Owner-authorized "
            f"{AUTHORIZED_RELEASE_SEGMENT} root."
        )
    if path is None and not explicit:
        return False, (
            "Production RC requires LG_DATA_DIR under the exact Owner-authorized "
            f"{AUTHORIZED_RELEASE_SEGMENT} root."
        )
    ok_base, base = authorized_release_rc_base()
    if not ok_base:
        return False, base
    ok_path, resolved = resolve_activation_path(root)
    if not ok_path:
        return False, resolved
    if not _path_equal_or_under(resolved, base):
        return False, (
            "Production RC data root must resolve under LG_AUTHORIZED_RC_ROOT "
            f"{base!r} (got {resolved!r}). Same-name {AUTHORIZED_RELEASE_SEGMENT!r} "
            "directories under other parents are refused."
        )
    # Defense in depth: still require the release segment on the authorized path.
    if not _path_has_segment(resolved, AUTHORIZED_RELEASE_SEGMENT):
        return False, (
            f"Production RC data root must include path segment "
            f"{AUTHORIZED_RELEASE_SEGMENT!r}: {resolved}"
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
    ok_expected, expected = resolve_activation_path(expected_raw)
    if not ok_expected:
        return False, f"production AppData resolution failed: {expected}"
    explicit = (os.environ.get("LG_DATA_DIR") or "").strip()
    root = str(path if path is not None else (explicit or expected_raw)).strip()
    ok_path, resolved = resolve_activation_path(root)
    if not ok_path:
        return False, resolved
    if os.path.normcase(resolved.rstrip("\\/")) != os.path.normcase(expected.rstrip("\\/")):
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
    try:
        import config

        identity = config.environment_identity()
        if getattr(identity, "rc_smoke", False):
            claims.append("production_rc_smoke")
    except Exception:
        pass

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

    try:
        identity = config.environment_identity()
    except Exception:
        identity = None
    if identity is not None and getattr(identity, "rc_smoke", False):
        ok_rc, _rc_detail = validate_release_rc_data_root()
        if ok_rc:
            return LearningRuntimeMode.PRODUCTION_RC
        return LearningRuntimeMode.UNSUPPORTED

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
    """
    import config

    if frozen is None:
        frozen = config.is_frozen()
    if not frozen:
        return False, "genuine production requires a frozen build"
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
    """Non-empty when rc_smoke is claimed but the exact RC root is unauthorized."""
    try:
        import config

        identity = config.environment_identity()
        if not getattr(identity, "rc_smoke", False):
            return ""
    except Exception:
        return ""
    ok, detail = validate_release_rc_data_root()
    if ok:
        return ""
    return detail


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
