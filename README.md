<h1 align="center">clockwork</h1>

<p align="center"><strong>Static timing analysis for a gate-level netlist, with an oracle that walks every path.</strong></p>

<p align="center">
  <a href="https://github.com/18971181532/clockwork/actions/workflows/tests.yml"><img alt="tests" src="https://github.com/18971181532/clockwork/actions/workflows/tests.yml/badge.svg"></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-blue">
  <img alt="dependencies" src="https://img.shields.io/badge/dependencies-0-brightgreen">
  <img alt="license" src="https://img.shields.io/badge/license-MIT-blue">
</p>

A clock period is a promise: *every* path through the logic finishes in time. Most timing
tools answer with one number per endpoint and leave you to trust it. `clockwork` answers the
same way — arrival, required, slack, and the exact hops of the path that won — and then hands
the design to a second routine that enumerates **every** launch-to-endpoint path and adds up
its delays by brute force. If the two disagree by one picosecond, the tool exits with a code
that says so.

The point is not that propagation is hard. The point is that an answer about a fabricated
design is worth exactly as much as your ability to check it, and here the check costs nothing
to run: `clockwork check design.cw`.

![how it works](docs/architecture.svg)

## What it does

| verb | question it answers |
| --- | --- |
| `analyze` | what is the slack at every endpoint, and which path sets it? |
| `check` | does the analyzer agree with brute-force enumeration, hop for hop? |
| `fmax` | what is the shortest period this design closes at — and does a re-run confirm it? |
| `paths` | which endpoints are closest to failing, and through which cells? |
| `gen` | write a deterministic random design (`--seed`), pipelined or one flat cone |
| `demo` | seven claims about this implementation, each one checkable |

Timing itself is the ordinary two-pass kind: forward for arrival (latest, and earliest for
hold), backward for required, slack as the difference. What is unusual is everything around
it — integers only, a refused combinational loop, a reported clock crossing, and an oracle
with no propagation code in it at all.

## Requirements

* Python **3.10** or newer.
* **No dependencies.** Standard library only, including the tests.

## Install

```console
$ python -m pip install .
$ clockwork version
clockwork 1.0.0
```

Or run it straight from a checkout, no install:

```console
$ python -m clockwork analyze examples/alu.cw
```

## Use

### A design that fails, and the path that fails it

```console
$ clockwork analyze examples/alu.cw

alu-slice
  1 clock · 4 inputs · 1 output · 7 cells · 2 flops · 13 nets
  setup uncertainty 60 ps

  clock  period  frequency
  -----  ------  ---------
  sys    560 ps   1.79 GHz

  endpoint  clock  arrival  required    slack  verdict
  --------  -----  -------  --------  -------  --------
  f0.d      sys     295 ps    390 ps   +95 ps  met
  f1.d      sys     445 ps    390 ps   -55 ps  violated
  y0        sys     140 ps    460 ps  +320 ps  met
  3 endpoints timed

  failing:
    f1.d: setup -55 ps

  hold: data must not arrive before the capture edge plus hold
  endpoint  arrival  required    slack  verdict
  --------  -------  --------  -------  -------
  f0.d       205 ps     30 ps  +175 ps  met
  f1.d       155 ps     30 ps  +125 ps  met

  worst setup path: f1.d, slack -55 ps (a0 -> x1 -> a2 -> o1 -> m1 -> f1.d)
  #  cell     from   to     arrive   adds
  -  -------  -----  -----  ------  -----
  -  (input)  sys    a0     120 ps      -
  1  x1       a0     s0     210 ps  90 ps
  2  a2       s0     c1     285 ps  75 ps
  3  o1       c1     carry  350 ps  65 ps
  4  m1       carry  mux0   445 ps  95 ps
```

The exit code is `1`: the design does not close. The report says which endpoint, by how much,
and along which cells — a number without a path is not actionable.

![the critical path](docs/critical-path.svg)

### The same design, as a question about frequency

