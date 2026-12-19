"""Wire unified Adaptive Vocabulary into the unlocked Home / StudyMaster path.

Runtime activation is controlled by ``learning_runtime.resolve_learning_runtime_mode``.
Locked ScreenGuard sessions stay on ``VocabQuizApp``. Practice records and
exercise history live in device-local ``practice_records.db`` (distinct from
``account_study.db`` and the sync outbox).

Exercise completion vs SRS mastery (F1):
- Each planned word gets one varied active exercise per session
  (multiple choice, missing letters, or independent recall), rotated via
  bounded LRU ordering across feasible active kinds (F3).
- Recognition and assisted submissions may complete a word in the session and
  persist locally to ``practice_records.db``, NEVER emitting an authoritative
  ``IndependentWrite``, ``LearningAttempt``, SRS update, or sync outbox event.
- Only eligible unassisted independent recall on NEW/DUE words in a ``planned``
  session writes authoritative learning evidence.

Write-eligibility boundary (F2):
- ``allow_future_fallback`` defaults to ``False`` for strict due/new callers.
- When ``allow_future_fallback=True`` (used by unlocked ``StudyMaster``),
  FUTURE fallback words fill remaining slots and are strictly practice-only.
- ``free_review`` sessions (opened after today's goal is complete) are strictly
  practice-only even on independent recall and cannot attach a completion bridge.
"""

from __future__ import annotations

import os
import random
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Sequence

import config
from adaptive_vocabulary import (
    SESSION_PURPOSE_FREE_REVIEW,
    SESSION_PURPOSE_PLANNED,
    SESSION_PURPOSES,
    AdaptivePreviewRefused,
    AdaptiveSessionBridge,
    AdaptiveVocabularySession,
)
from practice_store import (
    PracticeStore,
    PracticeStoreError,
    load_exercise_history,
    load_history,
    open_account_store,
    open_guest_store,
    refuse_practice_data_root,
)
from study_data import StudyBundle, is_signed_in, open_study_data
from vocab_identity import entry_id


def _env_flag(name: str) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    return raw in ("1", "true", "yes", "y", "on")


def adaptive_opt_in_enabled() -> bool:
    """Explicit development opt-in. Source alone is not enough."""
    return _env_flag("LG_ADAPTIVE_STUDY")


def adaptive_data_root_allowed(data_root: str = None) -> tuple[bool, str]:
    """Require an explicit isolated LG_DATA_DIR that practice storage accepts."""
    explicit = (os.environ.get("LG_DATA_DIR") or "").strip()
    root = str(data_root if data_root is not None else explicit).strip()
    if not root:
        return False, "Adaptive Study needs LG_DATA_DIR set to an isolated data root."
    if not explicit:
        return False, "Adaptive Study needs LG_DATA_DIR set to an isolated data root."
    try:
        resolved = os.path.abspath(config.data_dir())
    except Exception as error:
        return False, str(error)
    if os.path.normcase(os.path.abspath(root)) != os.path.normcase(resolved):
        # Opt-in root must be the active data directory for this process.
        return False, "Adaptive Study data root must match the active LG_DATA_DIR."
    problem = refuse_practice_data_root(resolved)
    if problem:
        return False, problem
    try:
        from app_environment import assert_data_root_allowed

        assert_data_root_allowed(resolved)
    except Exception as error:
        return False, str(error)
    return True, resolved


