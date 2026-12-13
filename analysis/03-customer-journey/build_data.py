"""Step 1: build the sessions table in BigQuery and export the extracts.

  01 builds keila-portfolio.journey.sessions (one row per visit)
  02-04 read from it and are saved to ./data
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

print("01 Building sessions table ...")
client.query((SQL / "01_build_sessions.sql").read_text()).result()

for name, out in [("02_buyer_journeys.sql", "buyer_journeys.csv"),
                  ("03_funnel.sql", "funnel.csv"),
                  ("04_first_visits.sql", "first_visits.csv")]:
    print(f"{name[:2]} Exporting {out} ...")
    df = client.query((SQL / name).read_text()).to_dataframe()
    df.to_csv(DATA / out, index=False)
    print(f"   {len(df):,} rows")
