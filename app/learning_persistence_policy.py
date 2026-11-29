"""Phase 20.2 production-capable local persistence policies.

PracticeRecord and SentenceSkillRecord remain separate device-local files.
Wired into actual open/read/write paths via ``assert_learning_persistence_allowed``.
Does not open real learner databases or add Cloud Sync payloads.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

import config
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
    language_code: str = ""
    user_id: int = 0
    signed_in: bool = False
    environment: str = ""


def _active_environment_label() -> str:
    try:
        identity = config.environment_identity()
        return str(getattr(identity, "runtime_environment", "") or "")
    except Exception:
        return ""


def evaluate_practice_persistence(
    data_root: str = None,
    *,
    language_code: str = "",
    user_id: int = 0,
    signed_in: bool = False,
) -> PersistenceDecision:
    """Whether Practice/Sentence skill stores may open under this runtime."""
    mode = resolve_learning_runtime_mode()
    explicit = (os.environ.get("LG_DATA_DIR") or "").strip()
    root = str(data_root or explicit or "").strip()
    env_label = _active_environment_label()
    code = str(language_code or "").strip().lower()
    uid = int(user_id or 0)
    signed = bool(signed_in)

    if not root:
        return PersistenceDecision(
            False,
            mode.value,
            "",
            "practice persistence needs an explicit data root",
            language_code=code,
            user_id=uid,
            signed_in=signed,
            environment=env_label,
        )
    problem = refuse_practice_data_root(root)
    if problem:
        return PersistenceDecision(
            False,
            mode.value,
            root,
            problem,
            language_code=code,
            user_id=uid,
            signed_in=signed,
            environment=env_label,
        )

    if signed and uid <= 0:
        return PersistenceDecision(
            False,
            mode.value,
            root,
            "signed-in practice persistence needs a positive account id",
            language_code=code,
            user_id=uid,
            signed_in=signed,
            environment=env_label,
        )
    if (not signed) and uid != 0:
        return PersistenceDecision(
            False,
            mode.value,
            root,
            "guest practice persistence must not carry an account id",
            language_code=code,
            user_id=uid,
            signed_in=signed,
            environment=env_label,
        )

    allowed_modes = {
        LearningRuntimeMode.LOCAL_CANDIDATE: "authorized local candidate isolation",
        LearningRuntimeMode.DEVELOPMENT_PREVIEW: "development preview isolation",
        LearningRuntimeMode.ISOLATED_RC: "isolated 20d2 RC fixtures (network disabled)",
        LearningRuntimeMode.PRODUCTION_READY: "production-capable readiness fixtures (synthetic only)",
    }
    if mode in allowed_modes:
        if mode in (
            LearningRuntimeMode.PRODUCTION_READY,
            LearningRuntimeMode.ISOLATED_RC,
        ):
            ok, detail = synthetic_readiness_root_ok(root)
            if not ok:
                return PersistenceDecision(
                    False,
                    mode.value,
                    root,
                    detail,
                    language_code=code,
                    user_id=uid,
                    signed_in=signed,
                    environment=env_label,
                )
            root = detail
        return PersistenceDecision(
            True,
            mode.value,
            root,
            allowed_modes[mode],
            language_code=code,
            user_id=uid,
            signed_in=signed,
            environment=env_label,
        )

    return PersistenceDecision(
        False,
        mode.value,
        root,
        "practice persistence not authorized for this runtime mode "
        "(no live production AppData activation in Phase 20.2)",
        language_code=code,
        user_id=uid,
        signed_in=signed,
        environment=env_label,
    )


def assert_learning_persistence_allowed(
    data_root: str,
    *,
    language_code: str = "",
    user_id: int = 0,
    signed_in: bool = False,
) -> PersistenceDecision:
    """Raise PracticeStoreError-compatible RuntimeError when persistence is refused."""
    decision = evaluate_practice_persistence(
        data_root,
        language_code=language_code,
        user_id=user_id,
        signed_in=signed_in,
    )
    if not decision.allowed:
        raise RuntimeError(decision.reason)
    return decision


def cloud_sync_supported_for_new_records() -> bool:
    """Phase 20.2 does not introduce Cloud Sync for practice/sentence skill rows."""
    return False
