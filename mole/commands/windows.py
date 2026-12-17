"""Allowlisted application launches and default playback-volume controls."""

import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import import_module
from pathlib import Path
from threading import Lock
from typing import Any

from .contracts import App, DesktopError, Direction

BROWSERS = {
    "edge": r"Microsoft\Edge\Application\msedge.exe",
    "chrome": r"Google\Chrome\Application\chrome.exe",
    "firefox": r"Mozilla Firefox\firefox.exe",
}
PROGRAM_ROOTS = ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")
APP_ARGUMENTS = {"browser": ("about:blank",), "counter_strike": ("-applaunch", "730")}
APP_MISSING = {
    "browser": (
        "No encuentro un navegador compatible instalado.",
        "apps.browser_missing",
    ),
    "calculator": ("La calculadora no está disponible.", "apps.calculator_unavailable"),
    "counter_strike": (
        "No encuentro Steam para abrir Counter-Strike.",
        "apps.launch_failed",
    ),
    "vscode": ("No encuentro Visual Studio Code.", "apps.vscode_missing"),
}
VOLUME_STEP = 0.1


def _installed_paths(roots: tuple[str, ...], relative: str) -> Iterator[Path]:
    for root in roots:
        location = os.environ.get(root)
        if location and Path(location).is_absolute():
            path = Path(location) / relative
            if path.is_file():
                yield path


def _browser_order() -> tuple[str, ...]:
    if sys.platform != "win32":
        return tuple(BROWSERS)

    import winreg

    preferred = None
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice",
        ) as key:
            progid, _ = winreg.QueryValueEx(key, "ProgId")
        # The registry only selects a known browser, never an executable or command line.
        if isinstance(progid, str):
            progid = progid.lower()
            if progid.startswith("firefoxurl"):
                preferred = "firefox"
            else:
                preferred = {"msedgehtm": "edge", "chromehtml": "chrome"}.get(progid)
    except OSError:
        pass
    return tuple(
        dict.fromkeys(([preferred] if preferred is not None else []) + list(BROWSERS))
    )


def _browser_paths() -> Iterator[Path]:
    for name in _browser_order():
        yield from _installed_paths((*PROGRAM_ROOTS, "LOCALAPPDATA"), BROWSERS[name])


def _steam_paths() -> Iterator[Path]:
    if sys.platform != "win32":
        return

    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            location, _ = winreg.QueryValueEx(key, "SteamPath")
        # The installation root can vary. The executable and Steam app ID are fixed.
        if isinstance(location, str) and Path(location).is_absolute():
            path = Path(location) / "steam.exe"
            if path.is_file():
                yield path
    except OSError:
        pass
    yield from _installed_paths(PROGRAM_ROOTS, r"Steam\steam.exe")


def _app_paths(app: App) -> Iterator[Path]:
    match app:
        case "browser":
            yield from _browser_paths()
        case "calculator":
            yield from _installed_paths(("SystemRoot",), r"System32\calc.exe")
        case "counter_strike":
            yield from _steam_paths()
        case "vscode":
            yield from _installed_paths(
                ("LOCALAPPDATA",), r"Programs\Microsoft VS Code\Code.exe"
            )
            yield from _installed_paths(PROGRAM_ROOTS, r"Microsoft VS Code\Code.exe")


def _require_windows() -> None:
    if sys.platform != "win32":
        raise DesktopError(
            "Esta acción solo está disponible en Windows.", "error.unavailable"
        )


@contextmanager
def _playback_endpoint() -> Iterator[Any]:
    _require_windows()
    try:
        comtypes = import_module("comtypes")
        audio = import_module("pycaw.pycaw")
        # COM initialization is per thread, including graph or push-to-talk workers.
        comtypes.CoInitialize()
        try:
            device = audio.AudioUtilities.GetSpeakers()
            if device is None:
                raise DesktopError(
                    "No encuentro una salida de audio.", "audio.output_missing"
                )
            yield device.EndpointVolume
        finally:
            comtypes.CoUninitialize()
    except DesktopError:
        raise
    except Exception as error:
        raise DesktopError(
            "No he podido ajustar el volumen.", "audio.volume_failed"
        ) from error


class WindowsDesktop:
    """Translate only typed capabilities into local Windows actions."""

    def __init__(self) -> None:
        self._audio_lock = Lock()

    def open_app(self, app: App) -> None:
        _require_windows()
        path = next(_app_paths(app), None)
        if path is None:
            raise DesktopError(*APP_MISSING[app])
        # No transcript, user-supplied path, shell or inherited working directory.
        command = [str(path), *APP_ARGUMENTS.get(app, ())]
        try:
            subprocess.Popen(command, cwd=path.parent, shell=False)
        except OSError as error:
            raise DesktopError(
                "La aplicación no se ha podido abrir.", "apps.launch_failed"
            ) from error

    def change_volume(self, direction: Direction) -> bool:
        with self._audio_lock, _playback_endpoint() as endpoint:
            before = float(endpoint.GetMasterVolumeLevelScalar())
            step = VOLUME_STEP if direction == "up" else -VOLUME_STEP
            after = min(1.0, max(0.0, before + step))
            if after == before:
                return False
            endpoint.SetMasterVolumeLevelScalar(after, None)
            return True

    def set_mute(self, muted: bool) -> None:
        with self._audio_lock, _playback_endpoint() as endpoint:
            endpoint.SetMute(muted, None)
