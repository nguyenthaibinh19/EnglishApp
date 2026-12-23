"""Tk objects end only on the window thread, so a worker's lock cannot freeze the app."""

from __future__ import annotations

import gc
import json
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

import config
import speech_player
import tk_lifetime
import ui_common

TESTS = Path(__file__).resolve().parent
APP = TESTS.parent / "app"
WAIT = 10  # seconds; only reached when something is wrong


@pytest.fixture(autouse=True)
def automatic_collection():
    before = gc.isenabled()
    gc.enable()
    yield
    gc.enable() if before else gc.disable()


class FakeRoot:
    """Records the timer; ``fire`` runs what is due."""

    def __init__(self):
        self.jobs = {}
        self.delays = []
        self.on_destroy = None

    def bind(self, _sequence, handler, add=None):
        self.on_destroy = handler

    def after(self, delay, action):
        self.delays.append(delay)
        self.jobs[len(self.delays)] = action
        return len(self.delays)

    def after_cancel(self, job):
        del self.jobs[job]

    def fire(self):
        jobs, self.jobs = self.jobs, {}
        for action in jobs.values():
            action()


class ProbeWindow:
    """A closed screen. ``ended_in`` receives the thread that ends it."""

    def __init__(self, ended_in):
        self.ended_in = ended_in

    def winfo_exists(self):
        return False

    def after(self, _delay, _action):
        raise RuntimeError("the window is gone")

    def __del__(self):
        self.ended_in.append(threading.current_thread())


# --- Automatic collection ------------------------------------------------------


@pytest.mark.parametrize("enabled", [True, False])
def test_collection_is_off_while_the_window_is_open_and_restored_after(enabled):
    gc.enable() if enabled else gc.disable()
    with pytest.raises(ValueError):
        with tk_lifetime.window_collection():
            assert not gc.isenabled()
            raise ValueError
    assert gc.isenabled() is enabled


def test_settings_locks_do_not_turn_collection_on_again():
    with tk_lifetime.window_collection():
        with config.pause_collection():
            with config.pause_collection():
                pass
            assert not gc.isenabled()
        assert not gc.isenabled()
        assert config.collection_pauses() == 1
    assert gc.isenabled()


def test_a_pause_that_started_first_does_not_turn_collection_on():
    pause = config.pause_collection()
    pause.__enter__()
    with tk_lifetime.window_collection():
        pause.__exit__(None, None, None)
        assert not gc.isenabled()
    assert gc.isenabled()


@pytest.fixture
def counts(monkeypatch):
    """Control what the collector sees. ``.asked`` lists the generations it collected."""
    state = SimpleNamespace(count=(0, 0, 0), now=100.0, cost=0.0, asked=[])

    def collect(generation=2):
        state.asked.append(generation)
        state.now += state.cost

    monkeypatch.setattr(
        tk_lifetime,
        "gc",
        SimpleNamespace(
            get_count=lambda: state.count, get_threshold=lambda: (700, 10, 10), collect=collect
        ),
    )
    monkeypatch.setattr(tk_lifetime, "time", SimpleNamespace(monotonic=lambda: state.now))
    return state


def test_collects_only_when_due_and_limits_full_collections(counts):
    root = FakeRoot()
    with tk_lifetime.window_collection() as collector:
        collector.attach(root)
        for count, expected in [
            ((700, 99, 99), []),
            ((701, 0, 0), [0]),
            ((701, 11, 0), [1]),
            ((701, 11, 11), [1]),  # a full one is due, but the app has just started
        ]:
            counts.count, counts.asked = count, []
            root.fire()
            assert counts.asked == expected
        counts.now += tk_lifetime.FULL_SECONDS
        counts.cost = 1.0  # a slow full collection has to wait longer for the next one
        counts.asked = []
        root.fire()
        counts.now += tk_lifetime.FULL_SECONDS
        root.fire()
        assert counts.asked == [2, 1]
        counts.now += tk_lifetime.FULL_COST
        root.fire()
        assert counts.asked == [2, 1, 2]


