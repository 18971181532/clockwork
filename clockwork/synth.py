"""Deterministic netlists to point the tool at.

The generator is seeded, so a design that breaks the analyzer is a file you can keep
and hand to somebody else: ``clockwork gen --seed 17`` always writes the same netlist,
on any machine, for as long as this file does not change.

Two shapes, because they hurt in different ways:

* pipelined (the default) — a flop after every level, so the longest path is bounded
  by one level. Many endpoints, few paths each.
* flat (``--flat``) — one combinational cone, cells free to read any net built before
  them. Few endpoints, and a path count that grows exponentially with the depth. That
  is the shape where the oracle earns its keep, and where it eventually gives up.
"""

from __future__ import annotations

import random

GATES = ("and", "or", "xor", "nand")


def _flop(rng: random.Random, lines: list[str], index: int, net: str, clock: str) -> str:
    lines.append(
        f"flop f{index} d={net} q=q{index} clock={clock} "
        f"setup={rng.randrange(40, 90, 10)} hold={rng.randrange(10, 40, 10)} "
        f"clkq={rng.randrange(40, 100, 10)}"
    )
    return f"q{index}"


def random_netlist(
    seed: int,
    levels: int = 4,
    width: int = 3,
    period: int = 1200,
    crossing: bool = False,
    loop: bool = False,
    pipelined: bool = True,
    name: str | None = None,
) -> str:
    """A small gate-level design, written out in the netlist format."""
    rng = random.Random(seed)
    design_name = name or f"synth-s{seed}-l{levels}-w{width}"
    lines = [f"design {design_name}", f"clock sys period={period}"]
    if crossing:
        lines.append(f"clock aux period={max(200, period * 2)}")

    inputs = [f"i{index}" for index in range(2)]
    for port in inputs:
        lines.append(f"input {port} delay={rng.randrange(0, 120, 10)}")

    available = list(inputs)
    net = 0
    flop = 0
    for level in range(levels):
        fresh: list[str] = []
        for column in range(width):
            # In flat mode the two pins come from a sliding window of recent nets,
            # which is what makes the cone deep instead of wide: each new cell reads
            # something that already has many paths behind it.
            pool = available if pipelined else (available + fresh)[-2 * width :]
            if len(pool) >= 2:
                left, right = rng.sample(pool, 2)
            else:  # pragma: no cover - two inputs always seed the pool
                left = right = pool[0]
            output = f"n{net}"
            net += 1
            delay = rng.randrange(40, 240, 10)
            fast = max(5, delay - rng.randrange(0, 60, 10))
            lines.append(
                f"cell g{level}_{column} type={rng.choice(GATES)} in=({left},{right}) "
                f"out={output} delay={delay} mindelay={fast}"
            )
            fresh.append(output)
        last = level == levels - 1
        if pipelined or last:
            flop += 1
            clock = "aux" if (crossing and last) else "sys"
            captured = rng.choice(fresh)
            q = _flop(rng, lines, flop, captured, clock)
            available = fresh + [q]
        else:
            available = available + fresh if not pipelined else fresh

    pool = available if len(available) >= 2 else available * 2
    left, right = rng.sample(pool, 2)
    lines.append(
        f"cell gout type=or in=({left},{right}) out=y delay={rng.randrange(40, 140, 10)}"
    )
    lines.append(f"output y delay={rng.randrange(0, 80, 10)}")

    if loop:
        lines.append("cell loop_a type=buf in=(lp2) out=lp1 delay=10")
        lines.append("cell loop_b type=buf in=(lp1) out=lp2 delay=10")

    return "\n".join(lines) + "\n"
