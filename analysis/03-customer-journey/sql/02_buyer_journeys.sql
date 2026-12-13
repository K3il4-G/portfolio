-- =====================================================================
-- 02 · Buyer journeys
-- One row per buyer whose first visit is in the data (visitNumber = 1
-- on their first row), describing the road to their FIRST purchase.
-- Buyers whose first visit happened before August 2016 are left out:
-- their journey started before the data does.
-- =====================================================================

WITH starters AS (
  SELECT visitor_id FROM `keila-portfolio.journey.sessions`
  WHERE seq = 1 AND visit_number = 1
),

first_buy AS (
  SELECT s.visitor_id, MIN(s.seq) AS buy_seq
  FROM `keila-portfolio.journey.sessions` s
  JOIN starters USING (visitor_id)
  WHERE s.transactions > 0
  GROUP BY 1
),

path AS (
  SELECT s.*, fb.buy_seq
  FROM `keila-portfolio.journey.sessions` s
  JOIN first_buy fb USING (visitor_id)
  WHERE s.seq <= fb.buy_seq
)

SELECT
  visitor_id,
  MAX(buy_seq)                                                       AS visits_to_purchase,
  ROUND(TIMESTAMP_DIFF(MAX(IF(seq = buy_seq, visit_ts, NULL)),
                       MIN(visit_ts), MINUTE) / 1440, 2)              AS days_to_purchase,
  MAX(IF(seq = 1, channel, NULL))                                    AS first_channel,
  MAX(IF(seq = buy_seq, channel, NULL))                              AS purchase_channel,
  COUNT(DISTINCT channel)                                            AS n_channels,
  MAX(IF(seq = 1, device, NULL))                                     AS first_device,
  MAX(IF(seq = buy_seq, device, NULL))                               AS purchase_device,
  LOGICAL_OR(seq = 1 AND is_us)                                      AS is_us,
  MAX(IF(seq = 1, CASE WHEN checkout_steps > 0 THEN 4 WHEN add_to_cart > 0 THEN 3
                       WHEN product_views > 0 THEN 2 WHEN pageviews > 1 THEN 1 ELSE 0 END,
         NULL))                                                      AS first_visit_step,
  SUM(IF(seq < buy_seq, add_to_cart, 0)) > 0                         AS carted_before,
  SUM(pageviews)                                                     AS pageviews_to_purchase,
  ROUND(MAX(IF(seq = buy_seq, revenue, NULL)), 2)                    AS order_value
FROM path
GROUP BY visitor_id
