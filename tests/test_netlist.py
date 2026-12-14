"""Reading a design, and every reason a file is not one."""

from __future__ import annotations

import unittest

from clockwork import netlist
from clockwork.errors import DesignError
from tests import support


class Parse(unittest.TestCase):
    def test_counts_and_names(self):
        design = support.parse(support.SMALL)
        self.assertEqual(design.name, "small")
        self.assertEqual(design.summary()["cells"], 4)
        self.assertEqual(design.summary()["flops"], 2)
        self.assertEqual(design.summary()["inputs"], 2)
        self.assertEqual(design.summary()["outputs"], 1)

    def test_delays_are_integers(self):
        design = support.parse(support.SMALL)
        self.assertEqual(design.cells["u1"].delay, 120)
        self.assertEqual(design.flops["f1"].setup, 90)

    def test_mindelay_defaults_to_delay(self):
        design = support.parse(support.SMALL)
        self.assertEqual(design.cells["u1"].mindelay, 120)

    def test_input_delay_defaults_to_zero(self):
        design = netlist.parse("design d\nclock c period=10\ninput a\ncell u type=buf in=(a) out=y delay=1\noutput y")
        self.assertEqual(design.inputs["a"].delay, 0)

    def test_uncertainty_is_read(self):
        design = support.parse(support.SMALL.replace("clock sys", "design small uncertainty=50\nclock sys"))
        self.assertEqual(design.uncertainty, 50)

    def test_comments_and_blank_lines_are_ignored(self):
        design = netlist.parse("# hello\n\ndesign d\nclock c period=10\n")
        self.assertEqual(design.name, "d")

    def test_spaces_after_commas_are_tolerated(self):
        design = netlist.parse(
            "design d\nclock c period=10\ninput a\ninput b\n"
            "cell u type=and in=(a, b) out=y delay=5\noutput y"
        )
        self.assertEqual(design.cells["u"].inputs, ("a", "b"))

    def test_generic_cell_takes_any_arity(self):
        design = netlist.parse(
            "design d\nclock c period=10\ninput a\ninput b\ninput e\n"
            "cell u type=generic in=(a,b,e) out=y delay=5\noutput y"
        )
        self.assertEqual(len(design.cells["u"].inputs), 3)

    def test_single_input_cell_with_one_net(self):
        design = netlist.parse("design d\nclock c period=10\ninput a\ncell u type=not in=(a) out=y delay=5\noutput y")
        self.assertEqual(design.cells["u"].inputs, ("a",))

    def test_drivers_and_sinks(self):
        design = support.parse(support.SMALL)
        self.assertEqual(design.drivers["n2"], ("cell", "u2"))
        self.assertEqual(design.sinks["n2"], (("flop", "f1"),))

    def test_loads_remember_the_pin(self):
        design = support.parse(support.SMALL)
        self.assertEqual(design.loads["b"], (("u1", 1), ("u3", 1)))

    def test_primary_clock_is_the_first_declared(self):
        design = support.parse(support.CROSSING)
        self.assertEqual(design.primary_clock.name, "fast")

    def test_output_clock_defaults_to_primary(self):
        design = support.parse(support.SMALL)
        self.assertEqual(design.clock_for(design.outputs["z"]).name, "sys")


