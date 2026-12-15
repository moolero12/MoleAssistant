"""Native Windows DPI and motion preferences for the Tk desktop window."""

import ctypes
import sys
import tkinter as tk
from ctypes import byref, c_int, c_uint, c_void_p


def enable_native_dpi() -> None:
    if sys.platform != "win32":
        return
    try:
        # Windows must know about DPI before Tk creates any native window.
        user = ctypes.WinDLL("user32")
        set_context = user.SetProcessDpiAwarenessContext
        set_context.argtypes = [c_void_p]
        set_context.restype = c_int
        per_monitor = c_void_p(-4)  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
        if not set_context(per_monitor):
            # A packaged host can set its process default before our code runs.
            set_thread_context = user.SetThreadDpiAwarenessContext
            set_thread_context.argtypes = [c_void_p]
            set_thread_context.restype = c_void_p
            set_thread_context(per_monitor)
    except (AttributeError, OSError):
        # Keep Tk's defaults when the host does not expose the DPI API.
        pass


def desktop_scale(root: tk.Tk) -> float:
    if sys.platform == "win32":
        try:
            window_dpi = ctypes.WinDLL("user32").GetDpiForWindow
            window_dpi.argtypes = [c_void_p]
            window_dpi.restype = c_uint
            if dpi := window_dpi(root.winfo_id()):
                root.tk.call("tk", "scaling", dpi / 72)
                return dpi / 96
        except (AttributeError, OSError):
            pass
    return root.winfo_fpixels("1i") / 96


def animations_enabled() -> bool:
    if sys.platform != "win32":
        return True
    try:
        enabled = c_int()
        query = ctypes.WinDLL("user32").SystemParametersInfoW
        query.argtypes = [c_uint, c_uint, c_void_p, c_uint]
        query.restype = c_int
        if query(0x1042, 0, byref(enabled), 0):  # SPI_GETCLIENTAREAANIMATION
            return bool(enabled.value)
    except (AttributeError, OSError):
        pass
    return True
