-- =====================================================================
-- 01 · Build the touchpoints table
-- One row per visit (touchpoint), for every visitor, in time order.
--
-- Rules
--   * Converted visitors: keep the visits in the 30 days up to and
--     including their FIRST purchase. Later visits are not part of the
--     journey that led to that purchase.
--   * Visitors who never bought: keep all their visits.
--   * "Internal" traffic: Referral visits whose source is masked as
--     "(direct)" behave like Google's employee store (51% Bay Area,
--     99% desktop, 10x the normal purchase rate). Those visitors are
--     excluded, because marketing did not bring them.
--   * Returning visits that came in directly (typed URL, bookmark) are
--     labeled Direct. By default Google Analytics re-uses the visitor's
--     previous campaign for these visits (flagged isTrueDirect), which
--     hides Direct returns and makes journeys look single-channel.
--     This affects 130,981 visits.
--   * The "(Other)" channel (120 visits) is dropped.
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS `keila-portfolio.attribution` OPTIONS (location = 'US');

CREATE OR REPLACE TABLE `keila-portfolio.attribution.touchpoints` AS

WITH sessions AS (
  SELECT
    fullVisitorId                                   AS visitor_id,
    visitId                                         AS visit_id,
    TIMESTAMP_SECONDS(visitStartTime)               AS visit_ts,
    CASE
      WHEN channelGrouping = 'Referral' AND trafficSource.source = '(direct)' THEN 'Internal'
      WHEN trafficSource.isTrueDirect THEN 'Direct'
      ELSE channelGrouping
    END                                             AS channel,
    IFNULL(totals.transactions, 0)                  AS transactions,
    IFNULL(totals.totalTransactionRevenue, 0) / 1e6 AS revenue
  FROM `bigquery-public-data.google_analytics_sample.ga_sessions_*`
  WHERE channelGrouping != '(Other)'
),

internal_visitors AS (
  SELECT DISTINCT visitor_id
  FROM sessions
  WHERE channel = 'Internal'
),

-- The first purchase of each buyer (ties on time broken by visit id)
first_purchase AS (
  SELECT
    visitor_id,
    ARRAY_AGG(STRUCT(visit_ts, visit_id, revenue)
              ORDER BY visit_ts, visit_id LIMIT 1)[OFFSET(0)] AS p
  FROM sessions
  WHERE transactions > 0
  GROUP BY visitor_id
),

journeys AS (
  SELECT
    s.visitor_id,
    s.visit_id,
    s.visit_ts,
    s.channel,
    f.visitor_id IS NOT NULL                                    AS converted,
    IF(s.visit_id = f.p.visit_id, f.p.revenue, 0)               AS revenue,
    ROUND(TIMESTAMP_DIFF(f.p.visit_ts, s.visit_ts, SECOND) / 86400, 2) AS days_before_purchase
  FROM sessions AS s
  LEFT JOIN first_purchase AS f USING (visitor_id)
  WHERE s.visitor_id NOT IN (SELECT visitor_id FROM internal_visitors)
    AND (
      f.visitor_id IS NULL
      OR (
        s.visit_ts >= TIMESTAMP_SUB(f.p.visit_ts, INTERVAL 30 DAY)
        AND (s.visit_ts < f.p.visit_ts
             OR (s.visit_ts = f.p.visit_ts AND s.visit_id <= f.p.visit_id))
      )
    )
)

SELECT
  *,
  ROW_NUMBER() OVER (PARTITION BY visitor_id ORDER BY visit_ts, visit_id) AS touch_order,
  COUNT(*)     OVER (PARTITION BY visitor_id)                             AS n_touches
FROM journeys;
