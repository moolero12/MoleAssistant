"""Apply the desktop palette to the native Windows title bar."""

import ctypes
import sys
import tkinter as tk

GA_ROOT = 2
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36


def style_title_bar(root: tk.Tk, background: str, foreground: str) -> None:
    if sys.platform != "win32":
        return

    try:
        ancestor = ctypes.WinDLL("user32").GetAncestor
        set_attribute = ctypes.WinDLL("dwmapi").DwmSetWindowAttribute
    except (AttributeError, OSError):
        return

    ancestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    ancestor.restype = ctypes.c_void_p
    set_attribute.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_void_p,
        ctypes.c_uint,
    ]
    set_attribute.restype = ctypes.c_long

    def colorref(color: str) -> ctypes.c_uint32:
        red, green, blue = root.winfo_rgb(color)
        return ctypes.c_uint32((red >> 8) | ((green >> 8) << 8) | ((blue >> 8) << 16))

    settings = (
        (DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.c_int(1)),
        (DWMWA_CAPTION_COLOR, colorref(background)),
        (DWMWA_TEXT_COLOR, colorref(foreground)),
    )

    def apply(event: tk.Event) -> None:
        if event.widget is not root:
            return
        # Tk's client widget is wrapped by the native window that owns the caption.
        hwnd = ancestor(root.winfo_id(), GA_ROOT)
        if not hwnd:
            return
        for attribute, value in settings:
            set_attribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))

    root.bind("<Map>", apply, add="+")
