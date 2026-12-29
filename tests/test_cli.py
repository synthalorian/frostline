"""Tests for CLI argument errors, help output, and script entry point."""

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import frostline

ROOT = Path(__file__).resolve().parent.parent


class CliParserErrorTests(unittest.TestCase):
    def test_invalid_arguments_raise_system_exit_2(self):
        cases = [
            (),
            ("plant",),
            ("window",),
            ("window", "--city", "Richmond"),
            ("window", "--crop", "tomato"),
            ("window", "--city"),
            ("window", "--city", "Richmond", "--crop", "tomato", "extra"),
            ("window", "--city", "Richmond", "--crop", "tomato", "--bogus"),
            ("window", "--ci=Richmond", "--crop=tomato"),
            ("window", "--city", "Richmond", "--cr=tomato"),
        ]
        for args in cases:
            with self.subTest(args=args):
                stdout = io.StringIO()
                stderr = io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as ctx:
                        frostline.main(list(args))
                self.assertEqual(ctx.exception.code, 2)
                self.assertEqual(stdout.getvalue(), "")
                self.assertIn("usage:", stderr.getvalue())
                self.assertNotIn("Traceback", stderr.getvalue())

    def test_help_exits_0_and_writes_usage_to_stdout(self):
        for args in (("--help",), ("-h",), ("window", "--help")):
            with self.subTest(args=args):
                stdout = io.StringIO()
                stderr = io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as ctx:
                        frostline.main(list(args))
                self.assertEqual(ctx.exception.code, 0)
                self.assertEqual(stderr.getvalue(), "")
                text = stdout.getvalue()
                self.assertIn("usage: frostline", text)
                if args == ("window", "--help"):
                    self.assertIn("--city", text)
                    self.assertIn("--crop", text)


class ScriptEntryPointTests(unittest.TestCase):
    def run_script(self, *args):
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        with tempfile.TemporaryDirectory() as tmp:
            return subprocess.run(
                [sys.executable, str(ROOT / "frostline.py"), *args],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=30,
            )

    def test_script_from_outside_cwd_prints_expected_window(self):
        result = self.run_script("window", "--city", "anchorage", "--crop", "lettuce")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(
            result.stdout,
            "city: Anchorage\ncrop: lettuce\nsow: 05-04\ntransplant: 05-04\n",
        )

    def test_script_propagates_nonzero_exit_code(self):
        result = self.run_script("window", "--city", "Richmond", "--crop", "nonexistent")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "unknown crop: nonexistent\n")


if __name__ == "__main__":
    unittest.main()
