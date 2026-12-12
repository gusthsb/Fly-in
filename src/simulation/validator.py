"""Independent validator for Fly-in simulation outputs."""

from collections.abc import Sequence

from src.models import Drone, DroneNetwork
from src.simulation.engine import SimulationEngine
from src.simulation.state import SimulationError, SimulationResult


class SimulationValidator:
    """Replays raw simulation output lines against a fresh SimulationEngine.

    Certifies that a simulation transcript respects every movement,
    restricted-transit, zone-capacity, connection-capacity, and completion
    rule defined in the specification.
    """

    def validate_output(
        self, network: DroneNetwork, output_lines: Sequence[str]
    ) -> SimulationResult:
        """Validate formatted output lines (e.g., 'D1-roof1 D2-corridorA').

        Args:
            network: The DroneNetwork the output was produced for.
            output_lines: Sequence of per-turn formatted strings.

        Returns:
            Verified SimulationResult reconstructed from the replay.

        Raises:
            SimulationError: If any token or turn violates simulation rules.
        """
        engine = SimulationEngine(network)
        conn_by_name = {conn.name: conn for conn in network.connections}

        for turn_idx, line in enumerate(output_lines, start=1):
            stripped = line.strip()
            actions: dict[int, str] = {}
            expected_tokens: dict[int, str] = {}

            if stripped:
                for token in stripped.split():
                    drone_id, target = self._parse_token(token, turn_idx)
                    if drone_id in actions:
                        raise SimulationError(
                            f"Turn {turn_idx}: duplicate move for "
                            f"D{drone_id}."
                        )
                    expected_tokens[drone_id] = token

                    if target in conn_by_name:
                        conn = conn_by_name[target]
                        drone = self._find_drone(engine, drone_id, turn_idx)
                        if not conn.connects(drone.current_zone):
                            raise SimulationError(
                                f"Turn {turn_idx}: D{drone_id} cannot enter "
                                f"connection '{target}' from "
                                f"'{drone.current_zone}'."
                            )
                        dest_zone_name = conn.other_zone(drone.current_zone)
                        dest_zone = network.get_zone(dest_zone_name)
                        if not dest_zone.is_restricted:
                            raise SimulationError(
                                f"Turn {turn_idx}: D{drone_id} used "
                                f"connection token '{target}' toward "
                                f"non-restricted zone '{dest_zone_name}'."
                            )
                        actions[drone_id] = dest_zone_name
                    else:
                        actions[drone_id] = target

            record = engine.step(actions)
            actual_tokens = {
                move.drone_id: move.format_token() for move in record.moves
            }
            if actual_tokens != expected_tokens:
                raise SimulationError(
                    f"Turn {turn_idx}: output mismatch. Expected "
                    f"{expected_tokens}, simulated {actual_tokens}."
                )

        if not engine.is_complete:
            raise SimulationError(
                "Simulation output ended before all drones were delivered."
            )
        return SimulationResult(turns=engine.history)

    def _parse_token(self, token: str, turn: int) -> tuple[int, str]:
        """Parse 'D<ID>-<target>' into (drone_id, target_name)."""
        if not token.startswith("D") or "-" not in token:
            raise SimulationError(
                f"Turn {turn}: invalid movement token '{token}'."
            )
        prefix, target = token.split("-", 1)
        raw_id = prefix[1:]
        if not raw_id.isdigit() or int(raw_id) <= 0 or not target:
            raise SimulationError(
                f"Turn {turn}: invalid movement token '{token}'."
            )
        return int(raw_id), target

    def _find_drone(
        self, engine: SimulationEngine, drone_id: int, turn: int
    ) -> Drone:
        """Look up a drone by ID from the engine or raise SimulationError."""
        for drone in engine.drones:
            if drone.drone_id == drone_id:
                return drone
        raise SimulationError(f"Turn {turn}: unknown drone D{drone_id}.")
