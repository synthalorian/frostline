"""Planting-window contract from SPEC.md."""

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import frostline

ROOT = Path(__file__).resolve().parent.parent

CITIES = """\
city,last_spring,first_fall
Richmond,04-15,10-26
Minneapolis,05-15,09-30
Atlanta,03-24,11-08
Portland,04-03,11-15
Phoenix,01-15,12-15
Denver,05-05,10-07
Chicago,04-20,10-21
Miami,00-00,00-00
Seattle,03-24,11-11
Austin,03-01,11-28
Boston,04-08,11-07
Nashville,04-06,10-31
Dallas,03-18,11-20
Detroit,04-26,10-20
Kansas City,04-15,10-20
San Francisco,01-15,12-15
Albuquerque,04-16,10-28
Fargo,05-15,09-24
Honolulu,00-00,00-00
Anchorage,05-18,09-15
"""

CROPS = """\
crop,sow_days_before_last_frost,transplant_days_after_last_frost
tomato,42,0
lettuce,14,-14
beans,0,7
basil,28,7
"""


def run(*args, cwd=ROOT):
    return subprocess.run(
        [sys.executable, "-m", "frostline", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


class DataTests(unittest.TestCase):
    def test_cities_csv_matches_spec(self):
        self.assertEqual((ROOT / "data" / "cities.csv").read_text(encoding="utf-8"), CITIES)

    def test_crops_csv_matches_spec(self):
        self.assertEqual((ROOT / "data" / "crops.csv").read_text(encoding="utf-8"), CROPS)


class WindowTests(unittest.TestCase):
    def test_richmond_tomato(self):
        result = run("window", "--city", "Richmond", "--crop", "tomato")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        self.assertEqual(
            result.stdout,
            "city: Richmond\ncrop: tomato\nsow: 03-04\ntransplant: 04-15\n",
        )

    def test_richmond_lettuce_transplant(self):
        result = run("window", "--city", "Richmond", "--crop", "lettuce")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            result.stdout,
            "city: Richmond\ncrop: lettuce\nsow: 04-01\ntransplant: 04-01\n",
        )

    def test_miami_no_frost(self):
        result = run("window", "--city", "Miami", "--crop", "tomato")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "no frost date on file\n")
        self.assertEqual(result.stderr, "")

    def test_unknown_city_exits_2(self):
        result = run("window", "--city", "Atlantis", "--crop", "tomato")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("unknown city", result.stderr)
        self.assertIn("Atlantis", result.stderr)

    def test_unknown_crop_exits_2(self):
        result = run("window", "--city", "Richmond", "--crop", "mango")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("unknown crop", result.stderr)

    def test_case_insensitive_match(self):
        result = run("window", "--city", "richmond", "--crop", "TOMATO")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            result.stdout,
            "city: Richmond\ncrop: tomato\nsow: 03-04\ntransplant: 04-15\n",
        )

    def test_negative_transplant_and_year_wrap(self):
        result = run("window", "--city", "Phoenix", "--crop", "basil")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            result.stdout,
            "city: Phoenix\ncrop: basil\nsow: 12-18\ntransplant: 01-22\n",
        )

    def test_honolulu_no_frost(self):
        result = run("window", "--city", "Honolulu", "--crop", "beans")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "no frost date on file\n")

    def test_data_path_independent_of_cwd(self):
        result = subprocess.run(
            [sys.executable, "-m", "frostline", "window", "--city", "Denver", "--crop", "beans"],
            cwd=ROOT / "tests",
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "PYTHONPATH": str(ROOT)},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout,
            "city: Denver\ncrop: beans\nsow: 05-05\ntransplant: 05-12\n",
        )


def call_main(*args):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = frostline.main(list(args))
    return code, stdout.getvalue(), stderr.getvalue()


