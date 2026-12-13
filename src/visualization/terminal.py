"""ANSI-colored terminal visualizer for Fly-in simulations."""

import sys
from typing import TextIO

from src.models import DroneNetwork
from src.simulation import DroneMoveRecord, SimulationResult, TurnRecord
from src.visualization.base import BaseVisualizer


class TerminalVisualizer(BaseVisualizer):
    """Renders turn-by-turn simulation output with ANSI zone colors.

    Displays a header summary, color-coded drone movements per turn,
    active zone occupancy states, and a final completion summary.
    """

    def __init__(self, stream: TextIO | None = None) -> None:
        """Initialize the terminal visualizer.

        Args:
            stream: Optional output stream; defaults to sys.stdout.
        """
        self._stream: TextIO = stream if stream is not None else sys.stdout

    def render(
        self, network: DroneNetwork, result: SimulationResult
    ) -> None:
        """Print the colored simulation breakdown to the output stream.

        Args:
            network: Parsed DroneNetwork graph.
            result: Completed SimulationResult.
        """
        self._write_header(network, result)
        for turn in result.turns:
            self._write_turn(network, turn, result.total_turns)
        self._write_footer(network, result)

    def _write_header(
        self, network: DroneNetwork, result: SimulationResult
    ) -> None:
        """Write the simulation banner and map statistics."""
        title = (
            f"{self.ANSI_BOLD}=== Fly-in Simulation "
            f"({network.nb_drones} drones | {len(network.zones)} zones | "
            f"{len(network.connections)} connections | "
            f"{result.total_turns} turns) ==={self.ANSI_RESET}"
        )
        self._stream.write(f"{title}\n")

    def _write_turn(
        self,
        network: DroneNetwork,
        turn: TurnRecord,
        total_turns: int,
    ) -> None:
        """Write a single turn's colored movements and active zone states."""
        turn_label = (
            f"{self.ANSI_BOLD}[Turn {turn.turn_number:02d}/"
            f"{total_turns:02d}]{self.ANSI_RESET}"
        )
        formatted_moves = " ".join(
            self._format_colored_move(network, move) for move in turn.moves
        )
        if not formatted_moves:
            formatted_moves = f"{self.ANSI_DIM}(waiting){self.ANSI_RESET}"

        self._stream.write(f"{turn_label} {formatted_moves}\n")

        occupied_parts: list[str] = []
        for zone in network.zones:
            count = turn.zone_occupancy.get(zone.name, 0)
            if count == 0:
                continue
            color_code = self.resolve_ansi_color(zone.color)
            cap_str = (
                "inf" if zone.has_unlimited_capacity else str(zone.max_drones)
            )
            occupied_parts.append(
                f"{color_code}{zone.name}({count}/{cap_str}){self.ANSI_RESET}"
            )

        status_line = (
            f"  {self.ANSI_DIM}Zones:{self.ANSI_RESET} "
            f"{', '.join(occupied_parts)}  "
            f"{self.ANSI_DIM}| Delivered: "
            f"{turn.delivered_count}/{network.nb_drones}{self.ANSI_RESET}"
        )
        self._stream.write(f"{status_line}\n")

    def _write_footer(
        self, network: DroneNetwork, result: SimulationResult
    ) -> None:
        """Write the final completion summary."""
        footer = (
            f"{self.ANSI_BOLD}\033[92mSimulation complete: "
            f"all {network.nb_drones} drones delivered in "
            f"{result.total_turns} turns.{self.ANSI_RESET}"
        )
        self._stream.write(f"{footer}\n")

    def _format_colored_move(
        self, network: DroneNetwork, move: DroneMoveRecord
    ) -> str:
        """Color a movement token using its destination zone's color."""
        if move.is_transit:
            origin_zone = network.get_zone(move.origin_zone)
            color_code = self.resolve_ansi_color(origin_zone.color)
            return (
                f"{color_code}{move.format_token()}{self.ANSI_RESET}"
                f"{self.ANSI_DIM}*{self.ANSI_RESET}"
            )
        dest_zone = network.get_zone(move.destination)
        color_code = self.resolve_ansi_color(dest_zone.color)
        return f"{color_code}{move.format_token()}{self.ANSI_RESET}"
