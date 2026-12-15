"""Checks that run without IRIS: the CSV -> SC_Data map and the weather parser."""
import csv
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
DATA = ROOT / "data" / "crunchco"

from packlist import sco_load  # noqa: E402
from packlist.service import parse_nws  # noqa: E402


@unittest.skipUnless(DATA.exists(), "run scripts/fetch_dataset.sh first")
class MapTest(unittest.TestCase):
    def test_every_csv_header_is_mapped(self):
        for name, (_, cols, _) in sco_load.MAPS.items():
            with open(DATA / f"{name}.csv", newline="", encoding="utf-8-sig") as f:
                heads = next(csv.reader(f))
            # ImageUrl and Type in a few files have no SC_Data column; everything else must be loaded.
            missing = set(heads) - set(cols) - {"ImageUrl", "Type"}
            self.assertFalse(missing, f"{name}.csv headers not loaded: {missing}")

    def test_values_convert(self):
        self.assertEqual(sco_load.convert("2026-12-11", "ts"), "2026-12-11 00:00:00")
        self.assertEqual(sco_load.convert("", "ts"), "")
        self.assertEqual(sco_load.convert("NO", "bit"), 0)
        self.assertEqual(sco_load.convert("12", "num"), 12.0)


class WeatherTest(unittest.TestCase):
    def test_parse_nws_converts_dew_point_to_f(self):
        doc = {"properties": {"periods": [{"startTime": "2026-12-18T19:00:00-05:00", "temperature": 60,
                                            "temperatureUnit": "F", "dewpoint": {"unitCode": "wmoUnit:degC", "value": 10},
                                            "relativeHumidity": {"value": 70}}]}}
        (t, temp, dew, rh), = parse_nws(doc)
        self.assertEqual((t.hour, temp, round(dew), rh), (19, 60.0, 50, 70.0))


if __name__ == "__main__":
    unittest.main()
