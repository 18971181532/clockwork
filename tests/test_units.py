"""Times are integers in picoseconds, and writing them is a formatting decision."""

from __future__ import annotations

import unittest

from clockwork import units
from clockwork.errors import DesignError


class ParsePs(unittest.TestCase):
    def test_bare_number_is_picoseconds(self):
        self.assertEqual(units.parse_ps("120"), 120)

    def test_suffix_ps(self):
        self.assertEqual(units.parse_ps("120ps"), 120)

    def test_suffix_ns_is_exact(self):
        self.assertEqual(units.parse_ps("1.5ns"), 1500)

    def test_suffix_us(self):
        self.assertEqual(units.parse_ps("2us"), 2_000_000)

    def test_suffix_ms(self):
        self.assertEqual(units.parse_ps("1ms"), 1_000_000_000)

    def test_integer_value_with_unit(self):
        self.assertEqual(units.parse_ps("3ns"), 3000)

    def test_negative_is_parsed_and_left_to_the_caller(self):
        self.assertEqual(units.parse_ps("-40"), -40)

    def test_fraction_of_a_picosecond_is_refused(self):
        with self.assertRaises(DesignError) as caught:
            units.parse_ps("0.5")
        self.assertIn("not a whole picosecond", str(caught.exception))

    def test_words_are_refused(self):
        with self.assertRaises(DesignError) as caught:
            units.parse_ps("fast")
        self.assertIn("is not a time", str(caught.exception))

    def test_where_is_included(self):
        with self.assertRaises(DesignError) as caught:
            units.parse_ps("soon", "line 4: delay")
        self.assertTrue(str(caught.exception).startswith("line 4: delay:"))

    def test_zero_is_a_time(self):
        self.assertEqual(units.parse_ps("0"), 0)


class FormatPs(unittest.TestCase):
    def test_plain_picoseconds(self):
        self.assertEqual(units.format_ps(1055), "1,055 ps")

    def test_whole_nanoseconds(self):
        self.assertEqual(units.format_ps(1000), "1 ns")

    def test_two_nanoseconds(self):
        self.assertEqual(units.format_ps(2000), "2 ns")

    def test_picoseconds_are_not_converted_to_fractions(self):
        self.assertEqual(units.format_ps(1500), "1,500 ps")

    def test_whole_microseconds(self):
        self.assertEqual(units.format_ps(2_000_000), "2 us")

    def test_zero(self):
        self.assertEqual(units.format_ps(0), "0 ps")

    def test_negative(self):
        self.assertEqual(units.format_ps(-30), "-30 ps")


class FormatDelta(unittest.TestCase):
    def test_positive_shows_a_plus(self):
        self.assertEqual(units.format_delta(145), "+145 ps")

    def test_negative_shows_a_minus(self):
        self.assertEqual(units.format_delta(-30), "-30 ps")

    def test_zero_is_neither(self):
        self.assertEqual(units.format_delta(0), "0 ps")


class FormatHz(unittest.TestCase):
    def test_one_nanosecond_is_one_gigahertz(self):
        self.assertEqual(units.format_hz(1000), "1.00 GHz")

    def test_picoseconds_below_a_nanosecond_are_megahertz(self):
        self.assertEqual(units.format_hz(1055), "947.9 MHz")

    def test_a_zero_period_has_no_frequency(self):
        self.assertEqual(units.format_hz(0), "—")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
