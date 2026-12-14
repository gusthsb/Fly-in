"""Simulation state snapshots, move records, and simulation errors."""

from dataclasses import dataclass

from src.models import Connection, Zone
from src.parser.exceptions import FlyInError


class SimulationError(FlyInError):
    """Raised when a simulation move violates movement or capacity rules."""


@dataclass(frozen=True)
class DroneMoveRecord:
    """Immutable record of a single drone movement during one turn.

    Attributes:
        drone_id: Numeric identifier of the moving drone.
        drone_label: Formatted label (e.g., 'D1').
        origin_zone: Zone the drone departed from (or transit origin).
        destination: Destination zone name or connection name (if in transit).
        is_transit: True if the drone entered a restricted connection.
    """

    drone_id: int
    drone_label: str
    origin_zone: str
    destination: str
    is_transit: bool = False

    def format_token(self) -> str:
        """Format this movement according to the output specification."""
        return f"{self.drone_label}-{self.destination}"


@dataclass(frozen=True)
class TurnRecord:
    """Immutable snapshot of a completed simulation turn.

    Attributes:
        turn_number: 1-based simulation turn index.
        moves: Ordered tuple of movements that occurred on this turn.
        zone_occupancy: Mapping of zone name to drone count at end of turn.
        connection_usage: Mapping of connection name to drone count this turn.
        drone_positions: Mapping of drone_id to current zone or connection.
        delivered_count: Total drones delivered to end_hub after this turn.
    """

    turn_number: int
    moves: tuple[DroneMoveRecord, ...]
    zone_occupancy: dict[str, int]
    connection_usage: dict[str, int]
    drone_positions: dict[int, str]
    delivered_count: int

    def format_line(self) -> str:
        """Format all movements of this turn as a single space-separated line.

        Returns:
            Formatted turn line (empty string if no drone moved).
        """
        return " ".join(move.format_token() for move in self.moves)

    def format_zone_capacity(self, zone: Zone) -> str:
        """Return '<used>/<cap>' occupancy ratio for a zone on this turn.

        Args:
            zone: Target Zone instance.

        Returns:
            Formatted ratio such as '1/2' or '3/inf'.
        """
        used = self.zone_occupancy.get(zone.name, 0)
        cap = "inf" if zone.has_unlimited_capacity else str(zone.max_drones)
        return f"{used}/{cap}"

    def format_link_capacity(self, connection: Connection) -> str:
        """Return '<used>/<cap>' usage ratio for a connection on this turn.

        Args:
            connection: Target Connection instance.

        Returns:
            Formatted ratio such as '1/2'.
        """
        used = self.connection_usage.get(connection.name, 0)
        return f"{used}/{connection.max_link_capacity}"


@dataclass(frozen=True)
class SimulationResult:
    """Complete output and turn-by-turn history of a finished simulation.

    Attributes:
        turns: Ordered tuple of all TurnRecord snapshots.
    """

    turns: tuple[TurnRecord, ...]

    @property
    def total_turns(self) -> int:
        """Return the total number of simulation turns executed."""
        return len(self.turns)

    def format_output(self) -> str:
        """Format the entire simulation output (one line per turn)."""
        return "\n".join(turn.format_line() for turn in self.turns)
