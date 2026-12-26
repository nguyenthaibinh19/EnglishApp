"""Background account sync worker (runs off the Tkinter UI thread)."""

from __future__ import annotations

import random
import sqlite3
import threading
import time
from dataclasses import replace
from typing import Callable, Optional

from account_local_store import (
    OUTBOX_KIND_PROGRESS,
    OUTBOX_KIND_VOCAB_DELETE,
    OUTBOX_KIND_VOCAB_PUT,
    STATUS_PARTIAL,
    STATUS_PENDING,
    STATUS_SYNCED,
    STATUS_UNAVAILABLE,
    AccountLocalConflict,
    AccountLocalStore,
    SyncStatusSnapshot,
)
from account_sync_client import (
    AccountSyncClient,
    SyncClientError,
    SyncConflictClientError,
    SyncOfflineError,
)

StatusCallback = Callable[[SyncStatusSnapshot], None]

# The file is in use, the disk is full or not readable now. Trying again can help. Any
# other database error is a fault in the app and must stay visible.
_SQLITE_FILE_ERRORS = {
    sqlite3.SQLITE_BUSY,
    sqlite3.SQLITE_LOCKED,
    sqlite3.SQLITE_IOERR,
    sqlite3.SQLITE_CANTOPEN,
    sqlite3.SQLITE_FULL,
}
# From this many failures in a row, the status says that sync does not work.
_LASTING_FILE_FAILURES = 3


def is_file_error(error: Exception) -> bool:
    """True for a file or disk problem that can pass by itself."""
    if isinstance(error, sqlite3.Error):
        code = getattr(error, "sqlite_errorcode", None)
        return code is not None and (code & 0xFF) in _SQLITE_FILE_ERRORS
    return isinstance(error, OSError)


