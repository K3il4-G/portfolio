"""First look at the NYC 311 table: size, columns, date range, and query cost."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "common"))
from bq import get_client  # noqa: E402
from google.cloud import bigquery  # noqa: E402

TABLE = "bigquery-public-data.new_york_311.311_service_requests"
client = get_client()

t = client.get_table(TABLE)
print(f"{t.num_rows:,} rows, {t.num_bytes / 1e9:.1f} GB")
print("Partitioning:", t.time_partitioning, "| Clustering:", t.clustering_fields)
for f in t.schema:
    print(f"  {f.name:32} {f.field_type}")


def dry(sql):
    job = client.query(sql, job_config=bigquery.QueryJobConfig(dry_run=True, use_query_cache=False))
    return job.total_bytes_processed / 1e9


SUMMARY = f"""
SELECT EXTRACT(YEAR FROM created_date) AS year, COUNT(*) AS requests,
       COUNTIF(closed_date IS NOT NULL) AS closed,
       COUNTIF(closed_date < created_date) AS closed_before_open,
       COUNT(DISTINCT agency) AS agencies
FROM `{TABLE}` GROUP BY year ORDER BY year
"""
print(f"\nSummary query would scan {dry(SUMMARY):.2f} GB")
print(client.query(SUMMARY).to_dataframe().to_string(index=False))

AGENCIES = f"""
SELECT agency, agency_name, COUNT(*) AS requests,
       APPROX_QUANTILES(TIMESTAMP_DIFF(closed_date, created_date, HOUR), 2)[OFFSET(1)] AS median_hours
FROM `{TABLE}` WHERE created_date >= '2022-01-01'
GROUP BY agency, agency_name ORDER BY requests DESC LIMIT 15
"""
print(f"\nAgency query would scan {dry(AGENCIES):.2f} GB")
print(client.query(AGENCIES).to_dataframe().to_string(index=False))
