"""Arrival, required and slack — checked against numbers worked out by hand."""

from __future__ import annotations

import unittest

from clockwork import timing
from clockwork.errors import InternalError
from tests import support


class Small(unittest.TestCase):
    """period 900, uncertainty 0, one clock: every number below was computed first."""

    def setUp(self):
        self.design = support.parse(support.SMALL)
        self.analysis = timing.analyze(self.design)
        self.by_net = {end.net: end for end in self.analysis.endpoints}

    def test_arrivals_propagate_through_cells(self):
        self.assertEqual(self.analysis.arrival["n1"], 220)
        self.assertEqual(self.analysis.arrival["n2"], 280)
        self.assertEqual(self.analysis.arrival["n3"], 180)
        self.assertEqual(self.analysis.arrival["z"], 110)

    def test_required_times_come_back_from_the_flops(self):
        self.assertEqual(self.analysis.required["n2"], 810)
        self.assertEqual(self.analysis.required["n3"], 810)
        self.assertEqual(self.analysis.required["z"], 900)

    def test_slack_is_required_minus_arrival(self):
        self.assertEqual(self.by_net["n2"].slack, 530)
        self.assertEqual(self.by_net["n3"].slack, 630)
        self.assertEqual(self.by_net["z"].slack, 790)

    def test_endpoints_are_named_by_what_captures_them(self):
        self.assertEqual(self.by_net["n2"].label, "f1.d")
        self.assertEqual(self.by_net["z"].label, "z")

    def test_worst_endpoint_has_the_least_slack(self):
        worst = self.analysis.worst()
        self.assertIsNotNone(worst)
        self.assertEqual(worst.label, "f1.d")
        self.assertEqual(worst.slack, 530)

    def test_hold_is_tracked_separately(self):
        self.assertEqual(self.by_net["n2"].hold_arrival, 280)
        self.assertEqual(self.by_net["n2"].hold_required, 25)
        self.assertEqual(self.by_net["n2"].hold_slack, 255)
        self.assertEqual(self.by_net["n3"].hold_slack, 125)

    def test_outputs_have_no_hold_check(self):
        self.assertIsNone(self.by_net["z"].hold_required)

    def test_worst_hold_endpoint(self):
        worst = self.analysis.worst_hold()
        self.assertIsNotNone(worst)
        self.assertEqual(worst.label, "f2.d")

    def test_no_violations(self):
        self.assertEqual(self.analysis.violations(), [])

    def test_min_period_is_the_latest_arrival_plus_setup(self):
        period, binding = self.analysis.min_period("sys")
        self.assertEqual(period, 370)
        self.assertIsNotNone(binding)
        self.assertEqual(binding.label, "f1.d")

    def test_the_reported_path_is_the_one_that_arrived(self):
        end = self.by_net["n2"]
        self.assertIsNotNone(end.path)
        self.assertEqual(end.path.cells(), ("u1", "u2"))
        self.assertEqual(end.path.launch.name, "a")
        self.assertEqual(end.path.arrival, 280)

    def test_cells_are_ordered_topologically(self):
        order = list(self.analysis.cell_order)
        self.assertLess(order.index("u1"), order.index("u2"))
        self.assertLess(order.index("u3"), order.index("u4"))


class Tiny(unittest.TestCase):
    def setUp(self):
        self.design = support.parse(support.TINY)
        self.analysis = timing.analyze(self.design)
        self.by_net = {end.net: end for end in self.analysis.endpoints}

    def test_flop_to_flop_path(self):
        self.assertEqual(self.analysis.arrival["n"], 50)
        self.assertEqual(self.by_net["n"].slack, 400)
        self.assertEqual(self.by_net["n"].path.cells(), ("u1",))

    def test_output_path_starts_at_the_flop(self):
        self.assertEqual(self.analysis.arrival["y"], 90)
        self.assertEqual(self.by_net["y"].path.launch.kind, "flop")
        self.assertEqual(self.by_net["y"].slack, 410)


class Hold(unittest.TestCase):
    def setUp(self):
        self.design = support.parse(support.HOLD_BAD)
        self.analysis = timing.analyze(self.design)
        self.end = next(end for end in self.analysis.endpoints if end.kind == "flop")

    def test_hold_violation_is_computed(self):
        self.assertEqual(self.end.hold_arrival, 10)
        self.assertEqual(self.end.hold_required, 40)
        self.assertEqual(self.end.hold_slack, -30)

    def test_setup_is_fine(self):
        self.assertGreater(self.end.slack, 0)

    def test_a_hold_failure_is_a_violation(self):
        self.assertEqual([end.label for end in self.analysis.violations()], ["f1.d"])

    def test_hold_path_uses_the_fast_corner(self):
        self.assertIsNotNone(self.end.hold_path)
        self.assertEqual(self.end.hold_path.cells(), ("u1",))


class Crossings(unittest.TestCase):
    def setUp(self):
        self.design = support.parse(support.CROSSING)
        self.analysis = timing.analyze(self.design)

    def test_the_same_domain_path_is_timed(self):
        timed = [end.label for end in self.analysis.timed()]
        self.assertEqual(timed, ["f1.d"])

    def test_crossing_endpoints_are_found(self):
        self.assertEqual([end.label for end in self.analysis.crossings()], ["f2.d", "y"])

    def test_crossings_carry_no_slack(self):
        for end in self.analysis.crossings():
            self.assertIsNone(end.slack)
            self.assertEqual(end.verdict(), "crossing")

    def test_a_clock_with_no_timed_endpoint_has_no_minimum(self):
        period, binding = self.analysis.min_period("slow")
        self.assertIsNone(period)
        self.assertIsNone(binding)


class Unconstrained(unittest.TestCase):
    """No design can produce this today; the branch exists so a partial graph is honest."""

    def test_missing_arrivals_are_reported_not_invented(self):
        design = support.parse(support.SMALL)
        blank = timing.Analysis(design=design)
        for net in design.drivers:
            blank.arrival[net] = None
            blank.early[net] = None
            blank.required[net] = None
        timing._collect_endpoints(design, blank)
        self.assertEqual(len(blank.unconstrained()), len(blank.endpoints))
        for end in blank.endpoints:
            self.assertIsNone(end.slack)
            self.assertEqual(end.verdict(), "unconstrained")


class Topology(unittest.TestCase):
    def test_a_cycle_is_an_internal_error_not_a_hang(self):
        design = support.parse(support.SMALL)
        # Forge the cycle the validator would have refused.
        design.cells["u1"] = type(design.cells["u1"])("u1", "and", ("n2", "b"), "n1", 120, 120)
        with self.assertRaises(InternalError):
            timing.topological_cells(design)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