class TableLookupTests(unittest.TestCase):
    def test_load_rows_accepts_utf8_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cities.csv"
            path.write_text(
                "\ufeffcity,last_spring,first_fall\nRichmond,04-15,10-26\n",
                encoding="utf-8",
            )
            rows = frostline.load_rows(path, "city")
            with mock.patch.object(frostline, "CITIES_PATH", path):
                result = call_main("window", "--city", "richmond", "--crop", "tomato")

        self.assertEqual(list(rows), ["richmond"])
        self.assertEqual(rows["richmond"]["last_spring"], "04-15")
        self.assertEqual(
            result,
            (
                0,
                "city: Richmond\ncrop: tomato\nsow: 03-04\ntransplant: 04-15\n",
                "",
            ),
        )

    def test_load_rows_skips_space_after_delimiter(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cities.csv"
            path.write_text(
                'city, last_spring, first_fall\n'
                "Miami, 00-00, 00-00\n"
                'Richmond, "04-15", 10-26\n',
                encoding="utf-8",
            )
            rows = frostline.load_rows(path, "city")
            with mock.patch.object(frostline, "CITIES_PATH", path):
                miami = call_main("window", "--city", "Miami", "--crop", "tomato")
                richmond = call_main("window", "--city", "Richmond", "--crop", "tomato")

        self.assertEqual(rows["richmond"]["last_spring"], "04-15")
        self.assertEqual(rows["richmond"]["first_fall"], "10-26")
        self.assertTrue(frostline.no_frost(rows["miami"]))
        self.assertEqual(miami, (0, frostline.NO_FROST + "\n", ""))
        self.assertEqual(
            richmond,
            (
                0,
                "city: Richmond\ncrop: tomato\nsow: 03-04\ntransplant: 04-15\n",
                "",
            ),
        )


class DateWindowTests(unittest.TestCase):
    def test_month_day_rejects_non_mm_dd_values(self):
        invalid = [
            "4-5",
            "04-5",
            "4-05",
            "004-05",
            "04-005",
            "04-05-2026",
            "0_4-05",
            "04-0_5",
            "０４-０５",
            " 04-05",
            "04-05 ",
            "",
            "--",
            "00-00",
            "13-01",
            "02-29",
            "04-31",
            None,
        ]
        for value in invalid:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    frostline.month_day(value)

    def test_month_day_accepts_valid_reference_dates(self):
        self.assertEqual(frostline.month_day("01-01"), date(2026, 1, 1))
        self.assertEqual(frostline.month_day("04-15"), date(2026, 4, 15))
        self.assertEqual(frostline.month_day("12-31"), date(2026, 12, 31))

    def test_window_lines_rejects_invalid_day_offsets(self):
        city = {"city": "Richmond", "last_spring": "04-15", "first_fall": "10-26"}
        base_crop = {
            "crop": "tomato",
            "sow_days_before_last_frost": "42",
            "transplant_days_after_last_frost": "0",
        }
        for field in ("sow_days_before_last_frost", "transplant_days_after_last_frost"):
            for value in ("1_0", "10.5", "４２", "42abc", "", "+", None):
                with self.subTest(field=field, value=value):
                    crop = {**base_crop, field: value}
                    with self.assertRaises(ValueError):
                        frostline.window_lines(city, crop)

    def test_window_lines_rejects_out_of_range_offsets(self):
        city = {"city": "Phoenix", "last_spring": "01-15", "first_fall": "12-15"}
        for sow, transplant in (("1000000000", "0"), ("0", "10000000")):
            crop = {
                "crop": "tomato",
                "sow_days_before_last_frost": sow,
                "transplant_days_after_last_frost": transplant,
            }
            with self.subTest(sow=sow, transplant=transplant):
                with self.assertRaises(ValueError):
                    frostline.window_lines(city, crop)

    def test_main_reports_invalid_window_data_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad_crops = Path(tmp) / "crops.csv"
            bad_crops.write_text(
                "crop,sow_days_before_last_frost,transplant_days_after_last_frost\n"
                "tomato,not-a-number,0\n",
                encoding="utf-8",
            )
            with mock.patch.object(frostline, "CROPS_PATH", bad_crops):
                bad_offset = call_main("window", "--city", "Richmond", "--crop", "tomato")

            bad_cities = Path(tmp) / "cities.csv"
            bad_cities.write_text(
                "city,last_spring,first_fall\nRichmond,04-31,10-26\n",
                encoding="utf-8",
            )
            with mock.patch.object(frostline, "CITIES_PATH", bad_cities):
                bad_date = call_main("window", "--city", "Richmond", "--crop", "tomato")

        for code, stdout, stderr in (bad_offset, bad_date):
            self.assertEqual(code, 2)
            self.assertEqual(stdout, "")
            self.assertNotEqual(stderr, "")
            self.assertNotIn("Traceback", stderr)


class CliArgumentTests(unittest.TestCase):
    def test_abbreviated_option_names_are_rejected(self):
        cases = [
            ("window", "--ci", "Richmond", "--crop", "tomato"),
            ("window", "--city", "Richmond", "--cr", "tomato"),
        ]
        for args in cases:
            with self.subTest(args=args):
                result = run(*args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("Traceback", result.stderr)

    def test_equals_option_syntax_still_works(self):
        result = run("window", "--city=Richmond", "--crop=tomato")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        self.assertEqual(
            result.stdout,
            "city: Richmond\ncrop: tomato\nsow: 03-04\ntransplant: 04-15\n",
        )


if __name__ == "__main__":
    unittest.main()
