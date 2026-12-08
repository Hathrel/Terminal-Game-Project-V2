"""Choose the graphical or legacy terminal presentation."""

from __future__ import annotations

import argparse


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gladiator Simulator")
    parser.add_argument(
        "--terminal",
        action="store_true",
        help="run the preserved text terminal interface instead of Pygame"
    )
    args = parser.parse_args(argv)
    if args.terminal:
        from .terminal import TerminalGame
        TerminalGame().run()
        return 0

    try:
        from .pygame_app import run_pygame
        run_pygame()
    except RuntimeError as error:
        if "Pygame is not installed" not in str(error):
            raise
        print(error)
        return 1
    return 0
