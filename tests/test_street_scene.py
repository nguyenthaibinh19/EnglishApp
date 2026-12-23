"""The street behind the app is decoration: it must never cost the learner a button."""

from __future__ import annotations

import os
import sys
import time
import tkinter as tk

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import street_scene
from street_scene import Street

PAGE = "#E1EBF5"


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    yield window
    window.destroy()


def _settle(window, seconds: float = 0.15) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        window.update()
        time.sleep(0.01)


@pytest.mark.parametrize("light", ["day", "dusk"])
@pytest.mark.parametrize("size", [(60, 24), (187, 90), (280, 72), (480, 104), (960, 300)])
def test_a_frame_has_one_color_per_pixel(size, light):
    width, rows = size
    street = Street(width, rows, light, PAGE)
    street.start_ride()
    for _ in range(3):
        street.step()
        header, pixels = street.frame().split(b" 255\n", 1)
        assert header == b"P6 %d %d" % size
        assert len(pixels) == width * rows * 3


def test_the_fox_rides_once_and_parks():
    street = Street(280, 90, "day", PAGE)
    street.start_ride()
    steps = 0
    while street.ride_x is not None:
        street.step()
        steps += 1
        assert steps < 1000
    assert steps > 50


def test_calm_street_stays_close_to_the_page_color():
    def spread(calm):
        pixels = Street(280, 90, "day", PAGE, calm).frame().split(b" 255\n", 1)[1]
        return max(pixels) - min(pixels)

    assert spread(street_scene.CALM) < spread(0) / 2


def test_short_window_keeps_the_button_and_gives_up_the_street(root):
    root.geometry("400x160+0+0")
    page = tk.Frame(root)
    page.pack(fill=tk.BOTH, expand=True)
    content = tk.Frame(page)
    content.pack(fill=tk.BOTH, expand=True)
    tk.Frame(content, height=110, width=10).pack()
    button = tk.Button(content, text="ok")
    button.pack()
    street = street_scene.pack_street(page, content=100, low=72, high=200)
    _settle(root)
    assert button.winfo_rooty() + button.winfo_height() <= street.winfo_rooty()
    assert button.winfo_height() >= button.winfo_reqheight()


def test_motion_rests_and_wakes(root, monkeypatch):
    monkeypatch.setattr(street_scene, "IDLE_MS", 1)
    monkeypatch.setattr(street_scene, "REST_AFTER", 3)
    monkeypatch.setattr(street_scene, "motion_allowed", lambda: True)
    root.geometry("560x200+0+0")
    street = street_scene.add_street(root)
    street.pack(fill=tk.BOTH, expand=True)
    _settle(root, 0.4)
    assert street._tick_job is None
    street._wake()
    assert street._tick_job is not None


def test_no_motion_when_calm_or_when_windows_turns_it_off(root, monkeypatch):
    root.geometry("560x400+0+0")
    calm = street_scene.add_street(root, calm=street_scene.CALM)
    monkeypatch.setattr(street_scene, "motion_allowed", lambda: False)
    still = street_scene.add_street(root)
    for street in (calm, still):
        street.pack(fill=tk.BOTH, expand=True)
    _settle(root)
    for street in (calm, still):
        street.ride()
        assert street._street is not None
        assert street._street.ride_x is None
        assert street._tick_job is None


def test_destroying_the_page_cancels_the_timers(root):
    errors = []
    root.report_callback_exception = lambda *args: errors.append(args)
    root.geometry("560x200+0+0")
    page = tk.Frame(root)
    page.pack(fill=tk.BOTH, expand=True)
    street = street_scene.pack_street(page, content=1, low=100, high=190)
    _settle(root)
    street.ride()
    page.destroy()
    _settle(root, 0.3)
    assert errors == []


def test_the_ride_starts_when_a_calm_strip_comes_to_life(root, monkeypatch):
    monkeypatch.setattr(street_scene, "motion_allowed", lambda: True)
    root.geometry("560x690+0+0")
    street = street_scene.pack_street(
        root, content=600, low=72, high=252, calm=street_scene.CALM
    )
    _settle(root)
    street.fit(420, 72, 336, calm=0)
    street.ride()
    _settle(root, 0.3)
    assert street._street.has_houses
    assert street._street.ride_x is not None
