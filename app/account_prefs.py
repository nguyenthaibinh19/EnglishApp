"""Account-scoped learning preferences (Phase 18C.2).

Synced keys: study_languages, reading_level, native, activities.
Machine-local (never synced): data paths, ScreenGuard, TTS, Windows startup.

Optimistic concurrency:
  - Each local edit locks ``_prefs_base_revision`` to the last accepted server tip.
  - Sync compares the live remote tip to that base. Divergent remote content becomes
    a persistent conflict; local unsynced values are preserved.
  - Sync never auto-PUTs against a newly fetched tip just to bypass the conflict.
  - Explicit ``resolve_preferences_conflict(keep=local|server)`` is required.
  - A fetched revision becomes the base only after settings.json holds its values.
    Otherwise an edit made from the old settings would replace the newer account values.

Only edited values are uploaded; the server merges them into the account's document.
``_prefs_edits`` remembers which ones. When it is missing or does not belong to the
current edit base (an older app version wrote the store), every stored value counts
as edited. The store holds account values only, so nothing from another account or
from guest use on this PC is sent.
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Any, Dict, Optional

import config

ACCOUNT_PREF_KEYS = ("study_languages", "reading_level", "native", "activities")

_EDITS_KEY = "_prefs_edits"

_remote_apply = threading.local()
# Guards read-then-write on the store between the sync worker and the UI thread.
# Never held during a network call.
_store_lock = threading.RLock()


@contextmanager
def _store_access():
    with config.pause_collection(), _store_lock:
        yield


def remote_apply_active() -> bool:
    return bool(getattr(_remote_apply, "active", False))


def collect_local_account_preferences() -> Dict[str, Any]:
    """Snapshot account-scoped settings from the current machine settings file."""
    activities = {}
    for activity in config.OPTIONAL_ACTIVITIES:
        activities[activity["id"]] = bool(config.activity_enabled(activity["id"]))
    return {
        "study_languages": list(config.study_codes()),
        "reading_level": str(config.READING_LEVEL or "A2").strip().upper(),
        "native": config.native_code(),
        "activities": activities,
    }


def preferences_dirty(store) -> bool:
    return bool(store.get_preferences().get("_prefs_dirty"))


def preferences_conflict(store) -> bool:
    return bool(store.get_preferences().get("_prefs_conflict"))


def _set_meta_flag(store, key: str, value: Any) -> None:
    store.set_preference(key, value)


def _values_equal(left: Any, right: Any) -> bool:
    return left == right


def _account_pref_subset(source: Dict[str, Any]) -> Dict[str, Any]:
    return {key: source[key] for key in ACCOUNT_PREF_KEYS if key in source}


def _base_revision(prefs: Dict[str, Any]) -> int:
    try:
        if "_prefs_base_revision" in prefs:
            return int(prefs.get("_prefs_base_revision") or 0)
        return int(prefs.get("_prefs_server_revision") or 0)
    except (TypeError, ValueError):
        return 0


def _merged(values: Dict[str, Any], edits: Dict[str, Any]) -> Dict[str, Any]:
    """``values`` with ``edits`` on top. Activities merge one by one."""
    merged = dict(values)
    for key, value in edits.items():
        if key == "activities" and isinstance(value, dict):
            current = merged.get(key)
            merged[key] = {**(current if isinstance(current, dict) else {}), **value}
        else:
            merged[key] = value
    return merged


def _changes(before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, Any]:
    """The part of ``after`` that differs from ``before``."""
    changed = {}
    for key, value in after.items():
        old = before.get(key)
        if key == "activities" and isinstance(value, dict):
            old = old if isinstance(old, dict) else {}
            part = {k: v for k, v in value.items() if k not in old or old[k] != v}
            if part:
                changed[key] = part
        elif key not in before or not _values_equal(old, value):
            changed[key] = value
    return changed


def _pending_edits(prefs: Dict[str, Any]) -> Dict[str, Any]:
    """Edited values that the server has not accepted yet."""
    if not prefs.get("_prefs_dirty"):
        return {}
    values = _account_pref_subset(prefs)
    record = prefs.get(_EDITS_KEY)
    if (
        not isinstance(record, dict)
        or record.get("base") != _base_revision(prefs)
        or not isinstance(record.get("edits"), dict)
        or not isinstance(record.get("values"), dict)
    ):
        return values
    # A value that no longer matches the record was edited by an older app version.
    return _merged(record["edits"], _changes(record["values"], values))


def _overtaken(edits: Dict[str, Any]) -> bool:
    """A sync replaced the study languages after the learner saved this list.

    The list was made from the older one, so it may lack what the sync brought.
    """
    codes = edits.get("study_languages")
    return codes is not None and config.study_codes() != codes


def _record_edits(store, edits: Dict[str, Any], *, overtaken: bool = False) -> None:
    """Add local edits, keeping earlier ones and the revision they were made on."""
    with _store_access():
        prefs = store.get_preferences()
        if prefs.get("_prefs_dirty"):
            base = _base_revision(prefs)
        else:
            base = int(prefs.get("_prefs_server_revision") or 0)
            if overtaken:
                base -= 1  # not made on this revision: the next sync reports a conflict
        values = _merged(_account_pref_subset(prefs), edits)
        record = {
            "base": base,
            "edits": _merged(_pending_edits(prefs), edits),
            "values": values,
        }
        _set_meta_flag(store, _EDITS_KEY, record)
        for key in edits:
            store.set_preference(key, values[key])
        _set_meta_flag(store, "_prefs_base_revision", base)
        _set_meta_flag(store, "_prefs_dirty", True)


def persist_account_preferences(store, edits: Optional[Dict[str, Any]] = None) -> None:
    """Write ``edits`` (default: all current account-scoped settings) as local edits.

    Locks ``_prefs_base_revision`` on the first dirty transition. Does not clear an
    existing preference conflict (user may refine the local side while conflicted).
    """
    _record_edits(store, collect_local_account_preferences() if edits is None else edits)


def _not_in_settings(values: Dict[str, Any]) -> Dict[str, Any]:
    """The part of ``values`` that settings.json does not hold yet. Raises OSError."""
    saved = config._load_settings()
    if isinstance(values.get("study_languages"), list):
        codes = config._supported_codes(values["study_languages"])
        values = {**values, "study_languages": codes}
    # The reading level is not in the file. It always has to be set.
    saved.pop("reading_level", None)
    return _changes(saved, values)


def apply_preferences_to_settings(values: Dict[str, Any], *, from_remote: bool = False) -> None:
    """Apply a preferences document onto local settings (account-scoped keys only)."""
    if not isinstance(values, dict):
        return
    if from_remote:
        # Without a needless write, a file error cannot undo an upload that is done.
        values = _not_in_settings(values)
        _remote_apply.active = True
    try:
        if "study_languages" in values and isinstance(values["study_languages"], list):
            config.set_study_codes(values["study_languages"])
        if "native" in values:
            native = str(values["native"] or "").strip().lower()
            if native in {"vi", "en"}:
                with config.edit_settings() as payload:
                    payload["native"] = native
                    payload.pop("emergency_password", None)
                config.reload(must_read=True)
        if "reading_level" in values:
            level = str(values["reading_level"] or "").strip().upper()
            if level:
                config.READING_LEVEL = level
        if "activities" in values and isinstance(values["activities"], dict):
            for activity_id, enabled in values["activities"].items():
                try:
                    config.set_activity_enabled(str(activity_id), bool(enabled))
                except OSError:
                    raise  # not applied: the sync worker has to try again
                except Exception:
                    continue
    finally:
        if from_remote:
            _remote_apply.active = False


def _record_conflict(store, *, remote_revision: int, remote_values: Dict[str, Any]) -> None:
    _set_meta_flag(store, "_prefs_conflict", True)
    _set_meta_flag(store, "_prefs_dirty", True)
    _set_meta_flag(store, "_prefs_conflict_remote_revision", int(remote_revision))
    _set_meta_flag(store, "_prefs_conflict_remote_values", dict(remote_values or {}))
    # Do not advance ``_prefs_server_revision`` / base — that would invite a silent PUT.


def _clear_conflict_meta(store) -> None:
    _set_meta_flag(store, "_prefs_conflict", False)
    _set_meta_flag(store, "_prefs_conflict_remote_revision", 0)
    _set_meta_flag(store, "_prefs_conflict_remote_values", {})


def _adopt(store, values: Dict[str, Any], revision: int) -> None:
    """Store an accepted document as the clean local state.

    Call ``apply_preferences_to_settings`` first: it raises when it cannot save them.
    """
    local = store.get_preferences()
    for key, value in _account_pref_subset(values).items():
        if key not in local or not _values_equal(local[key], value):
            store.set_preference(key, value)
    _set_meta_flag(store, "_prefs_server_revision", revision)
    _set_meta_flag(store, "_prefs_base_revision", revision)
    _set_meta_flag(store, "_prefs_dirty", False)
    _set_meta_flag(store, _EDITS_KEY, {})
    _clear_conflict_meta(store)


def _neutral_defaults() -> Dict[str, Any]:
    # Not the machine settings: they may belong to a previously signed-in account.
    import languages

    return {
        "study_languages": [languages.default_study_code()],
        "reading_level": "A2",
        "native": "vi",
        "activities": {
            activity["id"]: (activity["id"] == "reading")
            for activity in config.OPTIONAL_ACTIVITIES
        },
    }


def _prepare_upload(store, remote_values: Dict[str, Any], remote_revision: int) -> Dict[str, Any]:
    """Bring the store up to date with the fetched document; return what to upload."""
    local = store.get_preferences()
    picked = config.pending_native(store.user_id)

    if not local.get("_prefs_conflict") and not local.get("_prefs_dirty"):
        if not remote_values and remote_revision == 0 and not _account_pref_subset(local):
            # New account: seed neutral defaults once.
            _adopt(store, {}, 0)
            _record_edits(store, _neutral_defaults())
        else:
            shown = _merged(remote_values, {"native": picked} if picked else {})
            apply_preferences_to_settings(shown, from_remote=True)
            _adopt(store, remote_values, remote_revision)
        if picked == remote_values.get("native"):
            config.clear_pending_native(store.user_id, picked)
            picked = ""

    if picked:
        # On top of any earlier edits, and on the revision those were made on.
        _record_edits(store, {"native": picked})
        apply_preferences_to_settings({"native": picked}, from_remote=True)
        config.clear_pending_native(store.user_id, picked)

    local = store.get_preferences()
    if local.get("_prefs_conflict"):
        # Never auto-PUT or overwrite local. Wait for explicit resolve.
        _set_meta_flag(store, "_prefs_conflict_remote_revision", remote_revision)
        _set_meta_flag(store, "_prefs_conflict_remote_values", remote_values)
        return {}
    if not local.get("_prefs_dirty"):
        return {}
    edits = _pending_edits(local)
    if not _changes(remote_values, edits):
        # The account already has these values, for example after a lost reply.
        apply_preferences_to_settings(remote_values, from_remote=True)
        _adopt(store, remote_values, remote_revision)
        return {}
    if remote_revision != _base_revision(local):
        # Remote tip moved since this device's edit base → persistent conflict.
        _record_conflict(store, remote_revision=remote_revision, remote_values=remote_values)
        return {}
    return _upload_values(remote_values, edits)


def _upload_values(remote_values: Dict[str, Any], edits: Dict[str, Any]) -> Dict[str, Any]:
    """Only the edited keys. The server replaces ``activities`` whole, so send it whole."""
    merged = _merged(remote_values, edits)
    return {key: merged[key] for key in edits}


def _finish_upload(
    store, body: Dict[str, Any], sent: Dict[str, Any], edits: Dict[str, Any], base: int
) -> None:
    revision = int(body.get("revision") or base + 1)
    accepted = _account_pref_subset(body.get("values") or sent)
    with _store_access():
        # The learner may have changed something while the upload was running.
        newer = _changes(edits, _pending_edits(store.get_preferences()))
        apply_preferences_to_settings(_merged(accepted, newer), from_remote=True)
        _adopt(store, accepted, revision)
        if newer:
            _record_edits(store, newer)


def _record_put_conflict(store, error, remote_values: Dict[str, Any], remote_revision: int) -> None:
    tip = error.body.get("current") if isinstance(error.body, dict) else None
    if isinstance(tip, dict):
        if "revision" in tip:
            remote_revision = int(tip["revision"])
        if isinstance(tip.get("values"), dict):
            remote_values = tip["values"]
    with _store_access():
        _record_conflict(store, remote_revision=remote_revision, remote_values=remote_values)


def _fetch(client) -> tuple:
    remote = client.get_preferences()
    if not isinstance(remote, dict):
        return {}, 0
    return dict(remote.get("values") or {}), int(remote.get("revision") or 0)


def sync_preferences_once(store, client) -> None:
    """Pull / push preferences with true optimistic concurrency on the edit base."""
    from account_sync_client import SyncConflictClientError

    remote_values, remote_revision = _fetch(client)
    with _store_access():
        values = _prepare_upload(store, remote_values, remote_revision)
        edits = _pending_edits(store.get_preferences())
    if not values:
        return
    # A failed upload leaves the edits and their base in the store for the next try.
    try:
        body = client.put_preferences(values=values, expected_revision=remote_revision)
    except SyncConflictClientError as error:
        _record_put_conflict(store, error, remote_values, remote_revision)
        return
    _finish_upload(store, body, values, edits, remote_revision)


def resolve_preferences_conflict(store, client, *, keep: str) -> None:
    """Explicit Keep local / Keep server for a preference conflict."""
    keep = str(keep or "").strip().lower()
    if keep not in {"local", "server"}:
        raise ValueError("keep must be 'local' or 'server'.")
    local = store.get_preferences()
    if not local.get("_prefs_conflict") and not local.get("_prefs_dirty"):
        return

    from account_sync_client import SyncConflictClientError

    remote_values, remote_revision = _fetch(client)
    if keep == "server":
        with _store_access():
            apply_preferences_to_settings(remote_values, from_remote=True)
            _adopt(store, remote_values, remote_revision)
        return

    # keep == local: user explicitly authorizes overwriting the current remote tip
    # with every value shown as this PC's side.
    with _store_access():
        local = store.get_preferences()
        edits = _pending_edits(local)
        values = _upload_values(remote_values, _account_pref_subset(local))
    try:
        body = client.put_preferences(values=values, expected_revision=remote_revision)
    except SyncConflictClientError as error:
        _record_put_conflict(store, error, remote_values, remote_revision)
        return
    _finish_upload(store, body, values, edits, remote_revision)


def mark_preferences_dirty(
    store: Optional[Any] = None, *, edits: Optional[Dict[str, Any]] = None
) -> bool:
    """Call after the signed-in user changes account-scoped settings.

    ``edits`` names what changed; without it every current setting counts as edited.
    Returns True once the edits are in the account's store.
    """
    if remote_apply_active():
        return False
    if store is None:
        from study_data import active_account_store, is_signed_in

        if not is_signed_in():
            return False
        store = active_account_store()
    if store is None:
        return False
    prefs = store.get_preferences()
    never_synced = "_prefs_server_revision" not in prefs and not prefs.get("_prefs_dirty")
    if never_synced and edits is not None and set(edits) == {"native"}:
        # There is no revision to base the edit on yet. The choice stays pending and
        # the first sync puts it on top of the account's own document.
        saved = False
    else:
        if edits is None:
            persist_account_preferences(store)
        else:
            with _store_access():
                _record_edits(store, edits, overtaken=_overtaken(edits))
        saved = True
    try:
        from account_sync_engine import notify_local_change

        notify_local_change()
    except Exception:
        pass
    return saved
