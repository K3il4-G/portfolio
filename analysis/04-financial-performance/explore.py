"""First look at AdventureWorks: sales, margins, budgets."""
import sqlite3
from pathlib import Path

import pandas as pd

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)
pd.set_option("display.max_rows", 200)
con = sqlite3.connect(Path(__file__).resolve().parent / "data" / "adventureworks.db")


def q(title, sql):
    print(f"\n=== {title} ===")
    print(pd.read_sql(sql, con).to_string(index=False))


SALES = """
  SELECT 'Internet' channel, ProductKey, OrderDateKey, SalesTerritoryKey, CurrencyKey, NULL ResellerKey,
         CustomerKey, OrderQuantity, UnitPrice, ExtendedAmount, DiscountAmount, TotalProductCost,
         SalesAmount, Freight, SalesOrderNumber
  FROM FactInternetSales
  UNION ALL
  SELECT 'Reseller', ProductKey, OrderDateKey, SalesTerritoryKey, CurrencyKey, ResellerKey,
         NULL, OrderQuantity, UnitPrice, ExtendedAmount, DiscountAmount, TotalProductCost,
         SalesAmount, Freight, SalesOrderNumber
  FROM FactResellerSales
"""

q("Sales by channel and year", f"""
WITH s AS ({SALES})
SELECT channel, OrderDateKey / 10000 yr, COUNT(DISTINCT SalesOrderNumber) orders,
       ROUND(SUM(SalesAmount)) sales, ROUND(SUM(TotalProductCost)) cost,
       ROUND(SUM(SalesAmount - TotalProductCost)) gross_profit,
       ROUND(100.0 * SUM(SalesAmount - TotalProductCost) / SUM(SalesAmount), 1) gm_pct,
       ROUND(SUM(Freight)) freight, ROUND(SUM(DiscountAmount)) discounts
FROM s GROUP BY 1, 2 ORDER BY 1, 2""")

q("Months covered (first and last, rows per month at the edges)", f"""
WITH s AS ({SALES})
SELECT channel, OrderDateKey / 100 ym, COUNT(*) lines, ROUND(SUM(SalesAmount)) sales
FROM s GROUP BY 1, 2 ORDER BY 1, 2""")

q("Currency check: unit price vs list price by currency (internet)", """
SELECT f.CurrencyKey, c.CurrencyName, COUNT(*) n,
       ROUND(AVG(f.UnitPrice / p.ListPrice), 4) price_over_list
FROM FactInternetSales f JOIN DimProduct p USING (ProductKey) JOIN DimCurrency c USING (CurrencyKey)
GROUP BY 1, 2""")

q("Gross margin by channel and category", f"""
WITH s AS ({SALES})
SELECT channel, pc.EnglishProductCategoryName category,
       ROUND(SUM(SalesAmount)) sales, ROUND(SUM(SalesAmount - TotalProductCost)) gp,
       ROUND(100.0 * SUM(SalesAmount - TotalProductCost) / SUM(SalesAmount), 1) gm_pct,
       SUM(CASE WHEN SalesAmount < TotalProductCost THEN 1 ELSE 0 END) loss_lines, COUNT(*) lines
FROM s JOIN DimProduct p USING (ProductKey)
JOIN DimProductSubcategory ps USING (ProductSubcategoryKey)
JOIN DimProductCategory pc ON pc.ProductCategoryKey = ps.ProductCategoryKey
GROUP BY 1, 2 ORDER BY 1, 3 DESC""")

q("Reseller subcategories losing money", """
SELECT ps.EnglishProductSubcategoryName sub, ROUND(SUM(SalesAmount)) sales,
       ROUND(SUM(SalesAmount - TotalProductCost)) gp,
       ROUND(100.0 * SUM(SalesAmount - TotalProductCost) / SUM(SalesAmount), 1) gm_pct,
       ROUND(AVG(UnitPriceDiscountPct) * 100, 1) avg_disc
FROM FactResellerSales JOIN DimProduct p USING (ProductKey)
JOIN DimProductSubcategory ps USING (ProductSubcategoryKey)
GROUP BY 1 ORDER BY gp LIMIT 12""")

q("Resellers: profit concentration", """
WITH r AS (
  SELECT ResellerKey, SUM(SalesAmount) sales, SUM(SalesAmount - TotalProductCost) gp
  FROM FactResellerSales GROUP BY 1)
SELECT COUNT(*) resellers, SUM(gp > 0) profitable, SUM(gp < 0) losing,
       ROUND(SUM(CASE WHEN gp > 0 THEN gp END)) profit_from_winners,
       ROUND(SUM(CASE WHEN gp < 0 THEN gp END)) loss_from_losers, ROUND(SUM(gp)) net
FROM r""")

q("Reseller business type", """
SELECT r.BusinessType, COUNT(DISTINCT f.ResellerKey) n, ROUND(SUM(SalesAmount)) sales,
       ROUND(100.0 * SUM(SalesAmount - TotalProductCost) / SUM(SalesAmount), 1) gm_pct
FROM FactResellerSales f JOIN DimReseller r USING (ResellerKey) GROUP BY 1""")

q("Finance: scenarios x years x rows", """
SELECT s.ScenarioName, DateKey / 10000 yr, COUNT(*) rows, ROUND(SUM(Amount)) amount,
       COUNT(DISTINCT DateKey) months, COUNT(DISTINCT OrganizationKey) orgs,
       COUNT(DISTINCT AccountKey) accounts
FROM FactFinance f JOIN DimScenario s USING (ScenarioKey) GROUP BY 1, 2 ORDER BY 2, 1""")

q("Accounts", """
SELECT AccountKey, ParentAccountKey, AccountCodeAlternateKey code, AccountDescription, AccountType, Operator, ValueType
FROM DimAccount""")

q("Organizations / departments", """
SELECT o.OrganizationKey, o.ParentOrganizationKey, o.OrganizationName, o.CurrencyKey FROM DimOrganization o""")
q("Departments", "SELECT * FROM DimDepartmentGroup")

q("Finance amounts by top-level account, scenario, year (all orgs)", """
SELECT a.AccountDescription, s.ScenarioName, DateKey / 10000 yr, ROUND(SUM(Amount)) amount
FROM FactFinance f JOIN DimAccount a USING (AccountKey) JOIN DimScenario s USING (ScenarioKey)
WHERE a.AccountKey IN (SELECT AccountKey FROM DimAccount WHERE AccountDescription IN
   ('Net Sales','Gross Sales','Total Cost of Sales','Operating Expenses','Net Income','Gross Margin','Operating Profit'))
GROUP BY 1, 2, 3 ORDER BY 1, 3, 2""")

q("Sales quota vs actual (resellers), by year", """
WITH a AS (SELECT EmployeeKey, OrderDateKey / 10000 yr, SUM(SalesAmount) actual
           FROM FactResellerSales GROUP BY 1, 2),
     qt AS (SELECT EmployeeKey, CalendarYear yr, SUM(SalesAmountQuota) quota FROM FactSalesQuota GROUP BY 1, 2)
SELECT qt.yr, COUNT(*) reps, ROUND(SUM(quota)) quota, ROUND(SUM(actual)) actual
FROM qt LEFT JOIN a USING (EmployeeKey, yr) GROUP BY 1""")