def adaptive_integration_enabled() -> bool:
    """True when Adaptive Study is authorized for this runtime mode.

    Fail-closed: after ``resolve_learning_runtime_mode`` classifies the process,
    do not fall back to another activation route on failure.
    Local-candidate markers never authorize production AppData.
    """
    from learning_runtime import (
        LearningRuntimeMode,
        production_adaptive_enabled,
        production_capable_adaptive_enabled,
        resolve_learning_runtime_mode,
    )

    mode = resolve_learning_runtime_mode()
    if mode in (
        LearningRuntimeMode.PRODUCTION,
        LearningRuntimeMode.PRODUCTION_RC,
    ):
        # Unlocked Adaptive for genuine production / production RC (v1.6.0).
        # Locked ScreenGuard still refuses Adaptive via adaptive_unlocked_allowed.
        return production_adaptive_enabled()
    if mode in (
        LearningRuntimeMode.PRODUCTION_READY,
        LearningRuntimeMode.ISOLATED_RC,
    ):
        return production_capable_adaptive_enabled()
    if mode == LearningRuntimeMode.LOCAL_CANDIDATE:
        from local_candidate import adaptive_study_authorized_for_frozen

        if config.is_frozen():
            return adaptive_study_authorized_for_frozen()
        return adaptive_opt_in_enabled() and adaptive_data_root_allowed()[0]
    if mode == LearningRuntimeMode.DEVELOPMENT_PREVIEW:
        return True
    # LEGACY_LOCKED / UNSUPPORTED → no adaptive activation.
    return False


def adaptive_vocab_allowed(guard=None) -> bool:
    """True when Adaptive Vocabulary is the active vocabulary route.

    Authorized whenever ``adaptive_integration_enabled()`` is True, for both
    unlocked sessions and locked ScreenGuard sessions (Owner decision 2026-12-19:
    vocabulary checks use Adaptive Vocabulary while ScreenGuard locking,
    required completion, and emergency exit remain enforced).
    """
    return adaptive_integration_enabled()


def adaptive_unlocked_allowed(guard) -> bool:
    """Unlocked-only adaptive features (e.g. Sentence Practice) under an unlocked guard."""
    if not adaptive_integration_enabled():
        return False
    if guard is None:
        return True
    locks = getattr(guard, "locks_the_user", None)
    locking = callable(locks) and locks()
    if not locking:
        return True
    # Phase 20.2: locked readiness fixtures still opt in explicitly.
    try:
        from learning_runtime import locked_adaptive_readiness_enabled

        return locked_adaptive_readiness_enabled()
    except Exception:
        return False


def adaptive_locked_route_ready(guard) -> bool:
    """True when locked Adaptive may replace legacy quiz in readiness tests."""
    if not adaptive_integration_enabled():
        return False
    try:
        from learning_runtime import locked_adaptive_readiness_enabled

        if not locked_adaptive_readiness_enabled():
            return False
    except Exception:
        return False
    if guard is None:
        return False
    locks = getattr(guard, "locks_the_user", None)
    return bool(callable(locks) and locks())


@dataclass(frozen=True)
class AdaptiveStudyIdentity:
    """Account, language, data root, and session generation captured at open."""

    user_id: int
    language_code: str
    data_root: str
    signed_in: bool
    binding_id: str
    account_generation: int = 0

    def still_current(self, *, account_generation: int = None) -> bool:
        root = os.path.abspath(config.data_dir())
        if os.path.normcase(root) != os.path.normcase(self.data_root):
            return False
        code = str(config.active_code() or "").strip().lower()
        if code != self.language_code:
            return False
        signed = is_signed_in()
        if signed != self.signed_in:
            return False
        if signed and int(config.account_user_id() or 0) != int(self.user_id):
            return False
        if (not signed) and int(self.user_id) != 0:
            return False
        if account_generation is not None and int(account_generation) != int(
            self.account_generation
        ):
            return False
        return True


def capture_identity(
    language_code: str = None,
    *,
    data_root: str = None,
    account_generation: int = 0,
) -> AdaptiveStudyIdentity:
    code = str(language_code or config.active_code() or "").strip().lower()
    if data_root is None:
        raw_root = config.data_dir()
    else:
        raw_root = str(data_root).strip()
    root = os.path.abspath(raw_root) if raw_root else ""
    signed = is_signed_in()
    user_id = int(config.account_user_id() or 0) if signed else 0
    return AdaptiveStudyIdentity(
        user_id=user_id,
        language_code=code,
        data_root=root,
        signed_in=signed,
        binding_id=uuid.uuid4().hex,
        account_generation=int(account_generation or 0),
    )


