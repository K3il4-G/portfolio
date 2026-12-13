"""Second look: end of data, agencies, request types, due dates, channels (2019-2021)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "common"))
from bq import get_client  # noqa: E402

TABLE = "bigquery-public-data.new_york_311.311_service_requests"
client = get_client()
q = lambda sql: client.query(sql).to_dataframe().to_string(index=False)  # noqa: E731

print(q(f"SELECT MIN(created_date) first, MAX(created_date) last, MAX(closed_date) last_closed FROM `{TABLE}`"))

print(q(f"""
SELECT FORMAT_TIMESTAMP('%Y-%m', created_date) AS month, COUNT(*) n
FROM `{TABLE}` WHERE created_date >= '2021-01-01' GROUP BY month ORDER BY month"""))

print(q(f"""
SELECT agency, ANY_VALUE(agency_name) name, COUNT(*) requests,
  COUNTIF(closed_date IS NULL) open_now,
  COUNTIF(due_date IS NOT NULL) with_due,
  APPROX_QUANTILES(TIMESTAMP_DIFF(closed_date, created_date, MINUTE)/60, 2 IGNORE NULLS)[OFFSET(1)] med_h
FROM `{TABLE}` WHERE created_date >= '2019-01-01'
GROUP BY agency ORDER BY requests DESC LIMIT 12"""))

print(q(f"""
SELECT agency, complaint_type, COUNT(*) n,
  APPROX_QUANTILES(TIMESTAMP_DIFF(closed_date, created_date, MINUTE)/60, 2 IGNORE NULLS)[OFFSET(1)] med_h
FROM `{TABLE}` WHERE created_date >= '2019-01-01'
GROUP BY agency, complaint_type ORDER BY n DESC LIMIT 20"""))

print(q(f"""
SELECT open_data_channel_type, COUNT(*) n FROM `{TABLE}`
WHERE created_date >= '2019-01-01' GROUP BY 1 ORDER BY n DESC"""))

print(q(f"""
SELECT status, COUNT(*) n FROM `{TABLE}` WHERE created_date >= '2019-01-01' GROUP BY 1 ORDER BY n DESC"""))
