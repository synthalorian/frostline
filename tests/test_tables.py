"""Tests for CSV loading and table-driven lookup behavior in main."""

import contextlib
import io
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


class LoadRowsTests(unittest.TestCase):
    def test_casefolds_keys_and_last_duplicate_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cities.csv"
            path.write_bytes(
                (
                    "city,last_spring,first_fall\n"
                    "Straße,04-15,10-26\n"
                    "RICHMOND,04-01,10-01\n"
                    "richmond,04-20,10-21\n"
                ).encode("utf-8")
            )
            rows = frostline.load_rows(path, "city")

        self.assertEqual(sorted(rows), ["richmond", "strasse"])
        self.assertEqual(
            rows["richmond"],
            {"city": "richmond", "last_spring": "04-20", "first_fall": "10-21"},
        )
        self.assertEqual(rows["strasse"]["last_spring"], "04-15")

    def test_preserves_all_fields_quoted_commas_and_crlf(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cities.csv"
            path.write_bytes(
                (
                    'city,last_spring,first_fall\r\n'
                    '"Washington, D.C.",04-03,11-15\r\n'
                ).encode("utf-8")
            )
            rows = frostline.load_rows(path, "city")
            with mock.patch.object(frostline, "CITIES_PATH", path):
                result = call_main("window", "--city", "WASHINGTON, D.C.", "--crop", "beans")

        self.assertEqual(
            rows["washington, d.c."],
            {"city": "Washington, D.C.", "last_spring": "04-03", "first_fall": "11-15"},
        )
        self.assertEqual(
            result,
            (
                0,
                "city: Washington, D.C.\ncrop: beans\nsow: 04-03\ntransplant: 04-10\n",
                "",
            ),
        )

    def test_supports_alternate_key_column(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cities.csv"
            path.write_bytes(
                b"city,last_spring,first_fall\nRichmond,04-15,10-26\n"
            )
            rows = frostline.load_rows(path, "last_spring")

        self.assertEqual(list(rows), ["04-15"])
        self.assertEqual(rows["04-15"]["city"], "Richmond")


class MainTableTests(unittest.TestCase):
    def test_casefold_matching_differs_from_lower(self):
        with tempfile.TemporaryDirectory() as tmp:
            cities_path = Path(tmp) / "cities.csv"
            crops_path = Path(tmp) / "crops.csv"
            cities_path.write_bytes(
                "city,last_spring,first_fall\nStraße,04-15,10-26\n".encode("utf-8")
            )
            crops_path.write_bytes(
                (
                    "crop,sow_days_before_last_frost,transplant_days_after_last_frost\n"
                    "Weißkohl,21,7\n"
                ).encode("utf-8")
            )
            with (
                mock.patch.object(frostline, "CITIES_PATH", cities_path),
                mock.patch.object(frostline, "CROPS_PATH", crops_path),
            ):
                upper = call_main("window", "--city", "STRASSE", "--crop", "WEISSKOHL")
                lower_query = call_main("window", "--city", "straße", "--crop", "weißkohl")

        expected = (0, "city: Straße\ncrop: Weißkohl\nsow: 03-25\ntransplant: 04-22\n", "")
        self.assertEqual(upper, expected)
        self.assertEqual(lower_query, expected)

    def test_missing_non_key_city_column_exits_2_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cities.csv"
            path.write_bytes(b"city,first_fall\nRichmond,10-26\n")
            with mock.patch.object(frostline, "CITIES_PATH", path):
                result = call_main("window", "--city", "Richmond", "--crop", "tomato")

        code, stdout, stderr = result
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertTrue(stderr.startswith("invalid frost or crop data:"), stderr)
        self.assertNotIn("Traceback", stderr)

    def test_missing_offset_columns_exit_2_cleanly(self):
        for header in (
            "crop,sow_days_before_last_frost",
            "crop,transplant_days_after_last_frost",
        ):
            with self.subTest(header=header), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "crops.csv"
                path.write_bytes(f"{header}\ntomato,42\n".encode("utf-8"))
                with mock.patch.object(frostline, "CROPS_PATH", path):
                    result = call_main("window", "--city", "Richmond", "--crop", "tomato")

            code, stdout, stderr = result
            self.assertEqual(code, 2)
            self.assertEqual(stdout, "")
            self.assertTrue(stderr.startswith("invalid frost or crop data:"), stderr)
            self.assertNotIn("Traceback", stderr)

    def test_missing_key_column_exits_2_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            cities_path = Path(tmp) / "cities.csv"
            cities_path.write_bytes(
                b"name,last_spring,first_fall\nRichmond,04-15,10-26\n"
            )
            with mock.patch.object(frostline, "CITIES_PATH", cities_path):
                missing_city_key = call_main(
                    "window", "--city", "Richmond", "--crop", "tomato"
                )

            cities_path.write_bytes(
                b"city,last_spring,first_fall\nRichmond,04-15,10-26\n"
            )
            crops_path = Path(tmp) / "crops.csv"
            crops_path.write_bytes(
                b"name,sow_days_before_last_frost,transplant_days_after_last_frost\n"
                b"tomato,42,0\n"
            )
            with (
                mock.patch.object(frostline, "CITIES_PATH", cities_path),
                mock.patch.object(frostline, "CROPS_PATH", crops_path),
            ):
                missing_crop_key = call_main(
                    "window", "--city", "Richmond", "--crop", "tomato"
                )

        for code, stdout, stderr in (missing_city_key, missing_crop_key):
            self.assertEqual(code, 2)
            self.assertEqual(stdout, "")
            self.assertTrue(stderr.startswith("invalid frost or crop data:"), stderr)
            self.assertNotIn("Traceback", stderr)

    def test_short_rows_missing_key_value_exit_2_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            cities_path = Path(tmp) / "cities.csv"
            cities_path.write_bytes(b"last_spring,city\n04-15\n")
            with mock.patch.object(frostline, "CITIES_PATH", cities_path):
                short_city_key = call_main(
                    "window", "--city", "Richmond", "--crop", "tomato"
                )

            cities_path.write_bytes(
                b"city,last_spring,first_fall\nRichmond,04-15,10-26\n"
            )
            crops_path = Path(tmp) / "crops.csv"
            crops_path.write_bytes(
                b"sow_days_before_last_frost,crop\n42\n"
            )
            with (
                mock.patch.object(frostline, "CITIES_PATH", cities_path),
                mock.patch.object(frostline, "CROPS_PATH", crops_path),
            ):
                short_crop_key = call_main(
                    "window", "--city", "Richmond", "--crop", "tomato"
                )

        for code, stdout, stderr in (short_city_key, short_crop_key):
            self.assertEqual(code, 2)
            self.assertEqual(stdout, "")
            self.assertTrue(stderr.startswith("invalid frost or crop data:"), stderr)
            self.assertNotIn("Traceback", stderr)

    def test_short_rows_with_missing_values_exit_2_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            cities_path = Path(tmp) / "cities.csv"
            cities_path.write_bytes(
                b"city,last_spring,first_fall\nRichmond\n"
            )
            with mock.patch.object(frostline, "CITIES_PATH", cities_path):
                short_city = call_main("window", "--city", "Richmond", "--crop", "tomato")

            crops_path = Path(tmp) / "crops.csv"
            crops_path.write_bytes(
                b"crop,sow_days_before_last_frost,transplant_days_after_last_frost\ntomato\n"
            )
            with mock.patch.object(frostline, "CROPS_PATH", crops_path):
                short_crop = call_main("window", "--city", "Richmond", "--crop", "tomato")

        for code, stdout, stderr in (short_city, short_crop):
            self.assertEqual(code, 2)
            self.assertEqual(stdout, "")
            self.assertTrue(stderr.startswith("invalid frost or crop data:"), stderr)
            self.assertNotIn("Traceback", stderr)


if __name__ == "__main__":
    unittest.main()
