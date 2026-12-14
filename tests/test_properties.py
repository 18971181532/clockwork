"""Properties that must hold on every design, not just on the ones written by hand.

The designs come from the seeded generator, so a failure here names a seed you can
reproduce with ``clockwork gen --seed N``.
"""

from __future__ import annotations

import unittest

from clockwork import fmax, netlist, paths, synth, timing

SEEDS = range(1, 26)


def designs():
    for seed in SEEDS:
        yield seed, netlist.parse(synth.random_netlist(seed, levels=3, width=3))


class Agreement(unittest.TestCase):
    def test_propagation_matches_enumeration(self):
        for seed, design in designs():
            result = paths.check(design)
            self.assertTrue(result.ok, f"seed {seed}: {result.problems[:1]}")

    def test_every_reported_path_adds_up(self):
        for seed, design in designs():
            analysis = timing.analyze(design)
            for end in analysis.endpoints:
                if end.path is None:
                    continue
                total, faults = paths.replay(design, end.path)
                self.assertEqual(faults, [], f"seed {seed} {end.label}")
                self.assertEqual(total, end.arrival, f"seed {seed} {end.label}")


class Arithmetic(unittest.TestCase):
    def test_slack_is_required_minus_arrival(self):
        for seed, design in designs():
            for end in timing.analyze(design).endpoints:
                if end.timed:
                    self.assertEqual(end.slack, end.required - end.arrival, f"seed {seed}")

    def test_arrival_never_precedes_the_launch(self):
        for seed, design in designs():
            analysis = timing.analyze(design)
            for end in analysis.endpoints:
                if end.path is None:
                    continue
                self.assertGreaterEqual(end.arrival, end.path.launch.arrival, f"seed {seed}")


class Period(unittest.TestCase):
    def test_a_longer_period_adds_exactly_itself_to_every_setup_slack(self):
        for seed, design in designs():
            base = timing.analyze(design)
            slower = fmax.at_period(design, design.primary_clock.name, base.design.primary_clock.period + 137)
            by_net = {end.net: end for end in slower.endpoints}
            for end in base.timed():
                self.assertEqual(
                    by_net[end.net].slack, end.slack + 137, f"seed {seed} {end.label}"
                )

    def test_hold_does_not_care_about_the_period(self):
        for seed, design in designs():
            base = timing.analyze(design)
            slower = fmax.at_period(design, design.primary_clock.name, base.design.primary_clock.period + 137)
            by_net = {end.net: end for end in slower.endpoints}
            for end in base.timed():
                if end.hold_slack is None:
                    continue
                self.assertEqual(by_net[end.net].hold_slack, end.hold_slack, f"seed {seed}")

    def test_the_closure_period_leaves_the_binding_endpoint_at_zero(self):
        for seed, design in designs():
            analysis = timing.analyze(design)
            period, binding = analysis.min_period(design.primary_clock.name)
            self.assertIsNotNone(period)
            closed = fmax.at_period(design, design.primary_clock.name, period)
            at = next(end for end in closed.endpoints if end.net == binding.net)
            self.assertEqual(at.slack, 0, f"seed {seed}")
            self.assertTrue(all(end.slack is None or end.slack >= 0 for end in closed.timed()))


class Structure(unittest.TestCase):
    def test_the_topological_order_covers_every_cell_once(self):
        for seed, design in designs():
            order = timing.topological_cells(design)
            self.assertEqual(sorted(order), sorted(design.cells), f"seed {seed}")

    def test_every_output_is_an_endpoint(self):
        for seed, design in designs():
            labels = {end.label for end in timing.analyze(design).endpoints}
            self.assertTrue(set(design.outputs) <= labels, f"seed {seed}")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
