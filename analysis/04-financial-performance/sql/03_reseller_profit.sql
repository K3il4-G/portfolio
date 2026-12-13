-- =====================================================================
-- 03 · Which resellers make money? (the "whale curve")
-- Each reseller's contribution over the whole period, ranked from most
-- to least profitable, with the running total. The curve rises while
-- profitable clients are added and falls once the loss-makers start.
-- =====================================================================

WITH r AS (
  SELECT
    sl.reseller_key,
    dr.ResellerName                                     AS reseller,
    dr.BusinessType                                     AS business_type,
    MIN(sl.country)                                     AS country,
    COUNT(DISTINCT sl.order_number)                     AS orders,
    SUM(sl.sales)                                       AS sales,
    SUM(sl.gross_profit)                                AS gross_profit,
    SUM(sl.contribution)                                AS contribution,
    SUM(CASE WHEN sl.category = 'Bikes' THEN sl.sales ELSE 0 END) / SUM(sl.sales) AS bike_share,
    SUM(CASE WHEN sl.subcategory = 'Touring Bikes' THEN sl.sales ELSE 0 END) / SUM(sl.sales) AS touring_share
  FROM sales_lines sl
  JOIN DimReseller dr ON dr.ResellerKey = sl.reseller_key
  WHERE sl.channel = 'Reseller'
  GROUP BY sl.reseller_key, dr.ResellerName, dr.BusinessType
)
SELECT
  *,
  RANK() OVER (ORDER BY contribution DESC)                         AS profit_rank,
  SUM(contribution) OVER (ORDER BY contribution DESC
                          ROWS UNBOUNDED PRECEDING)                AS cumulative_contribution,
  SUM(sales) OVER (ORDER BY contribution DESC
                   ROWS UNBOUNDED PRECEDING)                       AS cumulative_sales
FROM r
ORDER BY profit_rank;
