-- =====================================================================
-- 03 · Touchpoints of buyers only
-- One row per visit for every journey that ended in a purchase.
-- Used by the rule-based models (first-touch, last-touch, linear,
-- time-decay, position-based), which only split credit among buyers.
-- The visitor id is replaced with a simple journey number.
-- =====================================================================

SELECT
  DENSE_RANK() OVER (ORDER BY visitor_id) AS journey_id,
  touch_order,
  n_touches,
  channel,
  days_before_purchase,
  ROUND(revenue, 2)                       AS revenue
FROM `keila-portfolio.attribution.touchpoints`
WHERE converted
ORDER BY journey_id, touch_order;
