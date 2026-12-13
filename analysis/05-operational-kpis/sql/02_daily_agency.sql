-- =====================================================================
-- 02 · Daily volume and speed by agency
-- One row per day, agency and request group (heat / other).
-- The eight largest agencies are kept; the rest become "Other".
-- "Within N days" counts requests closed (with a valid time) in N days,
-- over ALL requests, so unclosed requests count as not on time.
-- =====================================================================
SELECT
  created_date AS date,
  IF(agency IN ('NYPD','HPD','DOT','DSNY','DEP','DPR','DOB','DOHMH'), agency, 'Other') AS agency,
  IF(complaint_type = 'HEAT/HOT WATER', 'Heat/hot water', 'Other requests') AS request_group,
  COUNT(*)                                   AS requests,
  COUNTIF(close_ok)                          AS closed_valid,
  COUNTIF(hours_to_close <= 24)              AS within_1d,
  COUNTIF(hours_to_close <= 72)              AS within_3d,
  COUNTIF(hours_to_close <= 168)             AS within_7d,
  COUNTIF(hours_to_close <= 720)             AS within_30d,
  COUNTIF(closed IS NULL)                    AS no_close_time,
  COUNTIF(closed < created)                  AS closed_before_open,
  COUNTIF(closed > DATETIME '2021-11-08 23:59:59') AS closed_in_future,
  COUNTIF(hours_to_close = 0)                AS zero_time
FROM `keila-portfolio.ops.requests`
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3
