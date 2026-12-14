*This project has been created as part of the 42 curriculum by gustde-s.*

# Fly-in

## Description

**Fly-in** is an autonomous multi-drone routing and simulation system written in Python 3.10+. Given a map file describing a network of connected zones with capacity limits and movement constraints, the program computes a conflict-free schedule that moves every drone from the unique `start_hub` to the unique `end_hub` in the **minimum possible number of simulation turns**.

The project is built strictly from scratch following object-oriented design principles, full static type safety (`mypy --strict`), and PEP 8 / PEP 257 style compliance (`flake8`), without using any external graph libraries.

### Key Features

- **Custom Graph Engine (`src/models/`)**: Immutable `Zone` and `Connection` entities, stateful `Drone` lifecycle (`AT_ZONE`, `IN_TRANSIT`, `DELIVERED`), and a custom adjacency-list `DroneNetwork` with BFS reachability checks.
- **Strict Map Parser (`src/parser/`)**: Validates file syntax, metadata tags in any order, unique names and undirected connections (`a-b` / `b-a`), positive capacities, and reports clear line-numbered errors without crashing. Separates syntax errors (`MapParseError`) from disconnected graphs (`UnsolvableMapError`).
- **Atomic Simulation Engine & Validator (`src/simulation/`)**: Enforces simultaneous turn execution, same-turn capacity release on departure, 2-turn `restricted` zone transits, `max_drones` and `max_link_capacity` limits, and independent transcript verification (`SimulationValidator`).
- **Exact Optimal Router (`src/pathfinding/`)**: Custom Dinic Max-Flow and Min-Cost Max-Flow solver over a Time-Expanded Network.
- **CLI Visualization (`src/visualization/`)**: Polymorphic `BaseVisualizer` hierarchy with `PlainVisualizer` (strict specification format) and `TerminalVisualizer` (rich ANSI-colored CLI dashboard with progress bars, drone rosters, and active links via `--color`).

---

## Instructions

### Requirements

- Python `3.10` or later
- `pip` / `venv` (or `uv`, if available)

### Installation

```bash
make install
```

This sets up the virtual environment (`.venv`) and installs the development tools (`flake8`, `mypy`) using `uv` when available or `python3 -m venv` + `pip` as a fallback.

### Execution

Run the simulation with the default map (`maps/easy/01_linear_path.txt`):

```bash
make run
```

Run on a specific map (pure specification output format):

```bash
make run MAP=maps/medium/03_priority_puzzle.txt
# or directly:
python3 main.py maps/medium/03_priority_puzzle.txt
```

Run with **rich colored CLI visualization**:

```bash
make run MAP=maps/medium/03_priority_puzzle.txt ARGS="--color"
```

### Debugging, Linting, and Cleanup

```bash
make debug        # Run with Python's built-in debugger (pdb)
make lint         # Run flake8 . and mypy . with mandatory flags
make lint-strict  # Run flake8 . and mypy . --strict
make clean        # Remove __pycache__, .mypy_cache, .pytest_cache, etc.
```

---

## Algorithm Explanation

### Problem Formulation: Time-Expanded Flow Network

Routing multiple drones simultaneously with zone occupancy limits (`max_drones`), link capacities (`max_link_capacity`), and multi-turn `restricted` zones cannot be solved optimally by greedy per-drone pathfinding due to bottlenecks, strategic waiting, and deadlocks.

Instead, `TimeExpandedRouter` models the problem as a **Time-Expanded Flow Network** over discrete turn layers $t = 0, 1, \dots, T$:

