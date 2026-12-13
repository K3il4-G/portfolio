"""Step 6: the data model for the Power BI report (a star schema).

Writes powerbi/*.csv: one fact table of monthly sales (both channels) plus
dimension tables, the budget ledger and the forecast. The measures are in
powerbi/measures.dax and the build steps in powerbi/README.md.
"""
import sqlite3
from pathlib import Path

import pandas as pd

from analyze import forecast

HERE = Path(__file__).resolve().parent
OUT = HERE / "powerbi"
OUT.mkdir(exist_ok=True)
con = sqlite3.connect(HERE / "data" / "adventureworks.db")
con.executescript((HERE / "sql" / "01_sales_lines.sql").read_text())

tables = {
    # Fact: one row per month x channel x product x reseller x country
    "fact_sales": """
        SELECT printf('%04d-%02d-01', year, month)  AS month,
               channel, product_key, reseller_key, country,
               SUM(units) AS units, ROUND(SUM(sales), 2) AS sales,
               ROUND(SUM(product_cost), 2) AS product_cost, ROUND(SUM(freight), 2) AS freight
        FROM sales_lines
        GROUP BY 1, 2, 3, 4, 5""",
    "dim_product": """
        SELECT p.ProductKey AS product_key, p.EnglishProductName AS product, p.ModelName AS model,
               s.EnglishProductSubcategoryName AS subcategory, c.EnglishProductCategoryName AS category,
               ROUND(p.StandardCost, 2) AS standard_cost, ROUND(p.DealerPrice, 2) AS dealer_price,
               ROUND(p.ListPrice, 2) AS list_price
        FROM DimProduct p
        JOIN DimProductSubcategory s ON s.ProductSubcategoryKey = p.ProductSubcategoryKey
        JOIN DimProductCategory c ON c.ProductCategoryKey = s.ProductCategoryKey
        WHERE p.ProductKey IN (SELECT DISTINCT product_key FROM sales_lines)""",
    "dim_reseller": """
        SELECT r.ResellerKey AS reseller_key, r.ResellerName AS reseller, r.BusinessType AS business_type,
               g.EnglishCountryRegionName AS country
        FROM DimReseller r JOIN DimGeography g ON g.GeographyKey = r.GeographyKey
        WHERE r.ResellerKey IN (SELECT DISTINCT reseller_key FROM sales_lines)""",
}
for name, sql in tables.items():
    df = pd.read_sql(sql, con)
    df.to_csv(OUT / f"{name}.csv", index=False)
    print(f"{name:14s} {len(df):7,} rows")

months = pd.period_range("2011-01", "2014-05", freq="M")
pd.DataFrame({"month": months.to_timestamp().strftime("%Y-%m-%d"), "year": months.year,
              "quarter": "Q" + months.quarter.astype(str), "month_number": months.month,
              "month_name": months.strftime("%b")}).to_csv(OUT / "dim_month.csv", index=False)

b = pd.read_csv(HERE / "data" / "budget_vs_actual.csv")
b.to_csv(OUT / "budget_vs_actual.csv", index=False)

_, fc, _, _, _ = forecast()
fc.assign(month=pd.PeriodIndex(fc.period, freq="M").to_timestamp().strftime("%Y-%m-%d"))[
    ["month", "sales", "low", "high", "gross_profit"]].to_csv(OUT / "forecast.csv", index=False)
print("dim_month, budget_vs_actual, forecast written")
