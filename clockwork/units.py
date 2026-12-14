"""Times are integers, in picoseconds.

Floating point has no business deciding pass or fail. Two runs that differ in the
last bit would disagree about the sign of a slack, and a design would close on one
machine and fail on the next. Every delay here is a whole number of picoseconds;
``1.5ns`` is converted exactly to 1500, and ``0.5ps`` is rejected instead of being
rounded to something that looks fine.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from .errors import DesignError

_SCALE = {
    "ps": Decimal(1),
    "ns": Decimal(1_000),
    "us": Decimal(1_000_000),
    "ms": Decimal(1_000_000_000),
}

_TIME = re.compile(r"^([+-]?\d+(?:\.\d+)?)(ps|ns|us|ms)?$")


def parse_ps(text: object, where: str = "time") -> int:
    """Read a duration written as ``120``, ``120ps``, ``1.2ns`` or ``2us``."""
    raw = str(text).strip()
    match = _TIME.match(raw)
    if match is None:
        raise DesignError(
            f"{where}: {raw!r} is not a time — write a number of picoseconds, "
            f"or add one of ps/ns/us/ms"
        )
    try:
        value = Decimal(match.group(1)) * _SCALE[match.group(2) or "ps"]
    except InvalidOperation:  # pragma: no cover - the regex already excludes this
        raise DesignError(f"{where}: {raw!r} is not a time") from None
    if value != value.to_integral_value():
        raise DesignError(
            f"{where}: {raw!r} is {value} ps, which is not a whole picosecond — "
            f"this tool does not round times"
        )
    return int(value)


def format_ps(picoseconds: int) -> str:
    """Write a duration the way a timing report would: ``1,055 ps``, ``1.2 ns``."""
    sign = "-" if picoseconds < 0 else ""
    value = abs(picoseconds)
    if value and value % 1_000_000 == 0:
        return f"{sign}{value // 1_000_000:,} us"
    if value and value % 1_000 == 0:
        return f"{sign}{value // 1_000:,} ns"
    return f"{sign}{value:,} ps"


def format_delta(picoseconds: int) -> str:
    """A slack always shows its sign, because zero and plus-zero are different news."""
    if picoseconds > 0:
        return f"+{format_ps(picoseconds)}"
    if picoseconds < 0:
        return f"-{format_ps(-picoseconds)}"
    return "0 ps"


def format_hz(period_ps: int) -> str:
    """The frequency a period corresponds to, at a precision that stays honest."""
    if period_ps <= 0:
        return "—"
    mhz = 1_000_000 / period_ps
    if mhz >= 1_000:
        return f"{mhz / 1_000:,.2f} GHz"
    return f"{mhz:,.1f} MHz"
