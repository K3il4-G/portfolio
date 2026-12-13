-- =====================================================================
-- 09 · Weekly requests by agency and request type (weeks end on Sunday)
-- Used to name the main driver of each early-warning alert: the request
-- type whose volume changed most against the same week a year earlier.
-- =====================================================================
SELECT
  DATE_ADD(DATE_TRUNC(created_date, WEEK(MONDAY)), INTERVAL 6 DAY) AS week_ending,
  agency,
  complaint_type,
  COUNT(*) AS requests
FROM `keila-portfolio.ops.requests`
WHERE agency IN ('NYPD','HPD','DOT','DSNY','DEP','DPR','DOB','DOHMH')
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3
