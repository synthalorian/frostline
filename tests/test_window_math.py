"""Unit coverage for window math, date helpers, and no-frost detection."""

import unittest
from datetime import date

import frostline


class WindowLinesTests(unittest.TestCase):
    def test_returns_four_lines_without_trailing_newline(self):
        city = {"city": "Richmond", "last_spring": "04-15", "first_fall": "10-26"}
        crop = {
            "crop": "tomato",
            "sow_days_before_last_frost": "42",
            "transplant_days_after_last_frost": "0",
        }
        lines = frostline.window_lines(city, crop)
        self.assertEqual(
            lines,
            "city: Richmond\ncrop: tomato\nsow: 03-04\ntransplant: 04-15",
        )
        self.assertFalse(lines.endswith("\n"))

    def test_only_uses_last_spring_not_first_fall(self):
        crop = {
            "crop": "beans",
            "sow_days_before_last_frost": "0",
            "transplant_days_after_last_frost": "7",
        }
        expected = "city: Richmond\ncrop: beans\nsow: 04-15\ntransplant: 04-22"
        for fall in ("09-01", "10-26", "12-31"):
            with self.subTest(first_fall=fall):
                city = {"city": "Richmond", "last_spring": "04-15", "first_fall": fall}
                self.assertEqual(frostline.window_lines(city, crop), expected)

    def test_signed_and_whitespace_padded_offsets(self):
        city = {"city": "Richmond", "last_spring": "04-15", "first_fall": "10-26"}
        cases = [
            (" -7 ", " +14 ", "04-22", "04-29"),
            ("+0", "-0", "04-15", "04-15"),
            ("-42", "-14", "05-27", "04-01"),
        ]
        for sow_off, tr_off, exp_sow, exp_tr in cases:
            with self.subTest(sow=sow_off, transplant=tr_off):
                crop = {
                    "crop": "custom",
                    "sow_days_before_last_frost": sow_off,
                    "transplant_days_after_last_frost": tr_off,
                }
                self.assertEqual(
                    frostline.window_lines(city, crop),
                    f"city: Richmond\ncrop: custom\nsow: {exp_sow}\ntransplant: {exp_tr}",
                )

    def test_transplant_exact_date_max_boundary(self):
        city = {"city": "Edge", "last_spring": "01-01", "first_fall": "12-31"}
        base = date(2026, 1, 1)
        max_forward = (date.max - base).days
        crop = {
            "crop": "test",
            "sow_days_before_last_frost": "0",
            "transplant_days_after_last_frost": str(max_forward),
        }
        self.assertEqual(
            frostline.window_lines(city, crop),
            "city: Edge\ncrop: test\nsow: 01-01\ntransplant: 12-31",
        )
        crop["transplant_days_after_last_frost"] = str(max_forward + 1)
        with self.assertRaisesRegex(ValueError, "day offset out of range"):
            frostline.window_lines(city, crop)

    def test_sow_exact_date_min_boundary(self):
        city = {"city": "Edge", "last_spring": "12-31", "first_fall": "12-31"}
        base = date(2026, 12, 31)
        max_back = (base - date.min).days
        crop = {
            "crop": "test",
            "sow_days_before_last_frost": str(max_back),
            "transplant_days_after_last_frost": "0",
        }
        self.assertEqual(
            frostline.window_lines(city, crop),
            "city: Edge\ncrop: test\nsow: 01-01\ntransplant: 12-31",
        )
        crop["sow_days_before_last_frost"] = str(max_back + 1)
        with self.assertRaisesRegex(ValueError, "day offset out of range"):
            frostline.window_lines(city, crop)

    def test_missing_required_keys_raise_key_error(self):
        city = {"city": "Richmond", "last_spring": "04-15", "first_fall": "10-26"}
        crop = {
            "crop": "tomato",
            "sow_days_before_last_frost": "42",
            "transplant_days_after_last_frost": "0",
        }
        for key in ("city", "last_spring"):
            with self.subTest(city_key=key):
                bad_city = {k: v for k, v in city.items() if k != key}
                with self.assertRaises(KeyError):
                    frostline.window_lines(bad_city, crop)
        for key in ("crop", "sow_days_before_last_frost", "transplant_days_after_last_frost"):
            with self.subTest(crop_key=key):
                bad_crop = {k: v for k, v in crop.items() if k != key}
                with self.assertRaises(KeyError):
                    frostline.window_lines(city, bad_crop)


class DateHelperTests(unittest.TestCase):
    def test_month_day_non_string_types_raise_value_error(self):
        for value in (405, 0, True, b"04-15", ["04", "15"]):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    frostline.month_day(value)

    def test_month_day_non_leap_february_end(self):
        self.assertEqual(frostline.month_day("02-28"), date(2026, 2, 28))
        self.assertEqual(frostline.month_day("01-31"), date(2026, 1, 31))

    def test_month_day_round_trip(self):
        for text in ("01-01", "01-31", "02-28", "03-01", "04-30", "06-15", "12-31"):
            with self.subTest(value=text):
                self.assertEqual(frostline.format_month_day(frostline.month_day(text)), text)

    def test_format_month_day_pads_and_omits_year(self):
        cases = [
            (date(2025, 1, 5), "01-05"),
            (date(2027, 2, 9), "02-09"),
            (date(9999, 12, 31), "12-31"),
            (date(1, 1, 1), "01-01"),
        ]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(frostline.format_month_day(value), expected)


class NoFrostTests(unittest.TestCase):
    def test_requires_both_fields_equal_00_00(self):
        cases = [
            ({"last_spring": "00-00", "first_fall": "00-00"}, True),
            ({"last_spring": "00-00", "first_fall": "10-26"}, False),
            ({"last_spring": "04-15", "first_fall": "00-00"}, False),
            ({"last_spring": "04-15", "first_fall": "10-26"}, False),
            ({"last_spring": "0-0", "first_fall": "0-0"}, False),
            ({"last_spring": "", "first_fall": ""}, False),
        ]
        for row, expected in cases:
            with self.subTest(row=row):
                self.assertIs(frostline.no_frost(row), expected)


if __name__ == "__main__":
    unittest.main()