@dataclass(frozen=True)
class PracticeAvailability:
    """ok = writable store; unavailable = failed open/history; disabled = intentionally off."""

    status: str
    store: Optional[PracticeStore] = None
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ok" and self.store is not None

    @property
    def unavailable(self) -> bool:
        return self.status == "unavailable"


def open_practice_store(identity: AdaptiveStudyIdentity) -> PracticeStore:
    """Open the correct practice file for this account or guest language."""
    if not str(identity.data_root or "").strip():
        raise PracticeStoreError("practice store needs an explicit directory")
    if (not identity.signed_in) and not str(identity.language_code or "").strip():
        raise PracticeStoreError("guest practice store needs a supported study language")
    try:
        from learning_persistence_policy import assert_learning_persistence_allowed

        assert_learning_persistence_allowed(
            identity.data_root,
            language_code=identity.language_code,
            user_id=identity.user_id,
            signed_in=identity.signed_in,
        )
    except RuntimeError as error:
        # Honest storage-unavailable path for callers via PracticeStoreError.
        raise PracticeStoreError(str(error)) from error
    if identity.signed_in:
        if identity.user_id <= 0:
            raise PracticeStoreError("signed-in practice store needs an account id")
        return open_account_store(identity.data_root, identity.user_id)
    return open_guest_store(identity.data_root, identity.language_code)


def open_sentence_skill_store(identity: AdaptiveStudyIdentity, *, readonly: bool = False):
    """Open the separate sentence-skill store for this captured identity."""
    from sentence_skill_store import (
        SentenceSkillStoreError,
        open_account_sentence_skill_store,
        open_guest_sentence_skill_store,
    )

    if not str(identity.data_root or "").strip():
        raise SentenceSkillStoreError("sentence skill store needs an explicit directory")
    try:
        from learning_persistence_policy import assert_learning_persistence_allowed

        assert_learning_persistence_allowed(
            identity.data_root,
            language_code=identity.language_code,
            user_id=identity.user_id,
            signed_in=identity.signed_in,
        )
    except RuntimeError as error:
        raise SentenceSkillStoreError(str(error)) from error
    if identity.signed_in:
        if identity.user_id <= 0:
            raise SentenceSkillStoreError("signed-in sentence skill store needs an account id")
        return open_account_sentence_skill_store(
            identity.data_root, identity.user_id, readonly=readonly
        )
    return open_guest_sentence_skill_store(
        identity.data_root, identity.language_code, readonly=readonly
    )


def open_practice_availability(identity: AdaptiveStudyIdentity) -> PracticeAvailability:
    try:
        store = open_practice_store(identity)
    except PracticeStoreError as error:
        return PracticeAvailability(status="unavailable", detail=str(error or "practice store unavailable"))
    return PracticeAvailability(status="ok", store=store)


@dataclass(frozen=True)
class SelectedEntries:
    """Selection split distinguishing NEW/DUE words from FUTURE fallback words."""

    entries: tuple[dict, ...]
    due_new_ids: frozenset[str] = frozenset()
    future_fallback_ids: frozenset[str] = frozenset()


