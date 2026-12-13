-- =====================================================================
-- 01 · One table of order lines for both sales channels
--
--   * Internet: bikes and gear sold online to consumers, at list price.
--   * Reseller: sold to bike shops and warehouses, at dealer prices.
--   * Window: January 2011 to November 2013, the months both channels
--     have complete data (December 2010 is a 3-day start, and reseller
--     orders stop after November 2013).
--   * Gross profit  = sales after discounts - standard product cost
--     Contribution  = gross profit - freight (the cost to deliver it)
-- =====================================================================

DROP VIEW IF EXISTS sales_lines;
CREATE VIEW sales_lines AS
WITH lines AS (
  SELECT 'Online' AS channel, ProductKey, OrderDateKey, SalesTerritoryKey,
         NULL AS ResellerKey, CustomerKey, SalesOrderNumber,
         OrderQuantity, UnitPrice, SalesAmount, TotalProductCost, Freight
  FROM FactInternetSales
  UNION ALL
  SELECT 'Reseller', ProductKey, OrderDateKey, SalesTerritoryKey,
         ResellerKey, NULL, SalesOrderNumber,
         OrderQuantity, UnitPrice, SalesAmount, TotalProductCost, Freight
  FROM FactResellerSales
)
SELECT
  l.channel,
  l.OrderDateKey / 10000                                   AS year,
  (l.OrderDateKey / 100) % 100                             AS month,
  l.OrderDateKey / 100                                     AS year_month,
  l.SalesOrderNumber                                       AS order_number,
  l.ResellerKey                                            AS reseller_key,
  l.CustomerKey                                            AS customer_key,
  c.EnglishProductCategoryName                             AS category,
  s.EnglishProductSubcategoryName                          AS subcategory,
  p.ModelName                                              AS model,
  p.ProductKey                                             AS product_key,
  t.SalesTerritoryCountry                                  AS country,
  t.SalesTerritoryGroup                                    AS region,
  l.OrderQuantity                                          AS units,
  l.SalesAmount                                            AS sales,
  l.TotalProductCost                                       AS product_cost,
  l.SalesAmount - l.TotalProductCost                       AS gross_profit,
  l.Freight                                                AS freight,
  l.SalesAmount - l.TotalProductCost - l.Freight           AS contribution
FROM lines l
JOIN DimProduct p             ON p.ProductKey = l.ProductKey
JOIN DimProductSubcategory s  ON s.ProductSubcategoryKey = p.ProductSubcategoryKey
JOIN DimProductCategory c     ON c.ProductCategoryKey = s.ProductCategoryKey
JOIN DimSalesTerritory t      ON t.SalesTerritoryKey = l.SalesTerritoryKey
WHERE l.OrderDateKey BETWEEN 20110101 AND 20131130;
