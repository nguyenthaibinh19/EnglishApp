"""The canal street from langstudyguard.com, drawn behind the app's screens.

This is the ``Town`` drawing in the website's ``scripts/pixel-town.js``, moved to
Python so it fits any window width and needs no image files. ``Street`` turns a
size into pixels and knows nothing about Tk. ``StreetScene`` shows it.

It is decoration only: it reads no learner data, never takes focus, and a screen
must still work when ``add_street`` returns None.
"""

from __future__ import annotations

import logging
import math
import sys
import tkinter as tk
from datetime import datetime

import ui_foundation

_LOGGER = logging.getLogger(__name__)

INK = "#162038"
LAMP = "#E8B05C"
FUR = "#D96B38"
CREAM = "#FAF6EE"
NAVY = "#283D6B"
WHITE = "#FFFFFF"
LEAF = "#5E8262"
LEAF_DARK = "#446650"
BRICK = "#B9583A"
WOOD = "#7A5A3C"
SPOKE = "#8593AD"

LIGHT = {
    "day": {
        "tint": "#FFF3DC", "amount": 0.06, "horizon": "#F7F1E4",
        "far": "#CBD7E3", "far2": "#B9C8D7",
        "water": "#A9C2DA", "deep": "#8FADCB", "glint": "#E4EEF6",
        "quay": "#CDBFA9", "quay2": "#AE9E87",
        "cloud": "#FFFFFF", "cloud2": "#C9D8E7", "glass": "#BFD6E8",
    },
    "dusk": {
        "tint": "#C7673F", "amount": 0.2, "horizon": "#F6D9B4",
        "far": "#EBC6A4", "far2": "#D9A583",
        "water": "#8B8FB4", "deep": "#6E739E", "glint": "#F6CF9A",
        "quay": "#B79A86", "quay2": "#8E7467",
        "cloud": "#FFF1DD", "cloud2": "#F0C9A2", "glass": "#FFD98A",
    },
}  # fmt: skip

FOX_COLORS = {
    "K": INK, "O": FUR, "L": "#EC8C56", "R": "#B85126", "C": CREAM,
    "S": NAVY, "B": "#3D5A94", "D": "#1C2C4F", "A": LAMP, "G": "#FFE6A8",
    "P": "#F1A69B", "W": WHITE, "E": INK,
}  # fmt: skip

FOX_RIDING = (
    "....KK.......AGAKK....",
    "...KCKK.......AKKCK...",
    "...KCOKK......KKOCK...",
    "...KOOKKKKKKKKKKOOK...",
    "...KOOLLOOOOOOLLOOK.A.",
    "...KOOOOOOOOOOOOOOK...",
    "...KOKKOOOOOOOKKOOK...",
    "..KOPCCCOKKKKOCCCPK...",
    "...KKCCCCCCCCCCCCKK.KK",
    ".....KKSSSSSSSSKK..KCK",
    ".....KSBBSSSSSSDK.KCCK",
    ".....KOOCCCSSSDKKKCOOK",
    "....KOOOCCCSSDKKKOOOK.",
    "....KOOOCCCOOOOKKOOK..",
)