def select_session_entries(
    store,
    progress,
    limit: int,
    rng: random.Random,
    now: Optional[datetime] = None,
    *,
    allow_future_fallback: bool = False,
) -> SelectedEntries:
    """Select NEW/DUE words first (shuffled, deduped by valid vocab id).

    When ``allow_future_fallback`` is True, fill remaining slots with FUTURE
    words ordered by soonest due date first, tagged in ``future_fallback_ids``
    so callers enforce practice-only handling.
    """
    from scheduler import _stats_for_entry
    from srs import due_priority_key, ensure_utc, is_due, utc_now

    total = store.count() if store is not None else 0
    if total <= 0 or int(limit) <= 0:
        return SelectedEntries(entries=())
    moment = ensure_utc(now or utc_now())
    due_indices = []
    future_indices = []
    for index in range(total):
        entry = store.get(index)
        if entry is None:
            continue
        vid = entry_id(entry)
        if not vid:
            continue
        stats = _stats_for_entry(progress, entry) if progress is not None else None
        if is_due(stats, moment):
            due_indices.append(index)
        elif allow_future_fallback:
            future_indices.append((due_priority_key(stats, moment), index))
    ordered = list(due_indices)
    rng.shuffle(ordered)
    chosen = []
    due_new_ids = set()
    future_fallback_ids = set()
    seen = set()
    for index in ordered:
        if len(chosen) >= int(limit):
            break
        entry = store.get(index)
        if entry is None:
            continue
        vid = entry_id(entry)
        if not vid or vid in seen:
            continue
        seen.add(vid)
        due_new_ids.add(vid)
        chosen.append(entry)
    if allow_future_fallback and len(chosen) < int(limit):
        future_indices.sort(key=lambda item: item[0])
        for _key, index in future_indices:
            if len(chosen) >= int(limit):
                break
            entry = store.get(index)
            if entry is None:
                continue
            vid = entry_id(entry)
            if not vid or vid in seen:
                continue
            seen.add(vid)
            future_fallback_ids.add(vid)
            chosen.append(entry)
    return SelectedEntries(
        entries=tuple(chosen),
        due_new_ids=frozenset(due_new_ids),
        future_fallback_ids=frozenset(future_fallback_ids),
    )


def select_due_new_entries(
    store,
    progress,
    limit: int,
    rng: random.Random,
    now: Optional[datetime] = None,
    *,
    allow_future_fallback: bool = False,
) -> list:
    """Due and new words first, deduped by stable vocab id.

    When ``allow_future_fallback`` is True, fill any remaining slots with future
    review words ordered by soonest due date first.
    """
    return list(
        select_session_entries(
            store,
            progress,
            limit,
            rng,
            now=now,
            allow_future_fallback=allow_future_fallback,
        ).entries
    )


@dataclass(frozen=True)
class IntegratedSessionBuild:
    """Result of building an adaptive session against the required planned count."""

    required_count: int
    selected_count: int
    session: Optional[AdaptiveVocabularySession] = None
    practice: PracticeAvailability = PracticeAvailability(status="disabled")
    refusal_reason: str = ""
    session_purpose: str = SESSION_PURPOSE_PLANNED
    due_new_count: int = 0
    future_fallback_count: int = 0
    practice_only_ids: frozenset[str] = frozenset()

    @property
    def ok(self) -> bool:
        return (
            self.session is not None
            and self.required_count > 0
            and self.selected_count == self.required_count
            and not self.refusal_reason
        )