1. **Zone Capacity via Node Splitting**: Each passable zone $z$ at turn $t$ is split into two nodes, $\text{in}(z, t) \to \text{out}(z, t)$, linked by a directed edge of capacity $\min(\text{max\_drones}(z), D)$ (or $D$ for `start_hub` and `end_hub`, where $D = \text{nb\_drones}$). Clamping by $D$ ensures arbitrarily large capacities (e.g., `1000000`) never impact memory or runtime.
2. **Simultaneous Movement & Same-Turn Vacating**: Leaving $\text{out}(u, t)$ and arriving at $\text{in}(v, t + 1)$ naturally frees $u$'s slot at turn $t + 1$, allowing single-file convoys to advance every turn.
3. **Restricted Zones (2-Turn Transit)**: Entering a `restricted` zone $v$ from $u$ at turn $t$ is represented as a directed edge $\text{out}(u, t) \to \text{in}(v, t + 2)$ with capacity $\min(\text{max\_link\_capacity}, D)$, occupying the link on turn $t + 1$ and arriving at turn $t + 2$.
4. **Waiting**: Staying at zone $z$ is an edge $\text{out}(z, t) \to \text{in}(z, t + 1)$.

### Two-Phase Exact Optimization

1. **Phase 1 — Exact Minimum Horizon ($T^*$)**:
   - Compute a single-drone lower bound via Dijkstra on the base graph (cost `1` for `normal`/`priority`, `2` for `restricted`).
   - Use exponential + binary search over horizon $T$, testing feasibility at each step using **Dinic's Max-Flow algorithm** (`FlowNetwork.max_flow_dinic`) until the exact smallest $T^*$ that routes all $D$ drones is found.
2. **Phase 2 — Priority-Aware Min-Cost Max-Flow at $T^*$**:
   - Solve **Min-Cost Max-Flow** (`FlowNetwork.min_cost_max_flow` via Successive Shortest Path with Dijkstra and Johnson potentials) at horizon $T^*$ using strictly non-negative edge costs:
     - Wait at `end_hub`: `0` (rewards early delivery)
     - Wait at any other zone: `10`
     - Move into a `priority` zone: `11`
     - Move into a `normal` zone: `12`
     - Move into a `restricted` zone: `24`
   - Because `10 < 11 < 12`, priority zones are strictly preferred over equal-length normal routes, while staying put (`10 + 10 = 20`) is always strictly cheaper than two drones swapping in opposite directions across the same connection (`11 + 11 = 22`), preventing opposite-direction link conflicts.
3. **Phase 3 — Flow Decomposition & Verification**:
   - Decompose the integral flow of $D$ units into $D$ individual drone paths and execute them through `SimulationEngine` to guarantee 100% rule compliance.

### Complexity & Trade-offs

- **Time-Expanded Graph Size**: $V_T = O(V \cdot T^*)$ nodes and $E_T = O((V + E) \cdot T^*)$ edges.
- **Time Complexity**: $O(\log T^*)$ Dinic feasibility checks plus $O(D \cdot E_T \log V_T)$ for Min-Cost Max-Flow.
- **Trade-off**: Consumes $O((V + E) \cdot T^*)$ memory instead of $O(V + E)$ for greedy heuristics, in exchange for **mathematically guaranteed exact optimal turn counts** and zero deadlocks across all topologies.

### Benchmark Results (All 9 Mandatory Maps + Challenger Bonus)

| Map | Drones | Optimum | Result | Validated |
| :--- | :---: | :---: | :---: | :---: |
| `easy/01_linear_path.txt` | 2 | 4 | **4** | Yes |
| `easy/02_simple_fork.txt` | 4 | 4 | **4** | Yes |
| `easy/03_basic_capacity.txt` | 4 | 4 | **4** | Yes |
| `medium/01_dead_end_trap.txt` | 5 | 8 | **8** | Yes |
| `medium/02_circular_loop.txt` | 6 | 10 | **10** | Yes |
| `medium/03_priority_puzzle.txt` | 5 | 6 | **6** | Yes |
| `hard/01_maze_nightmare.txt` | 8 | 13 | **13** | Yes |
| `hard/02_capacity_hell.txt` | 12 | 16 | **16** | Yes |
| `hard/03_ultimate_challenge.txt` | 15 | 26 | **26** | Yes |
| `challenger/01_the_impossible_dream.txt` *(Bonus)* | 25 | 43 | **43** | Yes |

---

## Visual Representation

