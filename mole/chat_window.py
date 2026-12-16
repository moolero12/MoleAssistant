"""Native conversation view. The controller owns microphone and worker state."""

import sys
import tkinter as tk
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from math import ceil
from pathlib import Path
from tkinter import ttk

from .chat_markdown import markdown_runs
from .desktop_dpi import animations_enabled, desktop_scale
from .timers import countdown
from .voice_indicator import INDICATOR_SIZE, VoiceIndicator, VoiceState
from .window_chrome import style_title_bar

FONT = "Segoe UI"
INK = "#E8F0F7"
MUTED = "#A4B8CA"
SURFACE = "#101926"
PANEL = "#172537"
RAIL = "#121F2F"
CONTROL = "#20354A"
ACCENT = "#A9EDF3"
LINE = "#34485D"
MIC = "#FFCD93"
ICON_DIR = Path(__file__).resolve().parents[1] / "assets" / "desktop"
SIGNALS: dict[VoiceState, tuple[str, str]] = {
    "idle": ("Micrófono cerrado", MUTED),
    "armed": ("Activación por voz", ACCENT),
    "listening": ("Capturando voz", MIC),
    "working": ("Procesando", ACCENT),
    "playing": ("Salida de voz", "#B6C7FF"),
}


def label(
    parent: tk.Misc,
    text: str,
    *,
    size: int = 11,
    bold: bool = False,
    bg: str = SURFACE,
    fg: str = INK,
    textvariable: tk.StringVar | None = None,
) -> tk.Label:
    widget = tk.Label(
        parent,
        text=text,
        bg=bg,
        fg=fg,
        anchor="w",
        font=(FONT, size, "bold" if bold else "normal"),
    )
    if textvariable is not None:
        widget.configure(textvariable=textvariable)
    return widget


def action(
    parent: tk.Misc,
    text: str,
    command: Callable[[], None] | None = None,
    *,
    primary: bool = False,
    scale: float = 1.0,
) -> tk.Button:
    return tk.Button(
        parent,
        text=text,
        command=command or "",
        bg=ACCENT if primary else CONTROL,
        fg="#10232E" if primary else ACCENT,
        activebackground="#D1FBFF" if primary else "#2A4862",
        activeforeground="#10232E" if primary else INK,
        disabledforeground=MUTED,
        font=(FONT, 10, "bold"),
        padx=round(15 * scale),
        pady=round(8 * scale),
        borderwidth=0,
        highlightthickness=1,
        highlightbackground=LINE,
        highlightcolor=ACCENT,
        relief="flat",
        cursor="hand2",
        takefocus=True,
    )


@dataclass
class Message:
    mark: str
    audio: tk.Button | None = None


