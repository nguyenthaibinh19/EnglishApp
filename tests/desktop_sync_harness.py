"""The app's own screens and its real sync worker, running at the same time.

Usage: python desktop_sync_harness.py SOURCE_FOLDER home|study|locked [seconds] [--automatic-gc] [--slow-sync]

Synthetic account and words, a stand-in for the server, a temporary data folder. Screens
open and close all the time and the worker syncs without its 60 second wait, so this is
far busier than real use. "locked" has a real local emergency code and leaves through the
real emergency exit dialog; on Windows it covers the screen until then.
``--automatic-gc`` leaves Python's own collection on, as before the correction.
``--slow-sync`` keeps the real 60 second wait, to compare memory without the freeze.

Prints one JSON line. Exit code 1 with thread stacks: the window stopped for 8 seconds.
Exit code 77: no display.
"""

import collections
import contextlib
import faulthandler
import gc
import json
import os
import sys
import tempfile
import threading
import time
import uuid

FROZEN_AFTER = 8

source, workflow = os.path.abspath(sys.argv[1]), sys.argv[2]
seconds = float(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3][0].isdigit() else 40.0
automatic_gc = "--automatic-gc" in sys.argv
poll_seconds = 60.0 if "--slow-sync" in sys.argv else 0.05
sys.argv = [sys.argv[0]]
folder = tempfile.mkdtemp(prefix="lsg-harness-")
os.environ.update(
    LG_DATA_DIR=folder,
    LG_APP_ENVIRONMENT="development",
    LG_ADAPTIVE_STUDY="1",
    LOCK_SCREEN="1" if workflow == "locked" else "0",
)
sys.path.insert(0, os.path.join(source, "app"))

import tkinter as tk
from tkinter import font

import account_sync_engine
import config
import dictionary
import emergency_credential
from account_local_store import AccountLocalStore

config.save_account("alice", "synthetic-token", user_id=1)
config.save_language_choices("en", ["nl", "de"])
dictionary.is_ready = lambda *_args: True
config.set_activity_enabled("reading", True)

# Which thread ends Tk objects, and whether a collection did it.
ended = collections.Counter()
collecting = set()
collections_run = collections.Counter()
collection_started = {}
longest_collection = [0.0]


def on_collection(phase, info):
    thread = threading.get_ident()
    if phase == "start":
        collecting.add(thread)
        collection_started[thread] = time.perf_counter()
        return
    collecting.discard(thread)
    where = "window" if thread == threading.main_thread().ident else "worker"
    collections_run[f"generation {info['generation']} in {where}"] += 1
    longest_collection[0] = max(
        longest_collection[0], time.perf_counter() - collection_started.pop(thread)
    )


gc.callbacks.append(on_collection)


def count_ends(kind):
    original = kind.__del__

    def counted(self):
        thread = threading.get_ident()
        where = "window" if thread == threading.main_thread().ident else "worker"
        how = "collected" if thread in collecting else "released"
        ended[f"{kind.__name__} {how} in {where}"] += 1
        original(self)

    kind.__del__ = counted


for tk_kind in (font.Font, tk.Variable, tk.Image):
    count_ends(tk_kind)

WORDS = [str(uuid.UUID(int=0x40008000000000000000 | (n + 1) << 80)) for n in range(300)]


class Server:
    """Every sync downloads a page of new words, as in the first sync on a new PC."""

    cursor = 0

    def vocabulary_changes(self, *, after_cursor=0, **_kwargs):
        changes = []
        for _ in range(100):
            self.cursor += 1
            word = WORDS[self.cursor % len(WORDS)]
            text = f"woord{self.cursor % len(WORDS)}"
            changes.append(
                {
                    "cursor": self.cursor,
                    "language_code": "nl",
                    "vocab_id": word,
                    "revision": self.cursor,
                    "deleted": False,
                    "payload": {"id": word, "word": text, "meaning": "word"},
                }
            )
        return {"changes": changes, "next_cursor": self.cursor, "has_more": False}

    def progress_changes(self, **_kwargs):
        return {"changes": [], "next_cursor": 0, "has_more": False}

    def get_preferences(self):
        return {"values": {"native": "en", "study_languages": ["nl", "de"]}, "revision": 1}

    def __getattr__(self, name):
        raise AttributeError(name)


def memory_mb():
    if os.name != "nt":
        with open("/proc/self/statm", encoding="ascii") as handle:
            return int(handle.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1e6
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t)
            for name in ("peak", "working", "a", "b", "c", "d", "private", "peak_private")
        ]

    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
    kernel.K32GetProcessMemoryInfo(
        kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb
    )
    return counters.private / 1e6


class TestProtection:
    """Windows uses its own protection for the code; other systems have none."""

    name = "test"

    def protect(self, plaintext):
        return b"test:" + plaintext

    def unprotect(self, protected):
        return protected[5:]


