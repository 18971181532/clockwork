"""The design: clocks, ports, cells and flops — and every way a file can fail to be one.

A netlist here is deliberately small. There is no hierarchy, no multi-bit bus, no
library of characterised cells: one delay per cell, one driver per net, one clock
edge per flop. What the format does keep is the part that decides whether an answer
is trustworthy — a net has exactly one driver, a combinational loop is refused by
name, and a flop's setup and hold are written down next to it rather than guessed.

The grammar, one statement per line, ``#`` starts a comment:

    design alu uncertainty=50
    clock sys period=1200
    input  a delay=100
    output y delay=0 clock=sys
    cell   u1 type=and in=(a,b) out=n1 delay=120 mindelay=60
    flop   f1 d=n2 q=q1 clock=sys setup=90 hold=25 clkq=70

``in=(a,b)`` is the only place a comma appears, so whitespace around commas is
removed before parsing and ``in=(a, b)`` is accepted too.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .errors import DesignError
from .units import parse_ps

#: Cell types the tool knows, and how many inputs each one takes. ``generic``
#: takes any number, which is how you time a cell whose function does not matter.
ARITY: dict[str, int | None] = {
    "buf": 1,
    "not": 1,
    "and": 2,
    "nand": 2,
    "or": 2,
    "nor": 2,
    "xor": 2,
    "xnor": 2,
    "mux": 3,
    "generic": None,
}


@dataclass(frozen=True)
class Clock:
    name: str
    period: int


@dataclass(frozen=True)
class Port:
    name: str
    kind: str  # "input" or "output"
    delay: int  # input: time data arrives; output: time the next stage needs it
    clock: str | None = None  # outputs: which clock the requirement is measured against


@dataclass(frozen=True)
class Cell:
    name: str
    kind: str
    inputs: tuple[str, ...]
    output: str
    delay: int
    mindelay: int


@dataclass(frozen=True)
class Flop:
    name: str
    clock: str
    d: str
    q: str
    setup: int
    hold: int
    clkq: int


@dataclass
class Design:
    name: str = "design"
    uncertainty: int = 0
    clocks: dict[str, Clock] = field(default_factory=dict)
    inputs: dict[str, Port] = field(default_factory=dict)
    outputs: dict[str, Port] = field(default_factory=dict)
    cells: dict[str, Cell] = field(default_factory=dict)
    flops: dict[str, Flop] = field(default_factory=dict)

    #: net -> ("input" | "cell" | "flop", name)
    drivers: dict[str, tuple[str, str]] = field(default_factory=dict, init=False)
    #: net -> ((cell, pin index), ...)
    loads: dict[str, tuple[tuple[str, int], ...]] = field(default_factory=dict, init=False)
    #: net -> (("flop" | "output", name), ...) — the places a path can end
    sinks: dict[str, tuple[tuple[str, str], ...]] = field(default_factory=dict, init=False)

    @property
    def primary_clock(self) -> Clock:
        return next(iter(self.clocks.values()))

    def clock_for(self, output: Port) -> Clock:
        name = output.clock or self.primary_clock.name
        return self.clocks[name]

    def nets(self) -> list[str]:
        return list(self.drivers)

    def summary(self) -> dict[str, int]:
        return {
            "clocks": len(self.clocks),
            "inputs": len(self.inputs),
            "outputs": len(self.outputs),
            "cells": len(self.cells),
            "flops": len(self.flops),
            "nets": len(self.drivers),
        }

    # ------------------------------------------------------------------ validate

    def validate(self) -> None:
        """Refuse the design unless every statement in the docstring's grammar holds."""
        if not self.clocks:
            raise DesignError(
                "the design declares no clock — timing needs a period to check against"
            )

        self._check_names()
        self._check_arity()
        self._build_connectivity()
        self._check_connectivity()
        self._check_flops()
        self._check_loop()

    def _check_names(self) -> None:
        articles = {
            "clock": "a clock",
            "input": "an input",
            "output": "an output",
            "cell": "a cell",
            "flop": "a flop",
        }
        seen: dict[str, str] = {}
        for kind, table in (
            ("clock", self.clocks),
            ("input", self.inputs),
            ("output", self.outputs),
            ("cell", self.cells),
            ("flop", self.flops),
        ):
            for name in table:
                if name in seen:
                    raise DesignError(
                        f"two things are called {name!r}: {articles[seen[name]]} and "
                        f"{articles[kind]}"
                    )
                seen[name] = kind

    def _check_arity(self) -> None:
        for cell in self.cells.values():
            if cell.kind not in ARITY:
                known = ", ".join(sorted(ARITY))
                raise DesignError(
                    f"cell {cell.name!r} has type {cell.kind!r}, which this tool does not "
                    f"know (it knows: {known})"
                )
            expected = ARITY[cell.kind]
            if expected is not None and len(cell.inputs) != expected:
                raise DesignError(
                    f"cell {cell.name!r} is a {cell.kind!r}, which takes {expected} "
                    f"input{'' if expected == 1 else 's'}, but {len(cell.inputs)} "
                    f"{'was' if len(cell.inputs) == 1 else 'were'} given"
                )
            if not cell.inputs:
                raise DesignError(f"cell {cell.name!r} has no inputs")
            if cell.mindelay > cell.delay:
                raise DesignError(
                    f"cell {cell.name!r} has mindelay {cell.mindelay} ps above its delay "
                    f"{cell.delay} ps — the fastest case cannot be slower than the slowest"
                )

    def _build_connectivity(self) -> None:
        self.drivers = {}
        loads: dict[str, list[tuple[str, int]]] = {}
        sinks: dict[str, list[tuple[str, str]]] = {}

        def drive(net: str, kind: str, name: str) -> None:
            if net in self.drivers:
                other_kind, other_name = self.drivers[net]
                raise DesignError(
                    f"net {net!r} is driven twice: by {other_kind} {other_name!r} "
                    f"and by {kind} {name!r}"
                )
            self.drivers[net] = (kind, name)

        for port in self.inputs.values():
            drive(port.name, "input", port.name)
        for flop in self.flops.values():
            drive(flop.q, "flop", flop.name)
            sinks.setdefault(flop.d, []).append(("flop", flop.name))
        for cell in self.cells.values():
            drive(cell.output, "cell", cell.name)
            for pin, net in enumerate(cell.inputs):
                loads.setdefault(net, []).append((cell.name, pin))
        for port in self.outputs.values():
            sinks.setdefault(port.name, []).append(("output", port.name))

        self.loads = {net: tuple(entries) for net, entries in loads.items()}
        self.sinks = {net: tuple(entries) for net, entries in sinks.items()}

    def _check_connectivity(self) -> None:
        for cell in self.cells.values():
            for net in cell.inputs:
                self._require_driven(net, f"cell {cell.name!r} reads it")
        for flop in self.flops.values():
            self._require_driven(flop.d, f"flop {flop.name!r} samples it")
        for port in self.outputs.values():
            self._require_driven(port.name, f"output {port.name!r} needs it")

    def _require_driven(self, net: str, why: str) -> None:
        if net not in self.drivers:
            raise DesignError(f"net {net!r} has no driver, but {why}")

    def _check_flops(self) -> None:
        for flop in self.flops.values():
            if flop.clock not in self.clocks:
                known = ", ".join(self.clocks)
                raise DesignError(
                    f"flop {flop.name!r} is clocked by {flop.clock!r}, which is not a clock "
                    f"in this design (it has: {known})"
                )
            if flop.setup < 0 or flop.hold < 0 or flop.clkq < 0:
                raise DesignError(
                    f"flop {flop.name!r} has a negative setup, hold or clkq"
                )
        for port in self.outputs.values():
            if port.clock is not None and port.clock not in self.clocks:
                raise DesignError(
                    f"output {port.name!r} is measured against clock {port.clock!r}, "
                    f"which is not a clock in this design"
                )

    def _check_loop(self) -> None:
        """A combinational loop has no timing. Refuse it, and name the loop."""
        successors = {
            name: [cell for cell, _ in self.loads.get(cell.output, ())]
            for name, cell in self.cells.items()
        }
        state: dict[str, int] = {}
        path: list[str] = []

        for start in self.cells:
            if state.get(start, 0):
                continue
            state[start] = 1
            path.append(start)
            stack: list[tuple[str, object]] = [(start, iter(successors[start]))]
            while stack:
                node, iterator = stack[-1]
                advanced = False
                for nxt in iterator:  # type: ignore[union-attr]
                    seen = state.get(nxt, 0)
                    if seen == 1:
                        cycle = path[path.index(nxt) :] + [nxt]
                        raise DesignError(f"combinational loop: {_render_cycle(self, cycle)}")
                    if seen == 0:
                        state[nxt] = 1
                        path.append(nxt)
                        stack.append((nxt, iter(successors[nxt])))
                        advanced = True
                        break
                if not advanced:
                    state[node] = 2
                    stack.pop()
                    path.pop()


