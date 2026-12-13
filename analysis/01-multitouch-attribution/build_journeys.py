"""Step 1: build the customer journeys in BigQuery and save them as CSV files.

Runs the SQL files in ./sql in order:
  01 builds the touchpoints table in BigQuery (keila-portfolio.attribution)
  02 and 03 read from it and are saved to ./data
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

print("01 Building touchpoints table ...")
client.query((SQL / "01_build_touchpoints.sql").read_text()).result()

for name, out in [("02_paths.sql", "paths.csv"),
                  ("03_converter_touchpoints.sql", "converter_touchpoints.csv")]:
    print(f"{name[:2]} Exporting {out} ...")
    df = client.query((SQL / name).read_text()).to_dataframe()
    df.to_csv(DATA / out, index=False)
    print(f"   {len(df):,} rows")

print("\nSummary")
print(client.query("""
    SELECT
      COUNT(DISTINCT visitor_id)                          AS visitors,
      COUNT(DISTINCT IF(converted, visitor_id, NULL))     AS buyers,
      COUNT(*)                                            AS touchpoints,
      ROUND(SUM(revenue))                                 AS revenue_usd
    FROM `keila-portfolio.attribution.touchpoints`
""").to_dataframe().to_string(index=False))
