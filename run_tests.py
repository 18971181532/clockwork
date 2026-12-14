"""Run every test with nothing but the standard library: ``python run_tests.py``.

``python -m unittest discover`` works too; this file exists so the README can promise
one command, and so CI can run the same one on three operating systems.
"""

from __future__ import annotations

import sys
import unittest


def main() -> int:
    loader = unittest.TestLoader()
    suite = loader.discover("tests", top_level_dir=".")
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
