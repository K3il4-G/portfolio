-- =====================================================================
-- 02 · Profit and loss down to contribution, by channel, category, year
-- =====================================================================

SELECT
  channel,
  category,
  year,
  COUNT(DISTINCT order_number)                     AS orders,
  SUM(units)                                       AS units,
  ROUND(SUM(sales), 2)                             AS sales,
  ROUND(SUM(product_cost), 2)                      AS product_cost,
  ROUND(SUM(gross_profit), 2)                      AS gross_profit,
  ROUND(SUM(freight), 2)                           AS freight,
  ROUND(SUM(contribution), 2)                      AS contribution,
  SUM(CASE WHEN gross_profit < 0 THEN sales END)   AS sales_below_cost,
  SUM(CASE WHEN gross_profit < 0 THEN -gross_profit END) AS loss_on_below_cost_lines
FROM sales_lines
GROUP BY channel, category, year
ORDER BY channel, category, year;
