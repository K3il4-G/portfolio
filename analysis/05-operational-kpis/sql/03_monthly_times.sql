-- =====================================================================
-- 03 · Time to close by month and agency (median and 90th percentile)
-- Percentiles can't be added up later, so they are computed here.
-- Only requests with a valid closing time are included.
-- =====================================================================
SELECT
  DATE_TRUNC(created_date, MONTH) AS month,
  IF(agency IN ('NYPD','HPD','DOT','DSNY','DEP','DPR','DOB','DOHMH'), agency, 'Other') AS agency,
  COUNT(*) AS closed_valid,
  APPROX_QUANTILES(hours_to_close, 100)[OFFSET(50)] AS p50_hours,
  APPROX_QUANTILES(hours_to_close, 100)[OFFSET(90)] AS p90_hours
FROM `keila-portfolio.ops.requests`
WHERE close_ok
GROUP BY 1, 2
ORDER BY 1, 2
