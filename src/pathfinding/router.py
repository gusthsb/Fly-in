"""Multi-drone pathfinding and optimal scheduling via Time-Expanded Flow."""

from abc import ABC, abstractmethod
import heapq

from src.models import DroneNetwork, Zone
from src.parser.exceptions import UnsolvableMapError
from src.pathfinding.flow_network import FlowEdge, FlowNetwork
from src.simulation import SimulationEngine, SimulationResult


class BaseRouter(ABC):
    """Abstract base class for multi-drone routing strategies."""

    @abstractmethod
    def route(self, network: DroneNetwork) -> SimulationResult:
        """Compute and simulate a complete conflict-free routing plan.

        Args:
            network: Validated DroneNetwork instance.

        Returns:
            Verified SimulationResult delivering all drones to end_hub.
        """


class TimeExpandedRouter(BaseRouter):
    """Optimal multi-drone router using a Time-Expanded Flow Network.

    Strategy:
        1. Find the exact minimum turn horizon T* by incrementally expanding
           a time-layered network and pushing maximum flow with Dinic's
           algorithm until all `nb_drones` reach `end_hub`.
        2. Solve Min-Cost Max-Flow at horizon T* (with non-negative costs
           preferring priority zones and early arrivals) to obtain a clean,
           non-redundant integer flow.
        3. Decompose the flow into individual drone trajectories and execute
           them through SimulationEngine to certify 100% rule compliance.
    """

    _COST_WAIT_END: int = 0
    _COST_WAIT_ZONE: int = 10
    _COST_PRIORITY_MOVE: int = 11
    _COST_NORMAL_MOVE: int = 12
    _COST_RESTRICTED_MOVE: int = 24

    def route(self, network: DroneNetwork) -> SimulationResult:
        """Find an optimal turn-minimizing schedule and simulate it.

        Args:
            network: Validated DroneNetwork to solve.

        Returns:
            Verified SimulationResult with minimum total turns.

        Raises:
            UnsolvableMapError: If no path connects start_hub to end_hub.
        """
        if not network.has_valid_path():
            raise UnsolvableMapError(
                f"No valid path from '{network.start_zone.name}' "
                f"to '{network.end_zone.name}'."
            )

        min_horizon = self._find_minimum_horizon(network)
        flow_net, source, sink = self._build_time_expanded_network(
            network, min_horizon
        )
        pushed, _ = flow_net.min_cost_max_flow(
            source, sink, network.nb_drones
        )
        if pushed != network.nb_drones:
            raise UnsolvableMapError(
                f"Could only route {pushed}/{network.nb_drones} drones."
            )

        turn_plans = self._extract_turn_plans(
            flow_net, source, sink, network.nb_drones, min_horizon
        )
        engine = SimulationEngine(network)
        return engine.run_plan(turn_plans)

    def _compute_shortest_path_turns(self, network: DroneNetwork) -> int:
        """Compute single-drone shortest travel time via Dijkstra."""
        start_name = network.start_zone.name
        end_name = network.end_zone.name
        dist: dict[str, int] = {start_name: 0}
        heap: list[tuple[int, str]] = [(0, start_name)]

        while heap:
            cur_cost, zone_name = heapq.heappop(heap)
            if zone_name == end_name:
                return cur_cost
            if cur_cost > dist.get(zone_name, 10**9):
                continue
            for neighbor, _ in network.get_neighbors(zone_name):
                next_cost = cur_cost + neighbor.movement_cost
                if next_cost < dist.get(neighbor.name, 10**9):
                    dist[neighbor.name] = next_cost
                    heapq.heappush(heap, (next_cost, neighbor.name))

        raise UnsolvableMapError(
            f"No valid path from '{start_name}' to '{end_name}'."
        )

    def _find_minimum_horizon(self, network: DroneNetwork) -> int:
        """Find exact minimum turns T* via exponential + binary search."""
        lower_bound = self._compute_shortest_path_turns(network)
        return self._search_exact_horizon(network, lower_bound)

    def _search_exact_horizon(
        self, network: DroneNetwork, lower_bound: int
    ) -> int:
        """Find exact minimum T* using exponential + binary search + Dinic."""
        nb_drones = network.nb_drones

        def is_feasible(horizon: int) -> bool:
            net, src, snk = self._build_time_expanded_network(network, horizon)
            return net.max_flow_dinic(src, snk, nb_drones) == nb_drones

        if is_feasible(lower_bound):
            return lower_bound

        low = lower_bound
        high = max(lower_bound + 1, lower_bound + nb_drones)
        while not is_feasible(high):
            low = high
            high *= 2

        while low + 1 < high:
            mid = (low + high) // 2
            if is_feasible(mid):
                high = mid
            else:
                low = mid
        return high

    def _build_time_expanded_network(
        self, network: DroneNetwork, horizon: int
    ) -> tuple[FlowNetwork, int, int]:
        """Construct a complete Time-Expanded FlowNetwork for 0..horizon."""
        nb_drones = network.nb_drones
        passable_zones = [z for z in network.zones if z.is_passable]
        start_name = network.start_zone.name
        end_name = network.end_zone.name

        flow_net = FlowNetwork()
        in_nodes: dict[tuple[str, int], int] = {}
        out_nodes: dict[tuple[str, int], int] = {}

        for t in range(horizon + 1):
            for zone in passable_zones:
                node_in = flow_net.add_node()
                node_out = flow_net.add_node()
                in_nodes[(zone.name, t)] = node_in
                out_nodes[(zone.name, t)] = node_out
                cap = self._effective_zone_capacity(zone, nb_drones)
                flow_net.add_edge(node_in, node_out, capacity=cap, cost=0)

        for t in range(horizon):
            for zone in passable_zones:
                u_out = out_nodes[(zone.name, t)]
                wait_cost = (
                    self._COST_WAIT_END
                    if zone.name == end_name
                    else self._COST_WAIT_ZONE
                )
                wait_cap = self._effective_zone_capacity(zone, nb_drones)
                flow_net.add_edge(
                    u_out,
                    in_nodes[(zone.name, t + 1)],
                    capacity=wait_cap,
                    cost=wait_cost,
                    tag=(t, zone.name, zone.name, 1),
                )

                if zone.name == end_name:
                    continue

                for neighbor, conn in network.get_neighbors(zone.name):
                    duration = neighbor.movement_cost
                    if t + duration > horizon:
                        continue
                    link_cap = min(conn.max_link_capacity, nb_drones)
                    if neighbor.is_restricted:
                        step_cost = self._COST_RESTRICTED_MOVE
                    elif neighbor.is_priority:
                        step_cost = self._COST_PRIORITY_MOVE
                    else:
                        step_cost = self._COST_NORMAL_MOVE

                    flow_net.add_edge(
                        u_out,
                        in_nodes[(neighbor.name, t + duration)],
                        capacity=link_cap,
                        cost=step_cost,
                        tag=(t, zone.name, neighbor.name, duration),
                    )

        source = out_nodes[(start_name, 0)]
        sink = in_nodes[(end_name, horizon)]
        return flow_net, source, sink

    def _extract_turn_plans(
        self,
        flow_net: FlowNetwork,
        source: int,
        sink: int,
        nb_drones: int,
        horizon: int,
    ) -> list[dict[int, str]]:
        """Decompose integer flow into per-turn drone movement dictionaries."""
        turn_plans: list[dict[int, str]] = [{} for _ in range(horizon)]

        drone_paths: list[list[tuple[int, str]]] = []

        for drone_id in range(1, nb_drones + 1):
            curr = source
            path_moves: list[tuple[int, str]] = []
            while curr != sink:
                chosen: FlowEdge | None = None
                for edge in flow_net.get_edges(curr):
                    if edge.is_forward and edge.flow > 0:
                        chosen = edge
                        break
                if chosen is None:
                    raise UnsolvableMapError(
                        f"Failed to extract path for D{drone_id} from flow."
                    )
                chosen.flow -= 1
                if chosen.tag is not None:
                    turn_idx, origin, dest, _ = chosen.tag
                    if origin != dest:
                        path_moves.append((turn_idx, dest))
                curr = chosen.to
            drone_paths.append(path_moves)

        # Assign lower drone IDs (D1, D2, ...) to earlier-departing routes.
        drone_paths.sort(key=lambda moves: moves[0][0] if moves else horizon)
        for drone_id, moves in enumerate(drone_paths, start=1):
            for turn_idx, dest in moves:
                turn_plans[turn_idx][drone_id] = dest

        return turn_plans

    @staticmethod
    def _effective_zone_capacity(zone: Zone, nb_drones: int) -> int:
        """Clamp zone capacity to nb_drones to handle huge capacity values."""
        if zone.has_unlimited_capacity:
            return nb_drones
        return min(zone.max_drones, nb_drones)
