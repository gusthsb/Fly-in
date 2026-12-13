"""Custom residual flow network supporting Dinic Max-Flow and Min-Cost Flow."""

from collections import deque
from dataclasses import dataclass
import heapq


@dataclass
class FlowEdge:
    """Directed residual edge in a flow network.

    Attributes:
        to: Destination node index.
        rev: Index of the paired reverse edge in adjacency[to].
        capacity: Remaining residual capacity.
        cost: Per-unit traversal cost (non-negative for forward edges).
        flow: Current positive flow pushed along this edge.
        is_forward: True for original edges, False for residual back-edges.
        tag: Optional metadata describing the represented drone transition.
    """

    to: int
    rev: int
    capacity: int
    cost: int
    flow: int = 0
    is_forward: bool = True
    tag: tuple[int, str, str, int] | None = None


class FlowNetwork:
    """Custom-built directed flow network (no external graph libraries).

    Provides Dinic's algorithm for maximum flow and Successive Shortest Path
    (Dijkstra with Johnson potentials) for minimum-cost maximum flow.

    Attributes:
        node_count: Number of nodes currently allocated in the network.
    """

    def __init__(self, initial_nodes: int = 0) -> None:
        """Initialize the flow network with an optional number of nodes.

        Args:
            initial_nodes: Number of nodes to pre-allocate.
        """
        self._adj: list[list[FlowEdge]] = [
            [] for _ in range(initial_nodes)
        ]

    @property
    def node_count(self) -> int:
        """Return total allocated nodes in the flow network."""
        return len(self._adj)

    def add_node(self) -> int:
        """Allocate a new node and return its integer index."""
        node_id = len(self._adj)
        self._adj.append([])
        return node_id

    def add_edge(
        self,
        src: int,
        dst: int,
        capacity: int,
        cost: int = 0,
        tag: tuple[int, str, str, int] | None = None,
    ) -> FlowEdge:
        """Add a directed edge and its paired zero-capacity residual edge.

        Args:
            src: Origin node index.
            dst: Destination node index.
            capacity: Maximum flow capacity for this edge.
            cost: Per-unit cost (must be >= 0 for forward edges).
            tag: Optional metadata (turn, origin_zone, dest_zone, duration).

        Returns:
            The created forward FlowEdge.
        """
        forward = FlowEdge(
            to=dst,
            rev=len(self._adj[dst]),
            capacity=capacity,
            cost=cost,
            is_forward=True,
            tag=tag,
        )
        backward = FlowEdge(
            to=src,
            rev=len(self._adj[src]),
            capacity=0,
            cost=-cost,
            is_forward=False,
            tag=None,
        )
        self._adj[src].append(forward)
        self._adj[dst].append(backward)
        return forward

    def get_edges(self, node: int) -> list[FlowEdge]:
        """Return all outgoing residual edges from a node."""
        return self._adj[node]

    def max_flow_dinic(
        self, source: int, sink: int, flow_limit: int
    ) -> int:
        """Push up to `flow_limit` units of flow using Dinic's algorithm.

        Args:
            source: Source node index.
            sink: Sink node index.
            flow_limit: Maximum additional flow to push.

        Returns:
            Total additional flow pushed into `sink`.
        """
        total_pushed = 0
        while total_pushed < flow_limit:
            level = self._dinic_bfs(source, sink)
            if level[sink] < 0:
                break
            it_ptr = [0] * len(self._adj)
            while total_pushed < flow_limit:
                pushed = self._dinic_dfs(
                    source,
                    sink,
                    flow_limit - total_pushed,
                    level,
                    it_ptr,
                )
                if pushed == 0:
                    break
                total_pushed += pushed
        return total_pushed

    def min_cost_max_flow(
        self, source: int, sink: int, required_flow: int
    ) -> tuple[int, int]:
        """Push `required_flow` at minimum total cost via Dijkstra + SSP.

        Requires all forward edge costs to be non-negative.

        Args:
            source: Source node index.
            sink: Sink node index.
            required_flow: Desired units of flow to route.

        Returns:
            Tuple of (pushed_flow, total_cost).
        """
        num_nodes = len(self._adj)
        potentials = [0] * num_nodes
        pushed_flow = 0
        total_cost = 0
        inf = 10**18

        while pushed_flow < required_flow:
            dist = [inf] * num_nodes
            parent_node = [-1] * num_nodes
            parent_edge = [-1] * num_nodes
            dist[source] = 0
            heap: list[tuple[int, int]] = [(0, source)]

            while heap:
                cur_dist, u = heapq.heappop(heap)
                if cur_dist != dist[u]:
                    continue
                for edge_idx, edge in enumerate(self._adj[u]):
                    if edge.capacity <= 0:
                        continue
                    reduced = (
                        edge.cost + potentials[u] - potentials[edge.to]
                    )
                    next_dist = cur_dist + reduced
                    if next_dist < dist[edge.to]:
                        dist[edge.to] = next_dist
                        parent_node[edge.to] = u
                        parent_edge[edge.to] = edge_idx
                        heapq.heappush(heap, (next_dist, edge.to))

            if dist[sink] == inf:
                break

            for node in range(num_nodes):
                if dist[node] < inf:
                    potentials[node] += dist[node]

            augment = required_flow - pushed_flow
            curr = sink
            while curr != source:
                prev = parent_node[curr]
                edge = self._adj[prev][parent_edge[curr]]
                if edge.capacity < augment:
                    augment = edge.capacity
                curr = prev

            curr = sink
            while curr != source:
                prev = parent_node[curr]
                edge = self._adj[prev][parent_edge[curr]]
                rev_edge = self._adj[curr][edge.rev]
                edge.capacity -= augment
                edge.flow += augment
                rev_edge.capacity += augment
                rev_edge.flow -= augment
                curr = prev

            pushed_flow += augment
            total_cost += augment * potentials[sink]

        return pushed_flow, total_cost

    def _dinic_bfs(self, source: int, sink: int) -> list[int]:
        """Build Dinic's level graph via BFS."""
        level = [-1] * len(self._adj)
        level[source] = 0
        queue: deque[int] = deque([source])

        while queue:
            u = queue.popleft()
            for edge in self._adj[u]:
                if edge.capacity > 0 and level[edge.to] < 0:
                    level[edge.to] = level[u] + 1
                    queue.append(edge.to)
        return level

    def _dinic_dfs(
        self,
        u: int,
        sink: int,
        pushed: int,
        level: list[int],
        it_ptr: list[int],
    ) -> int:
        """Push blocking flow along shortest level-graph paths."""
        if u == sink or pushed == 0:
            return pushed

        edges = self._adj[u]
        while it_ptr[u] < len(edges):
            edge = edges[it_ptr[u]]
            if edge.capacity > 0 and level[edge.to] == level[u] + 1:
                tr = self._dinic_dfs(
                    edge.to,
                    sink,
                    min(pushed, edge.capacity),
                    level,
                    it_ptr,
                )
                if tr > 0:
                    edge.capacity -= tr
                    edge.flow += tr
                    rev = self._adj[edge.to][edge.rev]
                    rev.capacity += tr
                    rev.flow -= tr
                    return tr
            it_ptr[u] += 1
        return 0