code = ""
if workflow == "locked":
    if os.name != "nt":
        emergency_credential.set_protection_for_tests(TestProtection())
    code = emergency_credential.begin_or_resume()
    assert emergency_credential.acknowledge_current(code)

store = AccountLocalStore(1, data_root=folder)
engine = account_sync_engine.AccountSyncEngine(store, Server(), poll_seconds=poll_seconds)
account_sync_engine._active_engine = engine
engine.sync_once()  # the account has words before the first screen opens

steps = [0]
errors = collections.Counter()
beat = [0.0]
gaps = []
memory = []
emergency = {}


def widgets(parent):
    for child in parent.winfo_children():
        yield child
        yield from widgets(child)


def leave(root, app):
    """End the run: through the real emergency exit when the page is locked."""
    if workflow != "locked":
        root.destroy()
        return
    assert app.guard.locks_the_user()

    def answer():
        import customtkinter

        entries = [w for w in widgets(root) if isinstance(w, customtkinter.CTkEntry)]
        entries[-1].insert(0, code)
        buttons = [
            w
            for w in widgets(entries[-1].winfo_toplevel())
            if isinstance(w, customtkinter.CTkButton)
            and w.cget("text") == config.ui("Đồng ý", "OK")
        ]
        emergency["synced_before"] = engine.client.cursor
        buttons[-1].invoke()

    root.after(1000, answer)
    started = time.perf_counter()
    app.emergency_exit_all()
    emergency["seconds"] = round(time.perf_counter() - started, 2)
    try:
        emergency["closed"] = not root.winfo_exists()
    except tk.TclError:
        emergency["closed"] = True


def run(root):
    if workflow == "home":
        from home_app import FreeHome

        app = FreeHome(root)
        close_settings = getattr(app, "_close_settings", None) or (
            lambda: app._settings_dialog and app._settings_dialog.destroy()
        )
        screens = [
            app._open_settings,
            close_settings,
            lambda: app._open_bank("nl"),
            app._close_bank,
            lambda: app._show_progress("nl"),
            lambda: app.progress_window and app.progress_window.destroy(),
            lambda: app._show_mistake_book("nl"),
            app._close_mistake_book,
            app.refresh,
        ]
    else:
        from main import StudyMasterApp

        app = StudyMasterApp(root)
        app.guard.show_info = lambda title, *_a, **_k: errors.update([f"message: {title}"])
        screens = [
            app._build_language_rows,
            app._refresh_sync_status,
            lambda: app.open_vocab_section("nl"),
            app._refresh_sync_status,
            lambda: app._close_window(app.vocab_window),
            lambda: app.open_adaptive_vocab_section("nl"),
            lambda: app._close_window(app.vocab_window),
            lambda: app.open_reading_section("nl"),
            app._refresh_sync_status,
            lambda: app._close_window(app.reading_window),
            app._refresh_status,
        ]
    started = time.perf_counter()

    def heartbeat():
        now = time.perf_counter()
        gaps.append(now - beat[0])
        beat[0] = now
        faulthandler.dump_traceback_later(FROZEN_AFTER, exit=True)
        root.after(20, heartbeat)

    def step():
        if time.perf_counter() - started > seconds:
            leave(root, app)
            return
        steps[0] += 1
        try:
            screens[steps[0] % len(screens)]()
        except Exception as error:
            errors[f"{type(error).__name__}: {error}"[:90]] += 1
        if steps[0] % 20 == 0:
            memory.append((round(time.perf_counter() - started), round(memory_mb()), len(gc.get_objects())))
        root.after(30, step)

    beat[0] = time.perf_counter()
    heartbeat()
    engine.start()
    root.after(10, step)
    root.mainloop()


def main():
    try:
        probe = tk.Tk()
    except tk.TclError:
        sys.exit(77)
    probe.destroy()
    del probe
    if automatic_gc:
        run(tk.Tk())
        faulthandler.cancel_dump_traceback_later()
        engine._stop.set()
    else:
        import tk_lifetime

        with tk_lifetime.window_collection() as collector:
            root = tk.Tk()
            collector.attach(root)
            run(root)
            faulthandler.cancel_dump_traceback_later()
            account_sync_engine.stop_active()
    ordered = sorted(gaps)
    print(
        json.dumps(
            {
                "workflow": workflow,
                "steps": steps[0],
                "words_synced": engine.client.cursor,
                "ended": dict(ended),
                "collections": dict(collections_run),
                "longest_collection_ms": round(longest_collection[0] * 1000),
                "heartbeat_ms": {
                    "median": round(ordered[len(ordered) // 2] * 1000),
                    "p99": round(ordered[int(len(ordered) * 0.99)] * 1000),
                    "longest": round(ordered[-1] * 1000),
                },
                "memory_seconds_mb_objects": memory[:: max(1, len(memory) // 12)],
                "emergency_exit": emergency,
                "errors": dict(errors),
                "collection_restored": gc.isenabled(),
            }
        ),
        flush=True,
    )
    os._exit(0)


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        main()
