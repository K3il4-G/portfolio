"""Fourth look: monthly volume by agency (to find feed gaps) and the weather station."""
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "common"))
from bq import get_client  # noqa: E402

TABLE = "bigquery-public-data.new_york_311.311_service_requests"
client = get_client()
df = lambda sql: client.query(sql).to_dataframe()  # noqa: E731

m = df(f"""
SELECT FORMAT_TIMESTAMP('%Y-%m', created_date) month, agency, COUNT(*) n
FROM `{TABLE}` WHERE created_date >= '2017-01-01'
  AND agency IN ('NYPD','HPD','DOT','DSNY','DEP','DPR','DOB','DOHMH')
GROUP BY month, agency""")
pd.set_option("display.width", 200)
print(m.pivot(index="month", columns="agency", values="n").fillna(0).astype(int).to_string())

# HPD complaint types around the gap
print(df(f"""
SELECT complaint_type, FORMAT_TIMESTAMP('%Y-%m', created_date) month, COUNT(*) n
FROM `{TABLE}` WHERE agency='HPD' AND created_date BETWEEN '2019-05-01' AND '2020-04-01'
GROUP BY 1, 2""").pivot(index="complaint_type", columns="month", values="n").fillna(0).astype(int)
      .sort_values("2019-05", ascending=False).head(15).to_string())

print(df("""
SELECT usaf, wban, name, begin, `end` FROM `bigquery-public-data.noaa_gsod.stations`
WHERE state='NY' AND (name LIKE '%CENTRAL PARK%' OR name LIKE '%LAGUARDIA%' OR name LIKE '%KENNEDY%')""").to_string(index=False))
