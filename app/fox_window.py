"""The fox that cycles along the top of the screen, pulling a word on a small cart.

One borderless window holds the cart, the rope and the fox. On Windows its background
is a color that is not drawn and lets clicks through. That kind of window has no soft
edges, so everything here is pixel art or a plain box.

The window never takes the keyboard. Only a click in the answer box does, and the
keyboard goes back to the learner's own window afterwards.
"""

from __future__ import annotations

import logging
import sys
import time
import tkinter as tk
from tkinter import font as tkfont

import config
import street_scene
import ui_foundation
import windows_desktop
from fox_reminder import Visit

_LOGGER = logging.getLogger(__name__)

SEE_THROUGH = "#FE01FD"  # used nowhere in the drawing
INK = street_scene.INK
ROPE = "#8A6A4C"

READ_SECONDS = 5.0
ANSWER_SECONDS = 20.0
RIGHT_SECONDS = 2.2
WRONG_SECONDS = 4.0
# The pointer on the card or an answer being typed holds the fox, but not for ever.
HOLD_SECONDS = 2.0
HOLD_LIMIT = 60.0

TICK_MS = 20
CROSS_SECONDS = 4.4  # from one edge to the other at riding speed
WHEEL_TICK = 0.08

CART_WHEEL = 7
FOX_WIDTH, FOX_HEIGHT = 26, 30  # art pixels, with room to jump
_GROUND = FOX_HEIGHT - 13
_JUMP = (0, 3, 5, 3)

# The fox faces the way it rides, so its tail is behind it. The lamp stays at home.
_RIDER = tuple(row.replace("A", ".").replace("G", ".")[::-1] for row in street_scene.FOX_RIDING)


def _fox_pixels(turn: int, up: int, riding: bool):
    top = _GROUND - up
    for x, y, w, h, color, _light in street_scene.bike_parts(turn):
        yield int(x + 0.5) + 2, top + y, w, h, color
    bob = 1 if riding and turn % 2 else 0
    for y, row in enumerate(_RIDER):
        for x, key in enumerate(row):
            if key != ".":
                yield x + 1, top - 10 - bob + y, 1, 1, street_scene.FOX_COLORS[key]


def _picture(master, width: int, height: int, scale: int, pixels, hubs=()) -> tk.PhotoImage:
    """Pixel art with a transparent background, at a whole-number scale."""
    small = tk.PhotoImage(master=master, width=width, height=height)
    for left, top in hubs:  # light inside the wheels, so they show on any wallpaper
        small.put(street_scene.CREAM, to=(left + 1, top + 2, left + 6, top + 5))
        small.put(street_scene.CREAM, to=(left + 2, top + 1, left + 5, top + 6))
    for x, y, w, h, color in pixels:
        small.put(color, to=(x, y, x + w, y + h))
    return small.zoom(scale, scale)


def cycling_fox(master: tk.Misc, scale: int) -> tk.PhotoImage:
    """The fox on its bicycle, for a page that introduces it."""
    top = _GROUND - 10
    pixels = [(x, y - top, w, h, color) for x, y, w, h, color in _fox_pixels(0, 0, False)]
    hubs = [(2 + o, _GROUND + 6 - top) for o in (0, 15)]
    return _picture(master, FOX_WIDTH, FOX_HEIGHT - top, scale, pixels, hubs)


