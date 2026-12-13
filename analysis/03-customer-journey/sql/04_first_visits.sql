-- =====================================================================
-- 04 · First visits that ended without a purchase
-- What did the visitor do on that first visit, and did they come back
-- and buy within 30 days?
--
--   * Only first visits we can see (visitNumber = 1) up to 30 June 2017,
--     so every visitor has a full 30 days of follow-up in the data.
--   * Grouped by the first-visit behavior, to keep the file small;
--     "visitors" counts how many people share each combination.
--   * Only information available at the END of the first visit is used.
--     Anything later (a second visit, etc.) would leak the answer.
-- =====================================================================

WITH f AS (
  SELECT *
  FROM `keila-portfolio.journey.sessions`
  WHERE seq = 1 AND visit_number = 1 AND transactions = 0
    AND visit_date <= '2017-06-30'
),

later AS (
  SELECT f.visitor_id,
         LOGICAL_OR(s.transactions > 0)                    AS bought,
         SUM(s.revenue)                                     AS revenue
  FROM f
  JOIN `keila-portfolio.journey.sessions` s
    ON s.visitor_id = f.visitor_id AND s.seq > 1
   AND s.visit_ts <= TIMESTAMP_ADD(f.visit_ts, INTERVAL 30 DAY)
  GROUP BY 1
)

SELECT
  IF(visit_date < '2017-03-01', 'train', 'test')            AS period,
  CASE WHEN checkout_steps > 0 THEN 'Checkout'
       WHEN add_to_cart > 0    THEN 'Cart'
       WHEN product_views > 0  THEN 'Product'
       WHEN pageviews > 1      THEN 'Browse'
       ELSE 'Bounce' END                                     AS step,
  CASE WHEN pageviews <= 1 THEN '1' WHEN pageviews <= 3 THEN '2-3'
       WHEN pageviews <= 9 THEN '4-9' WHEN pageviews <= 19 THEN '10-19'
       ELSE '20+' END                                        AS pages,
  searches > 0                                               AS searched,
  device,
  is_us,
  channel,
  COUNT(*)                                                   AS visitors,
  COUNTIF(l.bought)                                          AS buyers,
  ROUND(SUM(IFNULL(l.revenue, 0)), 2)                        AS revenue
FROM f
LEFT JOIN later l USING (visitor_id)
GROUP BY 1, 2, 3, 4, 5, 6, 7
ORDER BY 1, 2, 3, 4, 5, 6, 7
