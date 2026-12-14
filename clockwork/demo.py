"""Seven claims, each one checked against the code that would have to be wrong.

A demo that prints what a tool can do is an advert. This one is a falsification list:
every line names a claim that could fail, and the run exits non-zero if one does.
"""

from __future__ import annotations

import copy
from dataclasses import replace

from . import fmax, netlist, paths, synth, timing
from .errors import DesignError
from .render import describe_path
from .units import format_ps


THIN_AND_FAT = """
design long-but-thin
clock sys period=400
input a delay=0
input b delay=0
output y delay=0
cell thin1 type=buf in=(a) out=t1 delay=10
cell thin2 type=buf in=(t1) out=t2 delay=10
cell thin3 type=buf in=(t2) out=t3 delay=10
cell thin4 type=buf in=(t3) out=t4 delay=10
cell thin5 type=buf in=(t4) out=t5 delay=10
cell thin6 type=buf in=(t5) out=t6 delay=10
cell fat1 type=buf in=(b) out=f1 delay=40
cell fat2 type=buf in=(f1) out=f2 delay=40
cell join type=or in=(t6,f2) out=y delay=0
"""

SLOW_HOLD = """
design too-fast-to-hold
clock sys period=1000
input a delay=0
cell b1 type=buf in=(a) out=n delay=5
flop f1 d=n q=q clock=sys setup=10 hold=100 clkq=20
"""


def run() -> tuple[list[str], bool]:
    lines: list[str] = ["clockwork demo — seven claims, each one checkable", ""]
    all_hold = True

    def claim(number: int, title: str) -> None:
        lines.append(f"{number}. {title}")

    def holds(ok: bool, detail: str) -> None:
        nonlocal all_hold
        all_hold = all_hold and ok
        lines.append(f"   {detail}")
        lines.append(f"   {'holds' if ok else 'FAILS'}")
        lines.append("")

    # 1 -----------------------------------------------------------------------
    claim(1, "the path with the most cells is not the worst path")
    design = netlist.parse(THIN_AND_FAT)
    analysis = timing.analyze(design)
    worst = analysis.worst()
    assert worst is not None and worst.path is not None
    thin, fat = 6 * 10, 2 * 40
    holds(
        worst.arrival == max(thin, fat)
        and not any(cell.startswith("thin") for cell in worst.path.cells()),
        f"the thin path is 6 cells x 10 ps = {thin} ps; the fat path is 2 cells x 40 ps = "
        f"{fat} ps; the analyzer reports {format_ps(worst.arrival)} on "
        f"{describe_path(design, worst.path, worst.label)}",
    )

    # 2 -----------------------------------------------------------------------
    claim(2, "propagation and enumeration agree on every random design")
    disagreements: list[str] = []
    total_paths = 0
    for seed in range(1, 41):
        candidate = netlist.parse(synth.random_netlist(seed, levels=4, width=3))
        result = paths.check(candidate)
        total_paths += result.paths
        if not result.ok:
            disagreements.extend(result.problems)
    holds(
        not disagreements,
        f"40 designs, {total_paths:,} launch-to-endpoint paths enumerated, "
        f"{len(disagreements)} disagreement(s)"
        + (f": {disagreements[0]}" if disagreements else ""),
    )

    # 3 -----------------------------------------------------------------------
    claim(3, "the closure period is zero slack, and one picosecond less is not")
    closed = fmax.close(design)
    at = fmax.at_period(design, closed.clock, closed.period)
    below = fmax.at_period(design, closed.clock, closed.period - 1)
    now = next(end for end in at.endpoints if end.net == closed.binding.net)
    short = next(end for end in below.endpoints if end.net == closed.binding.net)
    holds(
        closed.confirmed and now.slack == 0 and short.slack == -1,
        f"closes at {format_ps(closed.period)}; at that period {closed.binding.label} has "
        f"slack {now.slack} ps, at {format_ps(closed.period - 1)} it has {short.slack} ps",
    )

    # 4 -----------------------------------------------------------------------
    claim(4, "a combinational loop is refused by name, not timed")
    try:
        netlist.parse(synth.random_netlist(7, levels=2, loop=True))
        message = "no error at all"
        caught = False
    except DesignError as error:
        message = str(error)
        caught = "combinational loop" in message and "loop_a" in message
    holds(caught, f"the loader says: {message}")

    # 5 -----------------------------------------------------------------------
    claim(5, "a path between two clocks is reported and not timed")
    crossed = netlist.parse(synth.random_netlist(11, levels=3, crossing=True))
    crossing = timing.analyze(crossed)
    marked = crossing.crossings()
    holds(
        bool(marked)
        and all(end.slack is None and not end.timed for end in marked)
        and all(not end.crossing for end in crossing.timed()),
        f"{len(marked)} crossing endpoint(s) "
        f"({', '.join(sorted(end.label for end in marked)) or 'none'}), none of them carry "
        f"a slack, and the {len(crossing.timed())} timed endpoints are all single-domain",
    )

    # 6 -----------------------------------------------------------------------
    claim(6, "a hold failure is not a frequency problem")
    fast = netlist.parse(SLOW_HOLD)
    one = timing.analyze(fast)
    slow = fmax.at_period(fast, "sys", 10_000)
    a = next(end for end in one.endpoints if end.kind == "flop")
    b = next(end for end in slow.endpoints if end.kind == "flop")
    holds(
        a.hold_slack is not None
        and a.hold_slack < 0
        and a.hold_slack == b.hold_slack,
        f"data arrives {format_ps(a.hold_arrival or 0)} after the edge and hold asks for "
        f"{format_ps(a.hold_required or 0)}: slack {a.hold_slack} ps at a 1,000 ps period "
        f"and {b.hold_slack} ps at 10,000 ps — the period does not enter the hold check",
    )

    # 7 -----------------------------------------------------------------------
    claim(7, "the oracle notices when the analysis is wrong")
    healthy = timing.analyze(design)
    victim = max(worst.path.cells(), key=lambda name: design.cells[name].delay)
    damaged = _damage(design, healthy, victim)
    result = paths.check(design, damaged)
    holds(
        not result.ok,
        f"a deliberately damaged result (the {design.cells[victim].delay} ps cell "
        f"{victim} on the critical path charged 0 ps) is caught: "
        + (result.problems[0] if result.problems else "nothing was caught"),
    )

    lines.append("all 7 claims hold" if all_hold else "some claims failed")
    return lines, all_hold


def _damage(design: netlist.Design, analysis: timing.Analysis, cell: str) -> timing.Analysis:
    """Shorten one endpoint's arrival, as a buggy analyzer would. Used to test the oracle."""
    damaged = copy.deepcopy(analysis)
    updated: list[timing.Endpoint] = []
    hit = False
    for end in damaged.endpoints:
        if not hit and end.slack is not None and end.path is not None and cell in end.path.cells():
            updated.append(
                replace(
                    end,
                    arrival=(end.arrival or 0) - design.cells[cell].delay,
                    slack=end.slack + design.cells[cell].delay,
                )
            )
            hit = True
        else:
            updated.append(end)
    if not hit:  # pragma: no cover - the caller picks a cell from a real path
        raise AssertionError("no endpoint uses that cell")
    damaged.endpoints = tuple(updated)
    return damaged