```console
$ clockwork fmax examples/alu.cw

  clock sys: closes down to 615 ps (1.63 GHz)
  binding endpoint f1.d: arrival 445 ps + setup + uncertainty = 615 ps
  the path: a0 -> x1 -> a2 -> o1 -> m1 -> f1.d

  confirmed by re-analysis: at 615 ps every endpoint closes and f1.d sits at 0 ps; at 614 ps it is 1 ps short
```

`fmax` is one subtraction, not a search — but it does not trust the subtraction. It re-runs
the whole analysis at the period it is claiming, and again one picosecond faster, and refuses
to report a closure whose confirmation disagrees.

### The check

```console
$ clockwork check examples/alu.cw

alu-slice: checked 3 endpoints against 11 enumerated paths
  longest path at every endpoint matches the analysis, hop for hop
  shortest path at every endpoint matches the hold analysis
  ok
```

Eleven paths is nothing. `examples/cone.cw` is a 67-cell combinational cone with
**1,701,419** launch-to-endpoint paths:

```console
$ clockwork check examples/cone.cw

cone: checked 2 endpoints against 1,701,419 enumerated paths
  longest path at every endpoint matches the analysis, hop for hop
  shortest path at every endpoint matches the hold analysis
  2 endpoints had ties for their longest path; each reported path was walked again and adds up
  ok
```

That takes about sixteen seconds. `clockwork analyze examples/cone.cw` takes **0.4 ms** on the
same file — about forty thousand times faster, because propagation visits each cell once while
enumeration visits each path. Enumeration is exponential on purpose: it is the only thing here
slow enough to be believable.

Ties are not failures. When two different paths arrive at the same picosecond, the checker
does not demand the analyzer's path be the one enumeration happened to find first — it walks
the reported path through the netlist hop by hop and requires the sum to land on the arrival.

### Crossings are reported, never timed

```console
$ clockwork analyze examples/crossing.cw

  endpoint  clock  arrival  required      slack  verdict
  --------  -----  -------  --------  ---------  --------
  f1.d      fast    120 ps    560 ps    +440 ps  met
  f2.d      slow    140 ps  2,320 ps  not timed  crossing
  y         fast    180 ps    560 ps  not timed  crossing
  1 endpoint timed · 2 crossing (not timed)
```

Two clocks with no declared relationship. Inventing a slack for a path between them would be
inventing a constraint the file never stated, so the tool says `not timed` and names the
endpoints instead.

### A held-too-fast path is a different failure

```console
$ clockwork analyze examples/hold.cw | tail -3

  failing:
    f1.d: hold -30 ps
```

Exit code `1` again, but no period fixes this one: the data arrives 30 ps before the capture
edge demands it. `fmax` says so in words rather than quietly returning a slower clock.

### Random designs, reproducibly

```console
$ clockwork gen --seed 7 --levels 4 --width 3
design synth-s7-l4-w3
clock sys period=1200
input i0 delay=50
input i1 delay=20
cell g0_0 type=and in=(i1,i0) out=n0 delay=60 mindelay=20
cell g0_1 type=and in=(i1,i0) out=n1 delay=200 mindelay=190
...
$ clockwork gen --seed 7 --levels 6 --width 4 --flat --out cone.cw
wrote cone.cw (31 lines)
```

`gen` parses its own output before writing it, so it cannot hand you a file this tool refuses.
`--flat` removes the flops between levels: one cone, a path count that grows exponentially, and
the shape that makes `check` slow.

### The demo

```console
$ clockwork demo
clockwork demo — seven claims, each one checkable

1. the path with the most cells is not the worst path
   ...
7. the oracle notices when the analysis is wrong
   ...
all 7 claims hold
```

The claims are falsification targets, not features: the path with six thin cells is *not* the
worst one; propagation and enumeration agree on 40 random designs (1,374 paths); the closure
period leaves zero slack and one picosecond less leaves −1; a loop is refused by name; a
crossing carries no slack; a hold failure does not move when the period does; and a
deliberately damaged analysis is caught with the endpoint named.

## The netlist format

One statement per line, `#` starts a comment, times are picoseconds (`120`, `120ps`, `1.2ns`).

