-- =====================================================================
-- 04 · Requests by month opened and month resolved
-- The backlog at the end of any month is then: opened by that month and
-- not resolved by it. Python adds it up from this table.
--
-- Resolved month:
--   * valid close time            -> month of the close time
--   * closed before it was opened -> month it was opened (counted as resolved)
--   * no close time, or a close time after the data ends -> NULL (still open)
-- Requests opened before 2017 are not in the table, so the backlog
-- starts at zero in January 2017; early months are left out of the KPIs.
-- =====================================================================
SELECT
  IF(agency IN ('NYPD','HPD','DOT','DSNY','DEP','DPR','DOB','DOHMH'), agency, 'Other') AS agency,
  DATE_TRUNC(created_date, MONTH) AS open_month,
  CASE
    WHEN close_ok THEN DATE_TRUNC(DATE(closed), MONTH)
    WHEN closed < created THEN DATE_TRUNC(created_date, MONTH)
  END AS resolved_month,
  COUNT(*) AS requests
FROM `keila-portfolio.ops.requests`
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3
