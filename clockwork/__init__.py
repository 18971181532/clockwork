"""clockwork — static timing analysis whose worst path can be counted.

The package is deliberately small at the top: everything interesting is either in
``netlist`` (what a design is), ``timing`` (what the clock does to it) or
``paths`` (the oracle that enumerates every path and disagrees loudly if the
analysis was wrong).
"""

__version__ = "1.0.0"
__all__ = ["__version__"]