Both visualizers inherit from `BaseVisualizer` (`src/visualization/base.py`), which maps any single-word `color` metadata label (with deterministic fallback for custom names) to ANSI escape sequences:

1. **Plain Specification Visualizer (default)**:
   - Outputs the exact specification format (`D<ID>-<zone>` / `D<ID>-<connection>`, one line per turn), ideal for automated evaluation scripts and pipelines.
2. **Rich Colored CLI Visualizer (`--color`)**:
   - Framed overview banner showing fleet size, zone/link counts, total turns, and a color-coded legend (`[S]/[E]` Start/End, `[•]` Normal, `[P]` Priority, `[R]` Restricted, `[X]` Blocked).
   - 2D Unicode map graph and colorized adjacency overview displaying zone coordinates and capacities.
   - Per-turn structured cards with a live Unicode delivery progress bar, color-coded origin-to-destination movement arrows, active link usage (`conn(used/cap)`), and per-zone occupancy with exact drone rosters (`[D1, D2]`).
   - Final summary box reporting total turns, total movement actions, and restricted transits.

---

## Example Input and Output

### Example Input (`maps/easy/01_linear_path.txt`)

```text
# Easy Level 1: Simple linear path
nb_drones: 2

start_hub: start 0 0 [color=green]
hub: waypoint1 1 0 [color=blue]
hub: waypoint2 2 0 [color=blue]
end_hub: goal 3 0 [color=red]

connection: start-waypoint1
connection: waypoint1-waypoint2
connection: waypoint2-goal
```

### Expected Standard Output (`python3 main.py maps/easy/01_linear_path.txt`)

```text
D1-waypoint1
D1-waypoint2 D2-waypoint1
D1-goal D2-waypoint2
D2-goal
```

### Expected Colored Terminal Output (`python3 main.py maps/easy/01_linear_path.txt --color`)

```text
┌──────────────────────────────────────────────────────────────────────┐
  FLY-IN DRONE SIMULATION  Route: start -> goal
  Fleet: 2 drones   Zones: 4   Links: 3   Total Turns: 4
├──────────────────────────────────────────────────────────────────────┤
  Legend: [S]/[E] Start/End   [•] Normal   [P] Priority   [R] Restricted   [X] Blocked
└──────────────────────────────────────────────────────────────────────┘

────────────────────────────────────────────────────────────────────────
MAP GRAPH
  [S]──[•]──[•]──[E]

  Connections (Adjacency):
    start [S] (0,0 cap=inf) ── waypoint1
    waypoint1 (1,0 cap=1) ── start, waypoint2
    waypoint2 (2,0 cap=1) ── waypoint1, goal
    goal [E] (3,0 cap=inf) ── waypoint2

────────────────────────────────────────────────────────────────────────
TURN 01/04  [░░░░░░░░░░░░░░░░░░░░]   0% (0/2 delivered)
  Movements:
    D1   start ──> waypoint1
  Active Links: start-waypoint1(1/1)
  Zone States:
    start [S] (1/inf)  [D2]
    waypoint1 (1/1)  [D1]
```

---

## Resources

### Technical References

- **Python 3.10+ Documentation** — `dataclasses`, `enum`, `collections.deque`, `heapq`, `argparse`, and `typing`.
- **Code Quality Standards** — [PEP 8](https://peps.python.org/pep-0008/), [PEP 257](https://peps.python.org/pep-0257/), [flake8](https://flake8.pycqa.org/), and [mypy](https://mypy.readthedocs.io/).
- **ANSI Escape Codes Guide** — [Colorist ANSI Introduction](https://jakob-bagterp.github.io/colorist-for-python/ansi-escape-codes/introduction/#color-and-effects-options).

### AI Usage Disclosure

AI assistance was used during development as a learning and engineering aid for:
- Structuring the project into modular OOP stages.
- Discussing and verifying the Time-Expanded Flow Network formulation (node splitting, Dinic feasibility search, and non-negative cost design for `priority` vs `restricted` zones).
- Drafting unit test cases for edge cases and refining documentation.
