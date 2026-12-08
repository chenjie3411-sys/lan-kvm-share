"""Server side: the PC whose physical mouse/keyboard is shared.

Run this on the PC you sit at (PC-A). It listens on TCP ``server_port``
(default 24800), waits for the client (PC-B) to connect and authenticate
with the shared token, then forwards input.

Two modes, toggled by edge or hotkey:

* ``LOCAL``  — input goes to this PC as normal. The mouse listener only
  watches for the cursor hitting the configured screen edge.
* ``REMOTE`` — input is captured and forwarded to the client. The cursor
  is parked at the centre of this screen and warped back there after
  every movement, so every mouse move produces a relative (dx, dy)
  delta that the client can replay. Both listeners are re-created with
  ``suppress=True``, so the keystrokes/clicks do *not* also act on this
  PC. (``pynput`` only takes ``suppress`` at listener creation time and
  a stopped listener cannot be restarted, so mode switches rebuild the
  listeners in a worker thread — see :meth:`_restart_listeners`.)

Hotkey ``Ctrl + Alt + S`` toggles between the two modes at any time.
Switching back sends ``release_all`` to the client first, so no key
can get stuck down on the remote PC.

On Windows, run from an ordinary (non-elevated) Command Prompt. If you
need to control an elevated window on the remote PC, run the *client*
as administrator there; the same applies in reverse.
"""

from __future__ import annotations

import hmac
import queue
import socket
import threading
import time

from .config import DEFAULT_TOKEN, Config
from .keys import encode_key, is_hotkey_pressed, normalise_pressed_names
from .protocol import (
    AUTH,
    AUTH_ERROR,
    AUTH_OK,
    KEY_PRESS,
    KEY_RELEASE,
    RELEASE_ALL,
    iter_messages,
    mouse_click_event,
    mouse_move_event,
    mouse_scroll_event,
    key_event,
    send_json,
)
from .screen import anchor_for_edge, get_screen_size, is_at_edge


