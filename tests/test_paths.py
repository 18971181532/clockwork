"""The oracle: every path, walked, and the ways a reported path can be wrong."""

from __future__ import annotations

import copy
import unittest
from dataclasses import replace

from clockwork import paths, timing
from clockwork.errors import LimitError
from tests import support


class Enumerate(unittest.TestCase):
    def setUp(self):
        self.design = support.parse(support.SMALL)
        self.analysis = timing.analyze(self.design)
        self.oracle = paths.enumerate_paths(self.design, self.analysis)

    def test_every_launch_to_endpoint_path_is_counted(self):
        self.assertEqual(self.oracle.count("n2"), 2)  # from a and from b
        self.assertEqual(self.oracle.count("n3"), 2)  # from q1 and from b
        self.assertEqual(self.oracle.count("z"), 1)  # from q2 only
        self.assertEqual(self.oracle.paths, 5)

    def test_the_longest_path_matches_the_propagation(self):
        self.assertEqual(self.oracle.longest("n2").arrival, 280)
        self.assertEqual(self.oracle.longest("n2").cells(), ("u1", "u2"))

    def test_the_shortest_path_uses_the_fast_corner(self):
        self.assertEqual(self.oracle.shortest("n3").arrival, 150)
        self.assertEqual(self.oracle.shortest("n3").launch.name, "f1")

    def test_a_launch_on_an_endpoint_is_a_zero_hop_path(self):
        design = support.parse(
            "design wire\nclock sys period=100\ninput a delay=10\n"
            "flop f d=a q=q clock=sys setup=20\n"
        )
        analysis = timing.analyze(design)
        oracle = paths.enumerate_paths(design, analysis)
        self.assertEqual(oracle.count("a"), 1)
        path = oracle.longest("a")
        self.assertEqual(path.hops, ())
        self.assertEqual(path.arrival, 10)

    def test_the_limit_is_the_tools_not_the_designs(self):
        with self.assertRaises(LimitError) as caught:
            paths.enumerate_paths(self.design, self.analysis, limit=3)
        self.assertIn("more than 3", str(caught.exception))


class Check(unittest.TestCase):
    def setUp(self):
        self.design = support.parse(support.SMALL)

    def test_a_correct_analysis_passes(self):
        result = paths.check(self.design)
        self.assertTrue(result.ok, result.problems)
        self.assertEqual(result.paths, 5)
        self.assertEqual(result.compared, 3)

    def test_a_short_arrival_is_caught(self):
        analysis = timing.analyze(self.design)
        damaged = copy.deepcopy(analysis)
        damaged.endpoints = tuple(
            replace(end, arrival=200, slack=(end.required or 0) - 200)
            if end.net == "n2"
            else end
            for end in damaged.endpoints
        )
        result = paths.check(self.design, damaged)
        self.assertFalse(result.ok)
        self.assertIn("the analyzer says 200 ps, enumeration says 280 ps", result.problems[0])

    def test_a_fabricated_path_is_caught(self):
        analysis = timing.analyze(self.design)
        end = next(end for end in analysis.endpoints if end.net == "z")
        real = end.path
        fake_hop = timing.Hop("u1", 0, "a", "n1", 120)
        forged = timing.Path(launch=real.launch, hops=(fake_hop,), arrival=real.arrival)
        total, faults = paths.replay(self.design, forged)
        self.assertTrue(faults)
        self.assertIn("does not read", faults[0])

    def test_a_tie_is_counted_but_not_a_failure(self):
        design = support.parse(support.TIE)
        result = paths.check(design)
        self.assertTrue(result.ok, result.problems)
        self.assertEqual(result.ties, 1)

    def test_the_reported_hold_path_is_replayed_too(self):
        analysis = timing.analyze(self.design)
        end = next(end for end in analysis.endpoints if end.net == "n3")
        total, faults = paths.replay(self.design, end.hold_path, early=True)
        self.assertEqual(faults, [])
        self.assertEqual(total, end.hold_arrival)


class Replay(unittest.TestCase):
    def setUp(self):
        self.design = support.parse(support.SMALL)
        self.analysis = timing.analyze(self.design)

    def test_every_reported_path_adds_up(self):
        for end in self.analysis.endpoints:
            if end.path is None:
                continue
            total, faults = paths.replay(self.design, end.path)
            self.assertEqual(faults, [])
            self.assertEqual(total, end.arrival)

    def test_a_hop_through_the_wrong_pin_is_caught(self):
        hop = timing.Hop("u1", 1, "a", "n1", 120)
        path = timing.Path(launch=self.analysis.launches["a"], hops=(hop,), arrival=220)
        total, faults = paths.replay(self.design, path)
        self.assertIn("pin 1 does not read 'a'", faults[0])

    def test_a_hop_that_lands_on_the_wrong_net_is_caught(self):
        hop = timing.Hop("u1", 0, "a", "elsewhere", 120)
        path = timing.Path(launch=self.analysis.launches["a"], hops=(hop,), arrival=220)
        total, faults = paths.replay(self.design, path)
        self.assertIn("drives 'n1'", faults[0])

    def test_a_hop_naming_a_cell_that_does_not_exist_is_caught(self):
        hop = timing.Hop("ghost", 0, "a", "n1", 120)
        path = timing.Path(launch=self.analysis.launches["a"], hops=(hop,), arrival=220)
        total, faults = paths.replay(self.design, path)
        self.assertIn("not a cell", faults[0])


class Critical(unittest.TestCase):
    def test_paths_are_ranked_by_slack_not_arrival(self):
        design = support.parse(support.SMALL)
        analysis = timing.analyze(design)
        rows, total = paths.critical(design, analysis, count=2)
        self.assertEqual(total, 5)
        self.assertEqual([end.label for end, _ in rows], ["f1.d", "f2.d"])
        self.assertEqual([end.slack for end, _ in rows], [530, 630])

    def test_count_is_respected(self):
        design = support.parse(support.SMALL)
        rows, _ = paths.critical(design, timing.analyze(design), count=1)
        self.assertEqual(len(rows), 1)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
