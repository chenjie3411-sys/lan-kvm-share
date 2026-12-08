"""Command-line interface: ``python main.py server`` / ``python main.py client``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import find_config_file, load_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lan-kvm-share",
        description="Share one mouse and keyboard across two Windows PCs over LAN.",
    )
    parser.add_argument("--config", default=None,
                        help="path to config.json (default: ./config.json if present)")
    parser.add_argument("--host", default=None,
                        help="server: bind address (default 0.0.0.0)")
    parser.add_argument("--port", type=int, default=None,
                        help="server: listen port (default 24800)")
    parser.add_argument("--remote-host", default=None,
                        help="client: server IP on the LAN, e.g. 192.168.1.100")
    parser.add_argument("--remote-port", type=int, default=None,
                        help="client: server port (default 24800)")
    parser.add_argument("--token", default=None, help="shared secret (must match on both PCs)")
    parser.add_argument("--edge", default=None, choices=["left", "right", "top", "bottom"],
                        help="screen edge that switches to the other PC")
    parser.add_argument("--sensitivity", type=float, default=None,
                        help="mouse speed multiplier, 0.1-5.0 (default 1.0)")
    parser.add_argument("role", choices=["server", "client"],
                        help="server = this PC's mouse/keyboard is shared; "
                             "client = this PC is controlled")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config_path = Path(args.config) if args.config else find_config_file()
    if config_path is None and args.config:
        print(f"config file not found: {args.config}", file=sys.stderr)
        return 2
    overrides = {
        "server_host": args.host,
        "server_port": args.port,
        "remote_host": args.remote_host,
        "remote_port": args.remote_port,
        "token": args.token,
        "edge": args.edge,
        "sensitivity": args.sensitivity,
    }
    try:
        config = load_config(config_path, overrides)
    except (ValueError, OSError) as exc:
        print(f"bad configuration: {exc}", file=sys.stderr)
        return 2
    if args.role == "server":
        from .server import run_server

        run_server(config)
    else:
        from .client import run_client

        run_client(config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
