-- =====================================================================
-- 03 · Shopping funnel, per visit
-- How many visits reach each step, by device, channel and month.
-- A step counts if the visit reached it (or a later step), so the
-- funnel never goes up: e.g. a purchase recorded without a checkout
-- hit still counts as having passed checkout.
-- =====================================================================

SELECT
  FORMAT_DATE('%Y-%m', visit_date)                                       AS month,
  device,
  channel,
  COUNT(*)                                                               AS visits,
  COUNTIF(product_views > 0 OR add_to_cart > 0 OR checkout_steps > 0
          OR transactions > 0)                                           AS viewed_product,
  COUNTIF(add_to_cart > 0 OR checkout_steps > 0 OR transactions > 0)     AS added_to_cart,
  COUNTIF(checkout_steps > 0 OR transactions > 0)                        AS checkout,
  COUNTIF(transactions > 0)                                              AS purchased,
  ROUND(SUM(revenue), 2)                                                 AS revenue
FROM `keila-portfolio.journey.sessions`
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3