def _render_cycle(design: Design, cycle: list[str]) -> str:
    """``u1 -> n1 -> u2 -> n2 -> u1`` — the nets matter as much as the cells."""
    parts: list[str] = []
    for index, name in enumerate(cycle[:-1]):
        parts.append(name)
        parts.append(design.cells[name].output)
    parts.append(cycle[-1])
    return " -> ".join(parts) + " (a flop or an input has to break it)"


# ---------------------------------------------------------------------- parsing


def _statements(text: str):
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0]
        line = re.sub(r",\s+", ",", line).strip()
        if line:
            yield number, line.split()


def _name_and_options(tokens: list[str], number: int) -> tuple[str, dict[str, str]]:
    head = tokens[0]
    if len(tokens) < 2:
        raise DesignError(f"line {number}: {head!r} needs a name")
    name = tokens[1]
    options: dict[str, str] = {}
    for token in tokens[2:]:
        key, sep, value = token.partition("=")
        if not sep:
            raise DesignError(
                f"line {number}: {token!r} should be key=value, as in delay=120"
            )
        if not key or not value:
            raise DesignError(f"line {number}: {token!r} has an empty key or value")
        if key in options:
            raise DesignError(f"line {number}: {head!r} gives {key!r} twice")
        options[key] = value
    return name, options


