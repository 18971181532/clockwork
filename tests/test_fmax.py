"""Closure: one subtraction, then two re-runs that have to agree with it."""

from __future__ import annotations

import unittest

from clockwork import fmax, timing
from tests import support


class Small(unittest.TestCase):
    def setUp(self):
        self.design = support.parse(support.SMALL)
        self.analysis = timing.analyze(self.design)
        self.closure = fmax.close(self.design, "sys", self.analysis)

    def test_the_period_is_arrival_plus_setup(self):
        self.assertEqual(self.closure.period, 370)
        self.assertEqual(self.closure.binding.label, "f1.d")

    def test_the_answer_is_confirmed(self):
        self.assertTrue(self.closure.confirmed, self.closure.notes)
        self.assertEqual(self.closure.notes, [])

    def test_at_that_period_the_binding_endpoint_has_zero_slack(self):
        at = fmax.at_period(self.design, "sys", self.closure.period)
        binding = next(end for end in at.endpoints if end.net == self.closure.binding.net)
        self.assertEqual(binding.slack, 0)
        self.assertTrue(all(end.slack is None or end.slack >= 0 for end in at.timed()))

    def test_one_picosecond_less_fails(self):
        below = fmax.at_period(self.design, "sys", self.closure.period - 1)
        binding = next(end for end in below.endpoints if end.net == self.closure.binding.net)
        self.assertEqual(binding.slack, -1)

    def test_the_design_is_not_modified(self):
        self.assertEqual(self.design.clocks["sys"].period, 900)


class HoldLimited(unittest.TestCase):
    def test_a_hold_failure_is_named_and_not_blamed_on_the_period(self):
        design = support.parse(support.HOLD_BAD)
        closure = fmax.close(design)
        self.assertTrue(closure.confirmed)
        self.assertTrue(any("hold fails" in note for note in closure.notes), closure.notes)


class Crossed(unittest.TestCase):
    def test_crossing_endpoints_do_not_limit_the_period(self):
        design = support.parse(support.CROSSING)
        closure = fmax.close(design, "fast")
        self.assertEqual(closure.period, 160)
        self.assertEqual(closure.binding.label, "f1.d")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
