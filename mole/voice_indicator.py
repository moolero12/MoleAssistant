"""Draw the voice signal at native pixel density and animate active states."""

import tkinter as tk
from math import sin, tau
from time import monotonic
from typing import Literal

VoiceState = Literal["idle", "armed", "listening", "working", "playing"]
INDICATOR_SIZE = 166
FRAME_MS = 33
ACTIVE = frozenset({"listening", "working", "playing"})
TRACK = "#294358"
RECESS = "#16283A"


class VoiceIndicator(tk.Canvas):
    def __init__(
        self, parent: tk.Misc, size: int, background: str, *, animate: bool
    ) -> None:
        super().__init__(
            parent, width=size, height=size, bg=background, highlightthickness=0
        )
        self._size = size
        self._animate = animate
        self._state: VoiceState = "idle"
        self._color = "#A4B8CA"
        self._started = monotonic()
        self._frame: str | None = None
        self.bind("<Map>", self._refresh)
        self.bind("<Unmap>", self._stop)
        self.bind("<Destroy>", self._stop)

    def set_state(self, state: VoiceState, color: str) -> None:
        self._state = state
        self._color = color
        self._started = monotonic()
        self._refresh()

    def _stop(self, _: tk.Event | None = None) -> None:
        if self._frame is not None:
            self.after_cancel(self._frame)
            self._frame = None

    def _refresh(self, _: tk.Event | None = None) -> None:
        self._stop()
        self._tick()

    def _tick(self) -> None:
        self._frame = None
        moving = self._animate and self._state in ACTIVE and self.winfo_ismapped()
        self._draw(monotonic() - self._started if moving else 0)
        if moving:
            self._frame = self.after(FRAME_MS, self._tick)

    def _draw(self, elapsed: float) -> None:
        self.delete("all")
        scale = self._size / INDICATOR_SIZE
        center = self._size / 2

        def ring(radius: float) -> tuple[float, float, float, float]:
            low = center - radius * scale
            high = center + radius * scale
            return low, low, high, high

        self.create_oval(*ring(73), outline=TRACK, width=scale)
        self.create_oval(*ring(57), outline=TRACK, fill=RECESS, width=scale)
        # Activity is expressed by shape and motion as well as color.
        if self._state == "working":
            rotation = -elapsed * 145
            for angle, extent in ((25, 82), (205, 48)):
                self.create_arc(
                    *ring(73),
                    start=rotation + angle,
                    extent=extent,
                    style="arc",
                    outline=self._color,
                    width=3 * scale,
                )
            for index in range(3):
                x = center + (index - 1) * 17 * scale
                y = center + 3 * scale * sin(elapsed * tau * 1.6 - index * 0.9)
                radius = 3 * scale
                self.create_oval(
                    x - radius,
                    y - radius,
                    x + radius,
                    y + radius,
                    fill=self._color,
                    outline="",
                )
            return

        bars = {
            "idle": (3, 5, 6, 5, 3),
            "armed": (5, 11, 19, 11, 5),
            "listening": (14, 30, 44, 34, 20),
            "playing": (18, 30, 40, 30, 18),
        }[self._state]
        if self._state != "idle":
            for angle in (30, 210):
                self.create_arc(
                    *ring(73),
                    start=angle,
                    extent=48,
                    outline=self._color,
                    style="arc",
                    width=2 * scale,
                )
        frequency = 2.0 if self._state == "listening" else 1.4
        for index, height in enumerate(bars):
            envelope = (
                0.82 + 0.35 * sin(elapsed * tau * frequency - index * 0.95)
                if self._state in ACTIVE
                else 1.0
            )
            x = center + (index - 2) * 12 * scale
            half = height * envelope * scale / 2
            self.create_line(
                x,
                center - half,
                x,
                center + half,
                fill=self._color,
                width=3.5 * scale,
                capstyle="round",
            )
