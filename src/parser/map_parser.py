"""Parser and validator for Fly-in map definition files."""

from collections.abc import Iterable
from pathlib import Path

from src.models import Connection, DroneNetwork, Zone, ZoneType
from src.parser.exceptions import MapParseError, UnsolvableMapError


class MapParser:
    """Strict parser converting Fly-in map files into a DroneNetwork.

    Validates all syntax, metadata, capacity, uniqueness, and connectivity
    requirements defined in the project specification.
    """

    _ZONE_PREFIXES: frozenset[str] = frozenset(
        {"start_hub", "end_hub", "hub"}
    )
    _ZONE_METADATA_KEYS: frozenset[str] = frozenset(
        {"zone", "color", "max_drones"}
    )
    _CONNECTION_METADATA_KEYS: frozenset[str] = frozenset(
        {"max_link_capacity"}
    )

    def parse_file(self, file_path: str | Path) -> DroneNetwork:
        """Read and parse a map file from disk.

        Args:
            file_path: Path to the map file.

        Returns:
            Validated DroneNetwork instance.

        Raises:
            MapParseError: If the file cannot be read or has invalid syntax.
            UnsolvableMapError: If the map is valid but disconnected.
        """
        path = Path(file_path)
        try:
            with path.open("r", encoding="utf-8") as handle:
                return self.parse_lines(handle)
        except OSError as exc:
            raise MapParseError(
                f"Cannot read map file '{path}': {exc.strerror or exc}."
            ) from exc
        except UnicodeDecodeError as exc:
            raise MapParseError(
                f"Map file '{path}' is not valid UTF-8 text."
            ) from exc

    def parse_lines(self, lines: Iterable[str]) -> DroneNetwork:
        """Parse an iterable of map text lines into a DroneNetwork.

        Args:
            lines: Sequence or stream of raw text lines.

        Returns:
            Validated DroneNetwork instance.

        Raises:
            MapParseError: If any line has invalid syntax or constraints.
            UnsolvableMapError: If no passable path connects start and end.
        """
        network: DroneNetwork | None = None

        for line_number, raw_line in enumerate(lines, start=1):
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            prefix, body = self._split_prefix(stripped, line_number)

            if network is None:
                if prefix != "nb_drones":
                    raise MapParseError(
                        "First non-comment line must define 'nb_drones: "
                        "<positive_integer>'.",
                        line_number=line_number,
                    )
                nb_drones = self._parse_positive_int(
                    body, "nb_drones", line_number
                )
                network = DroneNetwork(nb_drones=nb_drones)
                continue

            if prefix == "nb_drones":
                raise MapParseError(
                    "Duplicate 'nb_drones' definition.",
                    line_number=line_number,
                )
            if prefix in self._ZONE_PREFIXES:
                zone = self._parse_zone(prefix, body, line_number)
                try:
                    network.add_zone(zone)
                except ValueError as exc:
                    raise MapParseError(
                        str(exc), line_number=line_number
                    ) from exc
            elif prefix == "connection":
                connection = self._parse_connection(body, line_number)
                try:
                    network.add_connection(connection)
                except ValueError as exc:
                    raise MapParseError(
                        str(exc), line_number=line_number
                    ) from exc
            else:
                raise MapParseError(
                    f"Unknown directive '{prefix}'.",
                    line_number=line_number,
                )

        if network is None:
            raise MapParseError("Map file is empty (missing 'nb_drones').")

        self._validate_complete_network(network)
        return network

    def _split_prefix(
        self, line: str, line_number: int
    ) -> tuple[str, str]:
        """Split a non-empty line into its directive prefix and body."""
        if ":" not in line:
            raise MapParseError(
                f"Expected '<directive>: <content>', got '{line}'.",
                line_number=line_number,
            )
        prefix, body = line.split(":", 1)
        return prefix.strip(), body.strip()

    def _extract_body_and_metadata(
        self,
        body: str,
        allowed_keys: frozenset[str],
        line_number: int,
    ) -> tuple[str, dict[str, str]]:
        """Separate positional content from an optional [...] metadata block.

        Args:
            body: Line content after the directive colon.
            allowed_keys: Set of metadata keys permitted for this directive.
            line_number: 1-based line number for error reporting.

        Returns:
            Tuple of (positional_part, metadata_dict).
        """
        bracket_start = body.find("[")
        bracket_end = body.find("]")

        if bracket_start == -1 and bracket_end == -1:
            return body.strip(), {}

        if bracket_start == -1 or bracket_end == -1:
            raise MapParseError(
                "Unmatched metadata brackets '[' / ']'.",
                line_number=line_number,
            )
        if bracket_end < bracket_start:
            raise MapParseError(
                "Closing bracket ']' appears before '['.",
                line_number=line_number,
            )

        trailing = body[bracket_end + 1:].strip()
        if trailing:
            raise MapParseError(
                f"Unexpected trailing content after metadata: '{trailing}'.",
                line_number=line_number,
            )

        raw_meta = body[bracket_start + 1:bracket_end].strip()
        if "[" in raw_meta or "]" in raw_meta:
            raise MapParseError(
                "Nested or extra brackets inside metadata block.",
                line_number=line_number,
            )

        metadata = self._parse_metadata(raw_meta, allowed_keys, line_number)
        positional = body[:bracket_start].strip()
        return positional, metadata

    def _parse_metadata(
        self,
        raw_meta: str,
        allowed_keys: frozenset[str],
        line_number: int,
    ) -> dict[str, str]:
        """Parse key=value pairs inside a metadata block."""
        metadata: dict[str, str] = {}
        if not raw_meta:
            return metadata

        for token in raw_meta.split():
            if "=" not in token:
                raise MapParseError(
                    f"Invalid metadata token '{token}': expected 'key=value'.",
                    line_number=line_number,
                )
            key, value = token.split("=", 1)
            if not key or not value or "=" in value or "," in value:
                raise MapParseError(
                    f"Invalid metadata token '{token}': expected 'key=value'.",
                    line_number=line_number,
                )
            if key not in allowed_keys:
                allowed = ", ".join(sorted(allowed_keys))
                raise MapParseError(
                    f"Unknown metadata key '{key}'. Allowed: {allowed}.",
                    line_number=line_number,
                )
            if key in metadata:
                raise MapParseError(
                    f"Duplicate metadata key '{key}'.",
                    line_number=line_number,
                )
            metadata[key] = value

        return metadata

    def _parse_zone(
        self, prefix: str, body: str, line_number: int
    ) -> Zone:
        """Parse a start_hub, end_hub, or hub line into a Zone."""
        positional, metadata = self._extract_body_and_metadata(
            body, self._ZONE_METADATA_KEYS, line_number
        )
        parts = positional.split()
        if len(parts) != 3:
            raise MapParseError(
                f"Zone definition requires '<name> <x> <y>', "
                f"got '{positional}'.",
                line_number=line_number,
            )

        name, raw_x, raw_y = parts
        x = self._parse_int(raw_x, "x coordinate", line_number)
        y = self._parse_int(raw_y, "y coordinate", line_number)

        zone_type = ZoneType.NORMAL
        if "zone" in metadata:
            try:
                zone_type = ZoneType.from_str(metadata["zone"])
            except ValueError as exc:
                raise MapParseError(
                    str(exc), line_number=line_number
                ) from exc

        raw_color = metadata.get("color")
        color: str | None = None
        if raw_color is not None:
            if not all(ch.isalnum() or ch == "_" for ch in raw_color):
                raise MapParseError(
                    f"Invalid color '{raw_color}': expected a single-word "
                    "color name.",
                    line_number=line_number,
                )
            if raw_color.lower() != "none":
                color = raw_color

        is_start = prefix == "start_hub"
        is_end = prefix == "end_hub"

        max_drones = 1
        if "max_drones" in metadata:
            parsed_cap = self._parse_positive_int(
                metadata["max_drones"], "max_drones", line_number
            )
            if not (is_start or is_end):
                max_drones = parsed_cap

        try:
            return Zone(
                name=name,
                x=x,
                y=y,
                zone_type=zone_type,
                color=color,
                max_drones=max_drones,
                is_start=is_start,
                is_end=is_end,
            )
        except ValueError as exc:
            raise MapParseError(str(exc), line_number=line_number) from exc

    def _parse_connection(
        self, body: str, line_number: int
    ) -> Connection:
        """Parse a connection line into a Connection."""
        positional, metadata = self._extract_body_and_metadata(
            body, self._CONNECTION_METADATA_KEYS, line_number
        )
        parts = positional.split()
        if len(parts) != 1:
            raise MapParseError(
                f"Connection requires '<zone1>-<zone2>', got '{positional}'.",
                line_number=line_number,
            )

        endpoints = parts[0].split("-")
        if len(endpoints) != 2 or not endpoints[0] or not endpoints[1]:
            raise MapParseError(
                f"Invalid connection format '{parts[0]}': "
                "expected '<zone1>-<zone2>'.",
                line_number=line_number,
            )

        max_link_capacity = 1
        if "max_link_capacity" in metadata:
            max_link_capacity = self._parse_positive_int(
                metadata["max_link_capacity"],
                "max_link_capacity",
                line_number,
            )

        try:
            return Connection(
                zone_a=endpoints[0],
                zone_b=endpoints[1],
                max_link_capacity=max_link_capacity,
            )
        except ValueError as exc:
            raise MapParseError(str(exc), line_number=line_number) from exc

    def _parse_int(
        self, raw: str, field_name: str, line_number: int
    ) -> int:
        """Parse a strict base-10 integer (no whitespace or decimals)."""
        if "_" in raw:
            raise MapParseError(
                f"Invalid {field_name} '{raw}': expected an integer.",
                line_number=line_number,
            )
        try:
            return int(raw)
        except ValueError as exc:
            raise MapParseError(
                f"Invalid {field_name} '{raw}': expected an integer.",
                line_number=line_number,
            ) from exc

    def _parse_positive_int(
        self, raw: str, field_name: str, line_number: int
    ) -> int:
        """Parse a strict positive integer (> 0)."""
        value = self._parse_int(raw, field_name, line_number)
        if value <= 0:
            raise MapParseError(
                f"Invalid {field_name} '{raw}': must be a positive integer.",
                line_number=line_number,
            )
        return value

    def _validate_complete_network(self, network: DroneNetwork) -> None:
        """Verify required hubs exist and that a passable path exists."""
        try:
            start = network.start_zone
        except ValueError as exc:
            raise MapParseError(
                "Map is missing a 'start_hub' definition."
            ) from exc

        try:
            end = network.end_zone
        except ValueError as exc:
            raise MapParseError(
                "Map is missing an 'end_hub' definition."
            ) from exc

        if not network.has_valid_path():
            raise UnsolvableMapError(
                f"No valid passable path connects start_hub '{start.name}' "
                f"to end_hub '{end.name}'."
            )
