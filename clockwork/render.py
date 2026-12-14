"""Turning numbers into a report a person can read in a terminal.

Everything the CLI prints goes through here, and everything here is ASCII: a timing
report is something people paste into a bug tracker, an email or a build log, and a
box-drawing character that survives one of those and dies in another is not worth it.
"""

from __future__ import annotations

import unicodedata

from .netlist import Cell, Design
from .timing import Analysis, Path
from .units import format_delta, format_ps


def width(text: str) -> int:
    """Display width, counting East Asian wide characters as two columns."""
    total = 0
    for char in text:
        total += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return total


def pad(text: str, size: int, align: str = "<") -> str:
    filler = " " * max(0, size - width(text))
    if align == ">":
        return filler + text
    if align == "^":
        left = len(filler) // 2
        return " " * left + text + " " * (len(filler) - left)
    return text + filler


def table(headers: list[str], rows: list[list[str]], aligns: list[str] | None = None) -> list[str]:
    """A plain table: header, rule, rows. Header and rule are always the same width."""
    columns = len(headers)
    aligns = aligns or ["<"] * columns
    widths = [width(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], width(cell))
    lines = [
        "  ".join(pad(header, widths[index], aligns[index]) for index, header in enumerate(headers)),
        "  ".join("-" * size for size in widths),
    ]
    for row in rows:
        lines.append(
            "  ".join(
                pad(cell, widths[index], aligns[index]) for index, cell in enumerate(row)
            ).rstrip()
        )
    return [line.rstrip() for line in lines]


def path_table(design: Design, path: Path, early: bool = False, indent: str = "  ") -> list[str]:
    """Every hop of one path, with the arrival after each hop."""
    rows: list[list[str]] = []
    arrival = path.launch.arrival
    source = "input" if path.launch.kind == "input" else "flop q"
    rows.append(["-", f"({source})", path.launch.clock, path.launch.net, format_ps(arrival), "-"])
    for index, hop in enumerate(path.hops, 1):
        cell: Cell = design.cells[hop.cell]
        step = cell.mindelay if early else hop.delay
        arrival += step
        rows.append(
            [
                str(index),
                hop.cell,
                hop.source,
                hop.target,
                format_ps(arrival),
                format_ps(step),
            ]
        )
    lines = table(
        ["#", "cell", "from", "to", "arrive", "adds"],
        rows,
        ["<", "<", "<", "<", ">", ">"],
    )
    return [indent + line for line in lines]


def slack_bar(slack: int | None, scale: int, size: int = 12) -> str:
    """A tiny visual: how much of the period is left over, or how far past it we are."""
    if slack is None or scale <= 0:
        return ""
    filled = min(size, max(0, round(abs(slack) / scale * size)))
    if slack < 0:
        return "!" * max(1, filled)
    return "#" * filled + "." * (size - filled)


def endpoint_rows(analysis: Analysis) -> list[list[str]]:
    rows = []
    for end in analysis.endpoints:
        arrival = "-" if end.arrival is None else format_ps(end.arrival)
        required = "-" if end.required is None else format_ps(end.required)
        if end.crossing:
            slack = "not timed"
        elif end.slack is None:
            slack = "-"
        else:
            slack = format_delta(end.slack)
        rows.append([end.label, end.clock, arrival, required, slack, end.verdict()])
    return rows


def hold_rows(analysis: Analysis) -> list[list[str]]:
    """Hold only means something inside one clock domain, so crossings are left out."""
    rows = []
    for end in analysis.endpoints:
        if end.hold_required is None or end.hold_arrival is None or end.crossing:
            continue
        rows.append(
            [
                end.label,
                format_ps(end.hold_arrival),
                format_ps(end.hold_required),
                format_delta(end.hold_slack or 0),
                "met" if (end.hold_slack or 0) >= 0 else "violated",
            ]
        )
    return rows


def describe_path(design: Design, path: Path, label: str | None = None) -> str:
    """``i1 -> g0_0 -> g1_1 -> g2_2 -> f3.d``, launch and endpoint included."""
    cells = list(path.cells())
    launch = path.launch.name if path.launch.kind == "input" else f"{path.launch.name}.q"
    end = label or path.end
    if not cells:
        return f"{launch} -> {end} (a wire, no cells)"
    return " -> ".join([launch, *cells, end])


def counts(design: Design) -> str:
    summary = design.summary()
    parts = [
        f"{summary['clocks']} clock{'s' if summary['clocks'] != 1 else ''}",
        f"{summary['inputs']} input{'s' if summary['inputs'] != 1 else ''}",
        f"{summary['outputs']} output{'s' if summary['outputs'] != 1 else ''}",
        f"{summary['cells']} cell{'s' if summary['cells'] != 1 else ''}",
        f"{summary['flops']} flop{'s' if summary['flops'] != 1 else ''}",
        f"{summary['nets']} net{'s' if summary['nets'] != 1 else ''}",
    ]
    return " · ".join(parts)