class ChatWindow:
    def __init__(self, root: tk.Tk, wake_available: bool) -> None:
        self._root = root
        self._fullscreen = False
        self._scale = desktop_scale(root)
        px = self._px
        self._icons: dict[str, tk.PhotoImage] = {}
        for name in ("mole", "microphone", "play", "pause", "fullscreen", "restore"):
            try:
                self._icons[name] = tk.PhotoImage(
                    file=str(ICON_DIR / f"{name}.png"), master=root
                )
            except tk.TclError:
                # The conversation and keyboard shortcuts remain usable in asset-free builds.
                pass
        if brand := self._icons.get("mole"):
            root.iconphoto(True, brand)
        if sys.platform == "win32":
            try:
                root.iconbitmap(str(ICON_DIR / "mole.ico"))
            except tk.TclError:
                pass
        root.title("M.O.L.E. · Asistente de voz")
        style_title_bar(root, PANEL, INK)
        # Scale layout distances alongside Tk fonts, and keep the window on-screen.
        screen_width = root.winfo_screenwidth()
        screen_height = root.winfo_screenheight()
        width = min(px(1240), round(screen_width * 0.94))
        height = min(px(800), round(screen_height * 0.89))
        root.geometry(f"{width}x{height}")
        root.minsize(min(width, px(760)), min(height, px(520)))
        root.configure(bg=SURFACE)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)
        self._counter = 0
        self._history: deque[Message] = deque()
        self._welcome = True

        rail = tk.Frame(root, bg=RAIL, width=px(224))
        rail.grid(row=0, column=0, sticky="ns")
        rail.grid_propagate(False)
        rail.columnconfigure(0, weight=1)
        rail.rowconfigure(1, weight=1)
        identity = tk.Frame(rail, bg=RAIL)
        identity.grid(row=0, column=0, sticky="nw", padx=px(26), pady=(px(29), 0))
        if brand is not None:
            tk.Label(identity, image=brand, bg=RAIL, borderwidth=0).pack(
                anchor="w", pady=(0, px(12))
            )
        wordmark = label(identity, "M.O.L.E.", size=26, bold=True, bg=RAIL)
        wordmark.configure(font=("Bahnschrift", 26, "bold"))
        wordmark.pack(anchor="w")
        label(identity, "Asistente de voz con IA", size=10, bg=RAIL, fg=MUTED).pack(
            anchor="w", pady=(px(3), 0)
        )

        signal = tk.Frame(rail, bg=RAIL)
        signal.grid(row=1, column=0, sticky="ew", padx=px(22))
        self._meter = VoiceIndicator(
            signal, px(INDICATOR_SIZE), RAIL, animate=animations_enabled()
        )
        self._meter.pack()
        self._channel = tk.StringVar()
        channel = label(
            signal, "", size=10, bg=RAIL, fg=MUTED, textvariable=self._channel
        )
        channel.configure(anchor="center")
        channel.pack(fill="x", pady=(px(8), 0))
        self._state: VoiceState | None = None

        info = tk.Frame(rail, bg=RAIL)
        info.grid(row=2, column=0, sticky="ew", padx=px(22), pady=px(24))
        self.wake_label = tk.StringVar(value="Pausar «Oye, Mole»")
        self.wake_button: tk.Button | None = None
        if wake_available:
            self.wake_button = action(info, "", scale=self._scale)
            self.wake_button.configure(textvariable=self.wake_label, padx=px(10))
            self._button_icon(self.wake_button, "pause")
            self.wake_button.pack(fill="x")
        else:
            label(info, "Pulsación manual", size=10, bg=RAIL, fg=MUTED).pack(anchor="w")

        main = tk.Frame(root, bg=SURFACE)
        main.grid(row=0, column=1, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(2, weight=1)
        header = tk.Frame(
            main, bg=PANEL, highlightbackground=LINE, highlightthickness=1
        )
        header.grid(row=0, column=0, sticky="ew")
        heading = tk.Frame(header, bg=PANEL)
        heading.pack(side="left", padx=(px(26), 0), pady=px(12))
        title = label(heading, "Conversación", size=19, bold=True, bg=PANEL)
        title.configure(font=("Bahnschrift", 19, "bold"))
        title.pack(anchor="w")
        self.fullscreen_button = action(
            header, "Pantalla completa", self.toggle_fullscreen, scale=self._scale
        )
        self._button_icon(self.fullscreen_button, "fullscreen")
        self.fullscreen_button.pack(side="right", padx=(px(8), px(21)), pady=px(9))
        self.status = tk.StringVar(value="Micrófono cerrado")
        self._status_label = label(
            heading, "", size=10, bg=PANEL, fg=MUTED, textvariable=self.status
        )
        self._status_label.configure(wraplength=px(265), justify="left")
        self._status_label.pack(anchor="w", pady=(px(3), 0))
        self.set_status("Micrófono cerrado")
        root.bind("<F11>", self._fullscreen_key)
        root.bind("<Escape>", self._restore_key)
        # Ask the window manager to maximize without hiding the window controls.
        if root.tk.call("tk", "windowingsystem") == "x11":
            root.attributes("-zoomed", True)
        else:
            root.state("zoomed")

        self._tasks_panel = tk.Frame(
            main, bg=PANEL, highlightbackground=LINE, highlightthickness=1
        )
        self._tasks_panel.grid(
            row=1, column=0, sticky="ew", padx=(px(26), px(17)), pady=(px(10), 0)
        )
        self._tasks_panel.grid_remove()
        task_header = tk.Frame(self._tasks_panel, bg=PANEL)
        task_header.pack(fill="x", padx=px(12), pady=px(6))
        label(task_header, "Tareas activas", bold=True, bg=PANEL).pack(side="left")
        self._tasks_hint = label(task_header, "", size=10, bg=PANEL, fg=MUTED)
        self._tasks_hint.pack(side="right")
        self._task_rows: dict[int, tuple[tk.Frame, tk.Label]] = {}

        exchange = tk.Frame(main, bg=SURFACE)
        exchange.grid(
            row=2, column=0, sticky="nsew", padx=(px(26), px(17)), pady=px(19)
        )
        exchange.columnconfigure(0, weight=1)
        exchange.rowconfigure(0, weight=1)
        self.transcript = tk.Text(
            exchange,
            wrap="word",
            bg=SURFACE,
            fg=INK,
            font=(FONT, 13),
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            state="disabled",
            padx=px(4),
            pady=px(8),
            spacing1=px(1),
            spacing3=px(3),
            selectbackground="#315C71",
            selectforeground=INK,
            takefocus=True,
        )
        scrollbar = ttk.Style(root)
        # Use a theme whose scrollbar elements can follow the conversation palette.
        scrollbar.theme_use("clam")
        scrollbar.configure(
            "Mole.Vertical.TScrollbar",
            background=CONTROL,
            troughcolor=SURFACE,
            lightcolor=CONTROL,
            darkcolor=CONTROL,
            bordercolor=SURFACE,
            arrowcolor=MUTED,
            arrowsize=px(11),
            borderwidth=0,
        )
        scroll = ttk.Scrollbar(
            exchange,
            orient="vertical",
            command=self.transcript.yview,
            style="Mole.Vertical.TScrollbar",
        )

        def update_scroll(first: float, last: float) -> None:
            start, end = float(first), float(last)
            scroll.set(start, end)
            # Keep the presentation surface clean until the transcript actually overflows.
            if start <= 0 and end >= 1:
                scroll.grid_remove()
            else:
                scroll.grid(row=0, column=1, sticky="ns")

        self.transcript.configure(yscrollcommand=update_scroll)
        self.transcript.grid(row=0, column=0, sticky="nsew")
        self.transcript.bind("<Configure>", self._fit_transcript)
        styles: dict[
            str, dict[str, str | int | bool | tuple[str, int] | tuple[str, int, str]]
        ] = {
            "welcome": {"font": ("Bahnschrift", 29, "bold"), "spacing1": px(32)},
            "hint": {"foreground": MUTED, "spacing3": px(9)},
            "author": {
                "foreground": ACCENT,
                "font": (FONT, 10, "bold"),
                "spacing1": px(11),
            },
            "person": {
                "foreground": MUTED,
                "font": (FONT, 10, "bold"),
                "spacing1": px(11),
            },
            "request": {
                "background": CONTROL,
                "lmargin1": px(12),
                "lmargin2": px(12),
                "rmargin": px(15),
                "spacing1": px(7),
                "spacing3": px(7),
            },
            "heading": {
                "font": (FONT, 16, "bold"),
                "spacing1": px(5),
                "spacing3": px(4),
            },
            "strong": {"font": (FONT, 13, "bold")},
            "em": {"font": (FONT, 13, "italic")},
            "s": {"overstrike": True},
            "code": {"font": ("Consolas", 12), "background": CONTROL},
            "codeblock": {
                "font": ("Consolas", 12),
                "background": CONTROL,
                "lmargin1": px(10),
                "lmargin2": px(10),
            },
            "quote": {"foreground": MUTED, "lmargin1": px(16), "lmargin2": px(16)},
            "list": {"foreground": ACCENT},
            "table": {"background": PANEL, "spacing3": px(4)},
            "link": {"foreground": ACCENT, "underline": True},
            "separator": {"foreground": MUTED},
        }
        for name, options in styles.items():
            self.transcript.tag_configure(name, options)
        self.transcript.configure(state="normal")
        self.transcript.insert("end", "¿En qué te echo una mano?\n", ("welcome",))
        hint = (
            "Di «Oye, Mole» o mantén pulsado el botón para hablar."
            if wake_available
            else "Mantén pulsado el botón para hablar."
        )
        self.transcript.insert("end", hint + "\n", ("hint",))
        self.transcript.insert(
            "end",
            "Prueba «Abre la calculadora» o «Resume las notas del proyecto».",
            ("hint",),
        )
        self.transcript.configure(state="disabled")

        footer = tk.Frame(
            main, bg=PANEL, highlightbackground=LINE, highlightthickness=1
        )
        footer.grid(row=3, column=0, sticky="ew")
        self.talk_button = action(
            footer, "Mantén pulsado para hablar", primary=True, scale=self._scale
        )
        self._button_icon(self.talk_button, "microphone")
        self.talk_button.pack(side="left", padx=(px(26), px(16)), pady=px(17))
        shortcuts = label(
            footer,
            "Espacio: hablar   ·   F11: pantalla completa",
            size=10,
            bg=PANEL,
            fg=MUTED,
        )
        shortcuts.configure(wraplength=px(190), justify="left")
        shortcuts.pack(side="left")

    def show_active_tasks(
        self,
        timers: tuple[tuple[int, int], ...],
        cancel_timer: Callable[[int], None],
    ) -> None:
        if not self._tasks_panel.grid_info():
            self._tasks_panel.grid()
        count = len(timers)
        hint = f"En curso: {count}" if count else "Sin tareas activas"
        if self._tasks_hint.cget("text") != hint:
            self._tasks_hint.configure(text=hint)
        active = {number for number, _ in timers}
        for number in self._task_rows.keys() - active:
            row, _ = self._task_rows.pop(number)
            row.destroy()
        # Keep widgets and keyboard focus while the countdown ticks.
        for number, seconds in timers:
            if number not in self._task_rows:
                row = tk.Frame(self._tasks_panel, bg=PANEL)
                row.pack(fill="x", padx=self._px(12), pady=(0, self._px(5)))
                label(row, f"Temporizador {number}", size=10, bg=PANEL).pack(
                    side="left"
                )
                button = action(
                    row, "Cancelar", partial(cancel_timer, number), scale=self._scale
                )
                button.configure(pady=self._px(3))
                button.pack(side="right")
                remaining = label(row, "", bold=True, bg=PANEL, fg=ACCENT)
                remaining.configure(font=("Consolas", 12, "bold"))
                remaining.pack(side="right", padx=self._px(12))
                self._task_rows[number] = row, remaining
            remaining = self._task_rows[number][1]
            value = countdown(seconds)
            if remaining.cget("text") != value:
                remaining.configure(text=value)

    def _px(self, units: int) -> int:
        return ceil(units * self._scale)

    def _button_icon(self, button: tk.Button, name: str) -> None:
        if icon := self._icons.get(name):
            button.configure(image=icon, compound="left")

    def _fit_transcript(self, event: tk.Event) -> None:
        # Keep summaries readable on a projector or an ultrawide display.
        width = self._px(1120 if self._fullscreen else 940)
        self.transcript.configure(padx=max(self._px(4), (event.width - width) // 2))

    def toggle_fullscreen(self) -> None:
        self._set_fullscreen(not self._fullscreen)

    def _set_fullscreen(self, enabled: bool) -> None:
        self._root.attributes("-fullscreen", enabled)
        self._fullscreen = enabled
        size = 16 if enabled else 13
        self.transcript.configure(
            font=(FONT, size), spacing3=self._px(5 if enabled else 3)
        )
        self.transcript.tag_configure("heading", font=(FONT, size + 3, "bold"))
        self.transcript.tag_configure("strong", font=(FONT, size, "bold"))
        self.transcript.tag_configure("em", font=(FONT, size, "italic"))
        for tag in ("code", "codeblock"):
            self.transcript.tag_configure(tag, font=("Consolas", size - 1))
        self.fullscreen_button.configure(
            text="Salir de pantalla completa" if enabled else "Pantalla completa"
        )
        self._button_icon(
            self.fullscreen_button, "restore" if enabled else "fullscreen"
        )

    def _fullscreen_key(self, _: tk.Event) -> str:
        self.toggle_fullscreen()
        return "break"

    def _restore_key(self, _: tk.Event) -> str | None:
        if self._fullscreen:
            self._set_fullscreen(False)
            return "break"
        return None

    def set_wake_armed(self, armed: bool) -> None:
        self.wake_label.set("Pausar «Oye, Mole»" if armed else "Reanudar «Oye, Mole»")
        if self.wake_button is not None:
            self._button_icon(self.wake_button, "pause" if armed else "play")

    def set_status(self, text: str, state: VoiceState = "idle") -> None:
        if self.status.get() != text:
            self.status.set(text)
        if self._state == state:
            return
        self._state = state
        name, color = SIGNALS[state]
        self._channel.set(name)
        self._status_label.configure(fg=color)
        self._meter.set_state(state, color)

    def _entry(self, author: str, style: str) -> Message:
        self.transcript.configure(state="normal")
        if self._welcome:
            self.transcript.delete("1.0", "end")
            self._welcome = False
        self._counter += 1
        marker = f"entry_{self._counter}"
        self.transcript.mark_set(marker, "end-1c")
        self.transcript.mark_gravity(marker, "left")
        self.transcript.insert("end", f"{author}\n", (style,))
        message = Message(marker)
        self._history.append(message)
        if len(self._history) > 24:
            old = self._history.popleft()
            if old.audio is not None:
                old.audio.destroy()
            self.transcript.delete(old.mark, self._history[0].mark)
            self.transcript.mark_unset(old.mark)
        return message

    def _finish_entry(self) -> None:
        self.transcript.configure(state="disabled")
        self.transcript.see("end")

    def request(self, text: str) -> None:
        self._entry("Tú", "person")
        self.transcript.insert("end", text + "\n", ("request",))
        self._finish_entry()

    def reply(self, text: str, *, audio: bool = True) -> Message:
        message = self._entry("M.O.L.E.", "author")
        for run in markdown_runs(text):
            self.transcript.insert("end", run.text, run.styles)
        if audio:
            message.audio = action(
                self.transcript, "Preparando audio…", scale=self._scale
            )
            message.audio.configure(state="disabled")
            self.transcript.window_create("end", window=message.audio, pady=self._px(3))
        self.transcript.insert("end", "\n")
        self._finish_entry()
        return message

    def audio_state(
        self,
        message: Message,
        text: str,
        play: Callable[[], None] | None = None,
        *,
        icon: str | None = "play",
    ) -> None:
        if message.audio is not None:
            message.audio.configure(
                text=text, state="normal" if play else "disabled", command=play or ""
            )
            if play and icon:
                self._button_icon(message.audio, icon)
            else:
                message.audio.configure(image="")
