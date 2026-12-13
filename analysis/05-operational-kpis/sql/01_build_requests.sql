-- =====================================================================
-- 01 · Build the requests table
-- One row per 311 service request, January 2017 to October 2021
-- (the public copy stops on 8 November 2021, so November is left out).
--
-- Data-quality rules, applied once here so every KPI uses the same ones:
--   * close_ok = FALSE when the closing time is missing, earlier than
--     the request, or later than the end of the data (e.g. year 3027).
--   * hours_to_close is only filled when close_ok is TRUE.
--   * Agency names are trimmed; HPD's two heat labels are merged.
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS `keila-portfolio.ops` OPTIONS (location = 'US');

-- Not partitioned on purpose: in the free BigQuery sandbox, partitions
-- older than 60 days are deleted as soon as they are written.
DROP TABLE IF EXISTS `keila-portfolio.ops.requests`;
CREATE TABLE `keila-portfolio.ops.requests`
CLUSTER BY agency, created_date AS
WITH base AS (
  SELECT
    unique_key,
    DATETIME(created_date) AS created,   -- stored as local New York time
    DATETIME(closed_date)  AS closed,
    DATE(created_date)     AS created_date,
    TRIM(agency)           AS agency,
    CASE WHEN complaint_type IN ('HEAT/HOT WATER', 'HEATING') THEN 'HEAT/HOT WATER'
         ELSE complaint_type END AS complaint_type,
    descriptor,
    status,
    IFNULL(NULLIF(borough, 'Unspecified'), 'Unknown') AS borough,
    open_data_channel_type AS channel
  FROM `bigquery-public-data.new_york_311.311_service_requests`
  WHERE created_date >= '2017-01-01' AND created_date < '2021-11-01'
)
SELECT
  *,
  closed IS NOT NULL AND closed >= created AND closed <= DATETIME '2021-11-08 23:59:59' AS close_ok,
  IF(closed IS NOT NULL AND closed >= created AND closed <= DATETIME '2021-11-08 23:59:59',
     DATETIME_DIFF(closed, created, SECOND) / 3600, NULL) AS hours_to_close
FROM base;
