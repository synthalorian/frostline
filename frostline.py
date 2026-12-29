"""Offline planting windows from a bundled frost-date table."""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CITIES_PATH = ROOT / "data" / "cities.csv"
CROPS_PATH = ROOT / "data" / "crops.csv"
REFERENCE_YEAR = 2026
NO_FROST = "no frost date on file"


def load_rows(path: Path, key: str) -> dict[str, dict[str, str]]:
    """Read the CSV at path, returning a dict mapping each casefolded
    value of the column named key to that row's fields."""
    rows: dict[str, dict[str, str]] = {}
    with path.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle, skipinitialspace=True):
            rows[row[key].casefold()] = row
    return rows


def month_day(value: str) -> date:
    """Convert an MM-DD string like '04-15' to a date in the reference year (2026)."""
    if (
        not isinstance(value, str)
        or len(value) != 5
        or value[2] != "-"
        or any(char < "0" or char > "9" for char in (value[0], value[1], value[3], value[4]))
    ):
        raise ValueError(f"invalid MM-DD date: {value!r}")
    return date(REFERENCE_YEAR, int(value[:2]), int(value[3:]))


def format_month_day(value: date) -> str:
    """Format a date as an MM-DD string, like '04-15'."""
    return f"{value.month:02d}-{value.day:02d}"


def _day_offset(value: str) -> int:
    if not isinstance(value, str):
        raise ValueError("day offset must be an integer")
    text = value.strip()
    digits = text[1:] if text[:1] in ("+", "-") else text
    if not digits or any(char < "0" or char > "9" for char in digits):
        raise ValueError(f"invalid day offset: {value!r}")
    return int(text)


def no_frost(city_row: dict[str, str]) -> bool:
    """Return True if the city row has no frost date on file (both fields are '00-00')."""
    return city_row["last_spring"] == "00-00" and city_row["first_fall"] == "00-00"


def window_lines(city_row: dict[str, str], crop_row: dict[str, str]) -> str:
    """Return the four-line planting window for a city row and a crop
    row: city, crop, sow date, and transplant date."""
    last_spring = month_day(city_row["last_spring"])
    sow_days = _day_offset(crop_row["sow_days_before_last_frost"])
    transplant_days = _day_offset(crop_row["transplant_days_after_last_frost"])
    try:
        sow = last_spring - timedelta(days=sow_days)
        transplant = last_spring + timedelta(days=transplant_days)
    except OverflowError as exc:
        raise ValueError("day offset out of range") from exc
    return "\n".join(
        [
            f"city: {city_row['city']}",
            f"crop: {crop_row['crop']}",
            f"sow: {format_month_day(sow)}",
            f"transplant: {format_month_day(transplant)}",
        ]
    )


def build_parser() -> argparse.ArgumentParser:
    """Build and return the argparse parser for the frostline command line."""
    parser = argparse.ArgumentParser(prog="frostline", allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    window = sub.add_parser("window", allow_abbrev=False)
    window.add_argument("--city", required=True)
    window.add_argument("--crop", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse argv, look up the city and crop, and print the planting
    window or the no-frost message; return 0 on success and 2 on unknown
    names or invalid table data."""
    args = build_parser().parse_args(argv)
    try:
        cities = load_rows(CITIES_PATH, "city")
        crops = load_rows(CROPS_PATH, "crop")
        city_row = cities.get(args.city.casefold())
        if city_row is None:
            print(f"unknown city: {args.city}", file=sys.stderr)
            return 2
        crop_row = crops.get(args.crop.casefold())
        if crop_row is None:
            print(f"unknown crop: {args.crop}", file=sys.stderr)
            return 2
        if no_frost(city_row):
            print(NO_FROST)
            return 0
        lines = window_lines(city_row, crop_row)
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError) as exc:
        print(f"invalid frost or crop data: {exc}", file=sys.stderr)
        return 2
    print(lines)
    return 0


if __name__ == "__main__":
    sys.exit(main())
