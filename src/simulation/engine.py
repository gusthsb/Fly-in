"""Turn-by-turn simulation engine enforcing all Fly-in movement rules."""

from collections.abc import Mapping, Sequence

from src.models import Connection, Drone, DroneNetwork
from src.simulation.state import (
    DroneMoveRecord,
    SimulationError,
    SimulationResult,
    TurnRecord,
)


class SimulationEngine:
    """Executes and enforces simultaneous turn-by-turn drone movements.

    Guarantees atomic turns: all movement, occupancy, restricted-transit,
    and connection-capacity constraints are validated before any drone state
    is mutated.

    Attributes:
        network: The DroneNetwork graph being simulated.
        turn_number: Number of turns completed so far.
        is_complete: True once every drone has reached the end_hub.
    """

    def __init__(self, network: DroneNetwork) -> None:
        """Initialize the engine with all drones positioned at start_hub.

        Args:
            network: Validated DroneNetwork instance.
        """
        self._network: DroneNetwork = network
        self._drones: dict[int, Drone] = {
            drone.drone_id: drone for drone in network.create_drones()
        }
        self._turn_number: int = 0
        self._history: list[TurnRecord] = []

    @property
    def network(self) -> DroneNetwork:
        """Return the underlying DroneNetwork."""
        return self._network

    @property
    def turn_number(self) -> int:
        """Return the number of completed simulation turns."""
        return self._turn_number

    @property
    def drones(self) -> tuple[Drone, ...]:
        """Return all drones ordered by ID."""
        return tuple(self._drones[idx] for idx in sorted(self._drones))

    @property
    def is_complete(self) -> bool:
        """Return True if all drones have been delivered to end_hub."""
        return all(drone.is_delivered for drone in self._drones.values())

    @property
    def history(self) -> tuple[TurnRecord, ...]:
        """Return all recorded turns so far."""
        return tuple(self._history)

    def step(self, actions: Mapping[int, str]) -> TurnRecord:
        """Validate and execute one simultaneous simulation turn.

        Drones currently in transit automatically complete their transit
        toward their restricted destination on this turn. Drones listed in
        `actions` attempt to move to the specified adjacent zone; all other
        undelivered drones stay in place.

        Args:
            actions: Mapping of drone_id -> destination zone name for drones
                initiating a move on this turn.

        Returns:
            TurnRecord snapshot for the completed turn.

        Raises:
            SimulationError: If any move violates connectivity, passability,
                transit, zone capacity, or connection capacity rules.
        """
        if self.is_complete:
            raise SimulationError(
                "Simulation is already complete; no further turns allowed."
            )

        next_turn = self._turn_number + 1
        self._validate_action_keys(actions, next_turn)

        # Plan transitions without mutating drones yet.
        direct_moves: dict[int, tuple[str, Connection]] = {}
        transit_starts: dict[int, tuple[str, Connection]] = {}
        transit_arrivals: dict[int, str] = {}
        conn_usage_by_key: dict[tuple[str, str], int] = {}

        for drone_id, drone in self._drones.items():
            if drone.is_delivered:
                continue

            if drone.is_in_transit:
                if drone_id in actions:
                    target = drone.transit_target
                    if actions[drone_id] != target:
                        raise SimulationError(
                            f"Turn {next_turn}: {drone.label} is in transit "
                            f"to '{target}' and cannot move to "
                            f"'{actions[drone_id]}'."
                        )
                if drone.transit_target is None:
                    raise SimulationError(
                        f"Turn {next_turn}: {drone.label} has no transit "
                        "target."
                    )
                transit_arrivals[drone_id] = drone.transit_target
                continue

            if drone_id not in actions:
                continue

            dest_name = actions[drone_id]
            conn = self._validate_new_move(drone, dest_name, next_turn)
            conn_usage_by_key[conn.key] = (
                conn_usage_by_key.get(conn.key, 0) + 1
            )

            dest_zone = self._network.get_zone(dest_name)
            if dest_zone.is_restricted:
                transit_starts[drone_id] = (dest_name, conn)
            else:
                direct_moves[drone_id] = (dest_name, conn)

        self._validate_connection_capacities(conn_usage_by_key, next_turn)
        zone_occupancy = self._compute_and_validate_occupancy(
            direct_moves, transit_starts, transit_arrivals, next_turn
        )

        # Commit all state transitions atomically.
        move_records: list[DroneMoveRecord] = []
        end_name = self._network.end_zone.name

        for drone_id in sorted(self._drones):
            drone = self._drones[drone_id]
            if drone_id in transit_arrivals:
                origin = drone.current_zone
                target = transit_arrivals[drone_id]
                arrived = drone.advance_transit(is_end=(target == end_name))
                if arrived is not None:
                    move_records.append(
                        DroneMoveRecord(
                            drone_id=drone_id,
                            drone_label=drone.label,
                            origin_zone=origin,
                            destination=arrived,
                            is_transit=False,
                        )
                    )
            elif drone_id in transit_starts:
                origin = drone.current_zone
                target, conn = transit_starts[drone_id]
                drone.start_transit(conn, target_zone=target, total_turns=2)
                move_records.append(
                    DroneMoveRecord(
                        drone_id=drone_id,
                        drone_label=drone.label,
                        origin_zone=origin,
                        destination=conn.name,
                        is_transit=True,
                    )
                )
            elif drone_id in direct_moves:
                origin = drone.current_zone
                target, _ = direct_moves[drone_id]
                drone.move_to(target, is_end=(target == end_name))
                move_records.append(
                    DroneMoveRecord(
                        drone_id=drone_id,
                        drone_label=drone.label,
                        origin_zone=origin,
                        destination=target,
                        is_transit=False,
                    )
                )

        connection_usage = {
            conn.name: conn_usage_by_key.get(conn.key, 0)
            for conn in self._network.connections
        }
        drone_positions: dict[int, str] = {}
        delivered_count = 0
        for drone_id in sorted(self._drones):
            drone = self._drones[drone_id]
            if drone.is_delivered:
                delivered_count += 1
                drone_positions[drone_id] = drone.current_zone
            elif drone.is_in_transit and drone.transit_connection is not None:
                drone_positions[drone_id] = drone.transit_connection.name
            else:
                drone_positions[drone_id] = drone.current_zone

        self._turn_number = next_turn
        record = TurnRecord(
            turn_number=next_turn,
            moves=tuple(move_records),
            zone_occupancy=zone_occupancy,
            connection_usage=connection_usage,
            drone_positions=drone_positions,
            delivered_count=delivered_count,
        )
        self._history.append(record)
        return record

    def run_plan(
        self, turn_plans: Sequence[Mapping[int, str]]
    ) -> SimulationResult:
        """Execute a full multi-turn plan and verify all drones are delivered.

        Args:
            turn_plans: Sequence of per-turn action mappings.

        Returns:
            SimulationResult containing all executed turns.

        Raises:
            SimulationError: If any turn is invalid or drones remain
                undelivered after the final turn.
        """
        for actions in turn_plans:
            self.step(actions)

        if not self.is_complete:
            undelivered = [
                drone.label
                for drone in self.drones
                if not drone.is_delivered
            ]
            raise SimulationError(
                "Simulation plan ended with undelivered drones: "
                f"{', '.join(undelivered)}."
            )
        return SimulationResult(turns=tuple(self._history))

    def _validate_action_keys(
        self, actions: Mapping[int, str], turn: int
    ) -> None:
        """Ensure every drone ID in actions exists and is not delivered."""
        for drone_id in actions:
            if drone_id not in self._drones:
                raise SimulationError(
                    f"Turn {turn}: unknown drone ID {drone_id}."
                )
            drone = self._drones[drone_id]
            if drone.is_delivered:
                raise SimulationError(
                    f"Turn {turn}: {drone.label} is already delivered."
                )

    def _validate_new_move(
        self, drone: Drone, dest_name: str, turn: int
    ) -> Connection:
        """Validate that a drone can legally move from its zone to dest."""
        if not self._network.has_zone(dest_name):
            raise SimulationError(
                f"Turn {turn}: {drone.label} targets unknown zone "
                f"'{dest_name}'."
            )
        dest_zone = self._network.get_zone(dest_name)
        if not dest_zone.is_passable:
            raise SimulationError(
                f"Turn {turn}: {drone.label} cannot enter blocked zone "
                f"'{dest_name}'."
            )
        if not self._network.has_connection(drone.current_zone, dest_name):
            raise SimulationError(
                f"Turn {turn}: {drone.label} has no connection from "
                f"'{drone.current_zone}' to '{dest_name}'."
            )
        return self._network.get_connection(drone.current_zone, dest_name)

    def _validate_connection_capacities(
        self, conn_usage: Mapping[tuple[str, str], int], turn: int
    ) -> None:
        """Verify no connection exceeds its max_link_capacity on this turn."""
        for conn in self._network.connections:
            used = conn_usage.get(conn.key, 0)
            if used > conn.max_link_capacity:
                raise SimulationError(
                    f"Turn {turn}: connection '{conn.name}' exceeded "
                    f"capacity ({used}/{conn.max_link_capacity})."
                )

    def _compute_and_validate_occupancy(
        self,
        direct_moves: Mapping[int, tuple[str, Connection]],
        transit_starts: Mapping[int, tuple[str, Connection]],
        transit_arrivals: Mapping[int, str],
        turn: int,
    ) -> dict[str, int]:
        """Compute end-of-turn zone counts and enforce max_drones limits."""
        occupancy: dict[str, int] = {
            zone.name: 0 for zone in self._network.zones
        }

        for drone_id, drone in self._drones.items():
            if drone_id in transit_arrivals:
                occupancy[transit_arrivals[drone_id]] += 1
            elif drone_id in transit_starts:
                # Drone leaves origin and is on the connection, not in a zone.
                continue
            elif drone_id in direct_moves:
                occupancy[direct_moves[drone_id][0]] += 1
            else:
                # Drone stays in its current zone (including delivered drones).
                occupancy[drone.current_zone] += 1

        for zone in self._network.zones:
            if zone.has_unlimited_capacity:
                continue
            count = occupancy[zone.name]
            if count > zone.max_drones:
                raise SimulationError(
                    f"Turn {turn}: zone '{zone.name}' exceeded max_drones "
                    f"({count}/{zone.max_drones})."
                )

        return occupancy
