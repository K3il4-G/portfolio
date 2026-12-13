-- =====================================================================
-- 06 · Monthly requests by agency and request type (drill-down detail)
-- Types with fewer than 500 requests in the whole period become "Other".
-- =====================================================================
WITH t AS (
  SELECT
    DATE_TRUNC(created_date, MONTH) AS month,
    IF(agency IN ('NYPD','HPD','DOT','DSNY','DEP','DPR','DOB','DOHMH'), agency, 'Other') AS agency,
    complaint_type,
    borough,
    COUNT(*) AS requests,
    COUNTIF(hours_to_close <= 168) AS within_7d
  FROM `keila-portfolio.ops.requests`
  GROUP BY 1, 2, 3, 4
),
labeled AS (
  SELECT *,
    IF(SUM(requests) OVER (PARTITION BY agency, complaint_type) >= 500, complaint_type, 'Other') AS request_type
  FROM t
)
SELECT
  month, agency, request_type, borough,
  SUM(requests) AS requests,
  SUM(within_7d) AS within_7d
FROM labeled
GROUP BY month, agency, request_type, borough
ORDER BY month, agency, request_type, borough
