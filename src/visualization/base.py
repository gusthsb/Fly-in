"""Abstract base visualizer and shared color resolution utilities."""

from abc import ABC, abstractmethod

from src.models import DroneNetwork
from src.simulation import SimulationResult


class BaseVisualizer(ABC):
    """Abstract base class for Fly-in simulation visualizers.

    Subclasses implement concrete rendering strategies (e.g., colored ANSI
    terminal output or Tkinter 2D graphical animation).
    """

    ANSI_RESET: str = "\033[0m"
    ANSI_BOLD: str = "\033[1m"
    ANSI_DIM: str = "\033[2m"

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

    _HEX_COLORS: dict[str, str] = {
        "black": "#4b5563",
        "gray": "#6b7280",
        "grey": "#6b7280",
        "red": "#ef4444",
        "crimson": "#dc2626",
        "darkred": "#991b1b",
        "maroon": "#881337",
        "green": "#22c55e",
        "lime": "#84cc16",
        "yellow": "#eab308",
        "gold": "#f59e0b",
        "orange": "#f97316",
        "brown": "#a16207",
        "blue": "#3b82f6",
        "magenta": "#ec4899",
        "purple": "#a855f7",
        "violet": "#8b5cf6",
        "pink": "#f472b6",
        "cyan": "#06b6d4",
        "white": "#e5e7eb",
        "rainbow": "#14b8a6",
    }

    _FALLBACK_HEX_PALETTE: tuple[str, ...] = (
        "#38bdf8",
        "#34d399",
        "#fbbf24",
        "#f472b6",
        "#a78bfa",
        "#fb7185",
    )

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
        """Map any map color label to an ANSI escape sequence.

        Args:
            color_name: Optional color string from zone metadata.

        Returns:
            ANSI foreground color code (or empty string if None).
        """
        if not color_name:
            return ""
        lowered = color_name.lower()
        if lowered in cls._ANSI_COLORS:
            return cls._ANSI_COLORS[lowered]
        idx = sum(ord(ch) for ch in lowered) % len(cls._FALLBACK_ANSI_PALETTE)
        return cls._FALLBACK_ANSI_PALETTE[idx]

    @classmethod
    def resolve_hex_color(cls, color_name: str | None) -> str:
        """Map any map color label to a valid Tkinter hex color string.

        Args:
            color_name: Optional color string from zone metadata.

        Returns:
            Hex RGB string such as '#3b82f6'.
        """
        if not color_name:
            return "#64748b"
        lowered = color_name.lower()
        if lowered in cls._HEX_COLORS:
            return cls._HEX_COLORS[lowered]
        idx = sum(ord(ch) for ch in lowered) % len(cls._FALLBACK_HEX_PALETTE)
        return cls._FALLBACK_HEX_PALETTE[idx]
