-- =====================================================================
-- 08 · Time to close for the scorecard periods
-- Last 12 months (Nov 2020 - Oct 2021) against the 12 months before.
-- Requests from the most recent weeks have had less time to close; the
-- percentiles only use requests with a valid close time, so they can be
-- slightly optimistic for the last month. Stated on the page.
-- =====================================================================
SELECT
  IF(agency IN ('NYPD','HPD','DOT','DSNY','DEP','DPR','DOB','DOHMH'), agency, 'Other') AS agency,
  IF(created_date >= '2020-11-01', 'current', 'previous') AS period,
  COUNT(*) AS closed_valid,
  APPROX_QUANTILES(hours_to_close, 100)[OFFSET(50)] AS p50_hours,
  APPROX_QUANTILES(hours_to_close, 100)[OFFSET(90)] AS p90_hours
FROM `keila-portfolio.ops.requests`
WHERE close_ok AND created_date >= '2019-11-01'
GROUP BY 1, 2
ORDER BY 1, 2
