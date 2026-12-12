"""Drone entity and lifecycle state representation."""

from enum import Enum

from src.models.connection import Connection


class DroneState(Enum):
    """Lifecycle states of a drone during the simulation.

    Attributes:
        AT_ZONE: Drone is currently positioned inside a zone.
        IN_TRANSIT: Drone is crossing a connection toward a restricted zone.
        DELIVERED: Drone has arrived at the end_hub and is no longer tracked.
    """

    AT_ZONE = "at_zone"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"


class Drone:
    """Mutable representation of a single autonomous drone.

    Tracks the drone's identifier, current zone, delivery state, and any
    multi-turn transit toward a restricted zone.

    Attributes:
        drone_id: Positive integer identifier (1 -> D1, 2 -> D2, ...).
        label: Formatted drone label (e.g., 'D1').
        current_zone: Name of the current zone (or origin while in transit).
        state: Current lifecycle DroneState (AT_ZONE, IN_TRANSIT, DELIVERED).
        transit_connection: Connection occupied during restricted transit.
        transit_target: Destination zone name while in transit.
        turns_remaining: Turns left before arriving at transit_target.
    """

    def __init__(self, drone_id: int, start_zone: str) -> None:
        """Initialize a drone positioned at the start zone.

        Args:
            drone_id: Positive integer identifier (1 -> D1, 2 -> D2, ...).
            start_zone: Name of the starting zone.

        Raises:
            ValueError: If drone_id is not positive or start_zone is empty.
        """
        if drone_id <= 0:
            raise ValueError(
                f"Drone ID must be positive, got {drone_id}."
            )
        if not start_zone:
            raise ValueError("Drone start_zone must be non-empty.")

        self._drone_id: int = drone_id
        self._current_zone: str = start_zone
        self._state: DroneState = DroneState.AT_ZONE
        self._transit_connection: Connection | None = None
        self._transit_target: str | None = None
        self._turns_remaining: int = 0

    @property
    def drone_id(self) -> int:
        """Return the numeric drone ID."""
        return self._drone_id

    @property
    def label(self) -> str:
        """Return the formatted drone label (e.g., 'D1')."""
        return f"D{self._drone_id}"

    @property
    def current_zone(self) -> str:
        """Return the drone's current zone (or origin while in transit)."""
        return self._current_zone

    @property
    def state(self) -> DroneState:
        """Return the drone's current lifecycle state."""
        return self._state

    @property
    def is_delivered(self) -> bool:
        """Return True if the drone has reached the end zone."""
        return self._state is DroneState.DELIVERED

    @property
    def is_in_transit(self) -> bool:
        """Return True if the drone is currently crossing a connection."""
        return self._state is DroneState.IN_TRANSIT

    @property
    def transit_connection(self) -> Connection | None:
        """Return the connection occupied during transit, if any."""
        return self._transit_connection

    @property
    def transit_target(self) -> str | None:
        """Return the destination zone while in transit, if any."""
        return self._transit_target

    @property
    def turns_remaining(self) -> int:
        """Return turns left before arriving at transit_target."""
        return self._turns_remaining

    def move_to(self, destination: str, is_end: bool = False) -> None:
        """Complete a 1-turn movement directly into an adjacent zone.

        Args:
            destination: Target zone name.
            is_end: True if destination is the end_hub.

        Raises:
            RuntimeError: If the drone is already delivered or in transit.
        """
        if self.is_delivered:
            raise RuntimeError(
                f"{self.label} is already delivered and cannot move."
            )
        if self.is_in_transit:
            raise RuntimeError(
                f"{self.label} is in transit and must complete transit first."
            )
        self._current_zone = destination
        self._state = (
            DroneState.DELIVERED if is_end else DroneState.AT_ZONE
        )

    def start_transit(
        self,
        connection: Connection,
        target_zone: str,
        total_turns: int = 2,
    ) -> None:
        """Begin a multi-turn movement across a connection (restricted zone).

        The first turn is consumed immediately upon entering the connection,
        leaving (total_turns - 1) turns until arrival.

        Args:
            connection: Connection being traversed.
            target_zone: Destination restricted zone name.
            total_turns: Total movement cost in turns (must be >= 2).

        Raises:
            RuntimeError: If the drone is delivered or already in transit.
            ValueError: If total_turns < 2 or connection does not link
                current_zone and target_zone.
        """
        if self.is_delivered:
            raise RuntimeError(
                f"{self.label} is already delivered and cannot start transit."
            )
        if self.is_in_transit:
            raise RuntimeError(f"{self.label} is already in transit.")
        if total_turns < 2:
            raise ValueError(
                f"Multi-turn transit requires total_turns >= 2, "
                f"got {total_turns}."
            )
        if connection.other_zone(self._current_zone) != target_zone:
            raise ValueError(
                f"Connection '{connection.name}' does not connect "
                f"'{self._current_zone}' to '{target_zone}'."
            )

        self._state = DroneState.IN_TRANSIT
        self._transit_connection = connection
        self._transit_target = target_zone
        self._turns_remaining = total_turns - 1

    def advance_transit(self, is_end: bool = False) -> str | None:
        """Advance a multi-turn transit by one turn.

        Args:
            is_end: True if the transit target is the end_hub.

        Returns:
            The destination zone name if the drone arrived on this turn,
            or None if still in transit.

        Raises:
            RuntimeError: If the drone is not currently in transit.
        """
        if not self.is_in_transit or self._transit_target is None:
            raise RuntimeError(f"{self.label} is not in transit.")

        self._turns_remaining -= 1
        if self._turns_remaining > 0:
            return None

        destination = self._transit_target
        self._current_zone = destination
        self._transit_connection = None
        self._transit_target = None
        self._turns_remaining = 0
        self._state = (
            DroneState.DELIVERED if is_end else DroneState.AT_ZONE
        )
        return destination

    def __repr__(self) -> str:
        """Return a developer-friendly string representation."""
        return (
            f"Drone(id={self._drone_id}, zone='{self._current_zone}', "
            f"state={self._state.value})"
        )
