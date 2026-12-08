"""Screen-size helpers.

Windows-first: uses ``ctypes.windll.user32.GetSystemMetrics`` on Windows,
which needs no extra dependency and no window. Falls back to tkinter
(ships with the standard Windows Python installer) and finally to
1920x1080, so the program still starts on an unusual setup.
"""

from __future__ import annotations

import sys

FALLBACK_SIZE = (1920, 1080)


def get_screen_size() -> tuple[int, int]:
    """Return ``(width, height)`` of the primary monitor in pixels."""
    if sys.platform == "win32":
        try:
            import ctypes

            user32 = ctypes.windll.user32
            width = user32.GetSystemMetrics(0)
            height = user32.GetSystemMetrics(1)
            if width > 0 and height > 0:
                return int(width), int(height)
        except Exception:
            pass
    try:
        import tkinter

        root = tkinter.Tk()
        root.withdraw()
        try:
            width = root.winfo_screenwidth()
            height = root.winfo_screenheight()
        finally:
            root.destroy()
        if width > 0 and height > 0:
            return int(width), int(height)
    except Exception:
        pass
    return FALLBACK_SIZE


def is_at_edge(x: int, y: int, width: int, height: int, edge: str, threshold: int = 3) -> bool:
    """True if point (x, y) is within *threshold* px of the given edge."""
    if edge == "right":
        return x >= width - threshold
    if edge == "left":
        return x <= threshold
    if edge == "top":
        return y <= threshold
    if edge == "bottom":
        return y >= height - threshold
    return False


def anchor_for_edge(width: int, height: int, edge: str, margin: int = 5) -> tuple[int, int]:
    """Position just inside *edge* to park the cursor when switching back."""
    if edge == "right":
        return width - margin, height // 2
    if edge == "left":
        return margin, height // 2
    if edge == "top":
        return width // 2, margin
    return width // 2, height - margin