def build_integrated_session(
    bundle: StudyBundle,
    *,
    planned_count: int,
    practice_store: Optional[PracticeStore] = None,
    practice: PracticeAvailability = None,
    rng: Optional[random.Random] = None,
    now=None,
    allow_future_fallback: bool = False,
    session_purpose: str = SESSION_PURPOSE_PLANNED,
) -> IntegratedSessionBuild:
    """Build one adaptive session only when eligible unique words equal planned_count."""
    purpose = str(session_purpose or SESSION_PURPOSE_PLANNED).strip().lower()
    if purpose not in SESSION_PURPOSES:
        raise ValueError(f"Unsupported session_purpose: {session_purpose!r}")
    rng = rng or random.Random()
    required = max(0, int(planned_count))
    availability = practice
    if availability is None:
        if practice_store is not None:
            availability = PracticeAvailability(status="ok", store=practice_store)
        else:
            availability = PracticeAvailability(status="disabled")

    selection = select_session_entries(
        bundle.vocab,
        bundle.progress,
        required,
        rng,
        now=now,
        allow_future_fallback=allow_future_fallback,
    )
    planned = list(selection.entries)
    selected = len(planned)
    if required <= 0:
        return IntegratedSessionBuild(
            required_count=required,
            selected_count=0,
            practice=availability,
            refusal_reason="no_planned_target",
            session_purpose=purpose,
        )
    if selected != required:
        return IntegratedSessionBuild(
            required_count=required,
            selected_count=selected,
            practice=availability,
            refusal_reason="insufficient_eligible_words",
            session_purpose=purpose,
            due_new_count=len(selection.due_new_ids),
            future_fallback_count=len(selection.future_fallback_ids),
        )

    history: list = []
    exercise_history: list = []
    history_error = ""
    store = availability.store if availability is not None else None
    vocab_ids = [entry_id(entry) for entry in planned]
    if store is not None and availability.ok:
        try:
            history = load_history(store, vocab_ids, bundle.language_code)
            exercise_history = load_exercise_history(
                store, vocab_ids, bundle.language_code
            )
        except PracticeStoreError as error:
            history = []
            exercise_history = []
            history_error = str(error or "practice history unavailable")
            availability = PracticeAvailability(
                status="unavailable",
                store=store,
                detail=history_error,
            )
    progress_words = {}
    try:
        progress_words = dict(bundle.progress.data.get("words") or {})
    except Exception:
        progress_words = {}
    attempts = ()
    try:
        attempts = bundle.attempts.load_attempts()
    except Exception:
        attempts = ()
    pool = []
    try:
        pool = [bundle.vocab.get(index) for index in range(bundle.vocab.count())]
        pool = [entry for entry in pool if entry is not None and entry_id(entry)]
    except Exception:
        pool = list(planned)
    if purpose == SESSION_PURPOSE_FREE_REVIEW:
        practice_only_ids = frozenset(vid for vid in vocab_ids if vid)
    else:
        practice_only_ids = selection.future_fallback_ids
    session = AdaptiveVocabularySession(
        planned,
        language_code=bundle.language_code,
        pool=pool or planned,
        progress_words=progress_words,
        attempts=attempts,
        practice_history=history,
        exercise_history=exercise_history,
        rng=rng,
        now=now,
        session_purpose=purpose,
        practice_only_vocab_ids=practice_only_ids,
    )
    # Session construction also drops invalid/duplicate ids; re-check equality.
    if int(session.counters.planned or 0) != required:
        return IntegratedSessionBuild(
            required_count=required,
            selected_count=int(session.counters.planned or 0),
            practice=availability,
            refusal_reason="insufficient_eligible_words",
            session_purpose=purpose,
            due_new_count=len(selection.due_new_ids),
            future_fallback_count=len(selection.future_fallback_ids),
        )
    return IntegratedSessionBuild(
        required_count=required,
        selected_count=required,
        session=session,
        practice=availability,
        session_purpose=purpose,
        due_new_count=len(selection.due_new_ids),
        future_fallback_count=len(selection.future_fallback_ids),
        practice_only_ids=practice_only_ids,
    )


def open_integrated_bundle(language_code: str = None, *, data_root: str = None) -> StudyBundle:
    return open_study_data(language_code, data_root=data_root)


def attach_bridge(
    study_session, controller: AdaptiveVocabularySession, *, locked: bool = False
) -> AdaptiveSessionBridge:
    return AdaptiveSessionBridge(study_session, controller, locked=bool(locked))


def incomplete_target_message(required: int, selected: int) -> tuple[str, str]:
    return (
        config.ui("Chưa đủ từ vựng", "Not enough vocabulary words"),
        config.ui(
            f"Phiên học hôm nay cần {required} từ, nhưng chỉ có {selected} từ "
            f"đủ điều kiện. Hãy thêm từ mới rồi thử lại.",
            f"Today's session needs {required} words, but only {selected} "
            f"eligible words are available. Add more words and try again.",
        ),
    )


def practice_unavailable_message() -> str:
    return config.ui(
        "Không dùng được lịch sử luyện Adaptive. Câu trả lời tự nhớ vẫn được ghi.",
        "Adaptive practice history is unavailable. Independent answers are still recorded.",
    )


def production_practice_storage_requirements() -> tuple[str, ...]:
    """What a future release would need before writing practice rows in production AppData."""
    return (
        "An Architect-approved release that includes Adaptive Vocabulary in the installed Study button.",
        "An explicit product decision to allow practice_records.db under production AppData.",
        "Retention and account-deletion rules for practice rows.",
        "Additive sync design if practice events ever leave the device.",
        "No change that turns practice rows into SRS progress events.",
        "LG_ADAPTIVE_STUDY opt-in must not be the production activation mechanism.",
    )
