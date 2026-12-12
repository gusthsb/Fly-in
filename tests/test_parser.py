"""Unit and integration tests for MapParser (Stage 3)."""

from pathlib import Path

import pytest

from src.models import ZoneType
from src.parser import MapParseError, MapParser, UnsolvableMapError

MAPS_DIR = Path(__file__).resolve().parent.parent / "maps"


class TestOfficialMaps:
    """Verify all shipped official maps parse without error."""

    @pytest.mark.parametrize(
        "relative_path,expected_drones",
        [
            ("easy/01_linear_path.txt", 2),
            ("easy/02_simple_fork.txt", 4),
            ("easy/03_basic_capacity.txt", 4),
            ("medium/01_dead_end_trap.txt", 5),
            ("medium/02_circular_loop.txt", 6),
            ("medium/03_priority_puzzle.txt", 5),
            ("hard/01_maze_nightmare.txt", 8),
            ("hard/02_capacity_hell.txt", 12),
            ("hard/03_ultimate_challenge.txt", 15),
            ("challenger/01_the_impossible_dream.txt", 25),
        ],
    )
    def test_parse_official_map(
        self, relative_path: str, expected_drones: int
    ) -> None:
        """Each official map parses with the expected drone count and path."""
        parser = MapParser()
        network = parser.parse_file(MAPS_DIR / relative_path)
        assert network.nb_drones == expected_drones
        assert network.start_zone is not None
        assert network.end_zone is not None
        assert network.has_valid_path() is True


class TestValidParsing:
    """Tests for defaults, metadata ordering, comments, and special rules."""

    def test_defaults_and_metadata_any_order(self) -> None:
        """Parser applies spec defaults and accepts tags in any order."""
        lines = [
            "# leading comment",
            "",
            "nb_drones: 3",
            "start_hub: base 0 0 [max_drones=1 color=green]",
            "hub: mid -2 5 [max_drones=4 color=cyan zone=priority]",
            "hub: plain 1 1",
            "end_hub: dest 10 -3 [max_drones=2]",
            "connection: base-mid [max_link_capacity=3]",
            "connection: mid-plain",
            "connection: plain-dest",
        ]
        network = MapParser().parse_lines(lines)

        assert network.nb_drones == 3
        assert network.start_zone.has_unlimited_capacity is True
        assert network.end_zone.has_unlimited_capacity is True

        mid = network.get_zone("mid")
        assert (mid.x, mid.y) == (-2, 5)
        assert mid.zone_type is ZoneType.PRIORITY
        assert mid.color == "cyan"
        assert mid.max_drones == 4

        plain = network.get_zone("plain")
        assert plain.zone_type is ZoneType.NORMAL
        assert plain.color is None
        assert plain.max_drones == 1

        conn_bm = network.get_connection("base", "mid")
        assert conn_bm.max_link_capacity == 3
        assert network.get_connection("mid", "plain").max_link_capacity == 1


