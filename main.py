"""Entry point for the Fly-in drone routing simulation."""

import argparse
import sys
from typing import Sequence

from src.parser import FlyInError, MapParser
from src.pathfinding import TimeExpandedRouter
from src.visualization import TerminalVisualizer, TkinterVisualizer


class FlyInCLI:
    """Command-line interface controller for the Fly-in application."""

    def __init__(self) -> None:
        """Initialize the argument parser."""
        self._parser = argparse.ArgumentParser(
            prog="fly-in",
            description="Autonomous drone fleet routing simulation.",
        )
        self._parser.add_argument(
            "map_file",
            help="Path to the map definition file.",
        )
        self._parser.add_argument(
            "--color",
            action="store_true",
            help="Display colored terminal visualization.",
        )
        self._parser.add_argument(
            "--gui",
            action="store_true",
            help="Launch the Tkinter graphical visualization.",
        )

    def run(self, argv: Sequence[str] | None = None) -> int:
        """Parse CLI arguments and execute the simulation.

        Args:
            argv: Optional argument list; defaults to sys.argv[1:].

        Returns:
            Process exit code (0 on success, non-zero on error).
        """
        try:
            args = self._parser.parse_args(argv)
            network = MapParser().parse_file(args.map_file)
            result = TimeExpandedRouter().route(network)

            if args.color:
                TerminalVisualizer().render(network, result)
            else:
                print(result.format_output())

            if args.gui:
                TkinterVisualizer().render(network, result)
            return 0
        except SystemExit as exc:
            return int(exc.code) if isinstance(exc.code, int) else 1
        except FlyInError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        except Exception as exc:
            print(f"Unexpected error: {exc}", file=sys.stderr)
            return 1


def main() -> None:
    """Run the Fly-in CLI and exit with its status code."""
    cli = FlyInCLI()
    sys.exit(cli.run())


if __name__ == "__main__":
    main()
