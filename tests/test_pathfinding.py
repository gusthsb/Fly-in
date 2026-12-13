"""Integration and benchmark tests for TimeExpandedRouter and CLI."""

import io
from pathlib import Path
import unittest

from main import FlyInCLI
from src.parser import MapParser
from src.pathfinding import TimeExpandedRouter
from src.simulation import SimulationValidator
from src.visualization import PlainVisualizer, TerminalVisualizer

MAPS_DIR = Path(__file__).resolve().parent.parent / "maps"


class TestOfficialBenchmarks(unittest.TestCase):
    """Verify exact optimal turns and 100% rule compliance on official maps."""

    def test_exact_optimum_on_all_official_maps(self) -> None:
        """All 9 mandatory maps + Challenger bonus hit their exact optimum."""
        benchmarks: list[tuple[str, int]] = [
            ("easy/01_linear_path.txt", 4),
            ("easy/02_simple_fork.txt", 4),
            ("easy/03_basic_capacity.txt", 4),
            ("medium/01_dead_end_trap.txt", 8),
            ("medium/02_circular_loop.txt", 10),
            ("medium/03_priority_puzzle.txt", 6),
            ("hard/01_maze_nightmare.txt", 13),
            ("hard/02_capacity_hell.txt", 16),
            ("hard/03_ultimate_challenge.txt", 26),
            ("challenger/01_the_impossible_dream.txt", 43),
        ]
        parser = MapParser()
        router = TimeExpandedRouter()
        validator = SimulationValidator()

        for relative_path, expected_optimum in benchmarks:
            with self.subTest(map_path=relative_path):
                network = parser.parse_file(MAPS_DIR / relative_path)
                result = router.route(network)
                self.assertEqual(result.total_turns, expected_optimum)

                lines = result.format_output().splitlines()
                validated = validator.validate_output(network, lines)
                self.assertEqual(validated.total_turns, expected_optimum)


class TestRouterEdgeCases(unittest.TestCase):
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
        self.assertEqual(result.total_turns, 2)
        self.assertEqual(
            result.format_output().splitlines(), ["D1-mid", "D1-e"]
        )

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
        self.assertEqual(result.total_turns, 2)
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
        self.assertEqual(result.total_turns, 2)
        self.assertEqual(
            result.format_output().splitlines(), ["D1-prio_way", "D1-e"]
        )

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
        self.assertEqual(result.total_turns, 3)
        SimulationValidator().validate_output(
            network, result.format_output().splitlines()
        )

    def test_visualizers_and_cli_exit_codes(self) -> None:
        """PlainVisualizer, TerminalVisualizer, and CLI exit codes work."""
        map_path = str(MAPS_DIR / "easy/01_linear_path.txt")
        network = MapParser().parse_file(map_path)
        result = TimeExpandedRouter().route(network)

        plain_buf = io.StringIO()
        PlainVisualizer(stream=plain_buf).render(network, result)
        self.assertEqual(len(plain_buf.getvalue().splitlines()), 4)

        color_buf = io.StringIO()
        TerminalVisualizer(stream=color_buf).render(network, result)
        self.assertIn("SIMULATION COMPLETE", color_buf.getvalue())

        cli = FlyInCLI()
        self.assertEqual(cli.run([map_path]), 0)
        self.assertEqual(cli.run(["maps/nonexistent_file.txt"]), 1)
