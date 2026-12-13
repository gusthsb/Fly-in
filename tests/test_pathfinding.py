"""Integration and benchmark tests for TimeExpandedRouter (Stage 5)."""

from pathlib import Path

import pytest

from src.parser import MapParser
from src.pathfinding import TimeExpandedRouter
from src.simulation import SimulationValidator

MAPS_DIR = Path(__file__).resolve().parent.parent / "maps"


class TestOfficialBenchmarks:
    """Verify exact optimal turns and 100% rule compliance on official maps."""

    @pytest.mark.parametrize(
        "relative_path,expected_optimum",
        [
            ("easy/01_linear_path.txt", 4),
            ("easy/02_simple_fork.txt", 4),
            ("easy/03_basic_capacity.txt", 4),
            ("medium/01_dead_end_trap.txt", 8),
            ("medium/02_circular_loop.txt", 10),
            ("medium/03_priority_puzzle.txt", 6),
            ("hard/01_maze_nightmare.txt", 13),
            ("hard/02_capacity_hell.txt", 16),
            ("hard/03_ultimate_challenge.txt", 26),
        ],
    )
    def test_exact_optimum_on_mandatory_maps(
        self, relative_path: str, expected_optimum: int
    ) -> None:
        """Each mandatory map hits its exact optimum and passes validator."""
        network = MapParser().parse_file(MAPS_DIR / relative_path)
        result = TimeExpandedRouter().route(network)

        assert result.total_turns == expected_optimum
        lines = result.format_output().splitlines()
        validated = SimulationValidator().validate_output(network, lines)
        assert validated.total_turns == expected_optimum


class TestRouterEdgeCases:
    """Edge cases required by the evaluation scale."""

    def test_single_drone_linear_path(self) -> None:
        """Single drone routes cleanly on a minimal linear path."""
        network = MapParser().parse_lines(
            [
                "nb_drones: 1",
                "start_hub: s 0 0",
                "hub: mid 1 0",
                "end_hub: e 2 0",
                "connection: s-mid",
                "connection: mid-e",
            ]
        )
        result = TimeExpandedRouter().route(network)
        assert result.total_turns == 2
        assert result.format_output().splitlines() == ["D1-mid", "D1-e"]

    def test_huge_capacities_do_not_degrade_performance(self) -> None:
        """Very high max_drones and max_link_capacity work seamlessly."""
        network = MapParser().parse_lines(
            [
                "nb_drones: 10",
                "start_hub: s 0 0",
                "hub: mega 1 0 [max_drones=1000000]",
                "end_hub: e 2 0",
                "connection: s-mega [max_link_capacity=1000000]",
                "connection: mega-e [max_link_capacity=1000000]",
            ]
        )
        result = TimeExpandedRouter().route(network)
        assert result.total_turns == 2
        SimulationValidator().validate_output(
            network, result.format_output().splitlines()
        )

    def test_priority_zone_preferred_over_equal_normal_path(self) -> None:
        """Among equal-length routes, priority zone is strictly preferred."""
        network = MapParser().parse_lines(
            [
                "nb_drones: 1",
                "start_hub: s 0 0",
                "hub: normal_way 1 1 [zone=normal]",
                "hub: prio_way 1 -1 [zone=priority]",
                "end_hub: e 2 0",
                "connection: s-normal_way",
                "connection: normal_way-e",
                "connection: s-prio_way",
                "connection: prio_way-e",
            ]
        )
        result = TimeExpandedRouter().route(network)
        assert result.total_turns == 2
        assert result.format_output().splitlines() == ["D1-prio_way", "D1-e"]

    def test_restricted_end_hub(self) -> None:
        """Routing into a restricted end_hub handles 2-turn final arrival."""
        network = MapParser().parse_lines(
            [
                "nb_drones: 2",
                "start_hub: s 0 0",
                "end_hub: e 1 0 [zone=restricted]",
                "connection: s-e",
            ]
        )
        result = TimeExpandedRouter().route(network)
        assert result.total_turns == 3
        SimulationValidator().validate_output(
            network, result.format_output().splitlines()
        )