def _allow(options: dict[str, str], allowed: set[str], statement: str, number: int) -> None:
    for key in options:
        if key not in allowed:
            known = ", ".join(sorted(allowed))
            raise DesignError(
                f"line {number}: {statement!r} has no option {key!r} (it has: {known})"
            )


def _need(options: dict[str, str], key: str, statement: str, number: int) -> str:
    if key not in options:
        raise DesignError(f"line {number}: {statement!r} needs {key}=...")
    return options[key]


def _optional_ps(
    options: dict[str, str], key: str, number: int, default: int = 0
) -> int:
    if key not in options:
        return default
    return parse_ps(options[key], where=f"line {number}: {key}")


def _net_list(text: str, number: int) -> tuple[str, ...]:
    raw = text.strip()
    if raw.startswith("(") or raw.endswith(")"):
        if not (raw.startswith("(") and raw.endswith(")")):
            raise DesignError(f"line {number}: unbalanced parentheses in {text!r}")
        raw = raw[1:-1]
    if not raw:
        return ()
    names = tuple(part.strip() for part in raw.split(","))
    if any(not name for name in names):
        raise DesignError(f"line {number}: an empty net name in {text!r}")
    return names


def parse(text: str, name: str = "design") -> Design:
    design = Design(name=name)

    for number, tokens in _statements(text):
        head = tokens[0]
        if head == "design":
            if len(tokens) > 1:
                design.name = tokens[1]
            options = tokens[2:]
            parsed: dict[str, str] = {}
            for token in options:
                key, sep, value = token.partition("=")
                if not sep:
                    raise DesignError(
                        f"line {number}: {token!r} should be key=value, as in uncertainty=50"
                    )
                parsed[key] = value
            _allow(parsed, {"uncertainty"}, "design", number)
            design.uncertainty = _optional_ps(parsed, "uncertainty", number)

        elif head == "clock":
            stop, options = _name_and_options(tokens, number)
            _allow(options, {"period"}, "clock", number)
            period = parse_ps(_need(options, "period", "clock", number), f"line {number}: period")
            if period <= 0:
                raise DesignError(f"line {number}: clock {stop!r} has a period of 0 ps")
            if stop in design.clocks:
                raise DesignError(f"line {number}: clock {stop!r} is declared twice")
            design.clocks[stop] = Clock(stop, period)

        elif head in ("input", "output"):
            port, options = _name_and_options(tokens, number)
            _allow(options, {"delay", "clock"}, head, number)
            if head == "input" and "clock" in options:
                raise DesignError(
                    f"line {number}: an input is launched by the outside world; "
                    f"clock= belongs on outputs"
                )
            delay = _optional_ps(options, "delay", number)
            if delay < 0:
                raise DesignError(f"line {number}: {head} {port!r} has a negative delay")
            table = design.inputs if head == "input" else design.outputs
            if port in table:
                raise DesignError(f"line {number}: {head} {port!r} is declared twice")
            table[port] = Port(port, head, delay, options.get("clock"))

        elif head == "cell":
            cell, options = _name_and_options(tokens, number)
            _allow(options, {"type", "in", "out", "delay", "mindelay"}, "cell", number)
            kind = _need(options, "type", "cell", number)
            output = _need(options, "out", "cell", number)
            nets = _net_list(_need(options, "in", "cell", number), number)
            delay = parse_ps(_need(options, "delay", "cell", number), f"line {number}: delay")
            if delay < 0:
                raise DesignError(f"line {number}: cell {cell!r} has a negative delay")
            mindelay = _optional_ps(options, "mindelay", number, default=delay)
            if cell in design.cells:
                raise DesignError(f"line {number}: cell {cell!r} is declared twice")
            design.cells[cell] = Cell(cell, kind, nets, output, delay, mindelay)

        elif head == "flop":
            flop, options = _name_and_options(tokens, number)
            _allow(options, {"d", "q", "clock", "setup", "hold", "clkq"}, "flop", number)
            record = Flop(
                name=flop,
                clock=_need(options, "clock", "flop", number),
                d=_need(options, "d", "flop", number),
                q=_need(options, "q", "flop", number),
                setup=_optional_ps(options, "setup", number),
                hold=_optional_ps(options, "hold", number),
                clkq=_optional_ps(options, "clkq", number),
            )
            if flop in design.flops:
                raise DesignError(f"line {number}: flop {flop!r} is declared twice")
            design.flops[flop] = record

        else:
            raise DesignError(
                f"line {number}: {head!r} is not a statement "
                f"(design, clock, input, output, cell, flop)"
            )

    design.validate()
    return design


def load(path: str | Path) -> Design:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise DesignError(f"cannot read {path}: {error.strerror}") from None
    return parse(text, name=path.stem)
