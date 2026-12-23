import copy
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from parity import (alias, collect, day, kilometers, load_csv, load_json, normalize_metrics,
                    reconcile, run, timestamp_day)

ROOT = Path(__file__).resolve().parents[1]
JSON = ROOT / "data/partner.json"
CSV = ROOT / "data/export.csv"


class ParityTest(unittest.TestCase):
    def setUp(self):
        self.j, self.c = load_json(JSON), load_csv(CSV)
        self.results, self.issues, self.summary = reconcile(self.j, self.c)

    def test_exact_statuses(self):
        self.assertEqual(len(self.results), 7)
        self.assertEqual({i["status"]:i["key_count"] for i in self.summary},
                         dict(matched=2,mismatched=1,missing_json=1,missing_csv=1,ambiguous=1,invalid=1))
        self.assertEqual(len(self.issues), 4)

    def test_utc_conversion(self):
        self.assertEqual(timestamp_day("2026-01-02T00:30:00+02:00"), "2026-01-01")
        with self.assertRaisesRegex(ValueError, "offset"):
            timestamp_day("2026-01-01T22:00:00")

    def test_distance_unit(self):
        self.assertEqual(kilometers(100, "mi"), Decimal("160.934400"))

    def test_value_rejection(self):
        for value in ("NaN","Inf","-1",True,"abc"):
            with self.assertRaises(ValueError):
                kilometers(value, "km")

    def test_unit_rejected(self):
        with self.assertRaisesRegex(ValueError, "unit"):
            kilometers(10, "m")

    def test_odometer_consistency(self):
        with self.assertRaisesRegex(ValueError, "exceeds"):
            normalize_metrics(20, 40, "km")

    def test_alias_and_day(self):
        with self.assertRaises(ValueError):
            alias("name")
        with self.assertRaises(ValueError):
            day("2026-13-01")

    def test_duplicate_quarantined(self):
        row = next(r for r in self.results if r["vehicle_alias"]=="V-005")
        self.assertEqual(row["status"],"ambiguous")
        self.assertIsNone(row["odometer_delta_km"])

    def test_mismatch_details(self):
        row = next(r for r in self.results if r["vehicle_alias"]=="V-002")
        self.assertEqual(row["reason"],"daily_distance")
        self.assertEqual(row["daily_delta_km"],Decimal("10.000000"))

    def test_invalid_key_not_counted(self):
        self.assertNotIn("V-008", {r["vehicle_alias"] for r in self.results})
        self.assertTrue(any("offset" in i["reason"] for i in self.issues))

    def test_invalid_metric_preserves_key(self):
        row = next(r for r in self.results if r["vehicle_alias"]=="V-006")
        self.assertEqual(row["status"],"invalid")
        self.assertIsNone(row["json_daily_km"])

    def test_tolerance_boundary(self):
        copied = copy.deepcopy(self.c)
        copied[1][1]["daily_distance"]="119.9"
        results,_,_ = reconcile(self.j,copied)
        row = next(r for r in results if r["vehicle_alias"]=="V-002")
        self.assertEqual(row["status"],"matched")
        copied[1][1]["daily_distance"]="119.899"
        results,_,_ = reconcile(self.j,copied)
        row = next(r for r in results if r["vehicle_alias"]=="V-002")
        self.assertEqual(row["status"],"mismatched")

    def test_cli_and_deterministic_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, second = Path(tmp)/"one", Path(tmp)/"two"
            result = subprocess.run([sys.executable,str(ROOT/"parity.py"),"--output",str(out)],
                                    capture_output=True,text=True,check=True)
            self.assertIn("Compared 7 canonical keys",result.stdout)
            run(JSON,CSV,second)
            for name in ("comparison.csv","issues.csv","summary.csv"):
                self.assertEqual((out/name).read_bytes(),(second/name).read_bytes())

    def test_schema_rejected(self):
        bad = copy.deepcopy(self.j)
        bad[0][1]["unexpected"] = True
        _, issues = collect("json", bad)
        self.assertTrue(any("schema" in x["reason"] for x in issues))


if __name__ == "__main__":
    unittest.main()
