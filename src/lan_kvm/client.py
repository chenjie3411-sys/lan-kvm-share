"""Client side: the PC being controlled.

Run this on the second PC (PC-B). It connects to the server (PC-A),
authenticates with the shared token, then replays every event it
receives using ``pynput`` controllers:

* ``mouse_move`` — relative move, multiplied by ``sensitivity``.
* ``mouse_click`` / ``mouse_scroll`` — injected as-is.
* ``key_press`` / ``key_release`` — injected as-is.
* ``release_all`` — releases every key this client is holding, so a
  dropped connection or a mode switch can never leave a key stuck down.

If the connection drops, the client releases all keys and retries
every 3 seconds until the server is back or you press Ctrl+C.

On Windows, run from an ordinary Command Prompt. Run as administrator
if you need to control elevated windows (for example an admin
Command Prompt or Task Manager) on this PC.
"""

from __future__ import annotations

import socket
import time

from .config import Config
from .keys import decode_key
from .protocol import (
    AUTH_OK,
    KEY_PRESS,
    KEY_RELEASE,
    MOUSE_CLICK,
    MOUSE_MOVE,
    MOUSE_SCROLL,
    RELEASE_ALL,
    auth_message,
    iter_messages,
    send_json,
)

RETRY_DELAY_SECONDS = 3.0


class LanKvmClient:
    """TCP client + pynput injectors. Call :meth:`run` to block."""

    def __init__(self, config: Config):
        self.config = config
        self._stop = False
        self._held_keys: set = set()
        self._mouse_controller = None
        self._keyboard_controller = None

    # -- injection -----------------------------------------------------------

    def _release_all(self) -> None:
        if self._keyboard_controller is None:
            self._held_keys.clear()
            return
        for key in list(self._held_keys):
            try:
                self._keyboard_controller.release(key)
            except Exception:
                pass
        self._held_keys.clear()

    def _handle_message(self, message: dict) -> None:
        from pynput.mouse import Button

        msg_type = message.get("type")
        if msg_type == MOUSE_MOVE:
            dx = int(message.get("dx", 0))
            dy = int(message.get("dy", 0))
            if dx or dy:
                scale = self.config.sensitivity
                self._mouse_controller.move(int(round(dx * scale)), int(round(dy * scale)))
        elif msg_type == MOUSE_CLICK:
            button = {"left": Button.left, "right": Button.right,
                      "middle": Button.middle}.get(str(message.get("button")))
            if button is None:
                return
            if message.get("pressed"):
                self._mouse_controller.press(button)
            else:
                self._mouse_controller.release(button)
        elif msg_type == MOUSE_SCROLL:
            self._mouse_controller.scroll(int(message.get("dx", 0)), int(message.get("dy", 0)))
        elif msg_type in (KEY_PRESS, KEY_RELEASE):
            try:
                key = decode_key(str(message.get("key", "")))
            except (ValueError, RuntimeError):
                return
            if msg_type == KEY_PRESS:
                self._keyboard_controller.press(key)
                self._held_keys.add(key)
            else:
                try:
                    self._keyboard_controller.release(key)
                except Exception:
                    pass
                self._held_keys.discard(key)
        elif msg_type == RELEASE_ALL:
            self._release_all()
        # Unknown types are ignored for forward compatibility.

    # -- connection ----------------------------------------------------------

    def _connect_once(self) -> tuple[socket.socket, object]:
        sock = socket.create_connection(
            (self.config.remote_host, self.config.remote_port), timeout=5.0
        )
        send_json(sock, auth_message(self.config.token, self.config.client_name))
        reader = sock.makefile("r", encoding="utf-8")
        reply = next(iter_messages(reader), None)
        if reply is None or reply.get("type") != AUTH_OK:
            error = (reply or {}).get("error", "no reply from server")
            sock.close()
            raise ConnectionError(f"authentication failed: {error}")
        return sock, reader

    def run(self) -> None:
        try:
            from pynput import keyboard, mouse
        except ImportError as exc:
            raise RuntimeError("pynput is required (pip install -r requirements.txt)") from exc

        self._mouse_controller = mouse.Controller()
        self._keyboard_controller = keyboard.Controller()
        print(f"[client] connecting to {self.config.remote_host}:{self.config.remote_port} ...")
        try:
            while not self._stop:
                try:
                    sock, reader = self._connect_once()
                except (OSError, ConnectionError) as exc:
                    print(f"[client] cannot connect: {exc} — retrying in {RETRY_DELAY_SECONDS:.0f}s")
                    time.sleep(RETRY_DELAY_SECONDS)
                    continue
                print("[client] connected and authenticated")
                try:
                    for message in iter_messages(reader):
                        self._handle_message(message)
                except (OSError, ValueError):
                    pass
                finally:
                    self._release_all()
                    try:
                        sock.close()
                    except OSError:
                        pass
                    print(f"[client] disconnected — retrying in {RETRY_DELAY_SECONDS:.0f}s")
                    time.sleep(RETRY_DELAY_SECONDS)
        except KeyboardInterrupt:
            print("\n[client] stopping...")
        finally:
            self._release_all()


def run_client(config: Config) -> None:
    LanKvmClient(config).run()
