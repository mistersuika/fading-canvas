"""Command-line entry point."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import DEFAULT_SEED, HEIGHT, WIDTH, __version__
from .server import DEFAULT_HOST, DEFAULT_PORT, serve
from .painting import generate
from .pngutil import write_png
from .strip import DEFAULT_MILESTONES, write_strip


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fading-canvas",
        description="A digital painting that wears a little each time it is viewed.",
    )
    parser.add_argument("--version", action="version", version=f"fading-canvas {__version__}")
    sub = parser.add_subparsers(dest="command")

    serve_p = sub.add_parser("serve", help="run the local viewing server (default)")
    serve_p.add_argument("--host", default=DEFAULT_HOST, help="bind address (default: 127.0.0.1)")
    serve_p.add_argument("--port", type=int, default=DEFAULT_PORT, help="bind port (default: 8765)")
    serve_p.add_argument("--data-dir", default="data", help="directory for the live worn state")
    serve_p.add_argument("--seed", type=int, default=DEFAULT_SEED, help="procedural seed")
    serve_p.add_argument("--width", type=int, default=WIDTH)
    serve_p.add_argument("--height", type=int, default=HEIGHT)

    strip_p = sub.add_parser("strip", help="render a documentation strip of the decay")
    strip_p.add_argument(
        "-o",
        "--output",
        default="docs/decay-strip.png",
        help="PNG path (default: docs/decay-strip.png)",
    )
    strip_p.add_argument(
        "--views",
        default=",".join(str(v) for v in DEFAULT_MILESTONES),
        help="comma-separated view counts to show",
    )
    strip_p.add_argument("--seed", type=int, default=DEFAULT_SEED)
    strip_p.add_argument("--width", type=int, default=WIDTH)
    strip_p.add_argument("--height", type=int, default=HEIGHT)

    prev_p = sub.add_parser("preview", help="write a PNG of the fresh, unworn painting")
    prev_p.add_argument("-o", "--output", default="docs/preview.png")
    prev_p.add_argument("--seed", type=int, default=DEFAULT_SEED)
    prev_p.add_argument("--width", type=int, default=WIDTH)
    prev_p.add_argument("--height", type=int, default=HEIGHT)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    command = args.command or "serve"
    if command == "serve":
        # When invoked without a subcommand, argparse has no serve attributes.
        if not hasattr(args, "host"):
            args = parser.parse_args(["serve"])
        if args.port < 1 or args.port > 65535:
            parser.error("port must be between 1 and 65535")
        serve(
            host=args.host,
            port=args.port,
            data_dir=args.data_dir,
            seed=args.seed,
            width=args.width,
            height=args.height,
        )
        return 0
    if command == "strip":
        try:
            milestones = tuple(int(part.strip()) for part in args.views.split(",") if part.strip())
        except ValueError:
            parser.error("views must be a comma-separated list of integers")
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        width, height = write_strip(
            str(out),
            milestones=milestones,
            seed=args.seed,
            width=args.width,
            height=args.height,
        )
        print(f"wrote {out} ({width}x{height})")
        return 0
    if command == "preview":
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        rgb = generate(seed=args.seed, width=args.width, height=args.height)
        write_png(str(out), args.width, args.height, rgb)
        print(f"wrote {out} ({args.width}x{args.height})")
        return 0
    parser.error(f"unknown command: {command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
