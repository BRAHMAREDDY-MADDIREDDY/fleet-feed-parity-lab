# Excel or Google Sheets practice (30–45 minutes)

This guide uses locally verified CSV outputs. Spreadsheet execution, actual dashboard publication and live API access are not claimed.

## 1. Run and import (5 minutes)

Run `python parity.py --output output`. Import comparison.csv (rename sheet Comparison), issues.csv (Issues), summary.csv (Summary) into Excel or Sheets. Make sure day is a date and distance columns are numbers, preserving blank values as blank. The Comparison sheet columns A:J follow comparison.csv.

## 2. Pivot and KPIs (10 minutes)

Create a pivot from Comparison. Rows: status; values: count of vehicle_alias. Verify 2 matched and one each of mismatched, missing_json, missing_csv, ambiguous and invalid. Total 7. Make a bar chart using these mutually exclusive statuses.

In a separate KPI sheet, use formulas (Excel or Google Sheets):

```
=COUNTIF(Comparison!I2:I8,"matched")
=COUNTIF(Comparison!I2:I8,"mismatched")
=COUNTA(Comparison!A2:A8)
=COUNTA(Issues!A2:A5)
=IFERROR(COUNTIF(Comparison!I2:I8,"matched")/(COUNTIF(Comparison!I2:I8,"matched")+COUNTIF(Comparison!I2:I8,"mismatched")),"")
=IFERROR(COUNTIF(Comparison!I2:I8,"matched")/COUNTA(Comparison!A2:A8),"")
```

Expected results: 2, 1, 7, 4, 66.67%, 28.57%. For larger datasets extend ranges or use dynamic tables. The last two KPIs answer different questions; name them Comparable Parity and All-Key Match Share. No comparable keys should report blank, not 100%.

In Google Sheets only, optionally reproduce the pivot using:

```
=QUERY(Comparison!A1:J8,"select I,count(A) where A is not null group by I label count(A) 'Key count'",1)
```

## 3. Detail review (5 minutes)

Filter mismatched records and inspect G/H delta fields. V-002 has a 10 km difference in daily distance, zero odometer delta. Ambiguous V-005 must have blank deltas. V-006 is invalid, and V-008's rejected timestamp is logged in Issues but not Comparison.

## 4. Controlled experiment (10 minutes)

Make a copy of data/export.csv and replace V-002 daily distance 110 with 120. Run `python parity.py --csv YOUR_COPY.csv --output output2`, import the new outputs and repeat. Predicted: matched becomes 3, mismatched 0; comparable parity becomes 100% (3/3), all-key match share 42.86% (3/7); input issues remain 4. Confirm other statuses are unchanged. Restore original data and rerun tests.

## 5. Interview talking points (5–10 minutes)

- Why canonicalize UTC day? Offset-aware source timestamps can land on the previous UTC date. Partners must agree reporting windows independently of normalized timestamps.
- Why use Decimal? Reproducible unit conversion; comparison uses an explicit tolerance rather than exact floating equality.
- Why quarantine duplicates? Arbitrarily picking a row may hide source issues; reconcile based on documented source version rules when available.
- Why full outer comparison? Inner joins silently omit missing partner records, inflating match rates.
- Why separate issues from status? Several issues can affect the same key; unparseable keys cannot be counted reliably.
- What is actually implemented? Synthetic REST-shaped JSON fixture and CSV, not live API or real telemetry. Explain which steps you personally reproduced and changed; do not claim independent project authorship or production outcomes that you have not demonstrated.

Official resources:
- Python JSON: https://docs.python.org/3/library/json.html
- Python CSV: https://docs.python.org/3/library/csv.html
- Google Sheets QUERY: https://support.google.com/docs/answer/3093343
- Microsoft PivotTables: https://support.microsoft.com/en-us/office/create-a-pivottable-to-analyze-worksheet-data-a9a84538-bfe9-40a9-a8e9-f99134456576