| statement | meaning |
| --- | --- |
| `design NAME [uncertainty=N]` | design name, and the setup uncertainty added to every check |
| `clock NAME period=N` | a clock and its period; the first one declared is the primary |
| `input NAME [delay=N]` | a primary input; `delay` is when its data arrives |
| `output NAME [delay=N] [clock=C]` | a primary output; `delay` is what the next stage needs |
| `cell NAME type=T in=(a,b) out=n delay=N [mindelay=M]` | a gate: one delay for the slow corner, one for the fast |
| `flop NAME d=n q=m clock=C setup=N hold=N clkq=N` | a register: what it samples, what it drives, and its three numbers |

Cell types: `buf`, `not`, `and`, `nand`, `or`, `nor`, `xor`, `xnor`, `mux` (three inputs), and
`generic` (any arity). `mindelay` defaults to `delay`; `setup`, `hold` and `clkq` default to 0.

Validated on load, each with a message that names the line: unknown statements and options, a
net with no driver, a net with two, a name used twice, an unknown cell type, the wrong number
of pins, `mindelay` above `delay`, a flop on a clock that does not exist, a negative duration,
a fractional picosecond, and a combinational loop — the loop is printed as
`n1 -> x -> n2 -> fb -> n1`, because "there is a loop somewhere" is not a bug report.

## What it deliberately does not model

Real static timing analysis is a much larger machine. This one stops at the point where the
next feature would stop being checkable, and says so instead of approximating:

* **one delay per cell**, not a pin-to-pin arc table, no rise/fall split, no slew or load
  dependence, no derating — `mindelay` exists so hold has a fast corner, nothing more;
* **one clock edge**: a single period per domain, no generated clocks, no clock latency, no
  skew, no on-chip variation, no multi-cycle or false paths;
* **crossings are not timed**: with no declared relationship between two clocks, any number
  would be fiction;
* **hold is checked at flops only**, from the fast corner, against the same edge that launches;
* **no hierarchy, no buses, no power, no area** — this is a timing tool, not a synthesis flow;
* **enumeration is exponential**: past the limit (`--max-paths`, default 2,000,000) `check`
  stops and tells you to use `analyze`, rather than pretending it checked everything.

## Exit codes

| code | meaning |
| --- | --- |
| `0` | timing closes; for `check`, the analyzer and the oracle agree |
| `1` | the design fails: a setup or hold violation, or the checker caught the analyzer |
| `2` | the tool could not finish or contradicted itself (path limit, or an unconfirmed closure) |
| `3` | the input is not a design, or the command line is not a command |

`2` is deliberately not `1`: a script that treats "this design is late" and "this tool does not
know" as the same thing will eventually ship the second one.

## Tests

```console
$ python run_tests.py
...
Ran 198 tests in 1.1s

OK
```

198 tests across 11 modules, standard library `unittest` only: hand-computed timing for the
reference designs, every refusal the parser can produce, the oracle against propagation on 25
seeded random designs, path replay, closure confirmation, table layout, every CLI verb and all
four exit codes, and a Windows-console regression (a cp1252 stream must not crash on a
non-ASCII design name).

CI runs the suite on Linux, macOS and Windows across Python 3.10–3.13, then asserts that each
exit code is the one documented above, that the JSON parses, that a generated cone still
checks out, and that `pip install .` produces a working `clockwork` command.

## Layout

```
clockwork/            2,152 lines, 13 files, no dependencies
  netlist.py    (449) the design, the grammar, and every way a file fails to be one
  timing.py     (334) two passes, slack, path reconstruction, crossings
  paths.py      (260) the oracle: enumerate, replay a reported path, compare
  cli.py        (262) seven verbs and four exit codes
  report.py     (199) the four reports, as lines
  demo.py       (181) seven claims with their evidence
  render.py     (147) widths, padding, tables, one path as prose
  synth.py       (97) deterministic designs, pipelined or one flat cone
  fmax.py        (96) closure, and the two re-runs that confirm it
  units.py       (75) integer picoseconds in, human times out
  errors.py      (39) design error, internal error, limit
  __main__.py, __init__.py
tests/                1,451 lines, 198 tests, 11 modules
examples/             alu, crossing, hold, loop, and a 67-cell cone
docs/                 the two diagrams above
```

## License

MIT.
