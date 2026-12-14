"""Timing closure: how fast could this design run, and does the answer survive a re-run?

There is no search here. For a single clock the shortest period that closes is the
period at which the worst endpoint's slack is exactly zero, and slack moves with the
period one for one — so the answer is one subtraction, not a binary search.

What makes it worth a module is the confirmation: the tool then *re-runs the whole
analysis* at that period and at one picosecond less, and refuses to report a closure
if the design does not behave the way the subtraction predicted.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass

from .errors import InternalError
from .netlist import Design
from .timing import Analysis, Endpoint, analyze


@dataclass
class Closure:
    clock: str
    period: int
    binding: Endpoint
    analysis: Analysis
    confirmed: bool
    notes: list[str]


def at_period(design: Design, clock: str, period: int) -> Analysis:
    """A copy of the design with one clock's period changed, analyzed from scratch."""
    clone = copy.deepcopy(design)
    old = clone.clocks[clock]
    clone.clocks[clock] = type(old)(name=old.name, period=period)
    return analyze(clone)


def close(design: Design, clock: str | None = None, analysis: Analysis | None = None) -> Closure:
    analysis = analysis or analyze(design)
    clock = clock or design.primary_clock.name
    period, binding = analysis.min_period(clock)
    if period is None or binding is None:
        raise InternalError(f"clock {clock!r} has no timed endpoint to close on")

    notes: list[str] = []
    confirmed = True

    at = at_period(design, clock, period)
    binding_now = _same_endpoint(at, binding)
    if binding_now is None or binding_now.slack != 0:
        confirmed = False
        notes.append(
            f"at {period} ps the binding endpoint {binding.label} does not sit at slack 0 "
            f"(it reports {binding_now.slack if binding_now else 'nothing'})"
        )
    later = [end.label for end in at.timed() if end.slack is not None and end.slack < 0]
    if later:
        confirmed = False
        notes.append(
            f"at {period} ps these endpoints are still violated: {', '.join(sorted(later))}"
        )

    tighter = at_period(design, clock, period - 1)
    binding_tighter = _same_endpoint(tighter, binding)
    if binding_tighter is None or binding_tighter.slack != -1:
        confirmed = False
        notes.append(
            f"at {period - 1} ps the binding endpoint {binding.label} reports "
            f"{binding_tighter.slack if binding_tighter else 'nothing'}, not -1 ps"
        )

    holds = [end for end in analysis.timed() if (end.hold_slack or 0) < 0]
    if holds:
        notes.append(
            "hold fails before setup does: "
            + ", ".join(f"{end.label} by {-end.hold_slack} ps" for end in holds)
            + " — no period fixes that"
        )

    return Closure(
        clock=clock,
        period=period,
        binding=binding,
        analysis=analysis,
        confirmed=confirmed,
        notes=notes,
    )


def _same_endpoint(analysis: Analysis, end: Endpoint) -> Endpoint | None:
    for candidate in analysis.endpoints:
        if candidate.net == end.net and candidate.kind == end.kind:
            return candidate
    return None
