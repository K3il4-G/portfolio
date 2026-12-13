-- =====================================================================
-- 07 · Central Park daily temperature, 2000-2022
-- Used to build mild / normal / cold winter scenarios for the forecast.
-- Central Park (WBAN 94728) is filed under several station IDs over the
-- years; one row per day is kept, preferring the current ID 725053.
-- =====================================================================
SELECT
  DATE(CAST(year AS INT64), CAST(mo AS INT64), CAST(da AS INT64)) AS date,
  ROUND((temp - 32) * 5 / 9, 2)                AS temp_mean_c,
  ROUND((NULLIF(min, 9999.9) - 32) * 5 / 9, 2) AS temp_min_c
FROM `bigquery-public-data.noaa_gsod.gsod*`
WHERE _TABLE_SUFFIX BETWEEN '2000' AND '2022' AND wban = '94728'
QUALIFY ROW_NUMBER() OVER (PARTITION BY date ORDER BY IF(stn = '725053', 0, 1), stn) = 1
ORDER BY date