FOX_WAITING = (
    # tail down, tail up, blink
    (
        "....KK..........KK....",
        "...KCKK........KKCK...",
        "...KCOKK......KKOCK...",
        "...KOOKKKKKKKKKKOOK...",
        "...KOOLLOOOOOOLLOOK...",
        "...KOOOOOOOOOOOOOOK...",
        "...KOOWEOOOOOOWEOOK...",
        "...KOEEOOOOOOOOEEOK...",
        "..KOPCCCOKKKKOCCCPK...",
        "...KKCCCCCCCCCCCCKK...",
        ".....KKSSSSSSSSKK.....",
        ".....KSBBSSSSSSDK..KK.",
        ".....KOOCCCSSSDKK.KCCK",
        "....KOOOCCCSSDKK.KCCOK",
        "....KOOOCCCOOOOKKKOOK.",
        "....KOOOCCOOOOOOKOOK..",
        "....KKKROOOOOOOROKK...",
        ".....KKK..KKKK.KKK....",
    ),
    (
        "....KK..........KK....",
        "...KCKK........KKCK...",
        "...KCOKK......KKOCK...",
        "...KOOKKKKKKKKKKOOK...",
        "...KOOLLOOOOOOLLOOK...",
        "...KOOOOOOOOOOOOOOK...",
        "...KOOWEOOOOOOWEOOK...",
        "...KOEEOOOOOOOOEEOK...",
        "..KOPCCCOKKKKOCCCPK...",
        "...KKCCCCCCCCCCCCKK.KK",
        ".....KKSSSSSSSSKK..KCK",
        ".....KSBBSSSSSSDK.KCCK",
        ".....KOOCCCSSSDKKKCOOK",
        "....KOOOCCCSSDKKKOOOK.",
        "....KOOOCCCOOOOKKOOK..",
        "....KOOOCCOOOOOOKKK...",
        "....KKKROOOOOOORK.....",
        ".....KKK..KKKKKK......",
    ),
)
FOX_BLINK = {6: "...KOOOOOOOOOOOOOOK...", 7: "...KOKKOOOOOOOOOKKK..."}

WHEEL_RING = (
    (2, 0), (3, 0), (4, 0), (1, 1), (5, 1), (0, 2), (6, 2), (0, 3), (6, 3),
    (0, 4), (6, 4), (1, 5), (5, 5), (2, 6), (3, 6), (4, 6),
)  # fmt: skip

# Rows of art needed before houses fit. Below this only the far shore is drawn.
HOUSES_MIN_ROWS = 62
FULL_ROWS = 84
MIN_ROWS = 24

IDLE_MS = 160
RIDE_MS = 45
HIDDEN_MS = 1000
# Endless motion is tiring. The street rests after this many idle steps (about
# half a minute) and wakes when the pointer comes over it.
REST_AFTER = 190


def light_for_hour(hour: int) -> str:
    return "day" if 5 <= hour < 17 else "dusk"


def pixel_size(width: int, height: int) -> int:
    """Largest whole-number zoom at which the whole street still fits."""
    for size in (4, 3):
        if height // size >= FULL_ROWS and width // size >= 170:
            return size
    return 2


def _round(value: float) -> int:
    return math.floor(value + 0.5)


def _noise(n: float) -> float:
    s = math.sin(n * 127.1 + 311.7) * 43758.5453
    return s - math.floor(s)


def _rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _mix(a: str, b: str, t: float) -> str:
    return "#" + "".join(
        f"{_round(x + (y - x) * t):02x}" for x, y in zip(_rgb(a), _rgb(b))
    )


