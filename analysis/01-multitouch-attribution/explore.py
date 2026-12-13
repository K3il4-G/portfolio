"""First look at the Google Analytics sample: channels and journey length."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "common"))
from bq import query_df  # noqa: E402

import pandas as pd  # noqa: E402

pd.set_option("display.width", 160)
T = "`bigquery-public-data.google_analytics_sample.ga_sessions_*`"

print("\n=== 1. Channels: visits, purchases, revenue ===")
print(query_df(f"""
    SELECT channelGrouping AS channel,
           COUNT(*) AS visits,
           COUNT(DISTINCT fullVisitorId) AS visitors,
           IFNULL(SUM(totals.transactions), 0) AS purchases,
           ROUND(IFNULL(SUM(totals.totalTransactionRevenue), 0) / 1e6) AS revenue_usd
    FROM {T}
    GROUP BY channel ORDER BY visits DESC
"""))

print("\n=== 2. Visits each buyer made up to and including their first purchase ===")
print(query_df(f"""
    WITH s AS (
      SELECT fullVisitorId, visitStartTime, IFNULL(totals.transactions, 0) AS tx
      FROM {T}
    ),
    first_buy AS (
      SELECT fullVisitorId, MIN(visitStartTime) AS t
      FROM s WHERE tx > 0 GROUP BY fullVisitorId
    ),
    paths AS (
      SELECT f.fullVisitorId, COUNT(*) AS visits_to_purchase
      FROM first_buy f JOIN s USING (fullVisitorId)
      WHERE s.visitStartTime <= f.t
      GROUP BY f.fullVisitorId
    )
    SELECT CASE WHEN visits_to_purchase >= 6 THEN '6+' ELSE CAST(visits_to_purchase AS STRING) END AS visits,
           COUNT(*) AS buyers
    FROM paths GROUP BY visits ORDER BY visits
"""))

print("\n=== 3. Buyers whose journey touched more than one channel ===")
print(query_df(f"""
    WITH s AS (
      SELECT fullVisitorId, visitStartTime, channelGrouping, IFNULL(totals.transactions, 0) AS tx
      FROM {T}
    ),
    first_buy AS (
      SELECT fullVisitorId, MIN(visitStartTime) AS t FROM s WHERE tx > 0 GROUP BY fullVisitorId
    )
    SELECT COUNTIF(n_channels = 1) AS single_channel_buyers,
           COUNTIF(n_channels > 1) AS multi_channel_buyers
    FROM (
      SELECT f.fullVisitorId, COUNT(DISTINCT channelGrouping) AS n_channels
      FROM first_buy f JOIN s USING (fullVisitorId)
      WHERE s.visitStartTime <= f.t
      GROUP BY f.fullVisitorId
    )
"""))
