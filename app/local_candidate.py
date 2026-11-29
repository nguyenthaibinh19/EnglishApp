"""Phase 20.1 isolated local product candidate activation.

Narrow, fail-closed exception to the frozen-runtime Adaptive Study lock.
Identity markers (any one, before settings load):

- EXE basename starts with ``langstudyguard-local-candidate``
- CLI flag ``--local-candidate``
- Environment ``LG_LOCAL_CANDIDATE=1``

Authorized data root must:

- Be supplied via ``LG_DATA_DIR``
- Contain the path segment ``20d1-candidate``
- Pass production / RC / recovery refusal checks

Missing or invalid isolation refuses Adaptive Study and refuses to open
writable settings under a production path. Ordinary ``langstudyguard.exe``
without these markers is unchanged.
"""

from __future__ import annotations

import os
import sys
from typing import Optional

CANDIDATE_EXE_PREFIX = "langstudyguard-local-candidate"
MARKER_ENV = "LG_LOCAL_CANDIDATE"
CLI_FLAG = "--local-candidate"
AUTHORIZED_ROOT_SEGMENT = "20d1-candidate"


def _env_flag(name: str) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    return raw in ("1", "true", "yes", "y", "on")


def is_local_candidate(*, frozen: Optional[bool] = None) -> bool:
    """True when this process is an explicit local-candidate run."""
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
    try:
        from app_environment import assert_data_root_allowed

        assert_data_root_allowed(resolved)
    except Exception as error:
        return False, str(error)
    return True, resolved


def candidate_isolation_error() -> str:
    """Non-empty when candidate markers are present but isolation is invalid."""
    if not is_local_candidate():
        return ""
    ok, detail = validate_candidate_data_root()
    if ok:
        return ""
    return detail


def adaptive_study_authorized_for_frozen() -> bool:
    """Frozen Adaptive Study only when this is a valid local candidate."""
    if not is_local_candidate(frozen=True):
        return False
    if not _env_flag("LG_ADAPTIVE_STUDY"):
        return False
    ok, _detail = validate_candidate_data_root()
    return ok


def sentence_simulated_ai_enabled() -> bool:
    """Explicit synthetic test mode only — never the ordinary candidate path."""
    return _env_flag("LG_SENTENCE_SIMULATED_AI")


def production_ai_integration_requirements() -> tuple[str, ...]:
    """What a future release still needs before genuine AI grading ships."""
    return (
        "An Architect-approved release that wires the deployed C-APP-AI-001 grade API.",
        "No FakeSentenceGradeProvider on the ordinary learner path.",
        "Honest unavailable / ungraded behaviour when the AI host is offline.",
        "No private AI repository changes from this candidate brief.",
        "No live AI calls from the local candidate or from Phase 20.1 source.",
    )
