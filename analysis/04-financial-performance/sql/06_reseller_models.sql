-- =====================================================================
-- 07 Â· Reseller sales by bike model and year, January to November
-- Input to the price-volume-mix bridge (same 11 months in each year,
-- so the comparison isn't distorted by the missing December 2013).
-- Also the average dealer price and standard cost per unit.
-- =====================================================================

SELECT
  model,
  category,
  subcategory,
  year,
  SUM(units)                         AS units,
  ROUND(SUM(sales), 2)               AS sales,
  ROUND(SUM(product_cost), 2)        AS product_cost,
  ROUND(SUM(gross_profit), 2)        AS gross_profit
FROM sales_lines
WHERE channel = 'Reseller' AND month <= 11
GROUP BY model, category, subcategory, year
ORDER BY model, year;
