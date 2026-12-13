"""Step 2: run the SQL files against the local database and save the
results to ./data as small CSV files (these are committed; the database
itself is rebuilt by get_data.py)."""
import sqlite3
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
SQL = HERE / "sql"
DATA = HERE / "data"

con = sqlite3.connect(DATA / "adventureworks.db")
con.executescript((SQL / "01_sales_lines.sql").read_text())

for name, out in [("02_profitability.sql", "profitability.csv"),
                  ("03_reseller_profit.sql", "reseller_profit.csv"),
                  ("04_budget_vs_actual.sql", "budget_vs_actual.csv"),
                  ("05_monthly.sql", "monthly.csv"),
                  ("06_reseller_models.sql", "reseller_models.csv")]:
    df = pd.read_sql((SQL / name).read_text(), con)
    df.to_csv(DATA / out, index=False)
    print(f"{name[:2]} {out:24s} {len(df):6,} rows")

# Check: the view reproduces the source tables' totals for the window
chk = pd.read_sql("""
  SELECT (SELECT ROUND(SUM(sales)) FROM sales_lines) AS view_sales,
         (SELECT ROUND(SUM(SalesAmount)) FROM FactInternetSales WHERE OrderDateKey BETWEEN 20110101 AND 20131130)
       + (SELECT ROUND(SUM(SalesAmount)) FROM FactResellerSales WHERE OrderDateKey BETWEEN 20110101 AND 20131130)
         AS source_sales""", con)
print(chk.to_string(index=False))
assert abs(chk.view_sales[0] - chk.source_sales[0]) <= 1, "view lost or duplicated rows"