class Street:
    """One street as RGB rows. ``fox`` seats the fox beside the parked bike."""

    def __init__(
        self, width: int, rows: int, light: str, page: str, fox: bool = False
    ):
        self.w = width
        self.h = rows
        self.light = LIGHT[light]
        self.page = page
        self.fox = fox
        self.t = 0
        self.ride_x: float | None = None
        self._ride_wrapped = False
        self._colors: dict = {}
        self.ground = rows - min(20, rows // 4)
        self.has_houses = rows >= HOUSES_MIN_ROWS
        self._place()
        self._buf = bytearray(3 * width * rows)
        self._paint_still()
        self._still = bytes(self._buf)
        self._reflection = self._reflect()

    # ---------- layout ----------

    def _place(self) -> None:
        w, small = self.w, self.w < 200
        self.houses: list[tuple] = []
        self.trees: list[tuple[int, int]] = []
        self.mill_x: int | None = None
        self.mill_scale = 0.8 if small else 1.0

        def add(x, width, height, color, gable, door):
            height = min(height, self.ground - 4)
            self.houses.append((_round(x), width, height, color, gable, door))
            return x + width - 1

        if small:
            x = add(-8, 25, 48, BRICK, "step", NAVY)
            x = add(x, 23, 40, "#E3C08A", "bell", "#7A3B24")
            add(x, 25, 52, "#3F5B8C", "neck", FUR)
            self.trees = [(w - 17, 26)]
            self.bike_x = 68
            self.mill_x = w - 38
            self.boat_x = w - 52
            self.duck_x = 30
            clouds = [(84, 66, 22)]
        else:
            m = max(0, _round((w - 340) / 4))
            x = m - 14
            x = add(x, 25, 46, "#8C4A3A", "bell", NAVY)
            x = add(x, 27, 58, "#C9683F", "step", NAVY)
            x = add(x, 23, 47, "#EBD3A6", "bell", "#7A3B24")
            x = add(x, 26, 62, "#3F5B8C", "neck", FUR)
            x = add(x, 24, 51, "#A94F35", "point", LAMP)
            self.trees.append((x + 15, 34))
            self.bike_x = x + 34
            right = w - m - 58
            self.mill_x = max(_round(w * 0.67), x + 76)
            if self.mill_x + 26 > right:
                # Too narrow for a second terrace.
                self.mill_x = min(self.mill_x, w - 26)
                self.trees.append((w - 6, 28))
            else:
                right = add(right, 25, 38, "#EBD3A6", "point", NAVY)
                right = add(right, 27, 49, BRICK, "step", NAVY)
                add(right, 25, 42, "#3F5B8C", "bell", FUR)
                self.trees.append((w - m - 74, 28))
                if w * 0.57 > self.bike_x + 36:
                    self.trees.append((_round(w * 0.57), 24))
            self.boat_x = _round(w * 0.6)
            self.duck_x = _round(w * 0.36)
            clouds = [(_round(w * 0.52), 72, 30), (_round(w * 0.88), 78, 24)]
            if w > 420:
                clouds.append((_round(w * 0.12), 80, 26))
        if not self.has_houses:
            self.houses = []
            self.mill_x = None
            self.trees = [(w * k // 6 + 11 * (k % 3), 20) for k in range(6)]
        # Heights are measured from the street, above the roofs. A tall window
        # lifts the clouds, and a low one has no room for them.
        lift = max(0, self.ground - 90) // 2
        self.clouds = [
            (x, self.ground - up - lift, width)
            for x, up, width in clouds
            if self.ground > up
        ]

    # ---------- pixels ----------

    def _color(self, color: str, k: float) -> bytes:
        key = (color, k)
        found = self._colors.get(key)
        if found is None:
            shown = _mix(color, self.light["tint"], self.light["amount"] * k)
            found = bytes(_rgb(shown))
            self._colors[key] = found
        return found

    def _rect(self, x, y, w, h, color: str, k: float = 1) -> None:
        x, y, w, h = _round(x), _round(y), _round(w), _round(h)
        x0, x1 = max(0, x), min(self.w, x + w)
        if x1 <= x0:
            return
        run = self._color(color, k) * (x1 - x0)
        stride = 3 * self.w
        for row in range(max(0, y), min(self.h, y + h)):
            at = row * stride + 3 * x0
            self._buf[at : at + len(run)] = run

    def _paint_still(self) -> None:
        r, w, g, light = self._rect, self.w, self.ground, self.light
        r(0, 0, w, self.h, self.page, 0)
        # The page color meets the horizon in a few flat bands.
        bands = 6
        for i in range(bands):
            top = g - _round(min(g, 54) * (bands - i) / (bands + 1))
            r(0, top, w, g - top, _mix(self.page, light["horizon"], (i + 1) / bands), 0)
        for x in range(w):
            back = 15 + 5 * math.sin(x / 31) + 3 * math.sin(x / 11 + 2)
            front = 9 + 3 * math.sin(x / 19 + 1) + 2 * math.sin(x / 7)
            r(x, g - back, 1, back, light["far"], 0)
            r(x, g - front, 1, front, light["far2"], 0)
        for i in range(w // 26 + 1):
            x, h = i * 26 + _noise(i) * 14, 18 + _noise(i + 5) * 8
            r(x, g - h, 9, h, light["far"], 0)
            r(x + 2, g - h - 2, 5, 2, light["far"], 0)
            r(x + 4, g - h - 4, 1, 2, light["far"], 0)
        if self.mill_x is not None:
            self._mill()
        for n, (x, h) in enumerate(self.trees):
            self._tree(x, h, n)
        for n, house in enumerate(self.houses):
            self._house(n, *house)
        for x in range(w):
            behind = any(h[0] - 2 < x < h[0] + h[1] + 1 for h in self.houses)
            if not behind and _noise(x // 9) > 0.45:
                r(x, g - 3 - (1 if 1 < x % 9 < 7 else 0), 1, 4, LEAF)
        r(0, g, w, 1, INK, 0.6)
        r(0, g + 1, w, 2, light["quay"], 0)
        r(0, g + 3, w, 1, light["quay2"], 0)
        for x in range(3, w, 9):
            r(x, g + 1, 1, 2, light["quay2"], 0)

    def _house(self, n, x, w, h, color, gable, door) -> None:
        r, g = self._rect, self.ground
        top, gable_h = g - h, 11
        eaves = top + gable_h
        dark, bright = _mix(color, INK, 0.22), _mix(color, WHITE, 0.16)
        mid = x + w / 2
        for i in range(gable_h + 1):
            if gable == "step":
                f = 0.26 + 0.74 * (i // 3) / 3.6
            elif gable == "point":
                f = 0.12 + 0.88 * i / gable_h
            elif gable == "neck":
                f = 0.46 if i < 7 else 0.5 + 0.5 * (i - 6) / 5
            else:
                f = 0.3 + 0.7 * (i / gable_h) ** (0.9 if i < 6 else 1.6)
            width = max(5, _round(w * min(1, f) / 2) * 2 - w % 2)
            left = _round(mid - width / 2)
            r(left, top + i, width, 1, INK)
            if i:
                trim = i == 1 or (gable == "step" and i % 3 == 0)
                r(left + 1, top + i, width - 2, 1, CREAM if trim else color)
        r(mid - 3, top - 2, 6, 2, INK)
        r(mid - 2, top - 1, 4, 1, CREAM)
        r(x, eaves, w, h - gable_h, INK)
        r(x + 1, eaves, w - 2, h - gable_h, color)
        r(x + w - 4, eaves, 3, h - gable_h, dark)
        r(x + 1, eaves, 1, h - gable_h, bright)
        for i in range(math.ceil(h * 0.7)):
            bx = x + 2 + int(_noise(i + n * 50) * (w - 7))
            by = eaves + 1 + int(_noise(i * 3 + n * 9) * (h - gable_h - 2))
            r(bx, by, 2, 1, dark if _noise(i) > 0.5 else bright)
        r(x + 1, eaves + 1, w - 2, 1, CREAM)
        self._window(mid - 2, top + 5, 4, 5, n * 7)
        gap = (w - 17) / 4
        for floor, y in enumerate(range(eaves + 4, g - 19, 11)):
            for i in range(3):
                left = x + 1 + gap + i * (5 + gap)
                self._window(left, y, 5, 7, n * 13 + floor * 3 + i)
        r(x + 1, g - 14, w - 2, 1, CREAM)
        door_x = x + 3 if n % 2 else x + w - 11
        r(door_x, g - 12, 8, 12, INK)
        r(door_x + 1, g - 11, 6, 11, door)
        r(door_x + 1, g - 11, 6, 2, self.light["glass"], 0)
        r(door_x + 5, g - 5, 1, 1, LAMP, 0)
        shop = x + 13 if n % 2 else x + 3
        self._window(shop, g - 11, w - 16, 7, n * 3 + 1, wide=True)
        r(shop, g - 3, w - 16, 2, WOOD)
        for i in range(0, w - 16, 2):
            r(shop + i, g - 4, 1, 1, FUR if i % 4 else LEAF)

    def _window(self, x, y, w, h, seed, wide: bool = False) -> None:
        r, x = self._rect, _round(x)
        glass = self.light["glass"]
        if self.light is LIGHT["dusk"] and _noise(seed) > 0.6:
            glass = "#8C6E86"
        r(x, y, w, h, CREAM)
        r(x + 1, y + 1, w - 2, h - 2, glass, 0)
        r(x + 1, y + 1, w - 2, 1, _mix(glass, INK, 0.25), 0)
        if wide:
            r(x + w // 2, y + 1, 1, h - 2, CREAM)
        else:
            r(x + 1, y + h // 2, w - 2, 1, CREAM)

    def _tree(self, x, h, n) -> None:
        r, radius = self._rect, 9
        cy = self.ground - h + radius
        r(x - 1, cy, 4, h - radius, INK)
        r(x, cy, 2, h - radius, WOOD)
        for j in range(-radius, radius + 1):
            wobble = (_noise(j + n * 40) - 0.4) * 2
            half = _round(math.sqrt(radius * radius - j * j) + wobble)
            if half < 1:
                continue
            r(x - half, cy + j, half * 2 + 2, 1, INK, 0.8)
            r(x + 1 - half, cy + j, half * 2, 1, LEAF_DARK if j > 4 else LEAF)
            if j < 5:
                r(x + 2 - half, cy + j, max(1, half * 0.8), 1, "#7DA078")
        for i in range(10):
            dx, dy = _noise(i + n) * 13, _noise(i * 5 + n) * 12
            r(x - 6 + dx, cy - 6 + dy, 2, 1, "#92B386" if i % 2 else LEAF_DARK)

    def _mill(self) -> None:
        r, g, x = self._rect, self.ground, self.mill_x
        h = _round(33 * self.mill_scale)
        for i in range(h):
            half = 5 + _round(7 * i / h)
            base = i > h * 0.72
            r(x - half, g - h + i, half * 2, 1, INK)
            r(x - half + 1, g - h + i, half * 2 - 2, 1, BRICK if base else "#8A7B66")
            r(x - half + 1, g - h + i, 2, 1, "#D17A56" if base else "#A99A83")
        r(x - 5, g - h - 4, 10, 5, INK)
        r(x - 4, g - h - 3, 8, 4, NAVY)
        r(x - 11, g - _round(h * 0.3), 22, 1, CREAM)
        self._window(x - 2, g - h + 8, 4, 5, 2)
        r(x - 3, g - 8, 6, 8, INK)
        r(x - 2, g - 7, 4, 7, FUR)

    def _reflect(self) -> list[bytes]:
        """The street upside down in the water, one ready row per water row."""
        stride, water = 3 * self.w, self._color(self.light["water"], 0)
        rows = []
        for i in range(self.h - self.ground - 4):
            at = max(0, self.ground - 2 - i * 3) * stride
            row = self._still[at : at + stride]
            rows.append(
                bytes(
                    (value * 42 + water[k % 3] * 58) // 100
                    for k, value in enumerate(row)
                )
            )
        return rows

    # ---------- one frame ----------

    def start_ride(self) -> None:
        """The fox takes the bike for one lap."""
        if self.ride_x is None:
            self.ride_x = float(self.bike_x)
            self._ride_wrapped = False

    def step(self) -> None:
        self.t += 1
        if self.ride_x is None:
            return
        self.ride_x += 1.8
        if self.ride_x > self.w + 4:
            self.ride_x = -30.0
            self._ride_wrapped = True
        if self._ride_wrapped and self.ride_x >= self.bike_x:
            self.ride_x = None

    def frame(self) -> bytes:
        """The current picture as PPM bytes."""
        self._buf[:] = self._still
        r, t, light = self._rect, self.t, self.light
        for i, (x, y, w) in enumerate(self.clouds):
            x += _round(math.sin(t / 90 + i) * 5)
            r(x, y + 4, w, 4, light["cloud"], 0)
            r(x + 4, y + 1, w * 0.4, 3, light["cloud"], 0)
            r(x + w * 0.5, y + 2, w * 0.3, 2, light["cloud"], 0)
            r(x + 2, y + 7, w - 3, 1, light["cloud2"], 0)
        if self.mill_x is not None:
            self._sails()
        self._water()
        if self.h - self.ground >= 16:
            self._boat()
            self._duck()
        if self.ride_x is not None:
            hop = t // 3 % 2
            self._sprite(FOX_RIDING, self.ride_x - 1, self.ground - 24 - hop)
            self._bike(self.ride_x, spinning=True)
        elif self.has_houses:
            self._bike(self.bike_x)
        if self.fox and self.ride_x is None:
            self._waiting_fox()
        return b"P6 %d %d 255\n" % (self.w, self.h) + bytes(self._buf)

    def _sprite(self, rows, x: float, y: int) -> None:
        left = _round(x)
        for j, row in enumerate(rows):
            for i, key in enumerate(row):
                if key != ".":
                    self._rect(left + i, y + j, 1, 1, FOX_COLORS[key], 0)

    def _waiting_fox(self) -> None:
        rows = FOX_WAITING[1 if self.t // 6 % 4 == 2 else 0]
        if self.t % 40 in (38, 39):
            rows = [FOX_BLINK.get(j, row) for j, row in enumerate(rows)]
        # Between the bike and the mill, or under the tree when that is too tight.
        roomy = self.mill_x is None or self.mill_x - self.bike_x > 62
        self._sprite(rows, self.bike_x + (24 if roomy else -23), self.ground - 18)

    def _sails(self) -> None:
        r, x = self._rect, self.mill_x
        y = self.ground - _round(33 * self.mill_scale) - 1
        for k in range(4):
            angle = self.t / 34 + k * math.pi / 2
            ca, sa = math.cos(angle), math.sin(angle)
            for i in range(2, _round(17 * self.mill_scale) + 1):
                r(x + ca * i, y + sa * i, 1, 1, INK)
                if i > 4:
                    for q in (1, 2, 3):
                        color = CREAM if (i + q) % 3 else "#C9B99C"
                        r(x + ca * i - sa * q, y + sa * i + ca * q, 1, 1, color)
        r(x - 1, y - 1, 2, 2, LAMP, 0)

    def _water(self) -> None:
        t, light, top, stride = self.t, self.light, self.ground + 4, 3 * self.w
        fill = self._color(light["water"], 0)
        for i, row in enumerate(self._reflection):
            shift = _round(math.sin(t / 7 + i * 0.9) * (1 + i / 9))
            if shift > 0:
                row = fill * shift + row[: -3 * shift]
            elif shift < 0:
                row = row[-3 * shift :] + fill * -shift
            at = (top + i) * stride
            self._buf[at : at + stride] = row
        depth = len(self._reflection)
        for i in range(self.w // 13 + 1):
            y = top + 1 + int(_noise(i + 7) * max(1, depth - 1))
            x = _noise(i) * self.w + math.sin(t / 14 + i) * 3
            color = light["deep"] if i % 3 else light["glint"]
            self._rect(x, y, 3 + _noise(i + 2) * 6, 1, color, 0)

    def _boat(self) -> None:
        r = self._rect
        x = self.boat_x + _round(math.sin(self.t / 40) * 2)
        y = self.ground + 7 + self.t // 9 % 2
        r(x + 8, y - 5, 16, 6, INK)
        r(x + 9, y - 4, 14, 5, CREAM)
        for i in (11, 16):
            r(x + i, y - 3, 4, 2, NAVY)
        r(x, y, 33, 1, INK)
        r(x + 1, y + 1, 31, 1, CREAM)
        r(x + 1, y + 2, 31, 1, FUR)
        r(x + 2, y + 3, 29, 2, "#8E3F22")
        r(x + 4, y + 5, 25, 1, INK)

    def _duck(self) -> None:
        x = self.duck_x + _round(math.sin(self.t / 55) * 7)
        y = self.ground + 9
        right = math.cos(self.t / 55) >= 0
        for a, b, w, h, color in (
            (5, 0, 3, 3, "#3C6B52"),
            (8, 1, 2, 1, LAMP),
            (0, 3, 8, 3, "#8A6A4C"),
            (5, 3, 2, 1, CREAM),
            (2, 4, 4, 1, CREAM),
            (-1, 2, 2, 2, "#8A6A4C"),
        ):
            self._rect(x + a if right else x + 9 - a - w, y + b, w, h, color)
        self._rect(x - 1, y + 6, 11, 1, self.light["glint"], 0)

    def _bike(self, x: float, spinning: bool = False) -> None:
        for a, b, w, h, color, light in bike_parts(self.t if spinning else 0):
            self._rect(x + a, self.ground - 13 + b, w, h, color, light)


def wheel_parts(turn: int):
    """One bicycle wheel, 7 by 7: (x, y, width, height, color)."""
    dx, dy = ((1, 0), (1, 1), (0, 1), (-1, 1))[turn % 4]
    for a, b in WHEEL_RING:
        yield a, b, 1, 1, INK
    yield 3, 3, 1, 1, LAMP
    for q in (-2, -1, 1, 2):
        yield 3 + dx * q, 3 + dy * q, 1, 1, SPOKE


def bike_parts(turn: int):
    """The fox's bicycle, 22 by 13: (x, y, width, height, color, how much daylight)."""
    for o in (0, 15):
        for a, b, w, h, color in wheel_parts(turn):
            yield o + a, 6 + b, w, h, color, 0
    for i in range(6):
        yield 3 + i * 0.5, 9 - i, 1, 1, FUR, 0.5
        yield 6 + i * 0.5, 4 + i, 2, 1, FUR, 0.5
        yield 9 + i * 1.2, 9 - i, 2, 1, FUR, 0.5
    yield 6, 4, 11, 1, FUR, 0.5
    yield 3, 9, 6, 1, FUR, 0.5
    yield 16, 1, 1, 4, FUR, 0.5
    yield 17, 5, 1, 4, FUR, 0.5
    yield 14, 1, 4, 1, INK, 0
    yield 4, 2, 5, 1, INK, 0
    yield 6, 3, 1, 1, INK, 0


def motion_allowed() -> bool:
    """Follow the Windows "show animations" setting."""
    if sys.platform != "win32":
        return True
    try:
        import ctypes

        shown = ctypes.c_int(1)
        get_client_area_animation = 0x1042
        ctypes.windll.user32.SystemParametersInfoW(
            get_client_area_animation, 0, ctypes.byref(shown), 0
        )
        return bool(shown.value)
    except Exception as error:  # noqa: BLE001 - decoration must not stop the app
        _LOGGER.debug("Animation setting was not read: %s", error)
        return True


class StreetScene(tk.Canvas):
    """The street along the bottom of a page. It fills whatever room it gets.

    ``fox`` seats the fox by the road, for pages that do not show it elsewhere.
    """

    def __init__(self, parent, *, page: str, fox: bool = False, height: int = 1):
        super().__init__(
            parent, bg=page, bd=0, highlightthickness=0, height=height, takefocus=0
        )
        self._page = page
        self._fox = fox
        self._moving = motion_allowed()
        self._street: Street | None = None
        self._zoom = 0
        self._small = self._shown = None
        self._item = None
        self._size = (0, 0)
        self._ride_wanted = False
        self._idle_steps = 0
        self._limits: tuple[int, int, int] | None = None
        self._layout_job = self._tick_job = None
        self.bind("<Configure>", self._on_configure)
        self.bind("<Destroy>", self._on_destroy)
        self.bind("<Button-1>", lambda _event: self.ride())
        self.bind("<Enter>", lambda _event: self._wake())

    def ride(self) -> None:
        """Send the fox round the block. Does nothing when motion is off."""
        if not self._moving:
            return
        street = self._street
        if street is None or not street.has_houses or self._layout_job is not None:
            # The next drawing may have the road; the fox sets off then.
            self._ride_wanted = True
            return
        street.start_ride()
        self._wake()

    def _wake(self) -> None:
        self._idle_steps = 0
        if self._moving and self._street is not None and self._tick_job is None:
            self._tick_job = self.after(IDLE_MS, self._tick)

    def fit(self, content: int, low: int, high: int) -> None:
        """Take what a page leaves after ``content`` pixels, from low to high."""
        self._limits = (content, low, high)
        self._use_page_height(self.master.winfo_height())

    def follow(self, page, *, content: int, low: int, high: int) -> None:
        """Keep the strip in proportion as ``page`` changes height."""

        def on_resize(event) -> None:
            if event.widget is page and self.winfo_exists():
                self._use_page_height(event.height)

        tk.Misc.bind(page, "<Configure>", on_resize, add="+")
        self.fit(content, low, high)

    def _use_page_height(self, page_height: int) -> None:
        if self._limits is None:
            return
        content, low, high = self._limits
        room = max(low, min(high, page_height - content))
        # Less than a drawable strip would only be an empty band.
        height = room if room >= MIN_ROWS * 2 else 1
        if int(self.cget("height")) != height:
            self.configure(height=height)

    def _on_configure(self, event) -> None:
        if (event.width, event.height) != self._size:
            self._size = (event.width, event.height)
            self._schedule_layout()

    def _schedule_layout(self) -> None:
        # Dragging a window edge sends many sizes; draw the last one.
        self._cancel("_layout_job")
        self._layout_job = self.after(30, self._layout)

    def _layout(self) -> None:
        self._layout_job = None
        self._cancel("_tick_job")
        width, height = self._size
        self._zoom = pixel_size(width, height)
        rows = height // self._zoom
        if rows < MIN_ROWS or width < 60:
            self._street = None
            self.delete("all")
            self._item = None
            return
        before = self._street
        self._street = Street(
            -(-width // self._zoom),
            rows,
            light_for_hour(datetime.now().hour),
            self._page,
            self._fox,
        )
        self._shown = tk.PhotoImage(
            master=self,
            width=self._street.w * self._zoom,
            height=rows * self._zoom,
        )
        self.delete("all")
        self._item = self.create_image(0, height, image=self._shown, anchor="sw")
        if before is not None:
            # A resize redraws the street but does not end the fox's ride.
            self._street.t = before.t
            self._ride_wanted = self._ride_wanted or before.ride_x is not None
        if self._ride_wanted:
            self._ride_wanted = False
            self.ride()
        self._draw()
        self._wake()

    def _draw(self) -> None:
        self._small = tk.PhotoImage(
            master=self, data=self._street.frame(), format="ppm"
        )
        self.tk.call(self._shown, "copy", self._small, "-zoom", self._zoom)

    def _tick(self) -> None:
        self._tick_job = None
        delay = HIDDEN_MS
        if self.winfo_viewable():
            self._street.step()
            self._draw()
            if self._street.ride_x is not None:
                delay = RIDE_MS
            else:
                delay = IDLE_MS
                self._idle_steps += 1
                if self._idle_steps > REST_AFTER:
                    return
        self._tick_job = self.after(delay, self._tick)

    def _cancel(self, name: str) -> None:
        job = getattr(self, name)
        setattr(self, name, None)
        if job is not None:
            try:
                self.after_cancel(job)
            except (tk.TclError, ValueError):
                pass

    def _on_destroy(self, event) -> None:
        if event.widget is self:
            self._cancel("_layout_job")
            self._cancel("_tick_job")


def add_street(
    parent, *, fox: bool = False, height: int = 1, page: str | None = None
):
    """A street widget to pack, or None when it cannot be drawn."""
    try:
        return StreetScene(
            parent, page=page or ui_foundation.COLOR_BG, fox=fox, height=height
        )
    except (tk.TclError, AttributeError, TypeError, RuntimeError) as error:
        _LOGGER.debug("Street scene was not created: %s", error)
        return None


def pack_street(page, *, content: int, low: int, high: int, fox: bool = False):
    """Put a street along the foot of ``page``, after what is already packed.

    Packing it last matters: Tk shrinks the last widget first, so a long answer
    or a small window takes the street away and never a button. Returns None when
    it cannot be drawn, and the page then looks as it did without it.
    """
    street = add_street(page, fox=fox, height=low)
    if street is None:
        return None
    try:
        street.pack(side=tk.BOTTOM, fill=tk.X)
        street.follow(page, content=content, low=low, high=high)
    except (tk.TclError, AttributeError, TypeError) as error:
        _LOGGER.debug("Street scene was not placed: %s", error)
        return None
    return street