def test_waits_while_another_thread_is_inside_a_settings_lock(counts):
    root = FakeRoot()
    counts.count = (701, 0, 0)
    with tk_lifetime.window_collection() as collector:
        collector.attach(root)
        with config.pause_collection():
            root.fire()
            assert counts.asked == []
            assert root.delays[-1] == tk_lifetime.BUSY_MS
        root.fire()
        assert counts.asked == [0]
        assert root.delays[-1] == tk_lifetime.INTERVAL_MS


def test_the_timer_ends_with_the_window(counts):
    root = FakeRoot()
    with tk_lifetime.window_collection() as collector:
        collector.attach(root)
        root.on_destroy(SimpleNamespace(widget="a closed child window"))
        assert root.jobs
        root.on_destroy(SimpleNamespace(widget=root))
        assert not root.jobs


def test_the_timer_never_collects_on_another_thread(counts):
    root = FakeRoot()
    counts.count = (701, 0, 0)
    with tk_lifetime.window_collection() as collector:
        collector.attach(root)
        worker = threading.Thread(target=root.fire)
        worker.start()
        worker.join(WAIT)
        assert counts.asked == []


# --- References held by a worker -------------------------------------------------


def run_async_call(window, screen, started, close):
    def work():
        started.set()
        assert close.wait(WAIT)
        return screen and None

    ui_common.run_async(window, work, lambda _value: screen, lambda _error: screen)


def run_async_failing(window, screen, started, close):
    def work():
        started.set()
        assert close.wait(WAIT)
        raise ValueError(str(bool(screen)))

    ui_common.run_async(window, work, lambda _value: screen, lambda _error: screen)


def speech_call(window, screen, started, close):
    class Provider:
        def play(self, *_args, **_kwargs):
            started.set()
            assert close.wait(WAIT)

    assert speech_player.play_async(
        window, text="hallo", language_code="nl", provider=Provider(), on_done=lambda: screen
    )


@pytest.mark.parametrize("call", [run_async_call, run_async_failing, speech_call])
def test_a_worker_that_outlives_its_screen_does_not_end_it(call):
    ended_in = []
    started, close = threading.Event(), threading.Event()
    with tk_lifetime.window_collection():
        before = set(threading.enumerate())
        call(ProbeWindow(ended_in), ProbeWindow(ended_in), started, close)
        assert started.wait(WAIT)
        workers = set(threading.enumerate()) - before
        close.set()
        for worker in workers:
            worker.join(WAIT)
        assert ended_in == []
    assert ended_in == [threading.main_thread()] * 2


def test_a_queued_callback_still_has_its_references(counts):
    """The worker hands over while its callback waits on the window."""
    root = FakeRoot()
    with tk_lifetime.window_collection() as collector:
        collector.attach(root)
        held = ["window"]
        tk_lifetime.release_on_window(held)
        root.fire()
        assert held == ["window"]
        root.fire()
        assert held == []


# --- Where it applies --------------------------------------------------------------


def test_main_covers_the_whole_window_and_stops_sync_first(monkeypatch):
    import main

    order = []
    root = SimpleNamespace(bind=lambda *_a, **_k: None, after=lambda *_a: "job", after_cancel=print)
    monkeypatch.setattr(sys, "argv", ["main.py"])
    monkeypatch.setattr(main.tk, "Tk", lambda: order.append(("window", gc.isenabled())) or root)
    monkeypatch.setattr(
        main, "_stop_account_sync", lambda: order.append(("sync stopped", gc.isenabled()))
    )

    def fail(*_args, **_kwargs):
        order.append(("running", gc.isenabled()))
        raise RuntimeError("startup failed")

    monkeypatch.setattr(main, "_run_window", fail)
    with pytest.raises(RuntimeError, match="startup failed"):
        main.main()
    assert order == [("window", False), ("running", False), ("sync stopped", False)]
    assert gc.isenabled()


@pytest.mark.parametrize("module", ["account_server", "health_monitor", "sync_backup"])
def test_server_processes_keep_normal_collection(module, tmp_path):
    script = (
        "import gc, sys; sys.path.insert(0, sys.argv[1]); before = gc.get_threshold();"
        f"import {module};"
        "assert gc.isenabled() and gc.get_threshold() == before;"
        "assert 'tk_lifetime' not in sys.modules and 'tkinter' not in sys.modules"
    )
    subprocess.run([sys.executable, "-c", script, str(APP)], cwd=tmp_path, check=True, timeout=60)


