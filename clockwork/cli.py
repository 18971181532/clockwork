"""One verb per question, and four exit codes that mean four different things."""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__, demo, fmax, netlist, paths, report, synth, timing
from .errors import DesignError, InternalError, LimitError
from .render import describe_path

PROGRAM = "clockwork"

EXIT_OK = 0
EXIT_FAILS = 1  # the design fails timing, or the checker caught the analyzer
EXIT_TOOL = 2  # the tool could not finish or contradicted itself
EXIT_INPUT = 3  # the input is not a design


class Parser(argparse.ArgumentParser):
    """argparse exits 2 on a usage error; this tool reserves 2 for its own failures."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise SystemExit(EXIT_INPUT)


def build_parser() -> Parser:
    parser = Parser(
        prog=PROGRAM,
        description="Static timing analysis for a gate-level netlist, with a path oracle.",
    )
    parser.add_argument("--version", action="version", version=f"{PROGRAM} {__version__}")
    verbs = parser.add_subparsers(dest="verb", metavar="VERB")

    analyze = verbs.add_parser("analyze", help="time the design and print the worst path")
    analyze.add_argument("netlist", help="a .cw netlist file")
    analyze.add_argument("--json", action="store_true", help="print the numbers, not the report")
    analyze.set_defaults(func=cmd_analyze)

    check = verbs.add_parser("check", help="enumerate every path and compare")
    check.add_argument("netlist")
    check.add_argument(
        "--max-paths", type=int, default=paths.DEFAULT_LIMIT, help="give up after this many paths"
    )
    check.add_argument("--json", action="store_true")
    check.set_defaults(func=cmd_check)

    close = verbs.add_parser("fmax", help="the shortest period this design closes at")
    close.add_argument("netlist")
    close.add_argument("--clock", help="which clock (default: the first one declared)")
    close.add_argument("--json", action="store_true")
    close.set_defaults(func=cmd_fmax)

    critical = verbs.add_parser("paths", help="the paths closest to failing")
    critical.add_argument("netlist")
    critical.add_argument("--top", type=int, default=5, help="how many paths to show")
    critical.add_argument("--max-paths", type=int, default=paths.DEFAULT_LIMIT)
    critical.set_defaults(func=cmd_paths)

    gen = verbs.add_parser("gen", help="write a deterministic random netlist")
    gen.add_argument("--seed", type=int, required=True)
    gen.add_argument("--levels", type=int, default=4)
    gen.add_argument("--width", type=int, default=3)
    gen.add_argument("--period", type=int, default=1200)
    gen.add_argument("--crossing", action="store_true", help="add a second clock domain")
    gen.add_argument("--loop", action="store_true", help="add a combinational loop")
    gen.add_argument(
        "--flat",
        action="store_true",
        help="no flop between levels: one cone, and a path count that explodes",
    )
    gen.add_argument("--out", help="write here instead of stdout")
    gen.set_defaults(func=cmd_gen)

    demo_verb = verbs.add_parser("demo", help="seven claims against this implementation")
    demo_verb.set_defaults(func=cmd_demo)

    version = verbs.add_parser("version", help="print the version")
    version.set_defaults(func=cmd_version)

    return parser


# ----------------------------------------------------------------------- verbs


def cmd_analyze(args: argparse.Namespace) -> int:
    design = netlist.load(args.netlist)
    analysis = timing.analyze(design)
    if args.json:
        print(json.dumps(_payload(design, analysis), indent=2, ensure_ascii=False))
    else:
        print("\n".join(report.analyze_report(design, analysis)))
    return EXIT_FAILS if analysis.violations() else EXIT_OK


def cmd_check(args: argparse.Namespace) -> int:
    design = netlist.load(args.netlist)
    analysis = timing.analyze(design)
    result = paths.check(design, analysis, args.max_paths)
    if args.json:
        print(
            json.dumps(
                {
                    "design": design.name,
                    "paths": result.paths,
                    "endpoints": result.endpoints,
                    "compared": result.compared,
                    "ok": result.ok,
                    "problems": result.problems,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print("\n".join(report.check_report(design, analysis, result)))
    return EXIT_OK if result.ok else EXIT_FAILS


def cmd_fmax(args: argparse.Namespace) -> int:
    design = netlist.load(args.netlist)
    analysis = timing.analyze(design)
    closure = fmax.close(design, args.clock, analysis)
    if args.json:
        print(
            json.dumps(
                {
                    "design": design.name,
                    "clock": closure.clock,
                    "period": closure.period,
                    "binding": closure.binding.label,
                    "confirmed": closure.confirmed,
                    "notes": closure.notes,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print("\n".join(report.closure_report(design, closure)))
    if not closure.confirmed:
        return EXIT_TOOL
    return EXIT_FAILS if analysis.violations() else EXIT_OK


def cmd_paths(args: argparse.Namespace) -> int:
    design = netlist.load(args.netlist)
    analysis = timing.analyze(design)
    rows, total = paths.critical(design, analysis, args.top, args.max_paths)
    print("\n".join(report.critical_report(design, analysis, rows, total)))
    return EXIT_OK


def cmd_gen(args: argparse.Namespace) -> int:
    text = synth.random_netlist(
        seed=args.seed,
        levels=args.levels,
        width=args.width,
        period=args.period,
        crossing=args.crossing,
        loop=args.loop,
        pipelined=not args.flat,
    )
    netlist.parse(text)  # never write a file this tool cannot read back
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        print(f"wrote {args.out} ({len(text.splitlines())} lines)")
    else:
        sys.stdout.write(text)
    return EXIT_OK


def cmd_demo(args: argparse.Namespace) -> int:
    lines, ok = demo.run()
    print("\n".join(lines))
    return EXIT_OK if ok else EXIT_FAILS


def cmd_version(args: argparse.Namespace) -> int:
    print(f"{PROGRAM} {__version__}")
    return EXIT_OK


# ---------------------------------------------------------------------- helpers


def _payload(design: netlist.Design, analysis: timing.Analysis) -> dict:
    summary = design.summary()
    worst = analysis.worst()
    return {
        "tool": PROGRAM,
        "version": __version__,
        "design": {"name": design.name, "uncertainty": design.uncertainty, **summary},
        "clocks": [{"name": clock.name, "period": clock.period} for clock in design.clocks.values()],
        "endpoints": [
            {
                "label": end.label,
                "net": end.net,
                "kind": end.kind,
                "clock": end.clock,
                "arrival": end.arrival,
                "required": end.required,
                "slack": end.slack,
                "hold_slack": end.hold_slack,
                "crossing": end.crossing,
                "verdict": end.verdict(),
                "path": list(end.path.cells()) if end.path is not None else None,
            }
            for end in analysis.endpoints
        ],
        "worst": (
            {
                "endpoint": worst.label,
                "slack": worst.slack,
                "path": describe_path(design, worst.path, worst.label) if worst.path else None,
            }
            if worst is not None
            else None
        ),
        "violations": [end.label for end in analysis.violations()],
    }


def _force_utf8() -> None:
    """A design name may be non-ASCII; the Windows console is cp1252 by default."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):  # pragma: no cover - StringIO in tests
            pass


def main(argv: list[str] | None = None) -> int:
    _force_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return EXIT_INPUT
    try:
        return args.func(args)
    except LimitError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_TOOL
    except InternalError as error:
        print(f"internal: {error}", file=sys.stderr)
        return EXIT_TOOL
    except DesignError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_INPUT
    except OSError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_INPUT


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
