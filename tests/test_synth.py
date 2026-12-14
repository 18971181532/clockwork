"""The generator is seeded, which is the whole point: a seed is a reproducible file."""

from __future__ import annotations

import unittest

from clockwork import netlist, synth, timing
from clockwork.errors import DesignError


class Determinism(unittest.TestCase):
    def test_the_same_seed_writes_the_same_file(self):
        self.assertEqual(synth.random_netlist(9), synth.random_netlist(9))

    def test_a_different_seed_writes_a_different_file(self):
        self.assertNotEqual(synth.random_netlist(9), synth.random_netlist(10))

    def test_the_period_is_the_one_asked_for(self):
        design = netlist.parse(synth.random_netlist(3, period=1234))
        self.assertEqual(design.clocks["sys"].period, 1234)


class Shape(unittest.TestCase):
    def setUp(self):
        self.text = synth.random_netlist(4, levels=3, width=2)
        self.design = netlist.parse(self.text)

    def test_a_cell_per_column_plus_the_output_gate(self):
        self.assertEqual(len(self.design.cells), 3 * 2 + 1)

    def test_a_flop_per_level(self):
        self.assertEqual(len(self.design.flops), 3)

    def test_two_inputs_and_one_output(self):
        self.assertEqual(sorted(self.design.inputs), ["i0", "i1"])
        self.assertEqual(list(self.design.outputs), ["y"])

    def test_every_flop_is_on_the_primary_clock(self):
        for flop in self.design.flops.values():
            self.assertEqual(flop.clock, "sys")

    def test_it_has_a_worst_path(self):
        analysis = timing.analyze(self.design)
        worst = analysis.worst()
        self.assertIsNotNone(worst)
        self.assertGreater(worst.arrival, 0)


class Variants(unittest.TestCase):
    def test_a_second_clock_makes_a_crossing(self):
        design = netlist.parse(synth.random_netlist(11, levels=3, crossing=True))
        self.assertEqual(len(design.clocks), 2)
        self.assertTrue(timing.analyze(design).crossings())

    def test_a_loop_makes_the_file_unreadable_on_purpose(self):
        with self.assertRaises(DesignError) as caught:
            netlist.parse(synth.random_netlist(7, levels=2, loop=True))
        self.assertIn("combinational loop", str(caught.exception))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
