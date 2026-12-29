"""Tests for main dispatch order, no-frost rules, and argv handling."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import frostline


def call_main(*args):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = frostline.main(list(args))
    return code, stdout.getvalue(), stderr.getvalue()


class MainDispatchTests(unittest.TestCase):
    def test_default_argv_reads_sys_argv(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        argv = ["frostline", "window", "--city", "Richmond", "--crop", "lettuce"]
        with (
            mock.patch.object(sys, "argv", argv),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            code = frostline.main()

        self.assertEqual(code, 0)
        self.assertEqual(
            stdout.getvalue(),
            "city: Richmond\ncrop: lettuce\nsow: 04-01\ntransplant: 04-01\n",
        )
        self.assertEqual(stderr.getvalue(), "")

    def test_unknown_city_reported_before_unknown_crop(self):
        self.assertEqual(
            call_main("window", "--city", "Atlantis", "--crop", "mango"),
            (2, "", "unknown city: Atlantis\n"),
        )

    def test_unknown_names_preserve_input_casing_and_empty_strings(self):
        cases = [
            (("window", "--city", "Richmond", "--crop", "Mango"), (2, "", "unknown crop: Mango\n")),
            (("window", "--city", "", "--crop", "tomato"), (2, "", "unknown city: \n")),
            (("window", "--city", "Richmond", "--crop", ""), (2, "", "unknown crop: \n")),
        ]
        for args, expected in cases:
            with self.subTest(args=args):
                self.assertEqual(call_main(*args), expected)

    def test_no_frost_city_with_unknown_crop_still_exits_2(self):
        self.assertEqual(
            call_main("window", "--city", "Miami", "--crop", "mango"),
            (2, "", "unknown crop: mango\n"),
        )
        self.assertEqual(
            call_main("window", "--city", "Honolulu", "--crop", "unknown"),
            (2, "", "unknown crop: unknown\n"),
        )

    def test_no_frost_message_constant_matches_spec(self):
        self.assertEqual(frostline.NO_FROST, "no frost date on file")

    def test_no_frost_city_does_not_parse_crop_offsets(self):
        with tempfile.TemporaryDirectory() as tmp:
            crops_path = Path(tmp) / "crops.csv"
            crops_path.write_bytes(
                (
                    "crop,sow_days_before_last_frost,transplant_days_after_last_frost\n"
                    "tomato,not-a-number,also-bad\n"
                ).encode("utf-8")
            )
            with mock.patch.object(frostline, "CROPS_PATH", crops_path):
                miami = call_main("window", "--city", "Miami", "--crop", "tomato")
                honolulu = call_main("window", "--city", "honolulu", "--crop", "TOMATO")

        expected = (0, "no frost date on file\n", "")
        self.assertEqual(miami, expected)
        self.assertEqual(honolulu, expected)

    def test_zero_zero_last_spring_without_zero_first_fall_is_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            cities_path = Path(tmp) / "cities.csv"
            cities_path.write_bytes(
                (
                    "city,last_spring,first_fall\n"
                    "Alpha,00-00,10-26\n"
                    "Beta,00-00,11-08\n"
                ).encode("utf-8")
            )
            with mock.patch.object(frostline, "CITIES_PATH", cities_path):
                alpha = call_main("window", "--city", "Alpha", "--crop", "tomato")
                beta = call_main("window", "--city", "Beta", "--crop", "tomato")

        for code, stdout, stderr in (alpha, beta):
            self.assertEqual(code, 2)
            self.assertEqual(stdout, "")
            self.assertTrue(stderr.startswith("invalid frost or crop data:"), stderr)
            self.assertNotIn("Traceback", stderr)


if __name__ == "__main__":
    unittest.main()
