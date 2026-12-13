"""Plain specification-compliant simulation output visualizer."""

import sys
from typing import TextIO

from src.models import DroneNetwork
from src.simulation import SimulationResult
from src.visualization.base import BaseVisualizer


class PlainVisualizer(BaseVisualizer):
    """Renders the exact specification output format (one line per turn)."""

    def __init__(self, stream: TextIO | None = None) -> None:
        """Initialize the plain output visualizer.

        Args:
            stream: Optional output stream; defaults to sys.stdout.
        """
        self._stream: TextIO = stream if stream is not None else sys.stdout

    def render(
        self, network: DroneNetwork, result: SimulationResult
    ) -> None:
        """Write the raw specification lines to the output stream.

        Args:
            network: Parsed DroneNetwork graph.
            result: Completed SimulationResult.
        """
        _ = network
        output = result.format_output()
        if output:
            self._stream.write(f"{output}\n")
