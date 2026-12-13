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
        self._write_graph_overview(network)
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
            f"{self.ANSI_GREEN}[S]/[E]{self.ANSI_RESET} Start/End   "
            f"[•] Normal   "
            f"{self.ANSI_CYAN}[P]{self.ANSI_RESET} Priority   "
            f"{self.ANSI_YELLOW}[R]{self.ANSI_RESET} Restricted   "
            f"{self.ANSI_RED}[X]{self.ANSI_RESET} Blocked\n"
        )
        self._stream.write(f"{self.ANSI_CYAN}{bot}{self.ANSI_RESET}\n")

    def _write_graph_overview(self, network: DroneNetwork) -> None:
        """Render a 2D Unicode map diagram and colored adjacency list."""
        rule = f"{self.ANSI_DIM}{'─' * self._WIDTH}{self.ANSI_RESET}"
        self._stream.write(
            f"\n{rule}\n"
            f"{self.ANSI_BOLD}{self.ANSI_CYAN}MAP GRAPH{self.ANSI_RESET}\n"
        )

        grid_lines = self._build_2d_grid(network)
        if grid_lines:
            for line in grid_lines:
                self._stream.write(f"  {line}\n")
            self._stream.write("\n")

        self._stream.write(
            f"  {self.ANSI_BOLD}Connections (Adjacency):{self.ANSI_RESET}\n"
        )
        for zone in network.zones:
            tag = self._zone_type_tag(zone)
            colored_zone = self.colorize(zone.name, zone.color)
            cap = (
                "inf" if zone.has_unlimited_capacity else str(zone.max_drones)
            )
            neighbors = network.get_neighbors(
                zone.name, include_blocked=True
            )
            links: list[str] = []
            for neighbor, conn in neighbors:
                n_colored = self.colorize(neighbor.name, neighbor.color)
                if conn.max_link_capacity > 1:
                    links.append(
                        f"{n_colored}"
                        f"{self.ANSI_DIM}(cap={conn.max_link_capacity})"
                        f"{self.ANSI_RESET}"
                    )
                else:
                    links.append(n_colored)
            joined = ", ".join(links) if links else "(none)"
            self._stream.write(
                f"    {colored_zone} {tag}"
                f"{self.ANSI_DIM}({zone.x},{zone.y} cap={cap})"
                f"{self.ANSI_RESET} ── {joined}\n"
            )

    def _build_2d_grid(self, network: DroneNetwork) -> list[str]:
        """Build a colored 2D Unicode grid diagram if coordinates fit."""
        xs = [zone.x for zone in network.zones]
        ys = [zone.y for zone in network.zones]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span_x = max_x - min_x
        span_y = max_y - min_y

        if span_x > 14 or span_y > 8:
            return []

        pos_map: dict[tuple[int, int], Zone] = {}
        for zone in network.zones:
            gx = zone.x - min_x
            gy = max_y - zone.y
            if (gx, gy) in pos_map:
                return []
            pos_map[(gx, gy)] = zone

        step_x = 5
        step_y = 2
        cols = span_x * step_x + 3
        rows = span_y * step_y + 1
        canvas: list[list[str]] = [
            [" " for _ in range(cols)] for _ in range(rows)
        ]

        # Draw edges between adjacent grid cells.
        for conn in network.connections:
            za = network.get_zone(conn.zone_a)
            zb = network.get_zone(conn.zone_b)
            gxa, gya = za.x - min_x, max_y - za.y
            gxb, gyb = zb.x - min_x, max_y - zb.y
            dx, dy = gxb - gxa, gyb - gya

            if dy == 0 and abs(dx) == 1:
                left_x = min(gxa, gxb)
                r = gya * step_y
                c = left_x * step_x + 3
                canvas[r][c] = f"{self.ANSI_DIM}─{self.ANSI_RESET}"
                canvas[r][c + 1] = f"{self.ANSI_DIM}─{self.ANSI_RESET}"
            elif dx == 0 and abs(dy) == 1:
                top_y = min(gya, gyb)
                r = top_y * step_y + 1
                c = gxa * step_x + 1
                canvas[r][c] = f"{self.ANSI_DIM}│{self.ANSI_RESET}"
            elif abs(dx) == 1 and abs(dy) == 1:
                top_y = min(gya, gyb)
                r = top_y * step_y + 1
                c1 = gxa * step_x + 1
                c2 = gxb * step_x + 1
                c = (c1 + c2) // 2
                slash = "\\" if (dx * dy > 0) else "/"
                canvas[r][c] = f"{self.ANSI_DIM}{slash}{self.ANSI_RESET}"

        # Draw colored 3-character node glyphs.
        for (gx, gy), zone in pos_map.items():
            r = gy * step_y
            c = gx * step_x
            glyph = self._zone_grid_glyph(zone)
            colored = self.colorize(glyph, zone.color)
            canvas[r][c] = colored
            canvas[r][c + 1] = ""
            canvas[r][c + 2] = ""

        return ["".join(row).rstrip() for row in canvas]

    @staticmethod
    def _zone_grid_glyph(zone: Zone) -> str:
        """Return a 3-character symbol for the 2D terminal grid."""
        if zone.is_start:
            return "[S]"
        if zone.is_end:
            return "[E]"
        if not zone.is_passable:
            return "[X]"
        if zone.is_restricted:
            return "[R]"
        if zone.is_priority:
            return "[P]"
        return "[•]"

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
            f"\n{rule}\n"
            f"{self.ANSI_BOLD}{self.ANSI_CYAN}"
            f"TURN {turn.turn_number:02d}/{total_turns:02d}"
            f"{self.ANSI_RESET}  {progress}\n"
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
