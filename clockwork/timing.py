"""What the clock does to the design.

Two passes over the same graph:

* forward, one arrival time per net — the latest a signal can get there, and the
  earliest it can get there (hold is about signals that are too fast, not too slow);
* backward, one required time per net — the latest a signal may arrive and still be
  captured, propagated from the flops and outputs that do the capturing.

Slack is the difference. A path is recovered by walking the predecessor chain of the
arrival that won, which is why the report can print the hops rather than just a number.

Everything is ``int`` picoseconds. There is no skew model, no clock latency and no
on-chip variation: one clock edge, one delay per cell. Those omissions are stated in
the README rather than hidden behind a fudge factor.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .errors import InternalError
from .netlist import Design

#: An input is launched by logic outside this design. Without a declared input
#: clock, that logic is assumed to run on the design's primary clock.
EXTERNAL = "external"


@dataclass(frozen=True)
class Hop:
    """One cell traversed through one of its input pins."""

    cell: str
    pin: int
    source: str
    target: str
    delay: int


@dataclass(frozen=True)
class Launch:
    """Where a path starts: an input port, or the Q output of a flop."""

    net: str
    kind: str  # "input" or "flop"
    name: str
    clock: str
    arrival: int


@dataclass(frozen=True)
class Path:
    launch: Launch
    hops: tuple[Hop, ...]
    arrival: int

    @property
    def end(self) -> str:
        return self.hops[-1].target if self.hops else self.launch.net

    def cells(self) -> tuple[str, ...]:
        return tuple(hop.cell for hop in self.hops)

    def describe(self) -> str:
        return f"{self.launch.name} -> " + " -> ".join(self.cells())


@dataclass(frozen=True)
class Endpoint:
    """A place a path can end, and what the clock demands of it."""

    net: str
    kind: str  # "flop" or "output"
    name: str
    clock: str
    crossing: bool
    arrival: int | None
    required: int | None
    slack: int | None
    path: Path | None
    hold_arrival: int | None = None
    hold_required: int | None = None
    hold_slack: int | None = None
    hold_path: Path | None = None

    @property
    def timed(self) -> bool:
        return self.slack is not None and not self.crossing

    @property
    def label(self) -> str:
        return f"{self.name}.d" if self.kind == "flop" else self.name

    def verdict(self) -> str:
        if self.arrival is None:
            return "unconstrained"
        if self.crossing:
            return "crossing"
        if self.slack is not None and self.slack < 0:
            return "violated"
        return "met"


@dataclass
class Analysis:
    design: Design
    launches: dict[str, Launch] = field(default_factory=dict)
    arrival: dict[str, int | None] = field(default_factory=dict)
    early: dict[str, int | None] = field(default_factory=dict)
    required: dict[str, int | None] = field(default_factory=dict)
    source_clock: dict[str, str] = field(default_factory=dict)
    predecessor: dict[str, tuple[str, int]] = field(default_factory=dict)
    early_predecessor: dict[str, tuple[str, int]] = field(default_factory=dict)
    endpoints: tuple[Endpoint, ...] = ()
    cell_order: tuple[str, ...] = ()

    # ------------------------------------------------------------------- queries

    def timed(self) -> list[Endpoint]:
        return [end for end in self.endpoints if end.timed]

    def crossings(self) -> list[Endpoint]:
        return [end for end in self.endpoints if end.crossing]

    def unconstrained(self) -> list[Endpoint]:
        return [end for end in self.endpoints if end.arrival is None]

    def worst(self) -> Endpoint | None:
        """The endpoint with the least setup slack — the one that limits the clock."""
        timed = self.timed()
        return min(timed, key=lambda end: (end.slack, end.label)) if timed else None

    def worst_hold(self) -> Endpoint | None:
        timed = [end for end in self.timed() if end.hold_slack is not None]
        return min(timed, key=lambda end: (end.hold_slack, end.label)) if timed else None

    def violations(self) -> list[Endpoint]:
        return [end for end in self.timed() if end.slack < 0 or (end.hold_slack or 0) < 0]

    def min_period(self, clock: str) -> tuple[int | None, Endpoint | None]:
        """The shortest period this clock can run at, and the endpoint that sets it."""
        best = None
        for end in self.timed():
            if end.clock != clock or end.arrival is None:
                continue
            assert end.required is not None and end.slack is not None
            # required = period - margin, so the period that makes slack zero is
            # arrival + margin, i.e. the current period minus the current slack.
            period = self.design.clocks[clock].period - end.slack
            if best is None or period > best[0]:
                best = (period, end)
        if best is None:
            return None, None
        return best


# ------------------------------------------------------------------- the passes


def analyze(design: Design) -> Analysis:
    order = topological_cells(design)
    result = Analysis(design=design, cell_order=tuple(order))

    _seed_launches(design, result)
    _forward(design, result, order)
    _backward(design, result, order)
    _collect_endpoints(design, result)
    return result


def topological_cells(design: Design) -> list[str]:
    """Kahn's algorithm over the cell graph. A loop here means validation was bypassed."""
    indegree = {name: 0 for name in design.cells}
    for cell in design.cells.values():
        for net in cell.inputs:
            driver = design.drivers.get(net)
            if driver and driver[0] == "cell":
                indegree[cell.name] += 1
    ready = [name for name, degree in indegree.items() if degree == 0]
    order: list[str] = []
    while ready:
        name = ready.pop(0)
        order.append(name)
        for consumer, _ in design.loads.get(design.cells[name].output, ()):
            indegree[consumer] -= 1
            if indegree[consumer] == 0:
                ready.append(consumer)
    if len(order) != len(design.cells):
        raise InternalError("the design has a combinational loop but passed validation")
    return order


