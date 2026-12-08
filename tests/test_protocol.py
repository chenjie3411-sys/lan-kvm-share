"""Tests that run without a display and without pynput installed.

Run from the project root:  python -m unittest discover -s tests -v
"""

import json
import socket
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lan_kvm.config import Config, load_config  # noqa: E402
from lan_kvm.protocol import (  # noqa: E402
    encode_message,
    iter_messages,
    key_event,
    mouse_click_event,
    mouse_move_event,
)
from lan_kvm.screen import is_at_edge  # noqa: E402


class ProtocolTest(unittest.TestCase):
    def test_mouse_move_round_trip(self):
        line = encode_message(mouse_move_event(12, -3)).decode("utf-8")
        self.assertEqual(json.loads(line), {"type": "mouse_move", "dx": 12, "dy": -3})

    def test_click_rejects_unknown_button(self):
        with self.assertRaises(ValueError):
            mouse_click_event("side", True)

    def test_key_event(self):
        self.assertEqual(key_event("key_press", "char:a"),
                         {"type": "key_press", "key": "char:a"})

    def test_iter_messages_skips_bad_lines(self):
        a, b = socket.socketpair()
        try:
            a.sendall(b'{"type": "mouse_move", "dx": 1, "dy": 0}\nnot json\n\n'
                      b'{"type": "release_all"}\n')
            a.shutdown(socket.SHUT_WR)
            reader = b.makefile("r", encoding="utf-8")
            self.assertEqual(
                list(iter_messages(reader)),
                [{"type": "mouse_move", "dx": 1, "dy": 0}, {"type": "release_all"}],
            )
        finally:
            a.close()
            b.close()


class ConfigTest(unittest.TestCase):
    def test_defaults(self):
        cfg = Config()
        self.assertEqual(cfg.server_port, 24800)
        self.assertEqual(cfg.edge, "right")

    def test_load_from_file_and_reject_bad_edge(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text('{"edge": "right", "sensitivity": 1.5}', encoding="utf-8")
            cfg = load_config(path)
            self.assertEqual((cfg.edge, cfg.sensitivity), ("right", 1.5))
            path.write_text('{"edge": "diagonal"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_config(path)

    def test_missing_file_uses_defaults(self):
        self.assertEqual(load_config(Path("/nonexistent/config.json")).server_port, 24800)


class ScreenTest(unittest.TestCase):
    def test_edge_detection(self):
        self.assertTrue(is_at_edge(1919, 500, 1920, 1080, "right", 3))
        self.assertFalse(is_at_edge(100, 500, 1920, 1080, "right", 3))
        self.assertTrue(is_at_edge(500, 1, 1920, 1080, "top", 3))


if __name__ == "__main__":
    unittest.main()
