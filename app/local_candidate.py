"""Phase 20.1 isolated local product candidate activation.

Fail-closed exception to the frozen-runtime Adaptive Study lock.

Markers alone are **claims**, not privileges:

- EXE basename starts with ``langstudyguard-local-candidate``
- CLI flag ``--local-candidate``
- Environment ``LG_LOCAL_CANDIDATE=1``

Privileges require **all** of:

1. An explicit candidate claim (marker)
2. Independently verified build identity: frozen builds must embed
   ``channel=development`` in ``build_manifest.json``
3. Valid isolated ``LG_DATA_DIR`` under path segment ``20d1-candidate``
4. Production / RC / recovery refusal checks

A production or mismatched frozen build must not gain candidate privileges
through filename, CLI, or environment markers. Missing or invalid isolation
fails closed before settings, credentials, or learning stores open.
"""

from __future__ import annotations

import os
import sys
from typing import Optional

CANDIDATE_EXE_PREFIX = "langstudyguard-local-candidate"
MARKER_ENV = "LG_LOCAL_CANDIDATE"
CLI_FLAG = "--local-candidate"
AUTHORIZED_ROOT_SEGMENT = "20d1-candidate"
REQUIRED_FROZEN_CHANNEL = "development"


def _env_flag(name: str) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    return raw in ("1", "true", "yes", "y", "on")


def candidate_markers_present(*, frozen: Optional[bool] = None) -> bool:
    """True when the process *claims* to be a local candidate (not yet authorized)."""
    if CLI_FLAG in sys.argv:
        return True
    if _env_flag(MARKER_ENV):
        return True
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if not frozen:
        return False
    name = os.path.basename(sys.executable).lower()
    return name.startswith(CANDIDATE_EXE_PREFIX)


def _path_has_authorized_segment(path: str) -> bool:
    parts = os.path.normpath(path).replace("/", os.sep).split(os.sep)
    needle = AUTHORIZED_ROOT_SEGMENT.lower()
    return any(part.lower() == needle for part in parts if part)


def validate_candidate_data_root(path: str = None) -> tuple[bool, str]:
    """Return (ok, detail). Detail is the resolved path on success, else reason."""
    explicit = (os.environ.get("LG_DATA_DIR") or "").strip()
    root = str(path if path is not None else explicit).strip()
    if not root:
        return False, (
            "Local candidate requires LG_DATA_DIR under an isolated "
            f"{AUTHORIZED_ROOT_SEGMENT} directory."
        )
    if not explicit and path is None:
        return False, (
            "Local candidate requires LG_DATA_DIR under an isolated "
            f"{AUTHORIZED_ROOT_SEGMENT} directory."
        )
    resolved = os.path.abspath(root)
    if not _path_has_authorized_segment(resolved):
        return False, (
            f"Local candidate data root must include path segment "
            f"{AUTHORIZED_ROOT_SEGMENT!r}: {resolved}"
        )
    try:
        from practice_store import refuse_practice_data_root

        problem = refuse_practice_data_root(resolved)
        if problem:
            return False, problem
    except Exception as error:
        return False, str(error)
    # Do not call assert_data_root_allowed here — it resolves identity and would
    # recurse when authorization runs inside resolve_identity(). data_dir() still
    # enforces identity-aware root checks after identity is cached.
    return True, resolved


def _verified_frozen_development_channel() -> tuple[bool, str]:
    """Independently load the embedded build manifest; require development."""
    try:
        from app_environment import ENV_DEVELOPMENT, load_build_manifest

        manifest = load_build_manifest()
    except Exception as error:
        return False, f"local candidate refused: cannot read build manifest ({error})"
    if manifest is None:
        return False, "local candidate refused: missing build manifest"
    channel = str(getattr(manifest, "channel", "") or "").strip().lower()
    if channel != ENV_DEVELOPMENT:
        shown = channel if channel else "missing"
        return False, (
            "local candidate refused: frozen build channel must be "
            f"{REQUIRED_FROZEN_CHANNEL!r} (got {shown!r})"
        )
    return True, channel


def authorize_local_candidate(*, frozen: Optional[bool] = None) -> tuple[bool, str]:
    """Full privilege gate. Markers alone never authorize a mismatched build."""
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if not candidate_markers_present(frozen=frozen):
        return False, "local candidate markers absent"
    if frozen:
        ok_channel, channel_detail = _verified_frozen_development_channel()
        if not ok_channel:
            return False, channel_detail
    ok_root, root_detail = validate_candidate_data_root()
    if not ok_root:
        return False, root_detail
    return True, root_detail


def is_local_candidate(*, frozen: Optional[bool] = None) -> bool:
    """True only for a fully authorized local candidate (not marker-only)."""
    ok, _detail = authorize_local_candidate(frozen=frozen)
    return ok


def candidate_isolation_error() -> str:
    """Non-empty when candidate markers are claimed but authorization fails."""
    if not candidate_markers_present():
        return ""
    ok, detail = authorize_local_candidate()
    if ok:
        return ""
    return detail


def adaptive_study_authorized_for_frozen() -> bool:
    """Frozen Adaptive Study only for a fully authorized local candidate."""
    if not _env_flag("LG_ADAPTIVE_STUDY"):
        return False
    ok, _detail = authorize_local_candidate(frozen=True)
    return ok


def guest_boundary_active() -> bool:
    """True when the local-candidate or isolated-RC guest/service boundary applies."""
    if is_local_candidate():
        return True
    try:
        from learning_runtime import is_isolated_rc

        return is_isolated_rc()
    except Exception:
        return False


def refuse_candidate_network_access(action: str = "network") -> None:
    """Runtime guest boundary: no account auth, Cloud Sync, or live AI."""
    if is_local_candidate():
        raise RuntimeError(
            f"Local candidate refuses {action}: guest synthetic trial only "
            "(no account authentication, Cloud Sync, or live AI)."
        )
    try:
        from learning_runtime import refuse_isolated_rc_network_access

        refuse_isolated_rc_network_access(action=action)
    except RuntimeError:
        raise


def sentence_simulated_ai_enabled() -> bool:
    """Simulated grading only in an authorized synthetic test context.

    Never on a production build channel or ordinary production learner path.
    """
    if not _env_flag("LG_SENTENCE_SIMULATED_AI"):
        return False
    try:
        from app_environment import ENV_PRODUCTION, get_identity

        identity = get_identity()
        if identity.is_production or identity.build_channel == ENV_PRODUCTION:
            return False
        if getattr(identity, "rc_smoke", False):
            return False
    except Exception:
        return False
    # Authorized local candidate with explicit synthetic flag.
    if is_local_candidate():
        return True
    # Non-frozen isolated lab/test only (never frozen production/staging EXE).
    if bool(getattr(sys, "frozen", False)):
        return False
    explicit = (os.environ.get("LG_DATA_DIR") or "").strip()
    if not explicit:
        return False
    try:
        from practice_store import refuse_practice_data_root

        if refuse_practice_data_root(explicit):
            return False
    except Exception:
        return False
    return True


def production_ai_integration_requirements() -> tuple[str, ...]:
    """What a future release still needs before genuine AI grading ships."""
    return (
        "An Architect-approved release that wires the deployed C-APP-AI-001 grade API.",
        "No FakeSentenceGradeProvider on the ordinary learner path.",
        "Honest unavailable / ungraded behaviour when the AI host is offline.",
        "No private AI repository changes from this candidate brief.",
        "No live AI calls from the local candidate or from Phase 20.1 source.",
    )
