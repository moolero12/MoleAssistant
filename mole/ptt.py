"""Hold-to-talk window with a worker that owns capture and recognition."""

import tkinter as tk
from collections import deque
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass, replace
from queue import Empty, SimpleQueue
from threading import Event, Thread
from typing import Any

from .chat_window import ChatWindow, Message
from .desktop_dpi import enable_native_dpi
from .telemetry import Outcome, Phase, Recorder, active_traceparent, finish_as, phase
from .timers import Timers
from .voice import (
    MAX_RECORDING_SECONDS,
    SpokenReply,
    StreamPlayback,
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
    respond_confirmation: VoiceResponder | None = None,
    record_answer: Callable[[Event, Event], bytes] | None = None,
    transcribe_approval: Callable[[bytes], str] | None = None,
    recorder: Recorder | None = None,
    wake: WakeMode | None = None,
    timers: Timers | None = None,
    timer_notice: Callable[[int], SpokenReply] | None = None,
) -> None:
    enable_native_dpi()
    root = tk.Tk()
    view = ChatWindow(root, wake is not None)
    button = view.talk_button

    release, cancel, opened, processing = Event(), Event(), Event(), Event()
    results: SimpleQueue[str | SpokenReply | None | Exception] = SimpleQueue()
    requests: SimpleQueue[str] = SimpleQueue()
    previews: SimpleQueue[str] = SimpleQueue()
    playback_results: SimpleQueue[bool] = SimpleQueue()
    current: Message | None = None
    queued_playback: tuple[Message, StreamPlayback] | None = None
    playback_stop: Event | None = None
    busy = False
    closing = False
    held: str | None = None
    armed = wake is not None
    waking: Event | None = None
    wake_opened = Event()
    wake_results: SimpleQueue[bool | Exception] = SimpleQueue()
    automatic_capture = False
    confirming_capture = False
    timer_audio: deque[tuple[Message, StreamPlayback]] = deque()

    def run(
        automatic: WakeMode | None, confirmation: bool, approval_required: bool
    ) -> None:
        try:
            with (
                recorder.turn(wake=automatic is not None)
                if recorder is not None
                else nullcontext()
            ):
                capture = record if automatic is None else automatic.record
                if confirmation and record_answer is not None:
                    capture = record_answer
                if (
                    automatic is not None
                    and automatic.cue is not None
                    and not cancel.is_set()
                    and not confirmation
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

                recognition = (
                    transcribe_approval
                    if approval_required and transcribe_approval is not None
                    else transcribe
                )
                text = voice_turn(capture_command, recognition, release, cancel, cue)
                # Commands only run for a completed capture and after the mic is closed.
                if cancel.is_set():
                    finish_as(Outcome.CANCELLED)
                    outcome = None
                else:
                    if text:
                        requests.put(text)
                    responder = respond_confirmation if confirmation else respond
                    outcome = (
                        responder(text, previews.put)
                        if text is not None and responder is not None
                        else text
                    )
                    if isinstance(outcome, SpokenReply) and outcome.stream is not None:
                        outcome = replace(outcome, traceparent=active_traceparent())
            results.put(outcome)
        # A failed worker must release the UI even for an unexpected library error.
        except Exception as error:  # noqa: BLE001
            results.put(error)

    def poll() -> None:
        nonlocal busy, current
        while not requests.empty():
            request = requests.get_nowait()
            if not closing:
                view.request(request)
        try:
            preview = previews.get_nowait()
        except Empty:
            pass
        else:
            if not closing:
                current = view.reply(preview)
        try:
            outcome = results.get_nowait()
        except Empty:
            if not closing and not cancel.is_set():
                if current is not None:
                    view.set_status("Micrófono cerrado · Preparando audio…", "working")
                elif processing.is_set():
                    view.set_status(
                        "Micrófono cerrado · Procesando petición…", "working"
                    )
                elif opened.is_set() and not release.is_set():
                    status = (
                        "Esperando tu respuesta…"
                        if confirming_capture
                        else "Escuchando…"
                    )
                    view.set_status(status, "listening")
            root.after(30, poll)
            return
        busy = False
        if closing:
            root.destroy()
        else:
            view.set_status("Micrófono cerrado")
            if current is not None and not isinstance(outcome, SpokenReply):
                view.audio_state(current, "Audio no disponible")
            if isinstance(outcome, VoiceError):
                view.reply(str(outcome), audio=False)
            elif isinstance(outcome, Exception):
                view.reply(
                    f"Fallo del motor de voz ({type(outcome).__name__}).", audio=False
                )
            elif outcome is None:
                view.reply("Captura cancelada.", audio=False)
            elif isinstance(outcome, SpokenReply):
                message = current or view.reply(outcome.text)
                stream = outcome.stream
                if stream is not None:
                    # Let Tk paint the Markdown before starting the audio worker.
                    busy = True
                    root.after_idle(
                        lambda: begin_playback(
                            message,
                            stream,
                            close_after=outcome.close,
                            confirmation=outcome.confirmation,
                            approval_required=outcome.approval_required,
                            narration_of=outcome.traceparent,
                        )
                    )
                    return
                view.audio_state(message, "Audio no disponible")
                if outcome.close:
                    close()
                    return
                if outcome.confirmation and begin_confirmation(
                    outcome.approval_required
                ):
                    return
            else:
                view.reply(outcome or "No he detectado voz.", audio=False)
            wait_for_wake()

    def begin(
        automatic: WakeMode | None = None,
        *,
        confirmation: bool = False,
        approval_required: bool = False,
    ) -> None:
        nonlocal busy, release, automatic_capture, confirming_capture, current
        busy = True
        current = None
        automatic_capture = automatic is not None
        confirming_capture = confirmation
        release = Event()
        cancel.clear()
        opened.clear()
        processing.clear()
        view.set_status(
            "Activación detectada…"
            if automatic_capture and not confirmation
            else "Abriendo el micrófono…",
            "working",
        )
        Thread(
            target=run,
            args=(automatic, confirmation, approval_required),
            name="mole-voice",
        ).start()
        if not automatic_capture:
            root.after(MAX_RECORDING_SECONDS * 1000, capture_limit, release)
        root.after(30, poll)

    def begin_confirmation(approval_required: bool) -> bool:
        if wake is None or not armed or respond_confirmation is None:
            return False
        # A confirmation gets one bounded input turn, after the output worker exits.
        begin(wake, confirmation=True, approval_required=approval_required)
        return True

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
        view.set_status("Preparando activación…", "working")

        def listen(mode: WakeMode) -> None:
            try:
                wake_results.put(mode.listen(stop, wake_opened))
            except Exception as error:  # noqa: BLE001
                wake_results.put(error)

        Thread(target=listen, args=(wake,), name="mole-wake").start()
        root.after(30, poll_wake)

    def poll_wake() -> None:
        nonlocal waking, queued_playback
        stop = waking
        if stop is None:
            return
        try:
            detected = wake_results.get_nowait()
        except Empty:
            if wake_opened.is_set() and not stop.is_set():
                view.set_status("Di «Oye, Mole»", "armed")
            root.after(30, poll_wake)
            return
        # A listener publishes only after its stream has closed.
        waking = None
        if closing:
            root.destroy()
        elif queued_playback is not None:
            message, play = queued_playback
            queued_playback = None
            begin_playback(message, play)
        elif held is not None:
            begin()
        elif not stop.is_set() and isinstance(detected, Exception):
            disarm()
            view.set_status("Micrófono cerrado")
            view.reply(
                str(detected)
                if isinstance(detected, VoiceError)
                else "Falló la activación por voz.",
                audio=False,
            )
        elif not stop.is_set() and detected is True and armed and wake is not None:
            begin(wake)
        else:
            view.set_status("Micrófono cerrado")
            wait_for_wake()

    def disarm() -> None:
        nonlocal armed
        armed = False
        view.set_wake_armed(False)
        if waking is not None:
            waking.set()
            view.set_status("Cerrando el micrófono…", "working")
        if busy and automatic_capture:
            cancel.set()
            release.set()

    def toggle_wake() -> None:
        nonlocal armed
        if armed:
            disarm()
        elif not closing:
            armed = True
            view.set_wake_armed(True)
            wait_for_wake()

    if view.wake_button is not None:
        view.wake_button.configure(command=toggle_wake)

    def offer_playback(message: Message, play: StreamPlayback) -> None:
        view.audio_state(
            message,
            "Reproducir audio",
            lambda: request_playback(message, play),
        )

    def request_playback(message: Message, play: StreamPlayback) -> None:
        nonlocal queued_playback, busy
        if busy or closing or held is not None:
            return
        busy = True
        if waking is not None:
            # Only start the output after the wake worker has closed its input stream.
            queued_playback = (message, play)
            waking.set()
            view.set_status("Cerrando el micrófono…", "working")
        else:
            begin_playback(message, play)

    def begin_playback(
        message: Message,
        play: StreamPlayback,
        *,
        close_after: bool = False,
        confirmation: bool = False,
        approval_required: bool = False,
        narration_of: str | None = None,
    ) -> None:
        nonlocal playback_stop
        stop = Event()
        started = Event()
        playback_stop = stop
        if closing:
            stop.set()
        view.set_status("Micrófono cerrado · Preparando audio…", "working")
        view.audio_state(message, "Detener audio", stop.set, icon=None)

        def run_playback() -> None:
            try:
                with (
                    recorder.turn(narration_of=narration_of)
                    if recorder is not None
                    else nullcontext(),
                    phase(Phase.PLAYBACK) as playback,
                ):
                    if not stop.is_set():
                        play(stop, started.set)
                    if stop.is_set():
                        playback.outcome = Outcome.CANCELLED
                        finish_as(Outcome.CANCELLED)
            except Exception:  # noqa: BLE001
                playback_results.put(False)
            else:
                playback_results.put(True)

        def poll_playback() -> None:
            nonlocal busy, playback_stop
            try:
                played = playback_results.get_nowait()
            except Empty:
                if not closing and stop.is_set():
                    view.set_status("Deteniendo audio…", "working")
                elif not closing and started.is_set():
                    view.set_status("Micrófono cerrado · Reproduciendo", "playing")
                root.after(30, poll_playback)
                return
            busy = False
            playback_stop = None
            if closing:
                root.destroy()
                return
            if close_after:
                close()
                return
            view.set_status("Micrófono cerrado")
            if played or stop.is_set():
                offer_playback(message, play)
            else:
                view.audio_state(
                    message,
                    "Reintentar audio",
                    lambda: request_playback(message, play),
                )
            if confirmation and begin_confirmation(approval_required):
                return
            wait_for_wake()

        Thread(target=run_playback, args=(), name="mole-playback").start()
        root.after(30, poll_playback)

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

    def cancel_timer(number: int) -> None:
        if timers is not None:
            timers.cancel(number)
            view.show_active_tasks(timers.active(), cancel_timer)

    def poll_timers() -> None:
        if timers is None or closing:
            return
        active, expired = timers.poll()
        view.show_active_tasks(active, cancel_timer)
        for number in expired:
            if timer_notice is None:
                view.reply(f"Ha terminado el temporizador {number}.", audio=False)
                continue
            reply = timer_notice(number)
            message = view.reply(reply.text, audio=reply.stream is not None)
            if reply.stream is not None:
                timer_audio.append((message, reply.stream))
        # Expiry notices use the same half-duplex handoff as replay.
        if timer_audio and not busy and held is None:
            message, play = timer_audio.popleft()
            request_playback(message, play)
        root.after(200, poll_timers)

    def stop(source: str) -> str:
        nonlocal held
        if source == held:
            held = None
            release.set()
            if busy:
                view.set_status("Procesando audio…", "working")
            else:
                wait_for_wake()
        return "break"

    def capture_limit(signal: Event) -> None:
        if signal is release and busy and not release.is_set():
            release.set()
            view.set_status("Procesando audio…", "working")

    def focus_changed(_: Any) -> None:
        def cancel_if_unfocused() -> None:
            nonlocal held
            if not closing and root.focus_displayof() is None:
                held = None
                # Only a held manual capture depends on the window focus.
                if busy and not automatic_capture and not release.is_set():
                    cancel.set()
                    release.set()
                    view.set_status("Cerrando el micrófono…", "working")

        root.after_idle(cancel_if_unfocused)

    def close() -> None:
        nonlocal closing
        closing = True
        disarm()
        cancel.set()
        release.set()
        if playback_stop is not None:
            playback_stop.set()
        if busy or waking is not None:
            view.set_status("Cerrando…", "working")
        else:
            root.destroy()

    def space(event: tk.Event) -> str | None:
        if isinstance(event.widget, tk.Button) and event.widget is not button:
            return None
        return press("space")

    root.bind("<KeyPress-space>", space)
    root.bind("<KeyRelease-space>", lambda _: stop("space"))
    button.bind("<KeyPress-space>", lambda _: press("space"))
    button.bind("<KeyRelease-space>", lambda _: stop("space"))
    view.transcript.bind("<KeyPress-space>", lambda _: press("space"))
    view.transcript.bind("<KeyRelease-space>", lambda _: stop("space"))
    button.bind("<ButtonPress-1>", lambda _: press("mouse"))
    button.bind("<ButtonRelease-1>", lambda _: stop("mouse"))
    root.bind("<FocusOut>", focus_changed)
    root.protocol("WM_DELETE_WINDOW", close)
    root.after_idle(wait_for_wake)
    if timers is not None:
        root.after_idle(poll_timers)
    root.mainloop()