def _seed_launches(design: Design, result: Analysis) -> None:
    primary = design.primary_clock.name
    for port in design.inputs.values():
        launch = Launch(port.name, "input", port.name, primary, port.delay)
        result.launches[port.name] = launch
        result.arrival[port.name] = port.delay
        result.early[port.name] = port.delay
        result.source_clock[port.name] = primary
    for flop in design.flops.values():
        launch = Launch(flop.q, "flop", flop.name, flop.clock, flop.clkq)
        result.launches[flop.q] = launch
        result.arrival[flop.q] = flop.clkq
        result.early[flop.q] = flop.clkq
        result.source_clock[flop.q] = flop.clock


def _forward(design: Design, result: Analysis, order: list[str]) -> None:
    for net in design.drivers:
        result.arrival.setdefault(net, None)
        result.early.setdefault(net, None)

    for name in order:
        cell = design.cells[name]
        best: int | None = None
        best_pin = -1
        earliest: int | None = None
        earliest_pin = -1
        for pin, net in enumerate(cell.inputs):
            value = result.arrival[net]
            if value is not None and (best is None or value + cell.delay > best):
                best = value + cell.delay
                best_pin = pin
            early = result.early[net]
            if early is not None and (earliest is None or early + cell.mindelay < earliest):
                earliest = early + cell.mindelay
                earliest_pin = pin
        result.arrival[cell.output] = best
        result.early[cell.output] = earliest
        if best is not None:
            result.predecessor[cell.output] = (cell.name, best_pin)
            result.source_clock[cell.output] = result.source_clock[cell.inputs[best_pin]]
        if earliest is not None:
            result.early_predecessor[cell.output] = (cell.name, earliest_pin)


def _backward(design: Design, result: Analysis, order: list[str]) -> None:
    for net in design.drivers:
        result.required[net] = None

    for flop in design.flops.values():
        period = design.clocks[flop.clock].period
        demand = period - flop.setup - design.uncertainty
        _tighten(result, flop.d, demand)
    for port in design.outputs.values():
        period = design.clock_for(port).period
        _tighten(result, port.name, period - port.delay)

    for name in reversed(order):
        cell = design.cells[name]
        demand = result.required[cell.output]
        if demand is None:
            continue
        for net in cell.inputs:
            _tighten(result, net, demand - cell.delay)


def _tighten(result: Analysis, net: str, demand: int) -> None:
    current = result.required.get(net)
    if current is None or demand < current:
        result.required[net] = demand


def _collect_endpoints(design: Design, result: Analysis) -> None:
    records: list[Endpoint] = []

    for net, sinks in design.sinks.items():
        for kind, name in sinks:
            if kind == "flop":
                flop = design.flops[name]
                clock = flop.clock
                hold_demand = flop.hold
            else:
                port = design.outputs[name]
                clock = design.clock_for(port).name
                hold_demand = None

            arrival = result.arrival[net]
            required = result.required[net]
            source = result.source_clock.get(net, EXTERNAL)
            crossing = arrival is not None and source != clock
            slack = None if (arrival is None or required is None or crossing) else required - arrival

            early = result.early[net]
            hold_slack = None if (early is None or hold_demand is None) else early - hold_demand

            records.append(
                Endpoint(
                    net=net,
                    kind=kind,
                    name=name,
                    clock=clock,
                    crossing=crossing,
                    arrival=arrival,
                    required=required,
                    slack=slack,
                    path=_trace(result, net, result.predecessor) if arrival is not None else None,
                    hold_arrival=early,
                    hold_required=hold_demand,
                    hold_slack=hold_slack,
                    hold_path=(
                        _trace(result, net, result.early_predecessor) if early is not None else None
                    ),
                )
            )

    records.sort(key=lambda end: (end.label, end.kind))
    result.endpoints = tuple(records)


def _trace(
    result: Analysis, net: str, predecessor: dict[str, tuple[str, int]]
) -> Path | None:
    """Walk the predecessor chain back to a launch point and reverse it."""
    hops: list[Hop] = []
    current = net
    while True:
        step = predecessor.get(current)
        if step is None:
            break
        cell_name, pin = step
        cell = result.design.cells[cell_name]
        source = cell.inputs[pin]
        hops.append(Hop(cell_name, pin, source, current, cell.delay))
        current = source
    launch = result.launches.get(current)
    if launch is None:
        return None
    hops.reverse()
    arrival = result.arrival[net]
    assert arrival is not None
    return Path(launch=launch, hops=tuple(hops), arrival=arrival)
