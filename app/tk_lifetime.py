"""End Tk objects only on the thread that owns the window.

A font, variable or image calls Tk when it ends, and Tk runs that call on the window
thread. If a worker ends one while it holds a lock the window is waiting for, neither
continues and the app freezes for good. Two things made workers end Tk objects:

1. Automatic garbage collection runs in whichever thread creates objects. While the
   window is open it is off, and a timer on the window thread collects instead.
2. A worker that finishes after its screen closed could hold the last reference to that
   screen. It hands its references back with ``release_on_window`` instead.

Only the desktop entry point starts this. The server, command line tools and tests keep
normal collection.
"""

import gc
import threading
import time
import tkinter as tk
from collections import deque
from contextlib import contextmanager

import config

INTERVAL_MS = 250
# Look again this soon when another thread is inside a settings or preference lock.
BUSY_MS = 20
# A full collection visits every object: not more often than this, and never more than
# about 1% of the time.
FULL_SECONDS = 30.0
FULL_COST = 100


class _WindowCollector:
    def __init__(self):
        self._root = None
        self._thread = None
        self._job = None
        self._next_full = 0.0
        self._handed_over = deque()
        self._releasing = []

    def attach(self, root: tk.Misc) -> None:
        """Start the timer. Call on the thread that created ``root``, before any worker."""
        self._root = root
        self._thread = threading.get_ident()
        self._next_full = time.monotonic() + FULL_SECONDS
        root.bind("<Destroy>", self._on_destroy, add="+")
        self._schedule(INTERVAL_MS)

    def hand_over(self, references: list) -> None:
        self._handed_over.append(references)

    def stop(self) -> None:
        """Cancel the timer and end what is left, on the window thread."""
        self._cancel()
        self._release()
        self._release()
        gc.collect()

    def _on_destroy(self, event) -> None:
        if event.widget is self._root:
            self._cancel()

    def _cancel(self) -> None:
        job, root = self._job, self._root
        self._job = self._root = None
        if job is not None:
            try:
                root.after_cancel(job)
            except tk.TclError:
                pass  # the window is already gone, and its timers with it

    def _schedule(self, delay_ms: int) -> None:
        self._job = self._root.after(delay_ms, self._tick)

    def _tick(self) -> None:
        self._job = None
        if self._root is None or threading.get_ident() != self._thread:
            return
        delay = INTERVAL_MS
        try:
            self._release()
            # One pause is our own. Any other belongs to code that holds a lock.
            if config.collection_pauses() > 1:
                delay = BUSY_MS
            else:
                self._collect()
        finally:
            if self._root is not None:
                self._schedule(delay)

    def _release(self) -> None:
        # Wait one more round: a callback from the worker that is already queued on the
        # window still needs its references.
        for references in self._releasing:
            references.clear()
        self._releasing = [self._handed_over.popleft() for _ in range(len(self._handed_over))]

    def _collect(self) -> None:
        """What automatic collection would do now, with a limit on full collections."""
        young, middle, old = gc.get_count()
        limits = gc.get_threshold()
        if young <= limits[0]:
            return
        started = time.monotonic()
        if middle <= limits[1]:
            gc.collect(0)
        elif old <= limits[2] or started < self._next_full:
            gc.collect(1)
        else:
            gc.collect(2)
            ended = time.monotonic()
            self._next_full = ended + max(FULL_SECONDS, (ended - started) * FULL_COST)


_active = None


@contextmanager
def window_collection():
    """Turn automatic collection off for the life of the desktop window.

    Yields the collector: call its ``attach(root)`` once the window exists. This is one
    long ``config.pause_collection()``, so the shorter pauses inside settings and
    preference locks cannot turn collection on again, and the state from before is
    restored at the end. Stop background workers before leaving the block.
    """
    global _active
    with config.pause_collection():
        collector = _WindowCollector()
        _active = collector
        try:
            yield collector
        finally:
            _active = None
            collector.stop()


def release_on_window(references: list) -> None:
    """Last call of a worker: let the window thread empty ``references``.

    The worker must keep no other reference to their content. Without a running desktop
    window this does nothing.
    """
    collector = _active
    if collector is not None:
        collector.hand_over(references)
