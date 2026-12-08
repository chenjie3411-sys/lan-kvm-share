"""Configuration loading for lan-kvm-share.

Configuration is a JSON file. Copy ``config.example.json`` to
``config.json`` (in the project root, next to ``main.py``) and edit it.
``config.json`` is git-ignored because it holds the shared secret.

Every field has a sane default, so a missing file still runs — but the
default token is deliberately weak, and the server prints a warning
until you change it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

EDGES = ("left", "right", "top", "bottom")
DEFAULT_TOKEN = "change-me-to-a-long-random-secret"


@dataclass
class Config:
    # Server: address/port to listen on. 0.0.0.0 = all LAN interfaces.
    server_host: str = "0.0.0.0"
    server_port: int = 24800
    # Client: where the server lives on the LAN.
    remote_host: str = "192.168.1.100"
    remote_port: int = 24800
    # Shared secret. Must be identical on both PCs.
    token: str = DEFAULT_TOKEN
    # Which screen edge switches control to the other PC.
    edge: str = "right"
    # Pixels from the edge that count as "at the edge".
    edge_threshold_px: int = 3
    # Mouse speed multiplier applied by the client (0.1 - 5.0).
    sensitivity: float = 1.0
    # Seconds after a switch during which edge-switching is ignored,
    # so switching back does not instantly re-trigger.
    switch_cooldown_seconds: float = 0.6
    # Name shown in the server log when this client connects.
    client_name: str = "lan-kvm-client"

    def validate(self) -> None:
        if not (1 <= self.server_port <= 65535):
            raise ValueError(f"server_port out of range: {self.server_port}")
        if not (1 <= self.remote_port <= 65535):
            raise ValueError(f"remote_port out of range: {self.remote_port}")
        if self.edge not in EDGES:
            raise ValueError(f"edge must be one of {EDGES}, got {self.edge!r}")
        if not (0.1 <= self.sensitivity <= 5.0):
            raise ValueError(f"sensitivity must be 0.1-5.0, got {self.sensitivity}")
        if not self.token:
            raise ValueError("token must not be empty")
        if self.edge_threshold_px < 0:
            raise ValueError("edge_threshold_px must be >= 0")


def default_config_dict() -> dict:
    """Return the default configuration as a plain dict (for examples)."""
    return {
        "server_host": "0.0.0.0",
        "server_port": 24800,
        "remote_host": "192.168.1.100",
        "remote_port": 24800,
        "token": DEFAULT_TOKEN,
        "edge": "right",
        "edge_threshold_px": 3,
        "sensitivity": 1.0,
        "switch_cooldown_seconds": 0.6,
        "client_name": "lan-kvm-client",
    }


def load_config(path: str | Path | None = None, overrides: dict | None = None) -> Config:
    """Load config from *path* (JSON) merged over the defaults.

    Unknown keys in the file are ignored. CLI overrides win over the file.
    Raises ValueError on a bad value and FileNotFoundError is *not* raised
    for a missing file — defaults are used instead.
    """
    data: dict = {}
    if path is not None:
        file_path = Path(path)
        if file_path.exists():
            with file_path.open(encoding="utf-8") as f:
                loaded = json.load(f)
            if not isinstance(loaded, dict):
                raise ValueError(f"config file {file_path} must contain a JSON object")
            data.update(loaded)
    if overrides:
        data.update({k: v for k, v in overrides.items() if v is not None})

    known = set(default_config_dict())
    filtered = {k: v for k, v in data.items() if k in known}
    config = Config(**filtered)
    config.validate()
    return config


def find_config_file(start: Path | None = None) -> Path | None:
    """Return ``config.json`` if it exists, searching upward from *start*."""
    current = (start or Path.cwd()).resolve()
    for candidate in [current, *current.parents]:
        found = candidate / "config.json"
        if found.exists():
            return found
    return None
