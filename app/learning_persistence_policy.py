"""Phase 20.2 production-capable local persistence policies.

PracticeRecord and SentenceSkillRecord remain separate device-local files.
This module replaces preview-only assumptions with explicit environment gates
without opening real learner databases or adding Cloud Sync payloads.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

from learning_runtime import (
    LearningRuntimeMode,
    resolve_learning_runtime_mode,
    synthetic_readiness_root_ok,
)
from practice_store import refuse_practice_data_root


@dataclass(frozen=True)
class PersistenceDecision:
    allowed: bool
    mode: str
    data_root: str
    reason: str


def evaluate_practice_persistence(data_root: str = None) -> PersistenceDecision:
    """Whether Practice/Sentence skill stores may open under this runtime."""
    mode = resolve_learning_runtime_mode()
    explicit = (os.environ.get("LG_DATA_DIR") or "").strip()
    root = str(data_root or explicit or "").strip()
    if not root:
        return PersistenceDecision(
            False, mode.value, "", "practice persistence needs an explicit data root"
        )
    problem = refuse_practice_data_root(root)
    if problem:
        return PersistenceDecision(False, mode.value, root, problem)

    if mode == LearningRuntimeMode.LOCAL_CANDIDATE:
        return PersistenceDecision(
            True, mode.value, root, "authorized local candidate isolation"
        )
    if mode == LearningRuntimeMode.DEVELOPMENT_PREVIEW:
        return PersistenceDecision(
            True, mode.value, root, "development preview isolation"
        )
    if mode == LearningRuntimeMode.PRODUCTION_READY:
        ok, detail = synthetic_readiness_root_ok(root)
        if not ok:
            return PersistenceDecision(False, mode.value, root, detail)
        return PersistenceDecision(
            True,
            mode.value,
            detail,
            "production-capable readiness fixtures (synthetic only)",
        )

    return PersistenceDecision(
        False,
        mode.value,
        root,
        "practice persistence not authorized for this runtime mode "
        "(no live production AppData activation in Phase 20.2)",
    )


def cloud_sync_supported_for_new_records() -> bool:
    """Phase 20.2 does not introduce Cloud Sync for practice/sentence skill rows."""
    return False
