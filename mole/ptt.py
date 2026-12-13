"""Hold-to-talk window with a worker that owns capture and recognition."""

import tkinter as tk
from collections.abc import Callable
from contextlib import nullcontext
from queue import Empty, SimpleQueue
from threading import Event, Thread
from tkinter.scrolledtext import ScrolledText
from typing import Any

from .telemetry import Outcome, Recorder, finish_as
from .voice import MAX_RECORDING_SECONDS, SpokenReply, VoiceError, voice_turn


def show_ptt(
    record: Callable[[Event, Event], bytes],
    transcribe: Callable[[bytes], str],
    cue: Callable[[], None] | None = None,
    *,
    respond: Callable[[str], SpokenReply] | None = None,
    recorder: Recorder | None = None,
) -> None:
    root = tk.Tk()
    root.title("M.O.L.E. · Voz")
    root.minsize(460, 270)
    root.configure(padx=22, pady=18)
    status = tk.StringVar(value="Micrófono cerrado")
    tk.Label(
        root,
        text=f"Mantén pulsado el botón o Espacio. Límite de {MAX_RECORDING_SECONDS} s.",
    ).pack(anchor="w")
    button = tk.Button(root, text="Mantén pulsado para hablar", takefocus=True)
    button.pack(fill="x", pady=12)
    tk.Label(root, textvariable=status, anchor="w").pack(fill="x")
    # Keep long remote summaries readable without growing the window indefinitely.
    result = ScrolledText(root, width=64, height=10, wrap="word", state="disabled")
    result.pack(fill="both", expand=True, pady=(8, 0))

    def show_result(text: str) -> None:
        result.configure(state="normal")
        result.delete("1.0", "end")
        result.insert("1.0", text)
        result.configure(state="disabled")

    release, cancel, opened = Event(), Event(), Event()
    results: SimpleQueue[str | SpokenReply | None | Exception] = SimpleQueue()
    busy = False
    closing = False
    held: str | None = None

    def run() -> None:
        try:
            with recorder.turn() if recorder is not None else nullcontext():
                text = voice_turn(
                    lambda stop: record(stop, opened), transcribe, release, cancel, cue
                )
                # Commands only run for a completed capture and after the mic is closed.
                if cancel.is_set():
                    finish_as(Outcome.CANCELLED)
                    outcome = None
                else:
                    outcome = respond(text) if text and respond is not None else text
            results.put(outcome)
        # A failed worker must release the UI even for an unexpected library error.
        except Exception as error:  # noqa: BLE001
            results.put(error)

    def poll() -> None:
        nonlocal busy
        try:
            outcome = results.get_nowait()
        except Empty:
            if opened.is_set() and not release.is_set() and not closing:
                status.set("Escuchando…")
            root.after(30, poll)
            return
        busy = False
        if closing:
            root.destroy()
        else:
            status.set("Micrófono cerrado")
            if isinstance(outcome, VoiceError):
                show_result(str(outcome))
            elif isinstance(outcome, Exception):
                show_result(f"Fallo del motor de voz ({type(outcome).__name__}).")
            elif outcome is None:
                show_result("Captura cancelada.")
            elif isinstance(outcome, SpokenReply):
                show_result(outcome.text)
                if outcome.close:
                    close()
            else:
                show_result(outcome or "No he detectado voz.")

    def press(source: str) -> str:
        nonlocal busy, held, release
        if held is None and not busy and not closing:
            if source == "mouse":
                button.focus_set()
            held, busy = source, True
            release = Event()
            cancel.clear()
            opened.clear()
            status.set("Abriendo el micrófono…")
            show_result("")
            Thread(target=run, name="mole-voice").start()
            root.after(MAX_RECORDING_SECONDS * 1000, capture_limit, release)
            root.after(30, poll)
        return "break"

    def stop(source: str) -> str:
        nonlocal held
        if source == held:
            held = None
            release.set()
            if busy:
                status.set("Procesando audio…")
        return "break"

    def capture_limit(signal: Event) -> None:
        if signal is release and busy and not release.is_set():
            release.set()
            status.set("Procesando audio…")

    def focus_changed(_: Any) -> None:
        def cancel_if_unfocused() -> None:
            nonlocal held
            if not closing and root.focus_displayof() is None:
                held = None
                if busy and not release.is_set():
                    cancel.set()
                    release.set()
                    status.set("Cerrando el micrófono…")

        root.after_idle(cancel_if_unfocused)

    def close() -> None:
        nonlocal closing
        closing = True
        cancel.set()
        release.set()
        if busy:
            status.set("Cerrando…")
        else:
            root.destroy()

    root.bind("<KeyPress-space>", lambda _: press("space"))
    root.bind("<KeyRelease-space>", lambda _: stop("space"))
    button.bind("<KeyPress-space>", lambda _: press("space"))
    button.bind("<KeyRelease-space>", lambda _: stop("space"))
    result.bind("<KeyPress-space>", lambda _: press("space"))
    result.bind("<KeyRelease-space>", lambda _: stop("space"))
    button.bind("<ButtonPress-1>", lambda _: press("mouse"))
    button.bind("<ButtonRelease-1>", lambda _: stop("mouse"))
    root.bind("<FocusOut>", focus_changed)
    root.protocol("WM_DELETE_WINDOW", close)
    root.mainloop()
