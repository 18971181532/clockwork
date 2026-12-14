"""The oracle: enumerate every launch-to-endpoint path and add up its delays.

This module does not reuse one line of timing logic. It walks the design forward,
hop by hop, and keeps the longest and shortest arrival it actually reaches at each
endpoint — the definition of arrival time, executed rather than propagated.

It is exponential on purpose. That is what makes it worth having: on a design with
enough reconvergence it is unusable, and on a design small enough to enumerate it is
the ground truth the analyzer is measured against.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .errors import LimitError
from .netlist import Design
from .timing import Analysis, Endpoint, Hop, Launch, Path, analyze

DEFAULT_LIMIT = 2_000_000


@dataclass
class Tally:
    """What enumeration found at one endpoint."""

    paths: int = 0
    longest: Path | None = None
    shortest: Path | None = None


@dataclass
class Oracle:
    tallies: dict[str, Tally] = field(default_factory=dict)
    paths: int = 0

    def longest(self, net: str) -> Path | None:
        tally = self.tallies.get(net)
        return tally.longest if tally else None

    def shortest(self, net: str) -> Path | None:
        tally = self.tallies.get(net)
        return tally.shortest if tally else None

    def count(self, net: str) -> int:
        tally = self.tallies.get(net)
        return tally.paths if tally else 0


@dataclass
class Check:
    """The result of asking the oracle whether the analyzer told the truth."""

    paths: int
    endpoints: int
    compared: int
    problems: list[str]
    ties: int = 0

    @property
    def ok(self) -> bool:
        return not self.problems


def consumers(design: Design, net: str) -> list[tuple[str, int]]:
    return list(design.loads.get(net, ()))


def enumerate_paths(
    design: Design, analysis: Analysis | None = None, limit: int = DEFAULT_LIMIT
) -> Oracle:
    """Walk every path from every launch point, recording the extremes per endpoint."""
    analysis = analysis or analyze(design)
    oracle = Oracle()

    for net, launch in analysis.launches.items():
        _walk(design, launch, oracle, limit)

    return oracle


def _walk(design: Design, launch: Launch, oracle: Oracle, limit: int) -> None:
    hops: list[Hop] = []
    # A frame is [net, options, index, late, early, owns_a_hop]. The hop is popped
    # when its frame is exhausted, which keeps recursion depth out of the picture.
    # ``late`` adds the slow corner of every cell on the path, ``early`` the fast one:
    # setup is decided by the first, hold by the second, and they are different sums.
    stack: list[list[object]] = [
        [launch.net, consumers(design, launch.net), 0, launch.arrival, launch.arrival, False]
    ]
    if launch.net in design.sinks:
        _record(design, oracle, launch, hops, launch.net, launch.arrival, launch.arrival, limit)

    while stack:
        frame = stack[-1]
        net, options, index, late, early, owns = frame
        if index == len(options):  # type: ignore[arg-type]
            stack.pop()
            if owns:
                hops.pop()
            continue
        frame[2] = index + 1  # type: ignore[operator]
        cell_name, pin = options[index]  # type: ignore[index]
        cell = design.cells[cell_name]
        hop = Hop(cell_name, pin, net, cell.output, cell.delay)  # type: ignore[arg-type]
        hops.append(hop)
        next_late = late + cell.delay  # type: ignore[operator]
        next_early = early + cell.mindelay  # type: ignore[operator]
        if cell.output in design.sinks:
            _record(design, oracle, launch, hops, cell.output, next_late, next_early, limit)
        onward = consumers(design, cell.output)
        if onward:
            stack.append([cell.output, onward, 0, next_late, next_early, True])
        else:
            hops.pop()

    # The stack is empty; anything left in hops would be a bug in the popping.


def _record(
    design: Design,
    oracle: Oracle,
    launch: Launch,
    hops: list[Hop],
    net: str,
    late: int,
    early: int,
    limit: int,
) -> None:
    tally = oracle.tallies.setdefault(net, Tally())
    tally.paths += 1
    oracle.paths += 1
    if oracle.paths > limit:
        raise LimitError(
            f"this design has more than {limit:,} launch-to-endpoint paths; "
            f"enumeration is the wrong tool for it (raise --max-paths, or time it "
            f"with `analyze` and trust the propagation)"
        )
    if tally.longest is None or late > tally.longest.arrival:
        tally.longest = Path(launch=launch, hops=tuple(hops), arrival=late)
    if tally.shortest is None or early < tally.shortest.arrival:
        tally.shortest = Path(launch=launch, hops=tuple(hops), arrival=early)


def replay(design: Design, path: Path, early: bool = False) -> tuple[int, list[str]]:
    """Walk a reported path through the design, hop by hop, and add up its delays.

    A path that does not exist is a worse bug than an arrival that is off by a
    picosecond, and it is invisible to a comparison of numbers. So the checker rebuilds
    the path: every hop must name a cell that really reads the net the previous hop
    left behind, and the sum must land on the arrival that was reported.
    """
    problems: list[str] = []
    net = path.launch.net
    total = path.launch.arrival
    for index, hop in enumerate(path.hops, 1):
        cell = design.cells.get(hop.cell)
        if cell is None:
            problems.append(f"hop {index} names {hop.cell!r}, which is not a cell")
            return total, problems
        if hop.pin >= len(cell.inputs) or cell.inputs[hop.pin] != net:
            problems.append(
                f"hop {index}: {cell.name!r} pin {hop.pin} does not read {net!r}"
            )
            return total, problems
        if cell.output != hop.target:
            problems.append(
                f"hop {index}: {cell.name!r} drives {cell.output!r}, not {hop.target!r}"
            )
            return total, problems
        total += cell.mindelay if early else cell.delay
        net = cell.output
    return total, problems


def check(
    design: Design,
    analysis: Analysis | None = None,
    limit: int = DEFAULT_LIMIT,
) -> Check:
    """Compare the analyzer's arrivals against the enumerated ones, endpoint by endpoint."""
    analysis = analysis or analyze(design)
    oracle = enumerate_paths(design, analysis, limit)
    problems: list[str] = []
    compared = 0
    ties = 0

    for end in analysis.endpoints:
        found = oracle.tallies.get(end.net)
        if end.arrival is None:
            if found and found.paths:
                problems.append(
                    f"{end.label}: the analyzer calls it unconstrained, but "
                    f"{found.paths} path(s) reach it"
                )
            continue
        if not found or found.longest is None:
            problems.append(
                f"{end.label}: the analyzer reports arrival {end.arrival} ps, but no path "
                f"reaches it"
            )
            continue
        compared += 1
        if found.longest.arrival != end.arrival:
            problems.append(
                f"{end.label}: the analyzer says {end.arrival} ps, enumeration says "
                f"{found.longest.arrival} ps ({found.longest.describe()})"
            )
        elif end.path is not None:
            total, faults = replay(design, end.path)
            if faults:
                problems.extend(f"{end.label}: {fault}" for fault in faults)
            elif total != end.arrival:
                problems.append(
                    f"{end.label}: the reported path adds up to {total} ps, but the arrival "
                    f"is {end.arrival} ps"
                )
            elif end.path.cells() != found.longest.cells():
                ties += 1
        if found.shortest is not None and end.hold_arrival is not None:
            if found.shortest.arrival != end.hold_arrival:
                problems.append(
                    f"{end.label} (hold): the analyzer says {end.hold_arrival} ps, enumeration "
                    f"says {found.shortest.arrival} ps ({found.shortest.describe()})"
                )

    dead = set(oracle.tallies) - {end.net for end in analysis.endpoints}
    for net in sorted(dead):
        problems.append(f"net {net!r}: enumeration reached it, the analyzer has no endpoint there")

    return Check(
        paths=oracle.paths,
        endpoints=len(analysis.endpoints),
        compared=compared,
        problems=problems,
        ties=ties,
    )


def critical(
    design: Design,
    analysis: Analysis | None = None,
    count: int = 5,
    limit: int = DEFAULT_LIMIT,
) -> tuple[list[tuple[Endpoint, Path]], int]:
    """The endpoints with the least slack, worst first, each with its longest path.

    Ranked by slack, not by arrival: a path that arrives late but has all afternoon to
    do it is not the path that limits the clock. Returns the rows and the number of
    paths enumeration had to walk to find them.
    """
    analysis = analysis or analyze(design)
    oracle = enumerate_paths(design, analysis, limit)
    rows: list[tuple[Endpoint, Path]] = []
    for end in analysis.timed():
        path = oracle.longest(end.net)
        if path is not None:
            rows.append((end, path))
    rows.sort(key=lambda row: (row[0].slack, row[0].label))
    return rows[:count], oracle.paths
