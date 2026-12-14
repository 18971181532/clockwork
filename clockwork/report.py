"""The four reports, as lists of lines.

Reports return lines rather than printing, so the CLI can decide where they go and the
tests can assert on the exact text without capturing stdout.
"""

from __future__ import annotations

from .fmax import Closure
from .netlist import Design
from .paths import Check
from .render import (
    counts,
    describe_path,
    endpoint_rows,
    hold_rows,
    path_table,
    table,
)
from .timing import Analysis, Endpoint, Path
from .units import format_delta, format_hz, format_ps


def header(design: Design) -> list[str]:
    lines = [design.name, f"  {counts(design)}"]
    if design.uncertainty:
        lines.append(f"  setup uncertainty {format_ps(design.uncertainty)}")
    return lines


def _plural(number: int, word: str) -> str:
    return f"{number} {word}{'' if number == 1 else 's'}"


def analyze_report(design: Design, analysis: Analysis, path_count: int = 3) -> list[str]:
    lines = header(design)
    lines.append("")
    lines.extend("  " + line for line in _clock_lines(analysis))
    lines.append("")
    lines.extend(
        "  " + line
        for line in table(
            ["endpoint", "clock", "arrival", "required", "slack", "verdict"],
            endpoint_rows(analysis),
            ["<", "<", ">", ">", ">", "<"],
        )
    )

    timed = len(analysis.timed())
    crossings = len(analysis.crossings())
    idle = len(analysis.unconstrained())
    summary = [f"{_plural(timed, 'endpoint')} timed"]
    if crossings:
        summary.append(f"{crossings} crossing (not timed)")
    if idle:
        summary.append(f"{idle} unconstrained")
    lines.append("  " + " · ".join(summary))

    violations = analysis.violations()
    if violations:
        lines.append("")
        lines.append("  failing:")
        for end in violations:
            reasons = []
            if end.slack is not None and end.slack < 0:
                reasons.append(f"setup {format_delta(end.slack)}")
            if end.hold_slack is not None and end.hold_slack < 0:
                reasons.append(f"hold {format_delta(end.hold_slack)}")
            lines.append(f"    {end.label}: " + ", ".join(reasons))

    holds = hold_rows(analysis)
    if holds:
        lines.append("")
        lines.append("  hold: data must not arrive before the capture edge plus hold")
        lines.extend(
            "  " + line
            for line in table(
                ["endpoint", "arrival", "required", "slack", "verdict"],
                holds,
                ["<", ">", ">", ">", "<"],
            )
        )

    worst = analysis.worst()
    if worst is not None and worst.path is not None:
        lines.append("")
        lines.append(
            f"  worst setup path: {worst.label}, slack {format_delta(worst.slack or 0)} "
            f"({describe_path(design, worst.path, worst.label)})"
        )
        lines.extend(path_table(design, worst.path))

    worst_hold = analysis.worst_hold()
    if worst_hold is not None and worst_hold.hold_path is not None and (worst_hold.hold_slack or 0) < 0:
        lines.append("")
        lines.append(
            f"  worst hold path: {worst_hold.label}, slack "
            f"{format_delta(worst_hold.hold_slack or 0)}"
        )
        lines.extend(path_table(design, worst_hold.hold_path, early=True))

    if crossings:
        names = ", ".join(sorted(end.label for end in analysis.crossings()))
        lines.append("")
        lines.append(
            f"  crossings are reported, not timed: {names} — two clocks have no declared "
            f"relationship here, so no period can be checked between them"
        )

    return lines


def _clock_lines(analysis: Analysis) -> list[str]:
    rows = []
    for clock in analysis.design.clocks.values():
        rows.append([clock.name, format_ps(clock.period), format_hz(clock.period)])
    return table(["clock", "period", "frequency"], rows, ["<", ">", ">"])


def check_report(design: Design, analysis: Analysis, check: Check) -> list[str]:
    lines = [
        f"{design.name}: checked {_plural(check.compared, 'endpoint')} against "
        f"{check.paths:,} enumerated path{'s' if check.paths != 1 else ''}",
    ]
    if check.ok:
        lines.append("  longest path at every endpoint matches the analysis, hop for hop")
        lines.append("  shortest path at every endpoint matches the hold analysis")
        if check.ties == 1:
            lines.append(
                "  1 endpoint had a tie for its longest path; the reported one was walked "
                "again and adds up"
            )
        elif check.ties:
            lines.append(
                f"  {check.ties} endpoints had ties for their longest path; each reported "
                f"path was walked again and adds up"
            )
        lines.append("  ok")
    else:
        lines.append(f"  {_plural(len(check.problems), 'problem')}:")
        for problem in check.problems:
            lines.append(f"    - {problem}")
    return lines


def closure_report(design: Design, closure: Closure) -> list[str]:
    end = closure.binding
    lines = header(design)
    lines.append("")
    lines.append(
        f"  clock {closure.clock}: closes down to {format_ps(closure.period)} "
        f"({format_hz(closure.period)})"
    )
    lines.append(
        f"  binding endpoint {end.label}: arrival {format_ps(end.arrival or 0)} + setup "
        f"+ uncertainty = {format_ps(closure.period)}"
    )
    if end.path is not None:
        lines.append(f"  the path: {describe_path(design, end.path, end.label)}")
    lines.append("")
    if closure.confirmed:
        lines.append(
            f"  confirmed by re-analysis: at {format_ps(closure.period)} every endpoint "
            f"closes and {end.label} sits at 0 ps; at {format_ps(closure.period - 1)} it is "
            f"1 ps short"
        )
    else:
        lines.append("  the closure could not be confirmed:")
        for note in closure.notes:
            lines.append(f"    - {note}")
    for note in closure.notes:
        if note.startswith("hold fails"):
            lines.append(f"  {note}")
    return lines


def critical_report(
    design: Design, analysis: Analysis, rows: list[tuple[Endpoint, Path]], total: int
) -> list[str]:
    lines = [
        f"{design.name}: the {len(rows)} path{'s' if len(rows) != 1 else ''} closest to "
        f"failing, out of {total:,} enumerated",
    ]
    table_rows = []
    for index, (end, path) in enumerate(rows, 1):
        table_rows.append(
            [
                str(index),
                end.label,
                format_delta(end.slack or 0),
                describe_path(design, path, end.label),
            ]
        )
    lines.extend(
        "  "
        + line
        for line in table(["#", "endpoint", "slack", "path"], table_rows, ["<", "<", ">", "<"])
    )
    return lines
