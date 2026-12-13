"""Third look: HPD seasonality, data quality, and Central Park weather in NOAA GSOD."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "common"))
from bq import get_client  # noqa: E402

TABLE = "bigquery-public-data.new_york_311.311_service_requests"
client = get_client()
q = lambda sql: client.query(sql).to_dataframe().to_string(index=False)  # noqa: E731

print(q(f"""
SELECT FORMAT_TIMESTAMP('%Y-%m', created_date) month,
  COUNTIF(complaint_type IN ('HEAT/HOT WATER','HEATING')) heat,
  COUNTIF(complaint_type NOT IN ('HEAT/HOT WATER','HEATING')) other_hpd,
  APPROX_QUANTILES(TIMESTAMP_DIFF(closed_date, created_date, MINUTE)/60, 2 IGNORE NULLS)[OFFSET(1)] med_h
FROM `{TABLE}` WHERE agency='HPD' AND created_date >= '2017-01-01'
GROUP BY month ORDER BY month"""))

print(q(f"""
SELECT EXTRACT(YEAR FROM created_date) yr,
  COUNT(*) n,
  COUNTIF(closed_date IS NULL) no_close,
  COUNTIF(closed_date < created_date) close_before_open,
  COUNTIF(closed_date = created_date) close_same_second,
  COUNTIF(closed_date > CURRENT_TIMESTAMP()) close_in_future,
  COUNTIF(status='Closed' AND closed_date IS NULL) closed_no_date,
  COUNTIF(EXTRACT(HOUR FROM created_date)=0 AND EXTRACT(MINUTE FROM created_date)=0 AND EXTRACT(SECOND FROM created_date)=0) midnight_stamp
FROM `{TABLE}` WHERE created_date >= '2018-01-01' GROUP BY yr ORDER BY yr"""))

print(q("""
SELECT stn, wban, name, begin, `end` FROM `bigquery-public-data.noaa_gsod.stations`
WHERE state='NY' AND (name LIKE '%CENTRAL PARK%' OR name LIKE '%LAGUARDIA%' OR name LIKE '%KENNEDY%')"""))
