"""Zone types and Zone domain entity."""

from dataclasses import dataclass
from enum import Enum


class ZoneType(Enum):
    """Supported zone types and their movement semantics.

    Attributes:
        NORMAL: Standard zone costing 1 turn to enter (default).
        BLOCKED: Inaccessible obstacle; drones cannot enter or pass through.
        RESTRICTED: Dangerous zone costing 2 turns (1 turn on the connection,
            arriving on the next turn).
        PRIORITY: Preferred zone costing 1 turn, prioritized in pathfinding.
    """

    NORMAL = "normal"
    BLOCKED = "blocked"
    RESTRICTED = "restricted"
    PRIORITY = "priority"

    @property
    def is_passable(self) -> bool:
        """Return True if drones are allowed to enter this zone type."""
        return self is not ZoneType.BLOCKED

    @property
    def movement_cost(self) -> int:
        """Return the number of turns required to enter this zone type.

        Returns:
            1 for normal/priority zones, 2 for restricted zones.

        Raises:
            ValueError: If called on a blocked zone.
        """
        if self is ZoneType.BLOCKED:
            raise ValueError("Blocked zones cannot be entered.")
        if self is ZoneType.RESTRICTED:
            return 2
        return 1

    @classmethod
    def from_str(cls, value: str) -> "ZoneType":
        """Parse a ZoneType from its string name.

        Args:
            value: Raw zone type string from a map file.

        Returns:
            Matching ZoneType enum member.

        Raises:
            ValueError: If the string does not match any valid zone type.
        """
        try:
            return cls(value)
        except ValueError as exc:
            valid = ", ".join(member.value for member in cls)
            raise ValueError(
                f"Invalid zone type '{value}'. Expected one of: {valid}."
            ) from exc


@dataclass(frozen=True)
class Zone:
    """Immutable representation of a zone (node) in the drone network.

    Attributes:
        name: Unique identifier (no spaces or dashes).
        x: Integer X coordinate.
        y: Integer Y coordinate.
        zone_type: Movement behavior category of the zone.
        color: Optional visual color label.
        max_drones: Maximum simultaneous drone occupancy (ignored on
            start/end hubs).
        is_start: Whether this zone is the unique start_hub.
        is_end: Whether this zone is the unique end_hub.
    """

    name: str
    x: int
    y: int
    zone_type: ZoneType = ZoneType.NORMAL
    color: str | None = None
    max_drones: int = 1
    is_start: bool = False
    is_end: bool = False

    def __post_init__(self) -> None:
        """Validate zone invariants after initialization."""
        if not self.name or "-" in self.name or any(
            ch.isspace() for ch in self.name
        ):
            raise ValueError(
                f"Invalid zone name '{self.name}': must be non-empty "
                "and contain no spaces or dashes."
            )
        if self.is_start and self.is_end:
            raise ValueError(
                f"Zone '{self.name}' cannot be both start_hub and end_hub."
            )
        if self.max_drones <= 0:
            raise ValueError(
                f"Zone '{self.name}' max_drones must be positive, "
                f"got {self.max_drones}."
            )

    @property
    def has_unlimited_capacity(self) -> bool:
        """Return True if this zone has no occupancy limit (start or end)."""
        return self.is_start or self.is_end

    @property
    def is_passable(self) -> bool:
        """Return True if drones can enter this zone."""
        return self.zone_type.is_passable

    @property
    def is_restricted(self) -> bool:
        """Return True if entering this zone requires 2 turns."""
        return self.zone_type is ZoneType.RESTRICTED

    @property
    def is_priority(self) -> bool:
        """Return True if this zone should be preferred in pathfinding."""
        return self.zone_type is ZoneType.PRIORITY

    @property
    def movement_cost(self) -> int:
        """Return the turn cost to enter this zone."""
        return self.zone_type.movement_cost
