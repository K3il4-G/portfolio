-- =====================================================================
-- 06 Â· Monthly sales and profit by channel (input to the forecast)
-- =====================================================================

SELECT
  year_month,
  channel,
  ROUND(SUM(sales), 2)          AS sales,
  ROUND(SUM(gross_profit), 2)   AS gross_profit,
  ROUND(SUM(contribution), 2)   AS contribution,
  COUNT(DISTINCT order_number)  AS orders
FROM sales_lines
GROUP BY year_month, channel
ORDER BY year_month, channel;
