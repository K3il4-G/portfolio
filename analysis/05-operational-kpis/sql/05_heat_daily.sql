-- =====================================================================
-- 05 · HPD heat and hot-water requests per day, with Central Park weather
-- Weather: NOAA Global Surface Summary of the Day, station 725053
-- (Central Park). Temperatures are converted from °F to °C; 9999.9 and
-- 99.99 are NOAA's "missing" codes.
-- Weather runs to the end of 2022, past the end of the 311 data, so the
-- forecast can be checked against the following winter's weather.
-- =====================================================================
WITH weather AS (
  SELECT
    DATE(CAST(year AS INT64), CAST(mo AS INT64), CAST(da AS INT64)) AS date,
    ROUND((temp - 32) * 5 / 9, 2)                     AS temp_mean_c,
    ROUND((NULLIF(min, 9999.9) - 32) * 5 / 9, 2)      AS temp_min_c,
    ROUND((NULLIF(max, 9999.9) - 32) * 5 / 9, 2)      AS temp_max_c,
    ROUND(NULLIF(prcp, 99.99) * 25.4, 1)              AS rain_mm
  FROM `bigquery-public-data.noaa_gsod.gsod*`
  WHERE _TABLE_SUFFIX BETWEEN '2016' AND '2022' AND stn = '725053' AND wban = '94728'
),
heat AS (
  SELECT
    created_date AS date,
    COUNT(*) AS heat_requests,
    COUNTIF(hours_to_close <= 24)  AS within_1d,
    COUNTIF(hours_to_close <= 72)  AS within_3d,
    COUNTIF(hours_to_close <= 168) AS within_7d,
    APPROX_QUANTILES(hours_to_close, 100 IGNORE NULLS)[OFFSET(50)] AS p50_hours
  FROM `keila-portfolio.ops.requests`
  WHERE agency = 'HPD' AND complaint_type = 'HEAT/HOT WATER'
  GROUP BY 1
)
SELECT w.*, h.heat_requests, h.within_1d, h.within_3d, h.within_7d, h.p50_hours
FROM weather w LEFT JOIN heat h USING (date)
ORDER BY date
