"""The command line: seven verbs, four exit codes, and a Windows console."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from clockwork import cli, netlist
from tests import support


def run(args: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(args)
    return code, out.getvalue(), err.getvalue()


class Fixtures(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)

    def write(self, name: str, text: str) -> str:
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def small(self) -> str:
        return self.write("small.cw", support.SMALL)

    def hold_bad(self) -> str:
        return self.write("hold.cw", support.HOLD_BAD)


class Version(Fixtures):
    def test_version_verb(self):
        code, out, _ = run(["version"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("clockwork 1.0.0"))

    def test_version_flag(self):
        with self.assertRaises(SystemExit) as caught:
            run(["--version"])
        self.assertEqual(caught.exception.code, 0)

    def test_no_verb_prints_help_and_exits_three(self):
        code, out, _ = run([])
        self.assertEqual(code, 3)
        self.assertIn("usage", out.lower())


class Analyze(Fixtures):
    def test_a_passing_design_exits_zero(self):
        code, out, _ = run(["analyze", self.small()])
        self.assertEqual(code, 0)
        self.assertIn("worst setup path", out)

    def test_a_hold_violation_exits_one(self):
        code, out, _ = run(["analyze", self.hold_bad()])
        self.assertEqual(code, 1)
        self.assertIn("failing:", out)

    def test_a_loop_is_an_input_error(self):
        path = self.write("loop.cw", support.LOOP)
        code, _, err = run(["analyze", path])
        self.assertEqual(code, 3)
        self.assertIn("combinational loop", err)

    def test_a_missing_file_is_an_input_error(self):
        code, _, err = run(["analyze", str(self.root / "nope.cw")])
        self.assertEqual(code, 3)
        self.assertIn("nope.cw", err)

    def test_json_mode_prints_numbers(self):
        code, out, _ = run(["analyze", self.small(), "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["design"]["name"], "small")
        self.assertEqual(payload["worst"]["endpoint"], "f1.d")
        self.assertEqual(payload["worst"]["slack"], 530)
        self.assertEqual(payload["violations"], [])

    def test_json_has_an_endpoint_per_sink(self):
        _, out, _ = run(["analyze", self.small(), "--json"])
        payload = json.loads(out)
        self.assertEqual([end["label"] for end in payload["endpoints"]], ["f1.d", "f2.d", "z"])


class Check(Fixtures):
    def test_a_correct_analysis_passes(self):
        code, out, _ = run(["check", self.small()])
        self.assertEqual(code, 0)
        self.assertIn("ok", out)

    def test_the_limit_is_reported_as_a_tool_failure(self):
        code, _, err = run(["check", self.small(), "--max-paths", "1"])
        self.assertEqual(code, 2)
        self.assertIn("more than 1", err)

    def test_json(self):
        code, out, _ = run(["check", self.small(), "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["paths"], 5)


class Fmax(Fixtures):
    def test_closure_is_printed(self):
        code, out, _ = run(["fmax", self.small()])
        self.assertEqual(code, 0)
        self.assertIn("370 ps", out)

    def test_closure_of_a_failing_design_still_exits_one(self):
        code, out, _ = run(["fmax", self.hold_bad()])
        self.assertEqual(code, 1)
        self.assertIn("hold fails", out)

    def test_json(self):
        _, out, _ = run(["fmax", self.small(), "--json"])
        payload = json.loads(out)
        self.assertEqual(payload["period"], 370)
        self.assertTrue(payload["confirmed"])


class Paths(Fixtures):
    def test_top_paths(self):
        code, out, _ = run(["paths", self.small(), "--top", "2"])
        self.assertEqual(code, 0)
        self.assertIn("f1.d", out)
        self.assertIn("out of 5 enumerated", out)


class Gen(Fixtures):
    def test_generated_text_can_be_read_back(self):
        code, out, _ = run(["gen", "--seed", "5"])
        self.assertEqual(code, 0)
        design = netlist.parse(out)
        self.assertEqual(design.name, "synth-s5-l4-w3")

    def test_generated_text_goes_to_a_file(self):
        target = self.root / "gen.cw"
        code, out, _ = run(["gen", "--seed", "5", "--out", str(target)])
        self.assertEqual(code, 0)
        self.assertTrue(target.exists())
        self.assertIn("wrote", out)
        netlist.load(target)

    def test_a_loop_can_be_asked_for_and_is_then_refused(self):
        code, _, err = run(["gen", "--seed", "5", "--loop"])
        self.assertEqual(code, 3)
        self.assertIn("combinational loop", err)


class Demo(Fixtures):
    def test_demo_passes(self):
        code, out, _ = run(["demo"])
        self.assertEqual(code, 0)
        self.assertIn("all 7 claims hold", out)


class Console(Fixtures):
    def test_a_cp1252_console_does_not_crash_on_a_non_ascii_design(self):
        path = self.write(
            "cjk.cw",
            "design 计数器\nclock sys period=100\ninput a\n"
            "cell u type=buf in=(a) out=y delay=10\noutput y\n",
        )
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="cp1252")
        original = sys.stdout
        sys.stdout = stream
        try:
            code = cli.main(["analyze", path])
            stream.flush()
        finally:
            sys.stdout = original
        self.assertEqual(code, 0)
        self.assertIn("计数器", raw.getvalue().decode("utf-8"))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
