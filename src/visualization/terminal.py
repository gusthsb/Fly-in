"""Rich ANSI-colored CLI visualizer for Fly-in drone simulations."""

import sys
from typing import TextIO

from src.models import Connection, DroneNetwork, Zone
from src.simulation import DroneMoveRecord, SimulationResult, TurnRecord
from src.visualization.base import BaseVisualizer


class TerminalVisualizer(BaseVisualizer):
    """Renders a clear, structured ANSI-colored CLI view of the simulation.

    Displays a framed header with network overview and legend, per-turn
    delivery progress bars, color-coded drone movements with origin and
    destination arrows, active link utilization, occupied zone states with
    drone rosters, and a final metrics summary.
    """

    _WIDTH: int = 72
    _BAR_WIDTH: int = 20

    def __init__(self, stream: TextIO | None = None) -> None:
        """Initialize the terminal visualizer.

        Args:
            stream: Optional output stream; defaults to sys.stdout.
        """
        self._stream: TextIO = stream if stream is not None else sys.stdout

    def render(
        self, network: DroneNetwork, result: SimulationResult
    ) -> None:
        """Render the complete colored simulation breakdown.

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
        """Write the framed simulation header and zone-type legend."""
        top = f"┌{'─' * (self._WIDTH - 2)}┐"
        mid = f"├{'─' * (self._WIDTH - 2)}┤"
        bot = f"└{'─' * (self._WIDTH - 2)}┘"

        start_colored = self.colorize(
            network.start_zone.name, network.start_zone.color
        )
        end_colored = self.colorize(
            network.end_zone.name, network.end_zone.color
        )

        self._stream.write(f"{self.ANSI_CYAN}{top}{self.ANSI_RESET}\n")
        self._stream.write(
            f"  {self.ANSI_BOLD}FLY-IN DRONE SIMULATION{self.ANSI_RESET}  "
            f"{self.ANSI_DIM}Route:{self.ANSI_RESET} "
            f"{start_colored} -> {end_colored}\n"
        )
        self._stream.write(
            f"  {self.ANSI_DIM}Fleet:{self.ANSI_RESET} "
            f"{self.ANSI_BOLD}{network.nb_drones}{self.ANSI_RESET} drones   "
            f"{self.ANSI_DIM}Zones:{self.ANSI_RESET} "
            f"{self.ANSI_BOLD}{len(network.zones)}{self.ANSI_RESET}   "
            f"{self.ANSI_DIM}Links:{self.ANSI_RESET} "
            f"{self.ANSI_BOLD}{len(network.connections)}{self.ANSI_RESET}   "
            f"{self.ANSI_DIM}Total Turns:{self.ANSI_RESET} "
            f"{self.ANSI_BOLD}{self.ANSI_GREEN}{result.total_turns}"
            f"{self.ANSI_RESET}\n"
        )
        self._stream.write(f"{self.ANSI_DIM}{mid}{self.ANSI_RESET}\n")
        self._stream.write(
            f"  {self.ANSI_DIM}Legend:{self.ANSI_RESET} "
            f"{self.ANSI_CYAN}[P]{self.ANSI_RESET} Priority   "
            f"{self.ANSI_YELLOW}[R]{self.ANSI_RESET} Restricted (2 turns)   "
            f"{self.ANSI_GREEN}[S]/[E]{self.ANSI_RESET} Start/End   "
            f"{self.ANSI_YELLOW}~~>{self.ANSI_RESET} In Transit\n"
        )
        self._stream.write(f"{self.ANSI_CYAN}{bot}{self.ANSI_RESET}\n")

    def _write_turn(
        self,
        network: DroneNetwork,
        turn: TurnRecord,
        total_turns: int,
    ) -> None:
        """Write a structured card for a single simulation turn."""
        progress = self._format_progress_bar(
            turn.delivered_count, network.nb_drones
        )
        rule = f"{self.ANSI_DIM}{'─' * self._WIDTH}{self.ANSI_RESET}"
        self._stream.write(
            f"\n{self.ANSI_BOLD}{self.ANSI_CYAN}"
            f"TURN {turn.turn_number:02d}/{total_turns:02d}"
            f"{self.ANSI_RESET}  {progress}\n"
            f"{rule}\n"
        )

        # 1. Drone movements
        self._stream.write(f"  {self.ANSI_BOLD}Movements:{self.ANSI_RESET}\n")
        if not turn.moves:
            self._stream.write(
                f"    {self.ANSI_DIM}(no drones moved this turn)"
                f"{self.ANSI_RESET}\n"
            )
        else:
            for move in turn.moves:
                self._stream.write(
                    f"    {self._format_move_line(network, move)}\n"
                )

        # 2. Active connections (only links used this turn)
        active_links = self._format_active_links(network, turn)
        if active_links:
            self._stream.write(
                f"  {self.ANSI_BOLD}Active Links:{self.ANSI_RESET} "
                f"{active_links}\n"
            )

        # 3. Occupied zones with drone rosters
        self._stream.write(
            f"  {self.ANSI_BOLD}Zone States:{self.ANSI_RESET}\n"
        )
        for line in self._format_zone_states(network, turn):
            self._stream.write(f"    {line}\n")

    def _write_footer(
        self, network: DroneNetwork, result: SimulationResult
    ) -> None:
        """Write the final summary metrics box."""
        total_moves = sum(len(turn.moves) for turn in result.turns)
        transit_moves = sum(
            1
            for turn in result.turns
            for move in turn.moves
            if move.is_transit
        )
        top = f"┌{'─' * (self._WIDTH - 2)}┐"
        bot = f"└{'─' * (self._WIDTH - 2)}┘"

        self._stream.write(f"\n{self.ANSI_GREEN}{top}{self.ANSI_RESET}\n")
        self._stream.write(
            f"  {self.ANSI_BOLD}{self.ANSI_GREEN}✓ SIMULATION COMPLETE"
            f"{self.ANSI_RESET} — "
            f"All {network.nb_drones} drones delivered in "
            f"{self.ANSI_BOLD}{result.total_turns} turns{self.ANSI_RESET}\n"
        )
        self._stream.write(
            f"  {self.ANSI_DIM}Total move actions:{self.ANSI_RESET} "
            f"{total_moves}   "
            f"{self.ANSI_DIM}Restricted transits:{self.ANSI_RESET} "
            f"{transit_moves}\n"
        )
        self._stream.write(f"{self.ANSI_GREEN}{bot}{self.ANSI_RESET}\n")

    def _format_progress_bar(self, delivered: int, total: int) -> str:
        """Render a colored Unicode progress bar with percentage."""
        ratio = delivered / total if total > 0 else 1.0
        filled = round(ratio * self._BAR_WIDTH)
        empty = self._BAR_WIDTH - filled
        pct = int(round(ratio * 100))
        bar = (
            f"{self.ANSI_GREEN}{'█' * filled}{self.ANSI_RESET}"
            f"{self.ANSI_DIM}{'░' * empty}{self.ANSI_RESET}"
        )
        return (
            f"[{bar}] {self.ANSI_BOLD}{pct:3d}%{self.ANSI_RESET} "
            f"{self.ANSI_DIM}({delivered}/{total} delivered){self.ANSI_RESET}"
        )

    def _format_move_line(
        self, network: DroneNetwork, move: DroneMoveRecord
    ) -> str:
        """Format a single movement row with aligned columns and tags."""
        origin_zone = network.get_zone(move.origin_zone)
        origin_txt = self.colorize(move.origin_zone, origin_zone.color)

        if move.is_transit:
            conn = self._find_connection(network, move.destination)
            target_name = (
                conn.other_zone(move.origin_zone)
                if conn is not None
                else move.destination
            )
            dest_color = (
                network.get_zone(target_name).color
                if network.has_zone(target_name)
                else "yellow"
            )
            dest_txt = self.colorize(target_name, dest_color)
            return (
                f"{self.ANSI_BOLD}{move.drone_label:<4}{self.ANSI_RESET} "
                f"{origin_txt} {self.ANSI_YELLOW}~~>{self.ANSI_RESET} "
                f"{dest_txt} "
                f"{self.ANSI_YELLOW}[in transit: {move.destination}]"
                f"{self.ANSI_RESET}"
            )

        dest_zone = network.get_zone(move.destination)
        dest_txt = self.colorize(move.destination, dest_zone.color)
        badge = self._move_badge(dest_zone)
        return (
            f"{self.ANSI_BOLD}{move.drone_label:<4}{self.ANSI_RESET} "
            f"{origin_txt} ──> {dest_txt}{badge}"
        )

    def _move_badge(self, dest_zone: Zone) -> str:
        """Return a visual status badge for the destination zone."""
        if dest_zone.is_end:
            return (
                f"  {self.ANSI_BOLD}{self.ANSI_GREEN}"
                f"✓ DELIVERED{self.ANSI_RESET}"
            )
        if dest_zone.is_restricted:
            return f"  {self.ANSI_YELLOW}[R arrived]{self.ANSI_RESET}"
        if dest_zone.is_priority:
            return f"  {self.ANSI_CYAN}[P]{self.ANSI_RESET}"
        return ""

    def _format_active_links(
        self, network: DroneNetwork, turn: TurnRecord
    ) -> str:
        """Format connections actively traversed during this turn."""
        items: list[str] = []
        for conn in network.connections:
            used = turn.connection_usage.get(conn.name, 0)
            if used == 0:
                continue
            color = (
                self.ANSI_YELLOW
                if used >= conn.max_link_capacity
                else self.ANSI_CYAN
            )
            items.append(
                f"{color}{conn.name}({used}/{conn.max_link_capacity})"
                f"{self.ANSI_RESET}"
            )
        return ", ".join(items)

    def _format_zone_states(
        self, network: DroneNetwork, turn: TurnRecord
    ) -> list[str]:
        """Build per-zone occupancy lines showing which drones occupy each."""
        drones_in_zone: dict[str, list[str]] = {}
        drones_in_transit: dict[str, list[str]] = {}
        conn_names = {conn.name for conn in network.connections}

        for drone_id, loc in sorted(turn.drone_positions.items()):
            label = f"D{drone_id}"
            if loc in conn_names:
                drones_in_transit.setdefault(loc, []).append(label)
            else:
                drones_in_zone.setdefault(loc, []).append(label)

        lines: list[str] = []
        for zone in network.zones:
            count = turn.zone_occupancy.get(zone.name, 0)
            if count == 0:
                continue
            cap_str = (
                "inf" if zone.has_unlimited_capacity else str(zone.max_drones)
            )
            tag = self._zone_type_tag(zone)
            colored_name = self.colorize(zone.name, zone.color)
            roster = ", ".join(drones_in_zone.get(zone.name, []))
            lines.append(
                f"{colored_name} {tag}"
                f"{self.ANSI_DIM}({count}/{cap_str}){self.ANSI_RESET}  "
                f"[{roster}]"
            )

        for conn_name, labels in drones_in_transit.items():
            lines.append(
                f"{self.ANSI_YELLOW}{conn_name} [TRANSIT]{self.ANSI_RESET}  "
                f"[{', '.join(labels)}]"
            )
        return lines

    def _zone_type_tag(self, zone: Zone) -> str:
        """Return a short colored tag for special zone types."""
        if zone.is_start:
            return f"{self.ANSI_GREEN}[S]{self.ANSI_RESET} "
        if zone.is_end:
            return f"{self.ANSI_GREEN}[E]{self.ANSI_RESET} "
        if zone.is_restricted:
            return f"{self.ANSI_YELLOW}[R]{self.ANSI_RESET} "
        if zone.is_priority:
            return f"{self.ANSI_CYAN}[P]{self.ANSI_RESET} "
        return ""

    @staticmethod
    def _find_connection(
        network: DroneNetwork, conn_name: str
    ) -> Connection | None:
        """Locate a Connection by its formatted name."""
        for conn in network.connections:
            if conn.name == conn_name:
                return conn
        return None
