"""Native conversation view. The controller owns microphone and worker state."""

import tkinter as tk
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from tkinter import ttk

from .chat_markdown import markdown_runs

FONT = "Segoe UI"
INK = "#211C32"
MUTED = "#625B76"
SURFACE = "#F8F7FC"
WHITE = "#FFFFFF"
RAIL = "#19142B"
LAVENDER = "#EBE4FF"
PURPLE = "#5C3BB8"
LINE = "#E7E1F1"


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
) -> tk.Button:
    return tk.Button(
        parent,
        text=text,
        command=command or "",
        bg=PURPLE if primary else LAVENDER,
        fg=WHITE if primary else PURPLE,
        activebackground="#493093" if primary else "#DDD0FF",
        activeforeground=WHITE if primary else INK,
        disabledforeground="#777085",
        font=(FONT, 10, "bold"),
        padx=15,
        pady=8,
        borderwidth=0,
        highlightthickness=1,
        highlightbackground=LINE,
        highlightcolor=PURPLE,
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
        root.title("M.O.L.E. · Asistente de voz")
        root.geometry("1080x735")
        root.minsize(760, 520)
        root.configure(bg=SURFACE)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)
        self._counter = 0
        self._history: deque[Message] = deque()
        self._welcome = True

        rail = tk.Frame(root, bg=RAIL, width=202)
        rail.grid(row=0, column=0, sticky="ns")
        rail.grid_propagate(False)
        rail.columnconfigure(0, weight=1)
        rail.rowconfigure(1, weight=1)
        identity = tk.Frame(rail, bg=RAIL)
        identity.grid(row=0, column=0, sticky="nw", padx=23, pady=(28, 0))
        mark = tk.Canvas(identity, width=48, height=48, bg=RAIL, highlightthickness=0)
        mark.pack(anchor="w", pady=(0, 15))
        mark.create_oval(2, 2, 46, 46, fill="#794EE2", outline="")
        for x, height in zip((14, 20, 26, 32, 38), (5, 12, 19, 11, 5), strict=True):
            mark.create_line(
                x,
                24 - height / 2,
                x,
                24 + height / 2,
                fill=WHITE,
                width=2,
                capstyle="round",
            )
        label(identity, "M.O.L.E.", size=22, bold=True, bg=RAIL, fg=WHITE).pack(
            anchor="w"
        )
        label(identity, "Asistente de voz", size=10, bg=RAIL, fg="#BDB0D6").pack(
            anchor="w", pady=(3, 0)
        )
        info = tk.Frame(rail, bg=RAIL)
        info.grid(row=2, column=0, sticky="sw", padx=23, pady=24)
        label(info, "Entrada de voz", bold=True, bg=RAIL, fg=WHITE).pack(anchor="w")
        self.wake_label = tk.StringVar(value="Pausar «Oye, Mole»")
        self.wake_button: tk.Button | None = None
        if wake_available:
            self.wake_button = action(info, "")
            self.wake_button.configure(textvariable=self.wake_label)
            self.wake_button.pack(anchor="w", pady=(10, 0))
        else:
            label(info, "Pulsación manual", size=10, bg=RAIL, fg="#BDB0D6").pack(
                anchor="w", pady=(5, 0)
            )

        main = tk.Frame(root, bg=SURFACE)
        main.grid(row=0, column=1, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)
        header = tk.Frame(
            main, bg=WHITE, highlightbackground=LINE, highlightthickness=1
        )
        header.grid(row=0, column=0, sticky="ew")
        label(header, "Conversación", size=19, bold=True, bg=WHITE).pack(
            side="left", padx=26, pady=15
        )
        self.status = tk.StringVar(value="Micrófono cerrado")
        label(header, "", size=10, bg=WHITE, fg=MUTED, textvariable=self.status).pack(
            side="right", padx=23
        )

        exchange = tk.Frame(main, bg=SURFACE)
        exchange.grid(row=1, column=0, sticky="nsew", padx=(26, 17), pady=19)
        self.transcript = tk.Text(
            exchange,
            wrap="word",
            bg=SURFACE,
            fg=INK,
            font=(FONT, 12),
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            state="disabled",
            padx=4,
            pady=8,
            spacing1=1,
            spacing3=3,
            selectbackground=LAVENDER,
            selectforeground=INK,
            takefocus=True,
        )
        scroll = ttk.Scrollbar(
            exchange, orient="vertical", command=self.transcript.yview
        )
        self.transcript.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.transcript.pack(side="left", fill="both", expand=True)
        styles: dict[
            str, dict[str, str | int | bool | tuple[str, int] | tuple[str, int, str]]
        ] = {
            "welcome": {"font": (FONT, 26, "bold"), "spacing1": 21},
            "hint": {"foreground": MUTED, "spacing3": 9},
            "author": {
                "foreground": PURPLE,
                "font": (FONT, 10, "bold"),
                "spacing1": 11,
            },
            "person": {"foreground": MUTED, "font": (FONT, 10, "bold"), "spacing1": 11},
            "request": {
                "background": LAVENDER,
                "lmargin1": 12,
                "lmargin2": 12,
                "rmargin": 15,
                "spacing1": 7,
                "spacing3": 7,
            },
            "heading": {"font": (FONT, 15, "bold"), "spacing1": 5, "spacing3": 4},
            "strong": {"font": (FONT, 12, "bold")},
            "em": {"font": (FONT, 12, "italic")},
            "s": {"overstrike": True},
            "code": {"font": ("Consolas", 11), "background": LAVENDER},
            "codeblock": {
                "font": ("Consolas", 11),
                "background": LAVENDER,
                "lmargin1": 10,
                "lmargin2": 10,
            },
            "quote": {"foreground": MUTED, "lmargin1": 16, "lmargin2": 16},
            "list": {"foreground": PURPLE},
            "table": {"background": "#F0EBFC", "spacing3": 4},
            "link": {"foreground": PURPLE, "underline": True},
            "separator": {"foreground": "#796995"},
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
            main, bg=WHITE, highlightbackground=LINE, highlightthickness=1
        )
        footer.grid(row=2, column=0, sticky="ew")
        self.talk_button = action(footer, "Mantén pulsado para hablar", primary=True)
        self.talk_button.pack(side="left", padx=(26, 16), pady=17)
        label(
            footer, "Atajo: mantén pulsado Espacio", size=10, bg=WHITE, fg=MUTED
        ).pack(side="left")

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
            message.audio = action(self.transcript, "Preparando audio…")
            message.audio.configure(state="disabled")
            self.transcript.window_create("end", window=message.audio, pady=3)
        self.transcript.insert("end", "\n")
        self._finish_entry()
        return message

    def audio_state(
        self, message: Message, text: str, play: Callable[[], None] | None = None
    ) -> None:
        if message.audio is not None:
            message.audio.configure(
                text=text, state="normal" if play else "disabled", command=play or ""
            )