class TestErrorHandling:
    """Strict error handling tests matching the evaluation scale."""

    def test_missing_file_raises_parse_error(self) -> None:
        """Non-existent map path raises MapParseError instead of crashing."""
        with pytest.raises(MapParseError):
            MapParser().parse_file("maps/does_not_exist.txt")

    def test_empty_file(self) -> None:
        """Empty or comment-only map raises MapParseError."""
        with pytest.raises(MapParseError):
            MapParser().parse_lines(["# only a comment", "   "])

    @pytest.mark.parametrize(
        "bad_first_line",
        [
            "start_hub: s 0 0",
            "nb_drones: 0",
            "nb_drones: -5",
            "nb_drones: abc",
            "nb_drones: 2.5",
            "nb_drones:",
        ],
    )
    def test_invalid_drone_count(self, bad_first_line: str) -> None:
        """Malformed or non-positive nb_drones raises MapParseError."""
        with pytest.raises(MapParseError) as exc_info:
            MapParser().parse_lines([bad_first_line])
        assert exc_info.value.line_number == 1

    def test_invalid_zone_type(self) -> None:
        """Unknown zone type raises MapParseError with line number."""
        lines = [
            "nb_drones: 1",
            "start_hub: s 0 0",
            "hub: bad 1 0 [zone=turbo]",
            "end_hub: e 2 0",
        ]
        with pytest.raises(MapParseError) as exc_info:
            MapParser().parse_lines(lines)
        assert exc_info.value.line_number == 3

    def test_missing_or_duplicate_start_and_end(self) -> None:
        """Missing or duplicate start_hub/end_hub raises MapParseError."""
        no_start = [
            "nb_drones: 1",
            "end_hub: e 1 0",
        ]
        with pytest.raises(MapParseError):
            MapParser().parse_lines(no_start)

        no_end = [
            "nb_drones: 1",
            "start_hub: s 0 0",
        ]
        with pytest.raises(MapParseError):
            MapParser().parse_lines(no_end)

        dup_start = [
            "nb_drones: 1",
            "start_hub: s1 0 0",
            "start_hub: s2 0 1",
            "end_hub: e 1 0",
        ]
        with pytest.raises(MapParseError) as exc_info:
            MapParser().parse_lines(dup_start)
        assert exc_info.value.line_number == 3

        dup_end = [
            "nb_drones: 1",
            "start_hub: s 0 0",
            "end_hub: e1 1 0",
            "end_hub: e2 2 0",
        ]
        with pytest.raises(MapParseError) as exc_info:
            MapParser().parse_lines(dup_end)
        assert exc_info.value.line_number == 4

    @pytest.mark.parametrize(
        "bad_cap",
        ["0", "-1", "abc", "1.5"],
    )
    def test_invalid_capacities(self, bad_cap: str) -> None:
        """Non-positive or non-integer capacities raise MapParseError."""
        bad_zone_cap = [
            "nb_drones: 1",
            "start_hub: s 0 0",
            f"hub: m 1 0 [max_drones={bad_cap}]",
            "end_hub: e 2 0",
        ]
        with pytest.raises(MapParseError):
            MapParser().parse_lines(bad_zone_cap)

        bad_link_cap = [
            "nb_drones: 1",
            "start_hub: s 0 0",
            "end_hub: e 1 0",
            f"connection: s-e [max_link_capacity={bad_cap}]",
        ]
        with pytest.raises(MapParseError):
            MapParser().parse_lines(bad_link_cap)

    def test_duplicate_zones_and_connections(self) -> None:
        """Duplicate zone names and a-b / b-a connections raise errors."""
        dup_zone = [
            "nb_drones: 1",
            "start_hub: s 0 0",
            "hub: a 1 0",
            "hub: a 2 0",
            "end_hub: e 3 0",
        ]
        with pytest.raises(MapParseError) as exc_info:
            MapParser().parse_lines(dup_zone)
        assert exc_info.value.line_number == 4

        dup_conn = [
            "nb_drones: 1",
            "start_hub: s 0 0",
            "end_hub: e 1 0",
            "connection: s-e",
            "connection: e-s",
        ]
        with pytest.raises(MapParseError) as exc_info:
            MapParser().parse_lines(dup_conn)
        assert exc_info.value.line_number == 5

    def test_undefined_zone_in_connection(self) -> None:
        """Connection referencing an unknown zone raises MapParseError."""
        lines = [
            "nb_drones: 1",
            "start_hub: s 0 0",
            "end_hub: e 1 0",
            "connection: s-ghost",
        ]
        with pytest.raises(MapParseError) as exc_info:
            MapParser().parse_lines(lines)
        assert exc_info.value.line_number == 4

    def test_malformed_metadata_brackets_and_keys(self) -> None:
        """Broken brackets or unknown metadata keys raise MapParseError."""
        broken_bracket = [
            "nb_drones: 1",
            "start_hub: s 0 0 [color=red",
            "end_hub: e 1 0",
        ]
        with pytest.raises(MapParseError):
            MapParser().parse_lines(broken_bracket)

        unknown_key = [
            "nb_drones: 1",
            "start_hub: s 0 0 [speed=99]",
            "end_hub: e 1 0",
        ]
        with pytest.raises(MapParseError):
            MapParser().parse_lines(unknown_key)

    def test_disconnected_and_blocked_maps_raise_unsolvable(self) -> None:
        """Disconnected or fully blocked maps raise UnsolvableMapError."""
        disconnected = [
            "nb_drones: 2",
            "start_hub: s 0 0",
            "hub: m 1 0",
            "end_hub: e 2 0",
            "connection: s-m",
        ]
        with pytest.raises(UnsolvableMapError):
            MapParser().parse_lines(disconnected)

        blocked_bridge = [
            "nb_drones: 2",
            "start_hub: s 0 0",
            "hub: wall 1 0 [zone=blocked]",
            "end_hub: e 2 0",
            "connection: s-wall",
            "connection: wall-e",
        ]
        with pytest.raises(UnsolvableMapError):
            MapParser().parse_lines(blocked_bridge)
