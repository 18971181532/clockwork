"""The reports as text: what a reader sees, asserted as a string."""

from __future__ import annotations

import unittest

from clockwork import fmax, netlist, paths, report, timing
from tests import support


class Analyze(unittest.TestCase):
    def setUp(self):
        self.design = support.parse(support.SMALL)
        self.analysis = timing.analyze(self.design)
        self.text = "\n".join(report.analyze_report(self.design, self.analysis))

    def test_names_the_design(self):
        self.assertTrue(self.text.startswith("small"))

    def test_lists_every_endpoint(self):
        for label in ("f1.d", "f2.d", "z"):
            self.assertIn(label, self.text)

    def test_prints_the_clock(self):
        self.assertIn("900 ps", self.text)
        self.assertIn("1.11 GHz", self.text)

    def test_prints_the_worst_path(self):
        self.assertIn("worst setup path", self.text)
        self.assertIn("a -> u1 -> u2 -> f1.d", self.text)

    def test_no_failing_section_when_nothing_fails(self):
        self.assertNotIn("failing:", self.text)


class Failing(unittest.TestCase):
    def test_a_hold_violation_is_called_out(self):
        design = support.parse(support.HOLD_BAD)
        text = "\n".join(report.analyze_report(design, timing.analyze(design)))
        self.assertIn("failing:", text)
        self.assertIn("f1.d: hold -30 ps", text)
        self.assertIn("worst hold path", text)


class Crossed(unittest.TestCase):
    def test_crossings_are_explained_rather_than_hidden(self):
        design = support.parse(support.CROSSING)
        text = "\n".join(report.analyze_report(design, timing.analyze(design)))
        self.assertIn("crossings are reported, not timed", text)
        self.assertIn("not timed", text)


class CheckReport(unittest.TestCase):
    def test_a_pass_reads_like_a_pass(self):
        design = support.parse(support.SMALL)
        analysis = timing.analyze(design)
        result = paths.check(design, analysis)
        text = "\n".join(report.check_report(design, analysis, result))
        self.assertIn("against 5 enumerated paths", text)
        self.assertIn("ok", text)

    def test_a_failure_lists_problems(self):
        design = support.parse(support.SMALL)
        analysis = timing.analyze(design)
        broken = paths.Check(paths=0, endpoints=0, compared=1, problems=["f1.d: something"])
        text = "\n".join(report.check_report(design, analysis, broken))
        self.assertIn("problem", text)
        self.assertIn("- f1.d: something", text)


class ClosureReport(unittest.TestCase):
    def test_says_what_period_and_why(self):
        design = support.parse(support.SMALL)
        closure = fmax.close(design)
        text = "\n".join(report.closure_report(design, closure))
        self.assertIn("370 ps", text)
        self.assertIn("binding endpoint f1.d", text)
        self.assertIn("confirmed by re-analysis", text)

    def test_an_unconfirmed_closure_is_reported_as_such(self):
        design = support.parse(support.SMALL)
        closure = fmax.close(design)
        closure.confirmed = False
        closure.notes = ["something disagreed"]
        text = "\n".join(report.closure_report(design, closure))
        self.assertIn("could not be confirmed", text)
        self.assertIn("something disagreed", text)


class CriticalReport(unittest.TestCase):
    def test_rows_are_numbered_and_ranked(self):
        design = support.parse(support.SMALL)
        analysis = timing.analyze(design)
        rows, total = paths.critical(design, analysis, count=2)
        text = "\n".join(report.critical_report(design, analysis, rows, total))
        self.assertIn("out of 5 enumerated", text)
        self.assertIn("f1.d", text)
        self.assertLess(text.index("f1.d"), text.index("f2.d"))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
