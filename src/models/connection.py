"""Connection (undirected edge) domain entity."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Connection:
    """Immutable bidirectional link between two zones.

    Attributes:
        zone_a: First endpoint zone name (as defined in the map).
        zone_b: Second endpoint zone name (as defined in the map).
        max_link_capacity: Maximum drones allowed on this link per turn.
    """

    zone_a: str
    zone_b: str
    max_link_capacity: int = 1

    def __post_init__(self) -> None:
        """Validate connection invariants after initialization."""
        if not self.zone_a or not self.zone_b:
            raise ValueError("Connection endpoints must be non-empty.")
        if self.zone_a == self.zone_b:
            raise ValueError(
                f"Self-loop connection is not allowed: '{self.zone_a}'."
            )
        if self.max_link_capacity <= 0:
            raise ValueError(
                f"Connection '{self.name}' max_link_capacity must be "
                f"positive, got {self.max_link_capacity}."
            )

    @property
    def name(self) -> str:
        """Return the connection identifier in definition order."""
        return f"{self.zone_a}-{self.zone_b}"

    @property
    def key(self) -> tuple[str, str]:
        """Return a canonical undirected key for duplicate detection."""
        if self.zone_a <= self.zone_b:
            return (self.zone_a, self.zone_b)
        return (self.zone_b, self.zone_a)

    def connects(self, zone_name: str) -> bool:
        """Return True if the given zone is an endpoint of this connection."""
        return zone_name == self.zone_a or zone_name == self.zone_b

    def other_zone(self, zone_name: str) -> str:
        """Return the opposite endpoint zone name.

        Args:
            zone_name: One endpoint of this connection.

        Returns:
            The name of the connected zone on the other side.

        Raises:
            ValueError: If zone_name is not an endpoint of this connection.
        """
        if zone_name == self.zone_a:
            return self.zone_b
        if zone_name == self.zone_b:
            return self.zone_a
        raise ValueError(
            f"Zone '{zone_name}' is not part of connection '{self.name}'."
        )