def test_the_diagnostics_command_keeps_normal_collection(monkeypatch):
    import main

    seen = []
    monkeypatch.setattr(sys, "argv", ["main.py", "--check"])
    monkeypatch.setattr(main, "run_diagnostics", lambda: seen.append(gc.isenabled()))
    main.main()
    assert seen == [True]


# --- With a real window ----------------------------------------------------------------

STORE_FREEZE = """
import contextlib, faulthandler, gc, os, sys, threading, time
import tkinter as tk
from tkinter import font

folder, app, corrected = sys.argv[1:]
os.environ.update(LG_APP_ENVIRONMENT="development", LG_DATA_DIR=folder)
sys.path.insert(0, app)
import tk_lifetime
from account_local_store import AccountLocalStore

store = AccountLocalStore(1, data_root=folder)
holding, done = threading.Event(), threading.Event()

def work():
    with store._lock:  # stands in for any store method the sync worker calls
        holding.set()
        time.sleep(0.5)  # the window thread starts waiting for the lock
        gc.set_threshold(1, 1, 1)  # a collection is due now
        [[] for _ in range(50)]
    done.set()

def click():
    closed = [font.Font(root=root, size=9)]  # left by a closed window, in a cycle
    closed.append(closed)
    del closed
    threading.Thread(target=work, daemon=True).start()
    holding.wait()
    store.get_preferences()  # any store read made by the window
    finish()

def finish():
    root.destroy() if done.is_set() else root.after(20, finish)

window = tk_lifetime.window_collection() if corrected == "yes" else contextlib.nullcontext()
with window as collector:
    try:
        root = tk.Tk()
    except tk.TclError:
        sys.exit(77)
    if collector:
        collector.attach(root)
    gc.collect()
    gc.set_threshold(1000000)
    faulthandler.dump_traceback_later(4, exit=True)
    root.after(10, click)
    root.mainloop()
    faulthandler.cancel_dump_traceback_later()
print("finished")
"""


def run_window(*args, cwd, timeout):
    result = subprocess.run(
        [sys.executable, *map(str, args)], cwd=cwd, timeout=timeout, capture_output=True, text=True
    )
    if result.returncode == 77:
        pytest.skip("No display for Tk.")
    return result


def test_store_lock_does_not_freeze_the_window(tmp_path):
    result = run_window("-c", STORE_FREEZE, tmp_path, APP, "yes", cwd=tmp_path, timeout=60)
    assert result.returncode == 0, result.stderr
    assert "finished" in result.stdout


def test_the_same_steps_freeze_with_automatic_collection(tmp_path):
    """Keeps the test above honest: its timing does reach the freeze."""
    result = run_window("-c", STORE_FREEZE, tmp_path, APP, "no", cwd=tmp_path, timeout=60)
    assert result.returncode == 1
    assert "Timeout" in result.stderr


@pytest.mark.parametrize(
    "workflow",
    [
        "home",
        "study",
        pytest.param(
            "locked",
            marks=pytest.mark.skipif(
                sys.platform == "win32", reason="Covers the screen; run the harness by hand."
            ),
        ),
    ],
)
def test_real_screens_during_sync(workflow, tmp_path):
    result = run_window(
        TESTS / "desktop_sync_harness.py", APP.parent, workflow, 8, cwd=tmp_path, timeout=120
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout.strip().splitlines()[-1])
    assert report["steps"] > 20 and report["words_synced"] > 1000
    assert report["errors"] == {}
    assert sum(report["ended"].values()) > 0
    assert not [where for where in report["ended"] if where.endswith("worker")]
    assert not [where for where in report["collections"] if where.endswith("worker")]
    assert report["heartbeat_ms"]["longest"] < 3000
    assert report["collection_restored"]
    if workflow == "locked":
        assert report["emergency_exit"]["closed"]
        assert report["emergency_exit"]["seconds"] < 5
