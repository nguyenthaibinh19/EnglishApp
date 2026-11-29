"""Phase 20.2 learning runtime modes — fail-closed, mutually exclusive.

Modes are separate authorization surfaces. Local-candidate markers never
authorize production. Production-capable readiness never opens real
production AppData in this phase; synthetic / isolated RC fixtures only.

Conflicting markers → UNSUPPORTED (no fallback to another activation route).
"""

from __future__ import annotations

import os
import sys
from enum import Enum
from typing import Optional

import config


class LearningRuntimeMode(str, Enum):
    DEVELOPMENT_PREVIEW = "development_preview"
    LOCAL_CANDIDATE = "local_candidate"
    PRODUCTION_RC = "production_rc"  # production-connected RC smoke (ADR-025)
    ISOLATED_RC = "isolated_rc"  # network-disabled 20d2 readiness RC
    PRODUCTION_READY = "production_ready"  # capability prep; not live AppData
    LEGACY_LOCKED = "legacy_locked"
    UNSUPPORTED = "unsupported"


AUTHORIZED_READINESS_SEGMENT = "20d2-readiness"
ISOLATED_RC_EXE_PREFIX = "langstudyguard-20d2-rc"
ENV_PRODUCTION_ADAPTIVE = "LG_PRODUCTION_ADAPTIVE_READY"
ENV_LOCKED_ADAPTIVE_READY = "LG_LOCKED_ADAPTIVE_READY"
ENV_ISOLATED_RC = "LG_20D2_ISOLATED_RC"


def _env_flag(name: str) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    return raw in ("1", "true", "yes", "y", "on")


def _path_has_segment(path: str, segment: str) -> bool:
    parts = os.path.normpath(path).replace("/", os.sep).split(os.sep)
    needle = segment.lower()
    return any(part.lower() == needle for part in parts if part)


def isolated_rc_markers_present(*, frozen: Optional[bool] = None) -> bool:
    if _env_flag(ENV_ISOLATED_RC):
        return True
    if "--20d2-isolated-rc" in sys.argv:
        return True
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if not frozen:
        return False
    name = os.path.basename(sys.executable).lower()
    return name.startswith(ISOLATED_RC_EXE_PREFIX)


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


def _conflicting_activation_claims(*, frozen: bool) -> Optional[str]:
    """Reject mutually exclusive activation claims. No silent preference."""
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
    if _env_flag("LG_ADAPTIVE_STUDY") and not frozen:
        # Development preview opt-in may coexist with production_adaptive under
        # readiness roots; only conflict when also claiming candidate/isolated RC.
        pass
    try:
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
    # production_adaptive + isolated_rc is allowed (same readiness family).
    if "production_adaptive" in hit and "isolated_rc" in hit:
        hit = [c for c in hit if c != "production_adaptive"]
    if len(set(hit)) > 1:
        return f"conflicting runtime activation markers: {sorted(set(hit))}"
    return None


def resolve_learning_runtime_mode(*, frozen: Optional[bool] = None) -> LearningRuntimeMode:
    """Classify the current process. Fail closed to UNSUPPORTED on conflict."""
    frozen = config.is_frozen() if frozen is None else bool(frozen)

    conflict = _conflicting_activation_claims(frozen=frozen)
    if conflict:
        return LearningRuntimeMode.UNSUPPORTED

    # 1) Authorized local candidate (markers + channel + 20d1-candidate root).
    try:
        from local_candidate import authorize_local_candidate, candidate_markers_present

        if candidate_markers_present(frozen=frozen):
            ok, _detail = authorize_local_candidate(frozen=frozen)
            if ok:
                return LearningRuntimeMode.LOCAL_CANDIDATE
            # Claimed but unauthorized → fail closed (no fallback).
            return LearningRuntimeMode.UNSUPPORTED
    except Exception:
        pass

    # 2) Production-connected RC smoke (ADR-025) — distinct from isolated RC.
    try:
        identity = config.environment_identity()
        if getattr(identity, "rc_smoke", False):
            return LearningRuntimeMode.PRODUCTION_RC
    except Exception:
        pass

    # 3) Isolated network-disabled readiness RC (20d2).
    if isolated_rc_markers_present(frozen=frozen):
        ok, _detail = synthetic_readiness_root_ok()
        if ok:
            return LearningRuntimeMode.ISOLATED_RC
        return LearningRuntimeMode.UNSUPPORTED

    # 4) Production-capable readiness fixtures (source or flagged process).
    if _env_flag(ENV_PRODUCTION_ADAPTIVE):
        ok, _detail = synthetic_readiness_root_ok()
        if ok:
            return LearningRuntimeMode.PRODUCTION_READY
        return LearningRuntimeMode.UNSUPPORTED

    # 5) Development preview (source only).
    if not frozen and _env_flag("LG_ADAPTIVE_STUDY"):
        try:
            from adaptive_study import adaptive_data_root_allowed

            ok, _ = adaptive_data_root_allowed()
            if ok:
                return LearningRuntimeMode.DEVELOPMENT_PREVIEW
        except Exception:
            pass
        return LearningRuntimeMode.UNSUPPORTED

    # 6) Genuine production frozen EXE → legacy locked study default.
    try:
        identity = config.environment_identity()
        if frozen and identity.is_production:
            return LearningRuntimeMode.LEGACY_LOCKED
    except Exception:
        pass

    return LearningRuntimeMode.UNSUPPORTED


def production_capable_adaptive_enabled() -> bool:
    """True for synthetic PRODUCTION_READY / ISOLATED_RC fixtures — not live AppData."""
    mode = resolve_learning_runtime_mode()
    return mode in (
        LearningRuntimeMode.PRODUCTION_READY,
        LearningRuntimeMode.ISOLATED_RC,
    )


def locked_adaptive_readiness_enabled() -> bool:
    """Locked adaptive may be exercised only under readiness fixtures + flag."""
    if not _env_flag(ENV_LOCKED_ADAPTIVE_READY):
        return False
    return production_capable_adaptive_enabled()


def refuse_isolated_rc_network_access(action: str = "network") -> None:
    """Isolated 20d2 RC refuses production network (account / sync / live AI)."""
    if resolve_learning_runtime_mode() != LearningRuntimeMode.ISOLATED_RC:
        return
    raise RuntimeError(
        f"Isolated 20d2 RC refuses {action}: synthetic trial only "
        "(no production credentials, Cloud Sync, or live AI)."
    )


def remaining_production_activation_requirements() -> tuple[str, ...]:
    return (
        "Architect + Owner acceptance to replace legacy locked VocabQuizApp on production Study.",
        "Authorized production AppData write policy for PracticeRecord and SentenceSkillRecord.",
        "Genuine live C-APP-AI-001 grade activation (contract extension decision for structured feedback).",
        "Production-connected RC smoke with Owner-controlled credentials (distinct from isolated 20d2 RC).",
        "No Startup / installed EXE replacement without an explicit public-release brief.",
    )
