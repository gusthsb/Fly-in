"""Custom exception hierarchy for Fly-in."""


class FlyInError(Exception):
    """Base exception for all Fly-in domain and application errors."""


class MapParseError(FlyInError):
    """Raised when a map file violates syntax or structural rules.

    Attributes:
        message: Human-readable description of the parsing error.
        line_number: Optional 1-based line number where the error occurred.
    """

    def __init__(
        self,
        message: str,
        line_number: int | None = None,
    ) -> None:
        """Initialize a MapParseError with optional line number context.

        Args:
            message: Description of what failed during parsing.
            line_number: Optional 1-based line index in the map file.
        """
        self.message: str = message
        self.line_number: int | None = line_number
        formatted = (
            f"Line {line_number}: {message}"
            if line_number is not None
            else message
        )
        super().__init__(formatted)


class UnsolvableMapError(FlyInError):
    """Raised when a syntactically valid map has no path from start to end."""
