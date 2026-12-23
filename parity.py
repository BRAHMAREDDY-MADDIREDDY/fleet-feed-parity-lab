"""Reconcile synthetic daily fleet aggregate JSON/CSV partner feeds."""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

MILE_KM = Decimal("1.609344")
TOLERANCE_KM = Decimal("0.10")
CSV_FIELDS = ("vehicle_alias", "day_utc", "odometer", "daily_distance", "unit")
JSON_FIELDS = {"vehicle_alias", "snapshot_timestamp", "metrics"}
METRIC_FIELDS = {"odometer", "daily_distance", "unit"}
RESULT_FIELDS = ("vehicle_alias", "day_utc", "json_odometer_km", "csv_odometer_km",
                 "json_daily_km", "csv_daily_km", "odometer_delta_km", "daily_delta_km",
                 "status", "reason")
ISSUE_FIELDS = ("feed", "record_number", "vehicle_alias", "day_utc", "reason")
SUMMARY_FIELDS = ("status", "key_count")
STATUSES = ("matched", "mismatched", "missing_json", "missing_csv", "ambiguous", "invalid")


def alias(value):
    if not isinstance(value, str) or not re.fullmatch(r"V-[0-9]{3}", value):
        raise ValueError("invalid fictional vehicle alias")
    return value


def day(value):
    if not isinstance(value, str):
        raise ValueError("invalid day")
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError
        return value
    except ValueError as exc:
        raise ValueError("day must use YYYY-MM-DD") from exc


def timestamp_day(value):
    if not isinstance(value, str):
        raise ValueError("invalid snapshot timestamp")
    try:
        if "T" not in value:
            raise ValueError
        ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            raise ValueError
        return ts.astimezone(timezone.utc).date().isoformat()
    except (ValueError, OverflowError) as exc:
        raise ValueError("snapshot timestamp requires ISO 8601 date, time and offset") from exc


def kilometers(value, unit):
    if not isinstance(unit, str) or unit not in {"km", "mi"}:
        raise ValueError("unit must be km or mi")
    if type(value) not in (str, int, float, Decimal):
        raise ValueError("metric must be numeric")
    try:
        result = Decimal(str(value))
        if not result.is_finite() or result < 0:
            raise ValueError("metric must be finite and nonnegative")
        return (result * MILE_KM if unit == "mi" else result).quantize(Decimal(".000001"))
    except InvalidOperation as exc:
        raise ValueError("invalid numeric metric") from exc


def normalize_metrics(odometer, daily_distance, unit):
    o = kilometers(odometer, unit)
    d = kilometers(daily_distance, unit)
    if d > o:
        raise ValueError("daily distance exceeds cumulative odometer")
    return o, d


def load_json(path):
    parsed = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    if not isinstance(parsed, dict) or set(parsed) != {"observations"} or not isinstance(parsed["observations"], list):
        raise ValueError("JSON root must be an observations list")
    return list(enumerate(parsed["observations"], 1))


def load_csv(path):
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != CSV_FIELDS:
            raise ValueError("unexpected CSV header")
        return list(enumerate(reader, 2))


def parse_record(feed, record):
    """Return canonical key and numeric metrics. Invalid metrics can retain a valid key."""
    if not isinstance(record, dict):
        raise ValueError("record must be an object")
    vehicle = alias(record.get("vehicle_alias"))
    period = timestamp_day(record.get("snapshot_timestamp")) if feed == "json" else day(record.get("day_utc"))
    return vehicle, period


def collect(feed, raw):
    groups = defaultdict(list)
    issues = []
    for row_number, record in raw:
        key = None
        try:
            key = parse_record(feed, record)
            if feed == "json":
                if set(record) != JSON_FIELDS or not isinstance(record.get("metrics"), dict) or set(record["metrics"]) != METRIC_FIELDS:
                    raise ValueError("JSON record or metrics schema mismatch")
                fields = record["metrics"]
            else:
                if set(record) != set(CSV_FIELDS):
                    raise ValueError("CSV record schema mismatch")
                fields = record
            value = normalize_metrics(fields["odometer"], fields["daily_distance"], fields["unit"])
            groups[key].append((row_number, value))
        except (ValueError, KeyError) as exc:
            if key:
                groups[key].append((row_number, None))
            vehicle, period = key or ("", "")
            issues.append(dict(feed=feed, record_number=row_number, vehicle_alias=vehicle,
                               day_utc=period, reason=str(exc)))
    for key, entries in groups.items():
        if len(entries) > 1:
            for number, _ in entries:
                issues.append(dict(feed=feed, record_number=number, vehicle_alias=key[0],
                                   day_utc=key[1], reason="duplicate canonical vehicle/day key"))
    return groups, issues


def reconcile(json_rows, csv_rows):
    a, ai = collect("json", json_rows)
    b, bi = collect("csv", csv_rows)
    output = []
    for vehicle, period in sorted(set(a) | set(b)):
        key = vehicle, period
        left, right = a.get(key, []), b.get(key, [])
        lv = left[0][1] if len(left) == 1 else None
        rv = right[0][1] if len(right) == 1 else None
        od = dd = None
        if len(left) > 1 or len(right) > 1:
            status, reason = "ambiguous", "duplicate key, not compared"
        elif (left and lv is None) or (right and rv is None):
            status, reason = "invalid", "invalid metrics, not compared"
        elif not left:
            status, reason = "missing_json", "key absent from JSON"
        elif not right:
            status, reason = "missing_csv", "key absent from CSV"
        else:
            od, dd = lv[0] - rv[0], lv[1] - rv[1]
            differences = [name for name, delta in (("odometer", od), ("daily_distance", dd)) if abs(delta) > TOLERANCE_KM]
            status, reason = ("mismatched", ", ".join(differences)) if differences else ("matched", "within tolerance")
        output.append(dict(vehicle_alias=vehicle, day_utc=period, json_odometer_km=lv[0] if lv else None,
                           csv_odometer_km=rv[0] if rv else None, json_daily_km=lv[1] if lv else None,
                           csv_daily_km=rv[1] if rv else None, odometer_delta_km=od, daily_delta_km=dd,
                           status=status, reason=reason))
    issues = sorted(ai + bi, key=lambda x: (x["feed"], x["record_number"], x["reason"]))
    counts = Counter(r["status"] for r in output)
    summary = [{"status": status, "key_count": counts[status]} for status in STATUSES]
    if sum(r["key_count"] for r in summary) != len(output):
        raise ValueError("summary reconciliation failed")
    return output, issues, summary


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(json_path, csv_path, output):
    result, issues, summary = reconcile(load_json(json_path), load_csv(csv_path))
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "comparison.csv", RESULT_FIELDS, result)
    write_csv(output / "issues.csv", ISSUE_FIELDS, issues)
    write_csv(output / "summary.csv", SUMMARY_FIELDS, summary)
    return result, issues, summary


def main():
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, default=root / "data/partner.json")
    parser.add_argument("--csv", type=Path, default=root / "data/export.csv")
    parser.add_argument("--output", type=Path, default=root / "output")
    args = parser.parse_args()
    try:
        result, issues, summary = run(args.json, args.csv, args.output)
        print(f"Compared {len(result)} canonical keys; {sum(r['status']=='matched' for r in result)} matched; {len(issues)} input issues.")
        for row in summary:
            print(f"{row['status']}: {row['key_count']}")
    except (ValueError, OSError) as exc:
        parser.exit(2, f"data error: {exc}\n")


if __name__ == "__main__":
    main()
