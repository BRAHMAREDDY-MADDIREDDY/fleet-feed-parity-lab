# Fleet Feed Parity Lab

[![Python tests](https://github.com/BRAHMAREDDY-MADDIREDDY/fleet-feed-parity-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/BRAHMAREDDY-MADDIREDDY/fleet-feed-parity-lab/actions/workflows/ci.yml)

A small, reproducible **civil logistics data-quality** portfolio prototype that reconciles fictional daily vehicle aggregate feeds from a REST-style JSON response and CSV export. Unlike an asset/billing reconciliation, this project focuses on partner schema normalization, timezone boundaries, units and aggregate reporting.

**Provenance:** This learning prototype was implemented with AI assistance for Brahma Reddy Maddireddy's practice portfolio. All aliases, dates and aggregates are fictional. No actual vehicles, people, GPS coordinates, location histories, tracking, live providers or employer data are used. It is not affiliated with any employer or a production monitoring system.

## Quick start

Python 3.11+, standard library only.

```bash
python parity.py
python parity.py --output sample_output
python -m unittest discover -s tests -v
```

The CLI accepts `--json`, `--csv` and `--output` paths. Structural input/header errors return status 2; record errors produce a separate issue log and prevent unreliable comparisons.

## Data flow

1. Input REST-style fixture (`data/partner.json`) contains an observations array and each observation has a fictional vehicle alias, ISO-8601 offset-aware snapshot timestamp and nested odometer/daily distance metrics. No actual API request is made.
2. CSV export (`data/export.csv`) contains vehicle alias, UTC day, odometer, daily distance and unit. Assumption: each feed intends to provide one daily summary per vehicle alias/UTC day, with consistent reporting windows. UTC conversion only canonicalizes the declared day; it does not prove that snapshots have equivalent cutoffs.
3. Validate alias pattern, timestamp/date, schema, finite nonnegative numeric values, allowed units (km/mi) and daily distance ≤ cumulative odometer. Convert miles to km (1.609344) with Decimal precision six fractional places.
4. Use **directed feed-independent grain vehicle alias + UTC day**. Full outer comparison preserves missing keys. All occurrences of a duplicate key are flagged and quarantined; no arbitrary latest-row selection. An invalid metric with a parseable key is retained as invalid; a bad key is excluded from key denominator and logged separately.
5. Where both records are unique and valid, compare the two km metrics using absolute tolerance inclusive ≤ 0.10 km. Output signed JSON-minus-CSV deltas. Tolerance is an illustrative business choice, not a validated SLA.
6. Generate deterministic CSVs: comparison (one row/canonical key), issues (one logged violation per source record/reason), summary (counts per status).

## Verified result

Default synthetic fixture: 8 JSON records and 6 CSV records, 7 distinct parseable canonical keys, 4 input issues. One JSON record lacks timezone, two occurrences of a duplicate key are logged, and one negative metric is logged.

| Status | Key count |
|---|---:|
| matched | 2 |
| mismatched | 1 |
| missing_json | 1 |
| missing_csv | 1 |
| ambiguous | 1 |
| invalid | 1 |

- Comparable keys = matched + mismatched = 3; parity among comparable records = 2/3 (66.67%). End-to-end matched share = 2/7 (28.57%); these are different metrics and both should retain the numerator and denominator.
- V-001 JSON 1,000 mi = 1,609.344 km; CSV 1,609.34 km: within tolerance. Timestamp 2026-01-02T00:30:00+02:00 belongs to the UTC day 2026-01-01.
- V-002 daily distance differs by +10 km, so mismatch; V-005 has duplicate canonical key and is not compared; V-006 contains invalid data and is not compared.
- V-008 raw record has an invalid timestamp; its canonical key cannot be established, so it appears in the issue log but not the comparison. The KPI denominator excludes it and the issue count separately exposes its existence. Do not equate 4 input issues with 4 distinct affected keys.

All 14 tests passed locally on Python 3.12.16; deterministic export verified byte-for-byte. GitHub Actions passed on Python 3.11 and 3.12: [verified CI run](https://github.com/BRAHMAREDDY-MADDIREDDY/fleet-feed-parity-lab/actions/runs/51396060911).

## Limitations

This reconciles daily aggregated snapshots only. No raw telemetry, route optimization, real REST authentication, networking, data ingestion retries, actual fleet monitoring or production validation is implemented. A production integration would need versioned schema contracts, partner-approved time-zone/cut-off definitions, tolerances based on measurement accuracy, separate missing-data alerts, secure API credentials, audit lineage, access permissions and carefully defined coverage metrics. Comparison equality does not prove the data are correct or that all expected fleet days are present.

Practice the output in [SPREADSHEET_LAB.md](SPREADSHEET_LAB.md).
