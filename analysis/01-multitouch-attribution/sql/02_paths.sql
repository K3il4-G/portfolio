-- =====================================================================
-- 02 · Journey paths
-- Each visitor's journey written as a sequence of channels,
-- e.g. "Organic Search > Direct > Paid Search", then grouped.
-- Used by the data-driven (Markov chain) model, which needs both the
-- journeys that ended in a purchase and the ones that did not.
-- =====================================================================

WITH per_visitor AS (
  SELECT
    visitor_id,
    STRING_AGG(channel, ' > ' ORDER BY touch_order) AS path,
    LOGICAL_OR(converted)                           AS converted,
    SUM(revenue)                                    AS revenue
  FROM `keila-portfolio.attribution.touchpoints`
  GROUP BY visitor_id
)

SELECT
  path,
  COUNT(*)                AS journeys,
  COUNTIF(converted)      AS conversions,
  ROUND(SUM(revenue), 2)  AS revenue
FROM per_visitor
GROUP BY path
ORDER BY journeys DESC;
