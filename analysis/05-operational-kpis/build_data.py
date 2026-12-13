"""Step 1: build the requests table in BigQuery and export the extracts.

  01 builds keila-portfolio.ops.requests (one row per request, 2017 to Oct 2021, ~2.5 GB scanned)
  02-06 read from it (and NOAA weather) and are saved to ./data
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "common"))
from bq import get_client  # noqa: E402

SQL = HERE / "sql"
DATA = HERE / "data"
DATA.mkdir(exist_ok=True)

client = get_client()

if "--skip-build" not in sys.argv:
    print("01 Building requests table ...")
    client.query((SQL / "01_build_requests.sql").read_text(encoding="utf-8")).result()

total = client.query("SELECT COUNT(*) n FROM `keila-portfolio.ops.requests`").to_dataframe()["n"][0]
print(f"   {total:,} requests in the table")
assert total > 12_000_000, "requests table looks empty or incomplete"

EXPORTS = [("02_daily_agency.sql", "daily_agency.csv"),
           ("03_monthly_times.sql", "monthly_times.csv"),
           ("04_open_close_months.sql", "open_close_months.csv"),
           ("05_heat_daily.sql", "heat_daily.csv"),
           ("06_monthly_types.sql", "monthly_types.csv"),
           ("07_weather_history.sql", "weather_history.csv"),
           ("08_period_times.sql", "period_times.csv"),
           ("09_weekly_types.sql", "weekly_types.csv")]

for name, out in EXPORTS:
    print(f"{name[:2]} Exporting {out} ...")
    df = client.query((SQL / name).read_text(encoding="utf-8")).to_dataframe()
    df.to_csv(DATA / out, index=False)
    print(f"   {len(df):,} rows")

# The daily table must add back to the full table
daily = __import__("pandas").read_csv(DATA / "daily_agency.csv")
assert daily["requests"].sum() == total, "daily totals don't match the requests table"
print("Check passed: daily totals match the requests table.")
