"""Unit tests for the domain models."""

import unittest

from src.models import (
    Connection,
    Drone,
    DroneNetwork,
    DroneState,
    Zone,
    ZoneType,
)


class TestZoneAndZoneType(unittest.TestCase):
    """Tests for ZoneType and Zone invariants."""

    def test_zone_type_costs_and_passability(self) -> None:
        """Normal and priority cost 1, restricted costs 2, blocked raises."""
        self.assertEqual(ZoneType.NORMAL.movement_cost, 1)
        self.assertEqual(ZoneType.PRIORITY.movement_cost, 1)
        self.assertEqual(ZoneType.RESTRICTED.movement_cost, 2)
        self.assertTrue(ZoneType.NORMAL.is_passable)
        self.assertFalse(ZoneType.BLOCKED.is_passable)
        with self.assertRaises(ValueError):
            _ = ZoneType.BLOCKED.movement_cost

    def test_zone_type_from_str(self) -> None:
        """ZoneType.from_str parses valid names and rejects unknown ones."""
        self.assertIs(ZoneType.from_str("normal"), ZoneType.NORMAL)
        self.assertIs(ZoneType.from_str("restricted"), ZoneType.RESTRICTED)
        self.assertIs(ZoneType.from_str("priority"), ZoneType.PRIORITY)
        self.assertIs(ZoneType.from_str("blocked"), ZoneType.BLOCKED)
        with self.assertRaises(ValueError):
            ZoneType.from_str("invalid_type")

    def test_zone_name_and_capacity_validation(self) -> None:
        """Zone rejects dashes, spaces, empty names, and non-positive cap."""
        valid = Zone(name="hub_1", x=0, y=0, max_drones=2, color="green")
        self.assertEqual(valid.name, "hub_1")
        self.assertFalse(valid.has_unlimited_capacity)

        with self.assertRaises(ValueError):
            Zone(name="bad-name", x=0, y=0)
        with self.assertRaises(ValueError):
            Zone(name="bad name", x=0, y=0)
        with self.assertRaises(ValueError):
            Zone(name="", x=0, y=0)
        with self.assertRaises(ValueError):
            Zone(name="hub", x=0, y=0, max_drones=0)
        with self.assertRaises(ValueError):
            Zone(name="hub", x=0, y=0, is_start=True, is_end=True)

    def test_start_and_end_unlimited_capacity(self) -> None:
        """Start and end hubs report unlimited capacity."""
        start = Zone(name="start", x=0, y=0, is_start=True)
        end = Zone(name="goal", x=5, y=5, is_end=True)
        self.assertTrue(start.has_unlimited_capacity)
        self.assertTrue(end.has_unlimited_capacity)


class TestConnection(unittest.TestCase):
    """Tests for bidirectional Connection model."""

    def test_connection_key_is_undirected(self) -> None:
        """a-b and b-a produce the same canonical key."""
        conn_ab = Connection(zone_a="alpha", zone_b="beta")
        conn_ba = Connection(zone_a="beta", zone_b="alpha")
        self.assertEqual(conn_ab.key, conn_ba.key)
        self.assertEqual(conn_ab.name, "alpha-beta")
        self.assertEqual(conn_ab.other_zone("alpha"), "beta")
        self.assertEqual(conn_ab.other_zone("beta"), "alpha")

    def test_connection_validation(self) -> None:
        """Reject self-loops, non-positive capacity, and unknown endpoints."""
        with self.assertRaises(ValueError):
            Connection(zone_a="a", zone_b="a")
        with self.assertRaises(ValueError):
            Connection(zone_a="a", zone_b="b", max_link_capacity=0)

        conn = Connection(zone_a="a", zone_b="b")
        with self.assertRaises(ValueError):
            conn.other_zone("c")


class TestDrone(unittest.TestCase):
    """Tests for Drone movement and multi-turn transit lifecycle."""

    def test_single_turn_move_and_delivery(self) -> None:
        """Drone moves between zones and stops being movable once delivered."""
        drone = Drone(drone_id=1, start_zone="start")
        self.assertEqual(drone.label, "D1")
        self.assertIs(drone.state, DroneState.AT_ZONE)

        drone.move_to("mid")
        self.assertEqual(drone.current_zone, "mid")
        self.assertFalse(drone.is_delivered)

        drone.move_to("goal", is_end=True)
        self.assertEqual(drone.current_zone, "goal")
        self.assertTrue(drone.is_delivered)

        with self.assertRaises(RuntimeError):
            drone.move_to("mid")

    def test_restricted_two_turn_transit(self) -> None:
        """Drone enters connection on turn 1 and arrives on turn 2."""
        conn = Connection(zone_a="a", zone_b="restricted_z")
        drone = Drone(drone_id=2, start_zone="a")

        drone.start_transit(conn, target_zone="restricted_z", total_turns=2)
        self.assertTrue(drone.is_in_transit)
        self.assertEqual(drone.transit_connection, conn)
        self.assertEqual(drone.turns_remaining, 1)

        arrived = drone.advance_transit(is_end=False)
        self.assertEqual(arrived, "restricted_z")
        self.assertEqual(drone.current_zone, "restricted_z")
        self.assertIs(drone.state, DroneState.AT_ZONE)
        self.assertIsNone(drone.transit_connection)


class TestDroneNetwork(unittest.TestCase):
    """Tests for custom DroneNetwork graph operations."""

    def test_build_network_and_neighbors(self) -> None:
        """Network stores zones, connections, and filters blocked neighbors."""
        net = DroneNetwork(nb_drones=3)
        net.add_zone(Zone(name="start", x=0, y=0, is_start=True))
        net.add_zone(Zone(name="mid", x=1, y=0))
        net.add_zone(
            Zone(name="wall", x=1, y=1, zone_type=ZoneType.BLOCKED)
        )
        net.add_zone(Zone(name="goal", x=2, y=0, is_end=True))

        net.add_connection(Connection("start", "mid"))
        net.add_connection(Connection("start", "wall"))
        net.add_connection(Connection("mid", "goal"))

        self.assertTrue(net.has_valid_path())
        passable = [z.name for z, _ in net.get_neighbors("start")]
        self.assertEqual(passable, ["mid"])
        all_neighbors = [
            z.name for z, _ in net.get_neighbors("start", include_blocked=True)
        ]
        self.assertEqual(set(all_neighbors), {"mid", "wall"})

        drones = net.create_drones()
        self.assertEqual([d.label for d in drones], ["D1", "D2", "D3"])

    def test_rejects_duplicates_and_detects_disconnected_graph(self) -> None:
        """Reject duplicate zones/connections and detect unsolvable graphs."""
        net = DroneNetwork(nb_drones=2)
        net.add_zone(Zone(name="start", x=0, y=0, is_start=True))
        net.add_zone(Zone(name="mid", x=1, y=0))
        net.add_zone(Zone(name="goal", x=2, y=0, is_end=True))
        net.add_connection(Connection("start", "mid"))

        self.assertFalse(net.has_valid_path())

        with self.assertRaises(ValueError):
            net.add_connection(Connection("mid", "start"))
        with self.assertRaises(ValueError):
            net.add_zone(Zone(name="start", x=0, y=0))
        with self.assertRaises(ValueError):
            net.add_zone(Zone(name="start2", x=0, y=1, is_start=True))
