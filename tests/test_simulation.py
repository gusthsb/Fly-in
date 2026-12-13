"""Unit tests for SimulationEngine and SimulationValidator."""

import unittest

from src.parser import MapParser
from src.simulation import (
    SimulationEngine,
    SimulationError,
    SimulationValidator,
)


class TestSimulationEngine(unittest.TestCase):
    """Tests for turn-by-turn rules, simultaneous vacating, and capacities."""

    def test_linear_convoy_vacating_same_turn(self) -> None:
        """Drones advance single-file by vacating zones in the same turn."""
        network = MapParser().parse_lines(
            [
                "nb_drones: 2",
                "start_hub: start 0 0",
                "hub: w1 1 0",
                "hub: w2 2 0",
                "end_hub: goal 3 0",
                "connection: start-w1",
                "connection: w1-w2",
                "connection: w2-goal",
            ]
        )
        engine = SimulationEngine(network)
        result = engine.run_plan(
            [
                {1: "w1"},
                {1: "w2", 2: "w1"},
                {1: "goal", 2: "w2"},
                {2: "goal"},
            ]
        )

        self.assertEqual(result.total_turns, 4)
        self.assertEqual(
            result.format_output().splitlines(),
            [
                "D1-w1",
                "D1-w2 D2-w1",
                "D1-goal D2-w2",
                "D2-goal",
            ],
        )
        self.assertEqual(result.turns[1].zone_occupancy["w2"], 1)
        self.assertEqual(result.turns[1].zone_occupancy["w1"], 1)
        self.assertEqual(result.turns[1].connection_usage["w1-w2"], 1)
        self.assertEqual(result.turns[3].delivered_count, 2)

    def test_restricted_zone_queueing_spec_example(self) -> None:
        """Restricted connection is freed on arrival turn for next drone."""
        network = MapParser().parse_lines(
            [
                "nb_drones: 2",
                "start_hub: start 0 0",
                "hub: rz 1 0 [zone=restricted]",
                "end_hub: goal 2 0",
                "connection: start-rz",
                "connection: rz-goal",
            ]
        )
        engine = SimulationEngine(network)
        result = engine.run_plan(
            [
                {1: "rz"},
                {2: "rz"},
                {1: "goal"},
                {2: "goal"},
            ]
        )

        expected = [
            "D1-start-rz",
            "D1-rz D2-start-rz",
            "D1-goal D2-rz",
            "D2-goal",
        ]
        self.assertEqual(result.format_output().splitlines(), expected)

        validated = SimulationValidator().validate_output(network, expected)
        self.assertEqual(validated.total_turns, 4)

    def test_restricted_arrival_blocked_by_occupant_fails(self) -> None:
        """If D1 stays in capacity-1 restricted zone, D2 arrival must fail."""
        network = MapParser().parse_lines(
            [
                "nb_drones: 2",
                "start_hub: start 0 0",
                "hub: rz 1 0 [zone=restricted max_drones=1]",
                "end_hub: goal 2 0",
                "connection: start-rz",
                "connection: rz-goal",
            ]
        )
        engine = SimulationEngine(network)
        engine.step({1: "rz"})
        engine.step({2: "rz"})
        with self.assertRaisesRegex(SimulationError, "exceeded max_drones"):
            engine.step({})

    def test_zone_capacity_and_link_capacity_enforced(self) -> None:
        """Exceeding max_drones or max_link_capacity raises SimulationError."""
        network = MapParser().parse_lines(
            [
                "nb_drones: 3",
                "start_hub: start 0 0",
                "hub: mid 1 0 [max_drones=2]",
                "end_hub: goal 2 0",
                "connection: start-mid [max_link_capacity=2]",
                "connection: mid-goal [max_link_capacity=2]",
            ]
        )
        engine = SimulationEngine(network)
        with self.assertRaisesRegex(SimulationError, "exceeded capacity"):
            engine.step({1: "mid", 2: "mid", 3: "mid"})
        self.assertEqual(engine.turn_number, 0)

        engine.step({1: "mid", 2: "mid"})
        self.assertEqual(engine.turn_number, 1)

        with self.assertRaisesRegex(SimulationError, "exceeded max_drones"):
            engine.step({3: "mid"})

    def test_blocked_and_non_adjacent_moves_rejected(self) -> None:
        """Entering blocked zones or teleporting raises SimulationError."""
        network = MapParser().parse_lines(
            [
                "nb_drones: 1",
                "start_hub: start 0 0",
                "hub: wall 1 0 [zone=blocked]",
                "hub: ok 0 1",
                "end_hub: goal 1 1",
                "connection: start-wall",
                "connection: start-ok",
                "connection: ok-goal",
            ]
        )
        engine = SimulationEngine(network)
        with self.assertRaisesRegex(SimulationError, "blocked"):
            engine.step({1: "wall"})
        with self.assertRaisesRegex(SimulationError, "no connection"):
            engine.step({1: "goal"})

    def test_validator_rejects_incomplete_or_bad_tokens(self) -> None:
        """Validator rejects incomplete runs and invalid tokens."""
        network = MapParser().parse_lines(
            [
                "nb_drones: 1",
                "start_hub: start 0 0",
                "hub: w1 1 0",
                "end_hub: goal 2 0",
                "connection: start-w1",
                "connection: w1-goal",
            ]
        )
        validator = SimulationValidator()

        with self.assertRaisesRegex(SimulationError, "before all drones"):
            validator.validate_output(network, ["D1-w1"])
        with self.assertRaisesRegex(SimulationError, "invalid movement token"):
            validator.validate_output(network, ["BADTOKEN"])
