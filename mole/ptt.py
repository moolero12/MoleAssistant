"""Hold-to-talk window with a worker that owns capture and recognition."""

import tkinter as tk
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from queue import Empty, SimpleQueue
from threading import Event, Thread
from tkinter.scrolledtext import ScrolledText
from typing import Any

from .telemetry import Outcome, Phase, Recorder, finish_as, phase
from .voice import (
    MAX_RECORDING_SECONDS,
    SpokenReply,
    VoiceError,
    VoiceResponder,
    voice_turn,
)


@dataclass(frozen=True)
class WakeMode:
    listen: Callable[[Event, Event], bool]
    record: Callable[[Event, Event], bytes]
    cue: Callable[[], None] | None = None


def show_ptt(
    record: Callable[[Event, Event], bytes],
    transcribe: Callable[[bytes], str],
    cue: Callable[[], None] | None = None,
    *,
    respond: VoiceResponder | None = None,
    recorder: Recorder | None = None,
    wake: WakeMode | None = None,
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
    wake_label = tk.StringVar(value="Pausar «Oye, Mole»")

    def show_result(text: str) -> None:
        result.configure(state="normal")
        result.delete("1.0", "end")
        result.insert("1.0", text)
        result.configure(state="disabled")

    release, cancel, opened, processing = Event(), Event(), Event(), Event()
    results: SimpleQueue[str | SpokenReply | None | Exception] = SimpleQueue()
    previews: SimpleQueue[str] = SimpleQueue()
    busy = False
    closing = False
    held: str | None = None
    armed = wake is not None
    waking: Event | None = None
    wake_opened = Event()
    wake_results: SimpleQueue[bool | Exception] = SimpleQueue()
    automatic_capture = False

    def run(automatic: WakeMode | None) -> None:
        try:
            with (
                recorder.turn(wake=automatic is not None)
                if recorder is not None
                else nullcontext()
            ):
                capture = record if automatic is None else automatic.record
                if (
                    automatic is not None
                    and automatic.cue is not None
                    and not cancel.is_set()
                ):
                    with phase(Phase.CUE) as prompt:
                        try:
                            automatic.cue()
                        except VoiceError:
                            # The visual prompt stays available when the output device fails.
                            prompt.outcome = Outcome.ERROR

                def capture_command(stop: Event) -> bytes:
                    try:
                        return capture(stop, opened)
                    finally:
                        # The mic is closed while transcription or a VPS request runs.
                        processing.set()

                text = voice_turn(capture_command, transcribe, release, cancel, cue)
                # Commands only run for a completed capture and after the mic is closed.
                if cancel.is_set():
                    finish_as(Outcome.CANCELLED)
                    outcome = None
                else:
                    outcome = (
                        respond(text, previews.put)
                        if text is not None and respond is not None
                        else text
                    )
            results.put(outcome)
        # A failed worker must release the UI even for an unexpected library error.
        except Exception as error:  # noqa: BLE001
            results.put(error)

    def poll() -> None:
        nonlocal busy
        try:
            preview = previews.get_nowait()
        except Empty:
            pass
        else:
            if not closing:
                # Show reply text while synthesis runs on the voice worker.
                show_result(preview)
        try:
            outcome = results.get_nowait()
        except Empty:
            if not closing and not cancel.is_set():
                if processing.is_set():
                    status.set("Micrófono cerrado · Procesando petición…")
                elif opened.is_set() and not release.is_set():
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
            wait_for_wake()

    def begin(automatic: WakeMode | None = None) -> None:
        nonlocal busy, release, automatic_capture
        busy = True
        automatic_capture = automatic is not None
        release = Event()
        cancel.clear()
        opened.clear()
        processing.clear()
        status.set(
            "Activación detectada…" if automatic_capture else "Abriendo el micrófono…"
        )
        show_result("")
        Thread(target=run, args=(automatic,), name="mole-voice").start()
        if not automatic_capture:
            root.after(MAX_RECORDING_SECONDS * 1000, capture_limit, release)
        root.after(30, poll)

    def wait_for_wake() -> None:
        nonlocal waking
        if (
            wake is None
            or not armed
            or closing
            or busy
            or held is not None
            or waking is not None
        ):
            return
        stop = Event()
        waking = stop
        wake_opened.clear()
        status.set("Preparando activación…")

        def listen(mode: WakeMode) -> None:
            try:
                wake_results.put(mode.listen(stop, wake_opened))
            except Exception as error:  # noqa: BLE001
                wake_results.put(error)

        Thread(target=listen, args=(wake,), name="mole-wake").start()
        root.after(30, poll_wake)

    def poll_wake() -> None:
        nonlocal waking
        stop = waking
        if stop is None:
            return
        try:
            detected = wake_results.get_nowait()
        except Empty:
            if wake_opened.is_set() and not stop.is_set():
                status.set("Micrófono abierto · Di «Oye, Mole»")
            root.after(30, poll_wake)
            return
        # A listener publishes only after its stream has closed.
        waking = None
        if closing:
            root.destroy()
        elif held is not None:
            begin()
        elif not stop.is_set() and isinstance(detected, Exception):
            disarm()
            status.set("Micrófono cerrado")
            show_result(
                str(detected)
                if isinstance(detected, VoiceError)
                else "Falló la activación por voz."
            )
        elif not stop.is_set() and detected is True and armed and wake is not None:
            begin(wake)
        else:
            status.set("Micrófono cerrado")
            wait_for_wake()

    def disarm() -> None:
        nonlocal armed
        armed = False
        wake_label.set("Reanudar «Oye, Mole»")
        if waking is not None:
            waking.set()
            status.set("Cerrando el micrófono…")
        if busy and automatic_capture:
            cancel.set()
            release.set()

    def toggle_wake() -> None:
        nonlocal armed
        if armed:
            disarm()
        elif not closing:
            armed = True
            wake_label.set("Pausar «Oye, Mole»")
            wait_for_wake()

    if wake is not None:
        toggle = tk.Button(root, textvariable=wake_label, command=toggle_wake)
        toggle.pack(fill="x", pady=(8, 0))
        toggle.bind("<KeyPress-space>", lambda _: press("space"))
        toggle.bind("<KeyRelease-space>", lambda _: stop("space"))
        toggle.bind("<Return>", lambda _: toggle_wake())

    def press(source: str) -> str:
        nonlocal held
        if held is None and not busy and not closing:
            if source == "mouse":
                button.focus_set()
            held = source
            if waking is None:
                begin()
            else:
                # Manual capture takes priority after the wake stream has stopped.
                waking.set()
        return "break"

    def stop(source: str) -> str:
        nonlocal held
        if source == held:
            held = None
            release.set()
            if busy:
                status.set("Procesando audio…")
            else:
                wait_for_wake()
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
                # Only a held manual capture depends on the window focus.
                if busy and not automatic_capture and not release.is_set():
                    cancel.set()
                    release.set()
                    status.set("Cerrando el micrófono…")

        root.after_idle(cancel_if_unfocused)

    def close() -> None:
        nonlocal closing
        closing = True
        disarm()
        cancel.set()
        release.set()
        if busy or waking is not None:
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
    root.after_idle(wait_for_wake)
    root.mainloop()
