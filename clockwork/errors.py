"""The two failures this package distinguishes.

``DesignError`` means the input is not a design: a net nobody drives, a loop, a
clock that does not exist. Nothing can be timed, and the tool says so instead of
inventing a number.

``InternalError`` means the tool caught itself: two independent analyses of the
same design disagree, or a confirmation run contradicts the answer it was
confirming. That is never the user's fault, and it has its own exit code so a
script cannot mistake it for a timing failure.
"""

from __future__ import annotations


class ClockworkError(Exception):
    """Base class, so callers can catch everything this package raises."""


class DesignError(ClockworkError):
    """The netlist is not a design that can be timed."""

    def __init__(self, message: str, where: str = "") -> None:
        self.message = message
        self.where = where
        super().__init__(f"{where}: {message}" if where else message)


class InternalError(ClockworkError):
    """The tool disagreed with itself. Never a property of the input."""

    def __init__(self, message: str, where: str = "") -> None:
        self.message = message
        self.where = where
        super().__init__(f"{where}: {message}" if where else message)


class LimitError(ClockworkError):
    """A check hit a limit that is the tool's, not the design's."""
