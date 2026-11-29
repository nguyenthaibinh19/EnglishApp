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
from languages import is_supported_language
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

    def _decision(allowed: bool, reason: str, resolved_root: str = "") -> PersistenceDecision:
        return PersistenceDecision(
            allowed,
            mode.value,
            resolved_root or root,
            reason,
            language_code=code,
            user_id=uid,
            signed_in=signed,
            environment=env_label,
        )

    if not root:
        return _decision(False, "practice persistence needs an explicit data root")
    problem = refuse_practice_data_root(root)
    if problem:
        return _decision(False, problem)

    if signed and uid <= 0:
        return _decision(False, "signed-in practice persistence needs a positive account id")
    if (not signed) and uid != 0:
        return _decision(False, "guest practice persistence must not carry an account id")
    if code and not is_supported_language(code):
        return _decision(False, f"unsupported study language for practice persistence: {code!r}")

    # Reject stale account / language / data-root bindings against live config.
    try:
        active_root = os.path.abspath(config.data_dir())
        if os.path.normcase(os.path.abspath(root)) != os.path.normcase(active_root):
            return _decision(False, "captured data root does not match the active LG_DATA_DIR")
        settings_uid = int(config.account_user_id() or 0)
        live_signed = bool(config.account_token()) and settings_uid > 0
        if signed and live_signed and settings_uid != uid:
            return _decision(False, "captured account id does not match the active session")
        if signed and not live_signed:
            # Synthetic account fixture seam (no live token): settings user id must match.
            readiness = mode in (
                LearningRuntimeMode.PRODUCTION_READY,
                LearningRuntimeMode.ISOLATED_RC,
                LearningRuntimeMode.DEVELOPMENT_PREVIEW,
                LearningRuntimeMode.LOCAL_CANDIDATE,
            )
            if not readiness or settings_uid != uid or uid <= 0:
                return _decision(False, "captured account binding is stale for this process")
        if (not signed) and live_signed:
            return _decision(False, "captured account binding is stale for this process")
        if code:
            live_code = str(config.active_code() or "").strip().lower()
            if live_code and live_code != code:
                return _decision(False, "captured language does not match the active study language")
    except Exception as error:
        return _decision(False, f"practice persistence identity check failed: {error}")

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
                return _decision(False, detail)
            root = detail
        return _decision(True, allowed_modes[mode], resolved_root=root)

    return _decision(
        False,
        "practice persistence not authorized for this runtime mode "
        "(no live production AppData activation in Phase 20.2)",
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