class LanKvmServer:
    """TCP server + pynput listeners. Call :meth:`run` to block."""

    def __init__(self, config: Config):
        self.config = config
        self.mode = "LOCAL"  # LOCAL | REMOTE
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._send_queue: queue.Queue[dict] = queue.Queue(maxsize=500)
        self._conn: socket.socket | None = None
        self._conn_lock = threading.Lock()
        self._width, self._height = get_screen_size()
        self._anchor = (self._width // 2, self._height // 2)
        self._suppress_next_move = False
        self._cooldown_until = 0.0
        self._physical_pressed: set = set()
        self._forwarded_pressed: set[str] = set()
        self._mouse_controller = None
        self._mouse_listener = None
        self._keyboard_listener = None
        self._listeners_suppress = False

    # -- connection handling -------------------------------------------------

    def _send(self, message: dict) -> None:
        """Queue an event for the client; drop it if nobody is connected."""
        with self._conn_lock:
            connected = self._conn is not None
        if not connected:
            return
        try:
            self._send_queue.put_nowait(message)
        except queue.Full:
            pass  # Shedding load is better than blocking the input thread.

    def _sender_loop(self, conn: socket.socket) -> None:
        while not self._stop.is_set():
            try:
                message = self._send_queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                send_json(conn, message)
            except (OSError, ValueError):
                break

    def _accept_loop(self) -> None:
        server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server_sock.bind((self.config.server_host, self.config.server_port))
        server_sock.listen(1)
        server_sock.settimeout(0.5)
        print(f"[server] listening on {self.config.server_host}:{self.config.server_port}")
        print(f"[server] edge={self.config.edge}  hotkey=Ctrl+Alt+S  mode=LOCAL")
        while not self._stop.is_set():
            try:
                conn, addr = server_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle_client, args=(conn, addr), daemon=True).start()
        server_sock.close()

    def _handle_client(self, conn: socket.socket, addr) -> None:
        print(f"[server] connection from {addr[0]}:{addr[1]}")
        try:
            conn.settimeout(5.0)
            reader = conn.makefile("r", encoding="utf-8")
            first = next(iter_messages(reader), None)
            if (
                first is None
                or first.get("type") != AUTH
                or not hmac.compare_digest(str(first.get("token", "")), self.config.token)
            ):
                try:
                    send_json(conn, {"type": AUTH_ERROR, "error": "bad token"})
                except OSError:
                    pass
                print(f"[server] rejected {addr[0]}: bad or missing token")
                return
            send_json(conn, {"type": AUTH_OK})
            conn.settimeout(None)
            print(f"[server] authenticated: {first.get('client_name', '?')} ({addr[0]})")
            with self._conn_lock:
                old = self._conn
                self._conn = conn
            if old is not None and old is not conn:
                try:
                    old.close()
                except OSError:
                    pass
            self._sender_loop(conn)
        except (OSError, ValueError, StopIteration):
            pass
        finally:
            with self._conn_lock:
                if self._conn is conn:
                    self._conn = None
            try:
                conn.close()
            except OSError:
                pass
            # The remote PC must not keep keys held if the link drops.
            self._forwarded_pressed.clear()
            print("[server] client disconnected")

    # -- mode switching ------------------------------------------------------

    def _switch_to_remote(self) -> None:
        if self.mode == "REMOTE":
            return
        self.mode = "REMOTE"
        self._anchor = (self._width // 2, self._height // 2)
        self._cooldown_until = time.monotonic() + self.config.switch_cooldown_seconds
        # Suppress locally from now on; rebuild happens in a worker thread
        # so we never stop a listener from inside its own callback.
        threading.Thread(target=self._restart_listeners, args=(True,), daemon=True).start()
        self._warp_to_anchor()
        print("[server] -> REMOTE (controlling the other PC, Ctrl+Alt+S to return)")

    def _switch_to_local(self) -> None:
        if self.mode == "LOCAL":
            return
        self._send({"type": RELEASE_ALL})
        self._forwarded_pressed.clear()
        self.mode = "LOCAL"
        self._cooldown_until = time.monotonic() + self.config.switch_cooldown_seconds
        threading.Thread(target=self._restart_listeners, args=(False,), daemon=True).start()
        x, y = anchor_for_edge(self._width, self._height, self.config.edge)
        try:
            if self._mouse_controller is not None:
                self._suppress_next_move = True
                self._mouse_controller.position = (x, y)
        except Exception:
            pass
        print("[server] -> LOCAL (controlling this PC)")

    def toggle_mode(self) -> None:
        if self.mode == "REMOTE":
            self._switch_to_local()
        else:
            self._switch_to_remote()

    def _warp_to_anchor(self) -> None:
        try:
            if self._mouse_controller is not None:
                self._suppress_next_move = True
                self._mouse_controller.position = self._anchor
        except Exception:
            pass

    # -- pynput callbacks ----------------------------------------------------

    def _on_move(self, x, y) -> None:
        if self._suppress_next_move:
            # This move was caused by our own warp back to the anchor.
            if (int(x), int(y)) == self._anchor:
                self._suppress_next_move = False
            return
        if self.mode == "LOCAL":
            if time.monotonic() < self._cooldown_until:
                return
            if is_at_edge(int(x), int(y), self._width, self._height,
                          self.config.edge, self.config.edge_threshold_px):
                self._switch_to_remote()
            return
        # REMOTE: forward the relative delta, then warp back to the anchor.
        dx = int(x) - self._anchor[0]
        dy = int(y) - self._anchor[1]
        if dx or dy:
            self._send(mouse_move_event(dx, dy))
            self._warp_to_anchor()

    def _on_click(self, x, y, button, pressed) -> None:
        if self.mode != "REMOTE":
            return
        name = getattr(button, "name", str(button))
        if name in ("left", "right", "middle"):
            self._send(mouse_click_event(name, bool(pressed)))

    def _on_scroll(self, x, y, dx, dy) -> None:
        if self.mode != "REMOTE":
            return
        self._send(mouse_scroll_event(int(dx), int(dy)))

    def _on_press(self, key) -> None:
        self._physical_pressed.add(key)
        if is_hotkey_pressed(normalise_pressed_names(self._physical_pressed)):
            # Hotkey itself is never forwarded.
            self.toggle_mode()
            self._physical_pressed.clear()
            return
        if self.mode != "REMOTE":
            return
        encoded = encode_key(key)
        if encoded not in self._forwarded_pressed:
            self._forwarded_pressed.add(encoded)
            self._send(key_event(KEY_PRESS, encoded))

    def _on_release(self, key) -> None:
        self._physical_pressed.discard(key)
        if self.mode != "REMOTE":
            return
        encoded = encode_key(key)
        if encoded in self._forwarded_pressed:
            self._forwarded_pressed.discard(encoded)
            self._send(key_event(KEY_RELEASE, encoded))

    # -- lifecycle -----------------------------------------------------------

    def run(self) -> None:
        """Start listeners and the TCP server; blocks until Ctrl+C."""
        if self.config.token == DEFAULT_TOKEN:
            print("[server] WARNING: you are using the default token in "
                  "config.example.json. Set a long random token in config.json "
                  "on both PCs before using this on a shared network.")
        try:
            from pynput import mouse
        except ImportError as exc:
            raise RuntimeError("pynput is required (pip install -r requirements.txt)") from exc

        self._mouse_controller = mouse.Controller()
        self._start_listeners(suppress=False)
        accept_thread = threading.Thread(target=self._accept_loop, daemon=True)
        accept_thread.start()
        print("[server] running — move the mouse to the "
              f"{self.config.edge} edge or press Ctrl+Alt+S. Ctrl+C to stop.")
        try:
            while not self._stop.is_set():
                time.sleep(0.2)
        except KeyboardInterrupt:
            print("\n[server] stopping...")
        finally:
            self.stop()

    def _start_listeners(self, suppress: bool) -> None:
        """Create and start fresh mouse + keyboard listeners.

        ``suppress=True`` swallows input system-wide on this PC (REMOTE
        mode: input must only reach the other PC). ``suppress=False``
        lets input through normally (LOCAL mode). A stopped pynput
        listener cannot be restarted, so every mode switch creates new
        ones via :meth:`_restart_listeners`.
        """
        from pynput import keyboard, mouse

        self._mouse_listener = mouse.Listener(
            on_move=self._on_move, on_click=self._on_click,
            on_scroll=self._on_scroll, suppress=suppress,
        )
        self._keyboard_listener = keyboard.Listener(
            on_press=self._on_press, on_release=self._on_release, suppress=suppress
        )
        self._listeners_suppress = suppress
        self._mouse_listener.start()
        self._keyboard_listener.start()

    def _restart_listeners(self, suppress: bool) -> None:
        """Rebuild both listeners with a new suppress flag.

        Runs in a worker thread: stopping a listener from inside its own
        callback can deadlock, and mode switches are triggered from
        exactly those callbacks. A tiny delay lets the triggering event
        finish propagating first.
        """
        if suppress == self._listeners_suppress:
            return
        time.sleep(0.05)
        for listener in (self._mouse_listener, self._keyboard_listener):
            if listener is not None:
                try:
                    listener.stop()
                except Exception:
                    pass
        try:
            self._start_listeners(suppress)
        except Exception as exc:  # keep the server alive; input stays local
            print(f"[server] WARNING: could not restart listeners: {exc}")

    def stop(self) -> None:
        self._stop.set()
        self._send({"type": RELEASE_ALL})
        for listener in (self._mouse_listener, self._keyboard_listener):
            if listener is not None:
                try:
                    listener.stop()
                except Exception:
                    pass
        with self._conn_lock:
            conn, self._conn = self._conn, None
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass


def run_server(config: Config) -> None:
    LanKvmServer(config).run()
