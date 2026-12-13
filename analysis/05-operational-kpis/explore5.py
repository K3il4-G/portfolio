"""Fifth look: time zone of timestamps, closing-time distribution by agency, weather coverage."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "common"))
from bq import get_client  # noqa: E402

client = get_client()
q = lambda sql: client.query(sql).to_dataframe().to_string(index=False)  # noqa: E731
R = "`keila-portfolio.ops.requests`"

# Residential noise should peak late at night in local time
print(q(f"""SELECT EXTRACT(HOUR FROM created) h, COUNT(*) n FROM {R}
WHERE complaint_type='Noise - Residential' GROUP BY h ORDER BY h"""))

print(q(f"""
SELECT agency, COUNT(*) n, ROUND(AVG(IF(close_ok,1,0)),3) close_ok,
  ROUND(COUNTIF(hours_to_close<=24)/COUNT(*),3) d1,
  ROUND(COUNTIF(hours_to_close<=72)/COUNT(*),3) d3,
  ROUND(COUNTIF(hours_to_close<=168)/COUNT(*),3) d7,
  ROUND(COUNTIF(hours_to_close<=720)/COUNT(*),3) d30,
  APPROX_QUANTILES(hours_to_close, 100 IGNORE NULLS)[OFFSET(50)] p50,
  APPROX_QUANTILES(hours_to_close, 100 IGNORE NULLS)[OFFSET(90)] p90,
  COUNTIF(hours_to_close = 0) zero_time
FROM {R} WHERE created_date >= '2020-10-01'
GROUP BY agency ORDER BY n DESC LIMIT 10"""))

print(q("""
SELECT EXTRACT(YEAR FROM DATE(CAST(year AS INT64), CAST(mo AS INT64), CAST(da AS INT64))) yr,
  stn, COUNT(*) days, MIN(DATE(CAST(year AS INT64), CAST(mo AS INT64), CAST(da AS INT64))) first,
  MAX(DATE(CAST(year AS INT64), CAST(mo AS INT64), CAST(da AS INT64))) last
FROM `bigquery-public-data.noaa_gsod.gsod*`
WHERE _TABLE_SUFFIX BETWEEN '2017' AND '2022' AND wban='94728'
GROUP BY yr, stn ORDER BY yr"""))