class Refusals(unittest.TestCase):
    def refuse(self, text: str, fragment: str) -> str:
        with self.assertRaises(DesignError) as caught:
            netlist.parse(text)
        message = str(caught.exception)
        self.assertIn(fragment, message)
        return message

    def test_no_clock(self):
        self.refuse("design d\ninput a\ncell u type=buf in=(a) out=y delay=1\noutput y", "declares no clock")

    def test_unknown_statement(self):
        self.refuse("design d\nclock c period=10\nwire w\n", "'wire' is not a statement")

    def test_statement_without_a_name(self):
        self.refuse("design d\nclock\n", "'clock' needs a name")

    def test_option_that_is_not_key_value(self):
        self.refuse("design d\nclock c 10\n", "should be key=value")

    def test_unknown_option(self):
        self.refuse("design d\nclock c period=10 lag=4\n", "has no option 'lag'")

    def test_missing_option(self):
        self.refuse("design d\ncell u type=buf in=(a) delay=1\n", "needs out=...")

    def test_option_given_twice(self):
        self.refuse("design d\nclock c period=10 period=20\n", "gives 'period' twice")

    def test_empty_option_value(self):
        self.refuse("design d\nclock c period=\n", "empty key or value")

    def test_duplicate_clock(self):
        self.refuse("design d\nclock c period=10\nclock c period=20\n", "declared twice")

    def test_duplicate_input(self):
        self.refuse("design d\nclock c period=10\ninput a\ninput a\n", "declared twice")

    def test_duplicate_cell(self):
        self.refuse(
            "design d\nclock c period=10\ninput a\ncell u type=buf in=(a) out=y delay=1\n"
            "cell u type=buf in=(a) out=z delay=1\n",
            "declared twice",
        )

    def test_one_name_used_twice_across_kinds(self):
        self.refuse(
            "design d\nclock c period=10\ninput a\ncell a type=buf in=(a) out=y delay=1\n",
            "two things are called 'a'",
        )

    def test_unknown_cell_type(self):
        self.refuse(
            "design d\nclock c period=10\ninput a\ncell u type=magic in=(a) out=y delay=1\n",
            "does not know",
        )

    def test_wrong_arity(self):
        self.refuse(
            "design d\nclock c period=10\ninput a\ninput b\ninput e\n"
            "cell u type=and in=(a,b,e) out=y delay=1\n",
            "takes 2 inputs",
        )

    def test_cell_with_no_inputs(self):
        self.refuse(
            "design d\nclock c period=10\ncell u type=generic in=() out=y delay=1\n", "no inputs"
        )

    def test_mindelay_above_delay(self):
        self.refuse(
            "design d\nclock c period=10\ninput a\n"
            "cell u type=buf in=(a) out=y delay=10 mindelay=20\n",
            "cannot be slower than the slowest",
        )

    def test_undriven_net(self):
        self.refuse(
            "design d\nclock c period=10\ncell u type=buf in=(ghost) out=y delay=1\n"
            "output y\n",
            "has no driver",
        )

    def test_two_drivers(self):
        self.refuse(
            "design d\nclock c period=10\ninput a\n"
            "cell u type=buf in=(a) out=a delay=1\n",
            "driven twice",
        )

    def test_port_at_both_ends(self):
        self.refuse(
            "design d\nclock c period=10\ninput y\noutput y\n", "two things are called 'y'"
        )

    def test_unknown_flop_clock(self):
        self.refuse(
            "design d\nclock c period=10\ninput a\ncell u type=buf in=(a) out=y delay=1\n"
            "flop f d=y q=q clock=nope\n",
            "is not a clock",
        )

    def test_unknown_output_clock(self):
        self.refuse(
            "design d\nclock c period=10\ninput a\ncell u type=buf in=(a) out=y delay=1\n"
            "output y clock=nope\n",
            "measured against clock 'nope'",
        )

    def test_negative_flop_numbers(self):
        self.refuse(
            "design d\nclock c period=10\ninput a\ncell u type=buf in=(a) out=y delay=1\n"
            "flop f d=y q=q clock=c setup=-5\n",
            "negative setup",
        )

    def test_zero_period(self):
        self.refuse("design d\nclock c period=0\n", "period of 0 ps")

    def test_input_with_a_clock(self):
        self.refuse("design d\nclock c period=10\ninput a clock=c\n", "belongs on outputs")

    def test_unbalanced_parentheses(self):
        self.refuse(
            "design d\nclock c period=10\ninput a\n"
            "cell u type=buf in=(a out=y delay=1\n",
            "unbalanced parentheses",
        )

    def test_empty_net_name(self):
        self.refuse(
            "design d\nclock c period=10\ninput a\n"
            "cell u type=generic in=(a,) out=y delay=1\n",
            "empty net name",
        )

    def test_negative_delay(self):
        self.refuse(
            "design d\nclock c period=10\ninput a\n"
            "cell u type=buf in=(a) out=y delay=-1\n",
            "negative delay",
        )

    def test_bad_time(self):
        self.refuse("design d\nclock c period=soon\n", "is not a time")

    def test_line_numbers_are_in_the_message(self):
        message = self.refuse("design d\nclock c period=10\nwire w\n", "not a statement")
        self.assertTrue(message.startswith("line 3:"), message)

    def test_loop_is_named(self):
        message = self.refuse(support.LOOP, "combinational loop")
        self.assertIn("n1 -> x -> n2 -> fb -> n1", message)

    def test_self_loop_is_named(self):
        self.refuse(
            "design d\nclock c period=10\ncell u type=buf in=(u_out) out=u_out delay=1\n",
            "combinational loop: u -> u_out -> u",
        )


class Load(unittest.TestCase):
    def test_load_reads_a_file(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "d.cw"
            path.write_text(support.TINY, encoding="utf-8")
            design = netlist.load(path)
            self.assertEqual(design.name, "tiny")
            self.assertEqual(design.cells["u1"].delay, 40)

    def test_a_file_without_a_design_statement_takes_its_stem(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "nameless.cw"
            path.write_text("clock sys period=100\ninput a\n", encoding="utf-8")
            self.assertEqual(netlist.load(path).name, "nameless")

    def test_missing_file_names_the_path(self):
        with self.assertRaises(DesignError) as caught:
            netlist.load("does-not-exist.cw")
        self.assertIn("does-not-exist.cw", str(caught.exception))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