class FoxVisit:
    """One visit, from riding in to riding out. ``on_done`` is called once at the end.

    ``still_valid`` is asked before every picture and before an answer is shown. False
    means that the word belongs to a session that has ended: the visit closes at once.
    """

    def __init__(
        self,
        root: tk.Misc,
        visit: Visit,
        *,
        on_done,
        on_menu,
        still_valid=lambda: True,
        clock=time.monotonic,
    ):
        self.visit = visit
        self._on_done = on_done
        self._on_menu = on_menu
        self._still_valid = still_valid
        self._clock = clock
        self._moving = street_scene.motion_allowed()
        self._job = None
        self._entry = None
        self._hint = False
        self._came_from = 0  # the window to give the keyboard back to
        self._jumping = False
        self.phase = "in"  # in, stop, result, out, done

        self.window = window = tk.Toplevel(root, bg=SEE_THROUGH)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        if sys.platform == "win32":
            window.attributes("-transparentcolor", SEE_THROUGH)
        window.bind("<Destroy>", self._on_destroy, add="+")

        # 1.0 at 96 dots per inch.
        self._unit = max(1.0, window.winfo_fpixels("1i") / 96)
        self._scale = max(2, round(3 * self._unit))
        self._canvas = tk.Canvas(window, bg=SEE_THROUGH, bd=0, highlightthickness=0, takefocus=0)
        self._canvas.pack()
        self._make_pictures()
        self._draw_question()

        area = windows_desktop.work_area(window)
        self._left, self._top, self._right = area
        self._x = float(self._left - self._width if self._moving else self._middle())
        self._speed = (self._right - self._left) / CROSS_SECONDS
        self._place()
        window.update_idletasks()
        windows_desktop.never_take_focus(window)
        window.deiconify()
        self._last = self._clock()
        self._stopped_at = self._until = 0.0
        if not self._moving:
            self._stop()
        self._tick()

    # ---------- drawing ----------

    def _px(self, value: float) -> int:
        return round(value * self._unit)

    def _font(self, family: str, size: int, weight: str = "normal"):
        return tkfont.Font(root=self.window, family=family, size=-self._px(size), weight=weight)

    def _make_pictures(self) -> None:
        def fox(turn, up=0, riding=True):
            hubs = [(2 + o, _GROUND - up + 6) for o in (0, 15)]
            return _picture(
                self.window,
                FOX_WIDTH,
                FOX_HEIGHT,
                self._scale,
                _fox_pixels(turn, up, riding),
                hubs,
            )

        self._riding = [fox(turn) for turn in range(4)]
        self._standing = fox(0, riding=False)
        self._jumps = [fox(0, up, riding=False) for up in _JUMP]
        self._wheels = [
            _picture(
                self.window,
                CART_WHEEL,
                CART_WHEEL,
                self._scale,
                street_scene.wheel_parts(turn),
                [(0, 0)],
            )
            for turn in range(4)
        ]
        self._word_font = self._font(ui_foundation.FONT_BRAND[0], 23, "bold")
        self._text_font = self._font(ui_foundation.FONT_BODY[0], 15)
        self._button_font = self._font(ui_foundation.FONT_BODY[0], 14, "bold")

    def _draw_question(self) -> None:
        if self.visit.ask:
            self._draw(self.visit.meaning, None, ui_foundation.COLOR_CARD)
        else:
            self._draw(self.visit.word, self.visit.meaning, ui_foundation.COLOR_CARD)

    def _draw(self, title: str, text: str | None, paper: str) -> None:
        """Lay out the whole train. ``text`` None means: a box to type in."""
        canvas, px = self._canvas, self._px
        canvas.delete("all")
        if self._entry is not None:
            self._entry.master.destroy()
            self._entry = None
        line = self._scale  # the card's outline is one art pixel
        wrap = px(236)
        left, top = line + px(14), line + px(9)

        word = canvas.create_text(
            left, top, anchor="nw", text=title, font=self._word_font,
            fill=ui_foundation.COLOR_TEXT, width=wrap,
        )  # fmt: skip
        _, _, right, bottom = canvas.bbox(word)
        right += px(40)  # room for the close button
        if text is not None:
            item = canvas.create_text(
                left, bottom + px(1), anchor="nw", text=text, font=self._text_font,
                fill=ui_foundation.COLOR_MUTED, width=wrap,
            )  # fmt: skip
            box = canvas.bbox(item)
            right, bottom = max(right, box[2] + px(14)), box[3]
        else:
            form = self._answer_form(paper)
            form.update_idletasks()
            canvas.create_window(left, bottom + px(6), anchor="nw", window=form)
            right = max(right, left + form.winfo_reqwidth() + px(12))
            bottom += px(6) + form.winfo_reqheight()
        right = max(right, line + px(150))
        bottom += px(10)

        wheel = CART_WHEEL * self._scale
        card_height = bottom + line
        # The wheels go under the card, the fox stands on the same ground.
        height = max(card_height + wheel - line, FOX_HEIGHT * self._scale)
        down = height - (card_height + wheel - line)
        canvas.move("all", 0, down)
        self._card = (0, down, right + line, down + card_height)

        outline = canvas.create_polygon(
            *self._cut_corners(0, down, right + line, down + card_height, line), fill=INK
        )
        inside = canvas.create_rectangle(
            line, down + line, right, down + bottom, fill=paper, width=0
        )
        canvas.tag_lower(inside)
        canvas.tag_lower(outline)
        self._cart_wheels = [
            canvas.create_image(x, height - wheel, anchor="nw", image=self._wheels[0])
            for x in (px(18), right + line - px(18) - wheel)
        ]
        for item in self._cart_wheels:
            canvas.tag_lower(item)

        rope_y = height - 9 * self._scale
        fox_x = right + line + px(16)
        canvas.create_rectangle(
            right + line, rope_y, fox_x + 3 * self._scale, rope_y + line, fill=ROPE, width=0
        )
        self._fox = canvas.create_image(
            fox_x, height - FOX_HEIGHT * self._scale, anchor="nw", image=self._standing
        )
        canvas.tag_bind(self._fox, "<Button-1>", self._ask_menu)
        canvas.tag_bind(self._fox, "<Button-3>", self._ask_menu)
        self._draw_close(right - px(20), down + line + px(20), paper)

        self._width = fox_x + FOX_WIDTH * self._scale
        self._height = height
        canvas.configure(width=self._width, height=height)

    @staticmethod
    def _cut_corners(x0, y0, x1, y1, cut):
        return (
            x0 + cut, y0, x1 - cut, y0, x1 - cut, y0 + cut, x1, y0 + cut,
            x1, y1 - cut, x1 - cut, y1 - cut, x1 - cut, y1, x0 + cut, y1,
            x0 + cut, y1 - cut, x0, y1 - cut, x0, y0 + cut, x0 + cut, y0 + cut,
        )  # fmt: skip

    def _draw_close(self, x: int, y: int, paper: str) -> None:
        canvas, arm, reach = self._canvas, self._px(5), self._px(16)
        # A box in the card's own color: the whole corner can be clicked, not two thin lines.
        canvas.create_rectangle(
            x - reach, y - reach, x + reach, y + reach, width=0, fill=paper, tags="close"
        )
        for a, b in ((-arm, arm), (arm, -arm)):
            canvas.create_line(
                x + a, y - arm, x + b, y + arm, width=self._px(2),
                fill=ui_foundation.COLOR_MUTED, tags="close",
            )  # fmt: skip
        canvas.tag_bind("close", "<Button-1>", lambda _event: self.leave())

    def _answer_form(self, paper: str) -> tk.Frame:
        form = tk.Frame(self._canvas, bg=paper)
        self._entry = entry = tk.Entry(
            form,
            width=16,
            font=self._text_font,
            bg=ui_foundation.COLOR_FIELD,
            fg=ui_foundation.COLOR_TEXT,
            insertbackground=ui_foundation.COLOR_TEXT,
            relief="flat",
            highlightthickness=2,
            highlightbackground=ui_foundation.COLOR_SCROLLBAR,
            highlightcolor=ui_foundation.COLOR_PRIMARY,
        )
        # Says which language to answer in, until the box is clicked.
        entry.insert(0, config.language_name(self.visit.language_code))
        entry.configure(fg=ui_foundation.COLOR_MUTED)
        self._hint = True
        entry.pack(side=tk.LEFT, ipady=self._px(5))
        entry.bind("<Button-1>", self._take_keyboard)
        entry.bind("<Return>", self._submit)
        entry.bind("<KP_Enter>", self._submit)
        entry.bind("<Escape>", lambda _event: self.leave())
        entry.bind("<Key>", self._keep_waiting, add="+")
        send = tk.Label(
            form,
            text=config.ui("Gửi", "Send"),
            font=self._button_font,
            bg=ui_foundation.COLOR_PRIMARY,
            fg=ui_foundation.COLOR_ON_PRIMARY,
            padx=self._px(12),
            cursor="hand2",
        )
        send.pack(side=tk.LEFT, fill=tk.Y, padx=(self._px(6), 0))
        send.bind("<Button-1>", self._submit)
        return form

    # ---------- the learner ----------

    def _clear_hint(self) -> None:
        if self._hint:
            self._hint = False
            self._entry.delete(0, tk.END)
            self._entry.configure(fg=ui_foundation.COLOR_TEXT)

    def _take_keyboard(self, _event=None) -> None:
        self._clear_hint()
        if not self._came_from:
            self._came_from = windows_desktop.foreground_window()
        self._entry.focus_force()
        self._keep_waiting()

    def _give_keyboard_back(self) -> None:
        handle, self._came_from = self._came_from, 0
        windows_desktop.return_to(handle)

    def _keep_waiting(self, _event=None) -> None:
        self._stopped_at = self._clock()

    def _submit(self, _event=None) -> str:
        if not self._still_valid():
            self.close()
        elif self.phase in ("in", "stop") and self._entry is not None:
            answer = "" if self._hint else self._entry.get().strip()
            if answer:
                self._show_result(self.visit.accepts(answer))
            else:
                self._take_keyboard()
        return "break"

    def _show_result(self, right: bool) -> None:
        self._give_keyboard_back()
        if right:
            text = config.ui("Đúng rồi!", "That's right!")
        else:
            text = config.ui("Đáp án là từ này nhé", "This was the word")
        paper = ui_foundation.COLOR_OK_SOFT if right else ui_foundation.COLOR_WARM
        centre = self._x + self._width / 2
        self._draw(self.visit.word, text, paper)
        self._x = centre - self._width / 2
        self._place()
        self._jumping = right and self._moving
        self.phase = "result"
        self._until = self._clock() + (RIGHT_SECONDS if right else WRONG_SECONDS)

    def _ask_menu(self, event) -> None:
        self._on_menu(event.x_root, event.y_root)

    def leave(self) -> None:
        """Ride off. Used for "skip" and when nobody answers."""
        if self.phase in ("out", "done"):
            return
        self._give_keyboard_back()
        self._jumping = False
        self.phase = "out"
        if not self._moving:
            self.close()

    def close(self) -> None:
        """Gone at once: a full-screen app, a study session or the end of the app."""
        try:
            self.window.destroy()
        except tk.TclError:
            pass

    # ---------- the ride ----------

    def _middle(self) -> float:
        return self._left + (self._right - self._left - self._width) / 2

    def _place(self) -> None:
        self.window.geometry(
            f"{self._width}x{self._height}+{round(self._x)}+{self._top + self._px(10)}"
        )

    def _stop(self) -> None:
        self.phase = "stop"
        self._x = self._middle()
        self._place()
        self._stopped_at = self._clock()
        self._until = self._stopped_at + (ANSWER_SECONDS if self.visit.ask else READ_SECONDS)

    def _held(self) -> bool:
        x = self.window.winfo_pointerx() - self.window.winfo_rootx()
        y = self.window.winfo_pointery() - self.window.winfo_rooty()
        x0, y0, x1, y1 = self._card
        if x0 <= x < x1 and y0 <= y < y1:
            return True
        return self._entry is not None and self._entry.focus_displayof() is self._entry

    def _tick(self) -> None:
        if not self._still_valid():
            self.close()
            return
        now = self._clock()
        passed, self._last = min(now - self._last, 0.1), now
        if self.phase in ("in", "out"):
            self._x += self._speed * passed
            if self.phase == "in" and self._x >= self._middle():
                self._stop()
            elif self._x >= self._right:
                self.close()
                return
            else:
                self._place()
        elif self.phase == "stop":
            if now - self._stopped_at < HOLD_LIMIT and self._held():
                self._until = max(self._until, now + HOLD_SECONDS)
            if now >= self._until:
                self.leave()
        elif now >= self._until:
            self.leave()
        if self.phase == "done":
            return
        self._show_frame(int(now / WHEEL_TICK))
        self._job = self.window.after(TICK_MS, self._tick)

    def _show_frame(self, count: int) -> None:
        riding = self.phase in ("in", "out")
        fox = self._standing
        if riding:
            fox = self._riding[count % 4]
        elif self._jumping:
            fox = self._jumps[count % 4]
        self._canvas.itemconfigure(self._fox, image=fox)
        for item in self._cart_wheels:
            self._canvas.itemconfigure(item, image=self._wheels[count % 4 if riding else 0])

    def _on_destroy(self, event) -> None:
        if event.widget is not self.window or self.phase == "done":
            return
        self.phase = "done"
        if self._job is not None:
            try:
                self.window.after_cancel(self._job)
            except tk.TclError:
                pass
        self._on_done()
