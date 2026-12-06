"""Start the guard screen:  python -m screen.server [--settings FILE] [--port N] [--data-dir DIR] [--no-model]

The server answers on this machine only. There is no option to change that.
"""
from __future__ import annotations

import argparse
import socket
import sys
from pathlib import Path

import uvicorn

from .app import create_app
from .config import DEFAULT_SETTINGS, ROOT, load_settings

HOST = "127.0.0.1"
PORT_TRIES = 20


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m screen.server", description="The guard screen's local server.")
    parser.add_argument("--settings", type=Path, default=None, help=f"settings file (default: {DEFAULT_SETTINGS.relative_to(ROOT)})")
    parser.add_argument("--port", type=int, default=None, help="port to use; the next free one is taken when it is busy")
    parser.add_argument("--data-dir", type=Path, default=None, help="folder for sessions and the working copy of the rules; must be inside cctv-playground")
    parser.add_argument("--no-model", action="store_true", help="refuse every call that would reach a model, before a key is loaded (the browser tests use this)")
    return parser


def build_app(settings, *, no_model: bool = False, port: int | None = None):
    """With no_model the two paid routes refuse before a key is loaded: the browser tests start the server so.
    port is the port the server really takes, so that the app answers there and only there."""
    return create_app(settings, models=not no_model, port=port)


def free_port(start: int) -> int | None:
    """The first port from start that can be bound on this machine, trying up to 20."""
    for port in range(start, start + PORT_TRIES):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            # as uvicorn does: a port that a server just left is free again at once
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((HOST, port))
            except OSError:
                continue
            return port
    return None


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings(args.settings, data_dir=args.data_dir.resolve() if args.data_dir else None)
    if not settings.data_dir.resolve().is_relative_to(ROOT.resolve()):
        print("The data folder must be inside the cctv-playground folder. Choose another one.", file=sys.stderr)
        return 2
    wanted = args.port if args.port is not None else settings.port
    port = free_port(wanted)
    if port is None:
        print(f"No free port from {wanted} to {wanted + PORT_TRIES - 1}. Stop what is using them, or ask for another port.", file=sys.stderr)
        return 1
    print(f"Guard screen: http://{HOST}:{port}", flush=True)
    uvicorn.run(build_app(settings, no_model=args.no_model, port=port), host=HOST, port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