class AccountSyncEngine:
    """Push/pull vocabulary and progress for one signed-in account."""

    def __init__(
        self,
        store: AccountLocalStore,
        client: AccountSyncClient,
        *,
        poll_seconds: float = 60.0,
        on_status: Optional[StatusCallback] = None,
    ):
        self.store = store
        self.client = client
        # Floor is low so tests can exercise the worker loop; production uses ~60s.
        self.poll_seconds = max(0.05, float(poll_seconds))
        self.on_status = on_status
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._backoff = 1.0
        self._last_status: Optional[SyncStatusSnapshot] = None
        self._file_failures = 0
        self._file_retry_seconds = 1.0
        # New engine/session: allow one Sync capability probe. A prior session may
        # have persisted unavailable=1; that must not permanently block a future
        # authorized Sync pilot after login/account switch/engine restart.
        self.store.set_server_sync_unavailable(False)
        self.store.forget_refused_uploads()

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._run,
                name=f"account-sync-{self.store.user_id}",
                daemon=True,
            )
            self._thread.start()
        self.notify()

    def stop(self, *, timeout: float = 5.0) -> None:
        self._stop.set()
        self._wake.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=timeout)
        self.store.close()

    def notify(self) -> None:
        """Wake the worker after a local mutation or reconnect."""
        self._wake.set()

    def status(self) -> SyncStatusSnapshot:
        snapshot = self.store.status()
        failures = self._file_failures
        if not failures or snapshot.status not in {
            STATUS_SYNCED,
            STATUS_PARTIAL,
            STATUS_PENDING,
        }:
            return snapshot
        # The store may look caught up although the last cycle did not finish.
        return replace(
            snapshot,
            status=STATUS_PENDING if failures < _LASTING_FILE_FAILURES else STATUS_UNAVAILABLE,
            detail="A file on this PC could not be used; trying again",
        )

    def sync_once(self) -> SyncStatusSnapshot:
        """Run one full push/pull cycle (tests and local demo)."""
        try:
            # Vocabulary: pull first so identical remote tips can clear lost acks,
            # and divergent remote edits become explicit conflicts before any push.
            self._pull_vocabulary()
            self._push_vocabulary()
            self._push_progress()
            self._pull_progress()
            self._sync_preferences()
            self.store.set_offline(False)
            # A successful cycle means Sync routes are available again.
            self.store.set_server_sync_unavailable(False)
            self._backoff = 1.0
        except SyncOfflineError:
            self.store.set_offline(True)
            self._backoff = min(self._backoff * 2.0, 60.0)
        except SyncConflictClientError as error:
            self.store.mark_conflict("http", str(error))
        except AccountLocalConflict as error:
            self.store.mark_conflict("local", str(error))
        except SyncClientError as error:
            # Keep pending; do not treat validation/auth as offline forever.
            if error.status == 404:
                # Production STUDY_SYNC_ENABLED off → sync routes 404. Not Synced.
                self.store.set_server_sync_unavailable(True)
                self.store.set_offline(False)
            elif error.status in {401, 403}:
                self.store.mark_conflict("auth", str(error))
            elif error.status is None or error.status >= 500:
                self.store.set_offline(True)
        self._file_failures = 0
        return self._report_status()

    def _report_status(self) -> SyncStatusSnapshot:
        snapshot = self.status()
        self._last_status = snapshot
        if self.on_status is not None:
            self.on_status(snapshot)
        return snapshot

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                wait = self._run_cycle()
            except Exception as error:
                if not is_file_error(error):
                    raise
                if self._stop.is_set():
                    return
                # Nothing is lost: pending changes and conflicts stay in the store, and
                # the next cycle reads the settings again before it changes them.
                self._wait_after_file_error(error)
                continue
            self._wake.wait(timeout=wait)
            self._wake.clear()

    def _run_cycle(self) -> float:
        """One round of the worker. Returns how long to wait before the next."""
        if self.store.server_sync_unavailable():
            # Session-scoped suspend after Sync 404: do not call sync_once.
            # notify()/local edits may wake this wait early, but they must not
            # re-issue Sync HTTP while unavailable. A fresh AccountSyncEngine
            # (new login/session) clears the flag and probes once again.
            self._report_status()
            return max(self.poll_seconds * 5.0, 300.0)
        self.sync_once()
        if self.store.status().offline:
            return min(self.poll_seconds, self._backoff + random.uniform(0, 0.5))
        return self.poll_seconds

    def _wait_after_file_error(self, error: Exception) -> None:
        self._file_failures += 1
        if self._file_failures == 1:
            # The type only: the message can hold a path with the person's name.
            print(f"[AccountSync] {type(error).__name__}; trying again", flush=True)
        try:
            self._report_status()
        except Exception as status_error:
            if not is_file_error(status_error):
                raise
        # Only stop() ends this wait early. notify() must not turn it into a busy loop.
        delay = self._file_retry_seconds * 2.0 ** min(self._file_failures - 1, 6)
        self._stop.wait(timeout=min(delay, 60.0) * random.uniform(1.0, 1.25))

    def _push_vocabulary(self) -> None:
        # Snapshot then handle rows superseded while the HTTP call ran.
        for item in list(self.store.pending_outbox(OUTBOX_KIND_VOCAB_PUT)):
            if not self.store.is_outbox_pending(item["operation_id"]):
                continue
            record = self.client.put_vocabulary(item["payload"])
            if self.store.is_outbox_pending(item["operation_id"]):
                self.store.acknowledge_vocab_outbox(item["operation_id"], record)
            else:
                # In-flight race: user saved Y while X was uploading. Consume X's
                # acceptance without discarding Y or inventing a false conflict.
                self.store.note_accepted_vocab_upload(
                    item["operation_id"], item["payload"], record
                )
        for item in list(self.store.pending_outbox(OUTBOX_KIND_VOCAB_DELETE)):
            if not self.store.is_outbox_pending(item["operation_id"]):
                continue
            record = self.client.delete_vocabulary(item["payload"])
            if self.store.is_outbox_pending(item["operation_id"]):
                self.store.acknowledge_vocab_outbox(item["operation_id"], record)
            else:
                self.store.note_accepted_vocab_upload(
                    item["operation_id"], item["payload"], record
                )

    def _pull_vocabulary(self) -> None:
        while True:
            cursors = self.store.cursors()
            page = self.client.vocabulary_changes(after_cursor=cursors["vocab_cursor"])
            changes = page.get("changes") or []
            next_cursor = int(page.get("next_cursor") or cursors["vocab_cursor"])
            has_more = bool(page.get("has_more"))
            self.store.apply_vocab_changes_page(
                changes, next_cursor=next_cursor, has_more=has_more
            )
            if not has_more:
                break

    def _push_progress(self) -> None:
        held = {item["event_id"] for item in self.store.held_progress()}
        for item in self.store.pending_outbox(OUTBOX_KIND_PROGRESS):
            if item["event_id"] in held:
                continue
            event = item["payload"]
            try:
                body = self.client.accept_progress(event)
            except SyncClientError as error:
                if error.status != 400:
                    raise
                # The server will not take this answer as it is. The others go on.
                self.store.refuse_progress_upload(item["event_id"])
                continue
            self.store.acknowledge_progress_upload(item["event_id"] or item["operation_id"], body)

    def _pull_progress(self) -> None:
        while True:
            cursors = self.store.cursors()
            page = self.client.progress_changes(after_cursor=cursors["progress_cursor"])
            changes = page.get("changes") or []
            next_cursor = int(page.get("next_cursor") or cursors["progress_cursor"])
            has_more = bool(page.get("has_more"))
            self.store.apply_progress_changes_page(
                changes, next_cursor=next_cursor, has_more=has_more
            )
            if not has_more:
                break

    def _sync_preferences(self) -> None:
        from account_prefs import sync_preferences_once

        sync_preferences_once(self.store, self.client)


# Process-wide engine registry for the running Windows app.
_active_engine: Optional[AccountSyncEngine] = None
_active_lock = threading.Lock()


def active_engine() -> Optional[AccountSyncEngine]:
    with _active_lock:
        return _active_engine


def start_for_session(
    *,
    user_id: int,
    token: str,
    base_url: str,
    data_root: Optional[str] = None,
    on_status: Optional[StatusCallback] = None,
    poll_seconds: float = 60.0,
) -> AccountSyncEngine:
    """Replace any previous engine (logout / account switch)."""
    import app_environment

    app_environment.assert_network_writes_allowed(base_url)
    global _active_engine
    with _active_lock:
        if _active_engine is not None:
            _active_engine.stop()
            _active_engine = None
        store = AccountLocalStore(user_id, data_root=data_root)
        client = AccountSyncClient(base_url, token)
        engine = AccountSyncEngine(
            store, client, poll_seconds=poll_seconds, on_status=on_status
        )
        engine.start()
        _active_engine = engine
        return engine


def stop_active() -> None:
    global _active_engine
    with _active_lock:
        if _active_engine is not None:
            _active_engine.stop()
            _active_engine = None


def notify_local_change() -> None:
    engine = active_engine()
    if engine is not None:
        engine.notify()


def current_status_label() -> str:
    engine = active_engine()
    if engine is None:
        return ""
    return engine.status().status
