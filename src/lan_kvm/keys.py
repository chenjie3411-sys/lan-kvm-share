"""Encode / decode pynput keys as short strings for the wire protocol.

Format:
- character key: ``"char:a"``, ``"char:1"``, ``"char: "``
- special key:   ``"key:shift"``, ``"key:ctrl_l"``, ``"key:enter"``, ...

``pynput`` is imported lazily inside the functions, so importing this
module (and the protocol / config tests) does not need a display or
``pynput`` installed. The server and client import it for real at runtime.
"""

from __future__ import annotations


def encode_key(key) -> str:
    """Encode a pynput key object as a wire string."""
    # KeyCode (a printable character) has .char; Key (special) does not.
    char = getattr(key, "char", None)
    if char is not None:
        return f"char:{char}"
    name = getattr(key, "name", None)
    if name is not None:
        return f"key:{name}"
    return f"key:{key}"


def decode_key(text: str):
    """Decode a wire string back to a pynput key object.

    Raises ValueError for a malformed string and RuntimeError if
    ``pynput`` is not installed.
    """
    try:
        from pynput.keyboard import Key, KeyCode
    except ImportError as exc:  # pragma: no cover - runtime dependency
        raise RuntimeError("pynput is required (pip install -r requirements.txt)") from exc
    if text.startswith("char:"):
        return KeyCode.from_char(text[len("char:"):])
    if text.startswith("key:"):
        name = text[len("key:"):]
        special = getattr(Key, name, None)
        if special is None:
            raise ValueError(f"unknown special key: {name!r}")
        return special
    raise ValueError(f"malformed key string: {text!r}")


def normalise_pressed_names(pressed) -> set[str]:
    """Return the set of wire strings for currently-held keys."""
    return {encode_key(k) for k in pressed}


def is_hotkey_pressed(pressed_names: set[str]) -> bool:
    """True if Ctrl + Alt + S is held (either left/right Ctrl/Alt)."""
    has_ctrl = any(n in pressed_names for n in ("key:ctrl_l", "key:ctrl_r", "key:ctrl"))
    has_alt = any(n in pressed_names for n in ("key:alt_l", "key:alt_r", "key:alt", "key:alt_gr"))
    return has_ctrl and has_alt and "char:s" in pressed_names
