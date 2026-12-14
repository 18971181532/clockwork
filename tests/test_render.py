"""Layout: widths, padding, tables, and the one place a path becomes prose."""

from __future__ import annotations

import unittest

from clockwork import netlist, render, timing
from tests import support


class Width(unittest.TestCase):
    def test_ascii(self):
        self.assertEqual(render.width("abc"), 3)

    def test_east_asian_characters_are_two_columns(self):
        self.assertEqual(render.width("中文"), 4)

    def test_mixed(self):
        self.assertEqual(render.width("a中"), 3)


class Pad(unittest.TestCase):
    def test_left(self):
        self.assertEqual(render.pad("ab", 5), "ab   ")

    def test_right(self):
        self.assertEqual(render.pad("ab", 5, ">"), "   ab")

    def test_centre(self):
        self.assertEqual(render.pad("ab", 6, "^"), "  ab  ")

    def test_no_padding_when_it_already_fits(self):
        self.assertEqual(render.pad("abcdef", 3), "abcdef")

    def test_wide_text_is_padded_by_display_width(self):
        self.assertEqual(render.width(render.pad("中", 5)), 5)


class Tables(unittest.TestCase):
    def setUp(self):
        self.lines = render.table(["a", "bb"], [["1", "2"], ["333", "4"]], ["<", ">"])

    def test_header_and_rule_are_the_same_width(self):
        self.assertEqual(render.width(self.lines[0]), render.width(self.lines[1]))

    def test_no_line_ends_in_whitespace(self):
        for line in self.lines:
            self.assertEqual(line, line.rstrip())

    def test_the_table_is_exactly_what_was_asked_for(self):
        self.assertEqual(
            render.table(["a", "bb"], [["1", "2"], ["333", "4"]]),
            ["a    bb", "---  --", "1    2", "333  4"],
        )

    def test_right_alignment_puts_the_value_at_the_end_of_its_column(self):
        self.assertEqual(
            render.table(["a", "bb"], [["1", "2"], ["333", "4"]], ["<", ">"]),
            ["a    bb", "---  --", "1     2", "333   4"],
        )


class Path(unittest.TestCase):
    def setUp(self):
        self.design = support.parse(support.SMALL)
        self.analysis = timing.analyze(self.design)
        self.end = next(end for end in self.analysis.endpoints if end.net == "n2")

    def test_describe_path_names_the_launch_and_the_endpoint(self):
        text = render.describe_path(self.design, self.end.path, self.end.label)
        self.assertTrue(text.startswith("a -> u1 -> u2"))
        self.assertTrue(text.endswith("f1.d"))

    def test_describe_a_zero_hop_path(self):
        design = support.parse(
            "design wire\nclock sys period=100\ninput a delay=10\nflop f d=a q=q clock=sys\n"
        )
        analysis = timing.analyze(design)
        end = next(end for end in analysis.endpoints if end.net == "a")
        self.assertIn("a wire, no cells", render.describe_path(design, end.path, end.label))

    def test_path_table_has_a_row_per_hop(self):
        rows = render.path_table(self.design, self.end.path)
        self.assertEqual(len(rows), len(self.end.path.hops) + 3)  # header, rule, launch

    def test_path_table_arrives_at_the_reported_time(self):
        rows = render.path_table(self.design, self.end.path)
        self.assertIn("280 ps", rows[-1])

    def test_hold_path_table_uses_the_fast_corner(self):
        design = support.parse(support.HOLD_BAD)
        analysis = timing.analyze(design)
        end = next(end for end in analysis.endpoints if end.kind == "flop")
        rows = render.path_table(design, end.hold_path, early=True)
        self.assertIn("10 ps", rows[-1])

    def test_slack_bar_shows_violations_with_bangs(self):
        self.assertTrue(render.slack_bar(-50, 100).startswith("!"))

    def test_slack_bar_shows_margin_with_hashes(self):
        self.assertTrue(render.slack_bar(50, 100).startswith("#"))

    def test_slack_bar_of_nothing_is_empty(self):
        self.assertEqual(render.slack_bar(None, 100), "")


class Counts(unittest.TestCase):
    def test_plural_and_singular(self):
        design = support.parse(
            "design d\nclock sys period=100\ninput a\ncell u type=buf in=(a) out=y delay=1\noutput y\n"
        )
        text = render.counts(design)
        self.assertIn("1 clock", text)
        self.assertIn("1 input", text)
        self.assertIn("1 output", text)
        self.assertIn("1 cell", text)

    def test_many(self):
        self.assertIn("4 cells", render.counts(support.parse(support.SMALL)))


class HoldRows(unittest.TestCase):
    def test_crossings_are_left_out_of_the_hold_table(self):
        design = support.parse(support.CROSSING)
        rows = render.hold_rows(timing.analyze(design))
        self.assertEqual([row[0] for row in rows], ["f1.d"])

    def test_a_violation_is_named(self):
        design = support.parse(support.HOLD_BAD)
        rows = render.hold_rows(timing.analyze(design))
        self.assertEqual(rows[0][-1], "violated")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
