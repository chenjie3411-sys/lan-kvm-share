"""Wire protocol for lan-kvm-share.

Transport: one TCP connection, newline-delimited JSON, UTF-8.
Every message is one JSON object on one line.

Handshake (client -> server, first line only)::

    {"type": "auth", "token": "<shared secret>", "client_name": "PC-B"}

Server replies ``{"type": "auth_ok"}`` and keeps the connection, or
``{"type": "auth_error", "error": "..."}`` and closes it.

After authentication, the server sends only events::

    {"type": "mouse_move", "dx": 12, "dy": -3}
    {"type": "mouse_click", "button": "left", "pressed": true}
    {"type": "mouse_scroll", "dx": 0, "dy": -1}
    {"type": "key_press", "key": "char:a"}
    {"type": "key_press", "key": "key:shift"}
    {"type": "key_release", "key": "char:a"}
    {"type": "release_all"}

``mouse_move`` deltas are raw pixels measured on the server. The client
multiplies them by its configured sensitivity. ``key`` strings are produced
by :mod:`lan_kvm.keys` and understood by the client.

No other message types are sent by the server. Unknown types are ignored
by the client so the protocol can grow without breaking old clients.
"""

from __future__ import annotations

import json
import socket

DEFAULT_PORT = 24800

# Message types.
AUTH = "auth"
AUTH_OK = "auth_ok"
AUTH_ERROR = "auth_error"
MOUSE_MOVE = "mouse_move"
MOUSE_CLICK = "mouse_click"
MOUSE_SCROLL = "mouse_scroll"
KEY_PRESS = "key_press"
KEY_RELEASE = "key_release"
RELEASE_ALL = "release_all"

MOUSE_BUTTONS = ("left", "right", "middle")


def encode_message(message: dict) -> bytes:
    """Encode one message as a single newline-terminated JSON line."""
    if not isinstance(message, dict) or "type" not in message:
        raise ValueError("message must be a dict with a 'type' key")
    return (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")


def send_json(sock: socket.socket, message: dict) -> None:
    """Send one message on a connected socket."""
    sock.sendall(encode_message(message))


def auth_message(token: str, client_name: str = "lan-kvm-client") -> dict:
    return {"type": AUTH, "token": token, "client_name": client_name}


def mouse_move_event(dx: int, dy: int) -> dict:
    return {"type": MOUSE_MOVE, "dx": int(dx), "dy": int(dy)}


def mouse_click_event(button: str, pressed: bool) -> dict:
    if button not in MOUSE_BUTTONS:
        raise ValueError(f"unknown mouse button: {button!r}")
    return {"type": MOUSE_CLICK, "button": button, "pressed": bool(pressed)}


def mouse_scroll_event(dx: int, dy: int) -> dict:
    return {"type": MOUSE_SCROLL, "dx": int(dx), "dy": int(dy)}


def key_event(event_type: str, key: str) -> dict:
    if event_type not in (KEY_PRESS, KEY_RELEASE):
        raise ValueError(f"unknown key event type: {event_type!r}")
    return {"type": event_type, "key": key}


def iter_messages(file_obj):
    """Yield decoded JSON dicts from a text file object, one per line.

    Blank lines and malformed lines are skipped, never raised, so one
    corrupt line cannot kill a session.
    """
    for line in file_obj:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(message, dict) and isinstance(message.get("type"), str):
            yield message
