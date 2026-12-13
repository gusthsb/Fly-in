"""Abstract base visualizer and shared ANSI color utilities."""

from abc import ABC, abstractmethod

from src.models import DroneNetwork
from src.simulation import SimulationResult


class BaseVisualizer(ABC):
    """Abstract base class for Fly-in simulation visualizers.

    Subclasses implement concrete rendering strategies such as the strict
    specification output (`PlainVisualizer`) or the rich ANSI-colored CLI
    dashboard (`TerminalVisualizer`).
    """

    ANSI_RESET: str = "\033[0m"
    ANSI_BOLD: str = "\033[1m"
    ANSI_DIM: str = "\033[2m"
    ANSI_GREEN: str = "\033[92m"
    ANSI_YELLOW: str = "\033[93m"
    ANSI_CYAN: str = "\033[96m"
    ANSI_RED: str = "\033[91m"

    _ANSI_COLORS: dict[str, str] = {
        "black": "\033[90m",
        "gray": "\033[90m",
        "grey": "\033[90m",
        "red": "\033[91m",
        "crimson": "\033[91m",
        "darkred": "\033[31m",
        "maroon": "\033[31m",
        "green": "\033[92m",
        "lime": "\033[92m",
        "yellow": "\033[93m",
        "gold": "\033[93m",
        "orange": "\033[33m",
        "brown": "\033[33m",
        "blue": "\033[94m",
        "magenta": "\033[95m",
        "purple": "\033[95m",
        "violet": "\033[95m",
        "pink": "\033[95m",
        "cyan": "\033[96m",
        "white": "\033[97m",
        "rainbow": "\033[96m",
    }

    _FALLBACK_ANSI_PALETTE: tuple[str, ...] = (
        "\033[96m",
        "\033[92m",
        "\033[93m",
        "\033[95m",
        "\033[94m",
        "\033[91m",
    )

    @abstractmethod
    def render(
        self, network: DroneNetwork, result: SimulationResult
    ) -> None:
        """Render the simulation result for the given network.

        Args:
            network: Parsed DroneNetwork graph.
            result: Completed SimulationResult to display.
        """

    @classmethod
    def resolve_ansi_color(cls, color_name: str | None) -> str:
        """Map any map color label to an ANSI foreground escape code.

        Args:
            color_name: Optional color string from zone metadata.

        Returns:
            ANSI foreground color code, or empty string if None.
        """
        if not color_name:
            return ""
        lowered = color_name.lower()
        if lowered == "none":
            return ""
        if lowered in cls._ANSI_COLORS:
            return cls._ANSI_COLORS[lowered]
        idx = sum(ord(ch) for ch in lowered) % len(cls._FALLBACK_ANSI_PALETTE)
        return cls._FALLBACK_ANSI_PALETTE[idx]

    @classmethod
    def colorize(cls, text: str, color_name: str | None) -> str:
        """Wrap text in the ANSI color resolved from `color_name`."""
        code = cls.resolve_ansi_color(color_name)
        if not code:
            return text
        return f"{code}{text}{cls.ANSI_RESET}"
