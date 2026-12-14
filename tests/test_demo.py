"""The demo is a test with better formatting: if a claim fails, the suite fails."""

from __future__ import annotations

import unittest

from clockwork import demo


class Claims(unittest.TestCase):
    def setUp(self):
        self.lines, self.ok = demo.run()
        self.text = "\n".join(self.lines)

    def test_every_claim_holds(self):
        self.assertTrue(self.ok, self.text)

    def test_there_are_seven_numbered_claims(self):
        numbered = [line for line in self.lines if line[:2] in {f"{n}." for n in range(1, 8)}]
        self.assertEqual(len(numbered), 7)

    def test_each_claim_ends_in_holds(self):
        self.assertEqual(self.text.count("   holds"), 7)
        self.assertNotIn("FAILS", self.text)

    def test_the_summary_line_agrees(self):
        self.assertIn("all 7 claims hold", self.text)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
