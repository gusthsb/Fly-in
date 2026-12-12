"""Custom graph representation of the drone zone network."""

from collections import deque

from src.models.connection import Connection
from src.models.drone import Drone
from src.models.zone import Zone


class DroneNetwork:
    """Object-oriented graph storing zones, connections, and drone count.

    Implemented from scratch without external graph libraries.

    Attributes:
        nb_drones: Total number of drones to route from start to end.
        zones: All registered Zone objects in insertion order.
        connections: All registered Connection objects in insertion order.
        start_zone: The unique start_hub Zone in the network.
        end_zone: The unique end_hub Zone in the network.
    """

    def __init__(self, nb_drones: int) -> None:
        """Initialize an empty drone network.

        Args:
            nb_drones: Total number of drones to route (must be positive).

        Raises:
            ValueError: If nb_drones is not a positive integer.
        """
        if nb_drones <= 0:
            raise ValueError(
                f"nb_drones must be a positive integer, got {nb_drones}."
            )
        self._nb_drones: int = nb_drones
        self._zones: dict[str, Zone] = {}
        self._connections: dict[tuple[str, str], Connection] = {}
        self._adjacency: dict[str, list[tuple[str, Connection]]] = {}
        self._start_zone: Zone | None = None
        self._end_zone: Zone | None = None

    @property
    def nb_drones(self) -> int:
        """Return the number of drones in the simulation."""
        return self._nb_drones

    @property
    def zones(self) -> tuple[Zone, ...]:
        """Return all zones in insertion order."""
        return tuple(self._zones.values())

    @property
    def connections(self) -> tuple[Connection, ...]:
        """Return all connections in insertion order."""
        return tuple(self._connections.values())

    @property
    def start_zone(self) -> Zone:
        """Return the unique start_hub zone.

        Raises:
            ValueError: If no start_hub has been added yet.
        """
        if self._start_zone is None:
            raise ValueError("Network does not have a start_hub defined.")
        return self._start_zone

    @property
    def end_zone(self) -> Zone:
        """Return the unique end_hub zone.

        Raises:
            ValueError: If no end_hub has been added yet.
        """
        if self._end_zone is None:
            raise ValueError("Network does not have an end_hub defined.")
        return self._end_zone

    def add_zone(self, zone: Zone) -> None:
        """Register a new zone in the network.

        Args:
            zone: Zone instance to add.

        Raises:
            ValueError: If the zone name already exists, or if a duplicate
                start_hub / end_hub is added.
        """
        if zone.name in self._zones:
            raise ValueError(f"Duplicate zone name: '{zone.name}'.")
        if zone.is_start and self._start_zone is not None:
            raise ValueError(
                f"Duplicate start_hub '{zone.name}': "
                f"'{self._start_zone.name}' is already defined."
            )
        if zone.is_end and self._end_zone is not None:
            raise ValueError(
                f"Duplicate end_hub '{zone.name}': "
                f"'{self._end_zone.name}' is already defined."
            )

        self._zones[zone.name] = zone
        self._adjacency[zone.name] = []
        if zone.is_start:
            self._start_zone = zone
        if zone.is_end:
            self._end_zone = zone

    def add_connection(self, connection: Connection) -> None:
        """Register a bidirectional connection between two existing zones.

        Args:
            connection: Connection instance to add.

        Raises:
            ValueError: If either zone is undefined or if the connection
                already exists (in either direction).
        """
        if connection.zone_a not in self._zones:
            raise ValueError(
                f"Connection references undefined zone '{connection.zone_a}'."
            )
        if connection.zone_b not in self._zones:
            raise ValueError(
                f"Connection references undefined zone '{connection.zone_b}'."
            )
        if connection.key in self._connections:
            raise ValueError(
                f"Duplicate connection between '{connection.zone_a}' "
                f"and '{connection.zone_b}'."
            )

        self._connections[connection.key] = connection
        self._adjacency[connection.zone_a].append(
            (connection.zone_b, connection)
        )
        self._adjacency[connection.zone_b].append(
            (connection.zone_a, connection)
        )

    def has_zone(self, name: str) -> bool:
        """Return True if a zone with the given name exists."""
        return name in self._zones

    def get_zone(self, name: str) -> Zone:
        """Look up a zone by name.

        Args:
            name: Zone identifier.

        Returns:
            Matching Zone instance.

        Raises:
            KeyError: If no zone with that name exists.
        """
        if name not in self._zones:
            raise KeyError(f"Unknown zone: '{name}'.")
        return self._zones[name]

    def has_connection(self, zone_a: str, zone_b: str) -> bool:
        """Return True if a direct connection exists between two zones."""
        key = (zone_a, zone_b) if zone_a <= zone_b else (zone_b, zone_a)
        return key in self._connections

    def get_connection(self, zone_a: str, zone_b: str) -> Connection:
        """Look up the connection between two zones (direction-agnostic).

        Args:
            zone_a: First zone name.
            zone_b: Second zone name.

        Returns:
            Matching Connection instance.

        Raises:
            KeyError: If no direct connection exists between those zones.
        """
        key = (zone_a, zone_b) if zone_a <= zone_b else (zone_b, zone_a)
        if key not in self._connections:
            raise KeyError(
                f"No connection between '{zone_a}' and '{zone_b}'."
            )
        return self._connections[key]

    def get_neighbors(
        self,
        zone_name: str,
        include_blocked: bool = False,
    ) -> list[tuple[Zone, Connection]]:
        """Return adjacent zones and their linking connections.

        Args:
            zone_name: Origin zone name.
            include_blocked: If False (default), excludes blocked zones.

        Returns:
            List of (neighbor_zone, connection) tuples.

        Raises:
            KeyError: If zone_name is not in the network.
        """
        if zone_name not in self._adjacency:
            raise KeyError(f"Unknown zone: '{zone_name}'.")

        neighbors: list[tuple[Zone, Connection]] = []
        for neighbor_name, conn in self._adjacency[zone_name]:
            neighbor = self._zones[neighbor_name]
            if include_blocked or neighbor.is_passable:
                neighbors.append((neighbor, conn))
        return neighbors

    def has_valid_path(self) -> bool:
        """Check via BFS whether any passable path connects start to end.

        Returns:
            True if end_zone is reachable from start_zone without entering
            blocked zones, False otherwise.
        """
        if self._start_zone is None or self._end_zone is None:
            return False
        if not self._start_zone.is_passable or not self._end_zone.is_passable:
            return False

        visited: set[str] = {self._start_zone.name}
        queue: deque[str] = deque([self._start_zone.name])

        while queue:
            current = queue.popleft()
            if current == self._end_zone.name:
                return True
            for neighbor, _ in self.get_neighbors(current):
                if neighbor.name not in visited:
                    visited.add(neighbor.name)
                    queue.append(neighbor.name)
        return False

    def create_drones(self) -> list[Drone]:
        """Instantiate all drones positioned at the start_hub.

        Returns:
            List of Drone objects with IDs 1 through nb_drones.
        """
        start_name = self.start_zone.name
        return [
            Drone(drone_id=idx, start_zone=start_name)
            for idx in range(1, self._nb_drones + 1)
        ]
