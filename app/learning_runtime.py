"""Phase 20.2 learning runtime modes — fail-closed, mutually explicit.

Modes are separate authorization surfaces. Local-candidate markers never
authorize production. Production-capable readiness never opens real
production AppData in this phase; synthetic fixtures only.
"""

from __future__ import annotations

import os
from enum import Enum
from typing import Optional

import config


class LearningRuntimeMode(str, Enum):
    DEVELOPMENT_PREVIEW = "development_preview"
    LOCAL_CANDIDATE = "local_candidate"
    PRODUCTION_RC = "production_rc"
    PRODUCTION_READY = "production_ready"  # capability prep; not live activation
    LEGACY_LOCKED = "legacy_locked"
    UNSUPPORTED = "unsupported"


AUTHORIZED_READINESS_SEGMENT = "20d2-readiness"
ENV_PRODUCTION_ADAPTIVE = "LG_PRODUCTION_ADAPTIVE_READY"
ENV_LOCKED_ADAPTIVE_READY = "LG_LOCKED_ADAPTIVE_READY"


def _env_flag(name: str) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    return raw in ("1", "true", "yes", "y", "on")


def _path_has_segment(path: str, segment: str) -> bool:
    parts = os.path.normpath(path).replace("/", os.sep).split(os.sep)
    needle = segment.lower()
    return any(part.lower() == needle for part in parts if part)


def synthetic_readiness_root_ok(path: str = None) -> tuple[bool, str]:
    """Accept only isolated readiness fixtures (never production AppData)."""
    explicit = (os.environ.get("LG_DATA_DIR") or "").strip()
    root = str(path if path is not None else explicit).strip()
    if not root or not explicit:
        return False, "Production-ready adaptive needs LG_DATA_DIR under 20d2-readiness."
    resolved = os.path.abspath(root)
    if not _path_has_segment(resolved, AUTHORIZED_READINESS_SEGMENT):
        return False, (
            f"Production-ready adaptive data root must include "
            f"{AUTHORIZED_READINESS_SEGMENT!r}: {resolved}"
        )
    try:
        from practice_store import refuse_practice_data_root

        problem = refuse_practice_data_root(resolved)
        if problem:
            return False, problem
    except Exception as error:
        return False, str(error)
    try:
        active = os.path.abspath(config.data_dir())
    except Exception as error:
        return False, str(error)
    if os.path.normcase(active) != os.path.normcase(resolved):
        return False, "LG_DATA_DIR must match the active data directory."
    return True, resolved


def resolve_learning_runtime_mode(*, frozen: Optional[bool] = None) -> LearningRuntimeMode:
    """Classify the current process. Fail closed to UNSUPPORTED on conflict."""
    frozen = config.is_frozen() if frozen is None else bool(frozen)
    try:
        from local_candidate import is_local_candidate

        if is_local_candidate(frozen=frozen):
            return LearningRuntimeMode.LOCAL_CANDIDATE
    except Exception:
        pass

    identity = config.environment_identity()
    if getattr(identity, "rc_smoke", False):
        return LearningRuntimeMode.PRODUCTION_RC

    # Production-capable readiness: explicit flag + synthetic 20d2 root only.
    if _env_flag(ENV_PRODUCTION_ADAPTIVE):
        ok, _detail = synthetic_readiness_root_ok()
        if ok:
            return LearningRuntimeMode.PRODUCTION_READY
        return LearningRuntimeMode.UNSUPPORTED

    if not frozen and _env_flag("LG_ADAPTIVE_STUDY"):
        # Existing Phase 19 development preview (isolated LG_DATA_DIR).
        try:
            from adaptive_study import adaptive_data_root_allowed

            ok, _ = adaptive_data_root_allowed()
            if ok:
                return LearningRuntimeMode.DEVELOPMENT_PREVIEW
        except Exception:
            pass
        return LearningRuntimeMode.UNSUPPORTED

    if frozen and identity.is_production:
        return LearningRuntimeMode.LEGACY_LOCKED

    return LearningRuntimeMode.UNSUPPORTED


def production_capable_adaptive_enabled() -> bool:
    """True for synthetic PRODUCTION_READY fixtures only — not live AppData."""
    return resolve_learning_runtime_mode() == LearningRuntimeMode.PRODUCTION_READY


def locked_adaptive_readiness_enabled() -> bool:
    """Locked adaptive may be exercised only under readiness fixtures + flag."""
    if not _env_flag(ENV_LOCKED_ADAPTIVE_READY):
        return False
    return production_capable_adaptive_enabled()


def remaining_production_activation_requirements() -> tuple[str, ...]:
    return (
        "Architect + Owner acceptance to replace legacy locked VocabQuizApp on production Study.",
        "Authorized production AppData write policy for PracticeRecord and SentenceSkillRecord.",
        "Genuine C-APP-AI-001 grade integration without FakeSentenceGradeProvider defaults.",
        "Upgrade/rollback validation on a controlled RC build (not this readiness branch alone).",
        "No Startup / installed EXE replacement without an explicit release brief.",
    )
