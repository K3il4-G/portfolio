-- =====================================================================
-- 01 · Build the sessions table
-- One row per visit, with what the visitor did in it.
--
-- Rules (same as Part 1, so the numbers line up)
--   * Channel: returning visits that came in directly are labeled
--     Direct (isTrueDirect); "(Other)" visits are dropped.
--   * Internal traffic: visitors with any Referral visit whose source is
--     masked as "(direct)" (Google's employee store) are excluded.
--
-- Shopping steps come from Enhanced Ecommerce actions on each hit:
--   2 = product detail view, 3 = add to cart, 5 = checkout, 6 = purchase
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS `keila-portfolio.journey` OPTIONS (location = 'US');

CREATE OR REPLACE TABLE `keila-portfolio.journey.sessions` AS

WITH raw AS (
  SELECT
    fullVisitorId                                    AS visitor_id,
    visitId                                          AS visit_id,
    visitNumber                                      AS visit_number,
    TIMESTAMP_SECONDS(visitStartTime)                AS visit_ts,
    PARSE_DATE('%Y%m%d', date)                       AS visit_date,
    CASE
      WHEN channelGrouping = 'Referral' AND trafficSource.source = '(direct)' THEN 'Internal'
      WHEN trafficSource.isTrueDirect THEN 'Direct'
      ELSE channelGrouping
    END                                              AS channel,
    device.deviceCategory                            AS device,
    geoNetwork.country = 'United States'             AS is_us,
    IFNULL(totals.pageviews, 0)                      AS pageviews,
    IFNULL(totals.timeOnSite, 0)                     AS seconds_on_site,
    (SELECT COUNTIF(h.eCommerceAction.action_type = '2') FROM UNNEST(hits) h) AS product_views,
    (SELECT COUNTIF(h.eCommerceAction.action_type = '3') FROM UNNEST(hits) h) AS add_to_cart,
    (SELECT COUNTIF(h.eCommerceAction.action_type = '5') FROM UNNEST(hits) h) AS checkout_steps,
    (SELECT COUNTIF(h.type = 'PAGE' AND REGEXP_CONTAINS(h.page.pagePath, r'(?i)search|q='))
       FROM UNNEST(hits) h)                          AS searches,
    IFNULL(totals.transactions, 0)                   AS transactions,
    IFNULL(totals.totalTransactionRevenue, 0) / 1e6  AS revenue
  FROM `bigquery-public-data.google_analytics_sample.ga_sessions_*`
  WHERE channelGrouping != '(Other)'
),

internal_visitors AS (
  SELECT DISTINCT visitor_id FROM raw WHERE channel = 'Internal'
)

SELECT
  *,
  ROW_NUMBER() OVER (PARTITION BY visitor_id ORDER BY visit_ts, visit_id) AS seq
FROM raw
WHERE visitor_id NOT IN (SELECT visitor_id FROM internal_visitors);
