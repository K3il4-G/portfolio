"""First look at customer journeys: who buys, when, and after what."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "common"))
from bq import get_client  # noqa: E402

import pandas as pd  # noqa: E402

pd.set_option("display.width", 180)
pd.set_option("display.max_columns", 30)
client = get_client()
S = "`keila-portfolio.journey.sessions`"


def q(title, sql):
    print(f"\n=== {title} ===")
    print(client.query(sql).to_dataframe().to_string(index=False))


if "--build" in sys.argv:
    print("Building sessions table ...")
    client.query((HERE / "sql" / "01_build_sessions.sql").read_text()).result()

q("Totals", f"""
SELECT COUNT(*) sessions, COUNT(DISTINCT visitor_id) visitors,
       COUNT(DISTINCT IF(transactions > 0, visitor_id, NULL)) buyers,
       ROUND(SUM(revenue)) revenue
FROM {S}""")

q("Is the first visit observed? (first row's visit_number)", f"""
SELECT visit_number = 1 AS first_visit_seen, COUNT(*) visitors
FROM {S} WHERE seq = 1 GROUP BY 1""")

q("Buyers whose first visit is in the data: when did they first buy?", f"""
WITH v AS (SELECT visitor_id FROM {S} WHERE seq = 1 AND visit_number = 1),
fb AS (
  SELECT s.visitor_id, MIN(seq) buy_seq
  FROM {S} s JOIN v USING (visitor_id) WHERE transactions > 0 GROUP BY 1),
d AS (
  SELECT fb.visitor_id, buy_seq,
         TIMESTAMP_DIFF(b.visit_ts, f.visit_ts, HOUR) / 24 AS days
  FROM fb
  JOIN {S} f ON f.visitor_id = fb.visitor_id AND f.seq = 1
  JOIN {S} b ON b.visitor_id = fb.visitor_id AND b.seq = fb.buy_seq)
SELECT CASE WHEN buy_seq >= 6 THEN '6+' ELSE CAST(buy_seq AS STRING) END visit_of_purchase,
       COUNT(*) buyers, ROUND(APPROX_QUANTILES(days, 2)[OFFSET(1)], 1) median_days,
       ROUND(APPROX_QUANTILES(days, 10)[OFFSET(9)], 1) p90_days
FROM d GROUP BY 1 ORDER BY 1""")

q("Session funnel", f"""
SELECT COUNT(*) sessions,
       COUNTIF(product_views > 0) viewed_product,
       COUNTIF(add_to_cart > 0) added_to_cart,
       COUNTIF(checkout_steps > 0) checkout,
       COUNTIF(transactions > 0) purchased,
       COUNTIF(transactions > 0 AND checkout_steps = 0) buy_without_checkout_hit,
       COUNTIF(transactions > 0 AND add_to_cart = 0) buy_without_cart_hit
FROM {S}""")

q("Session funnel by device", f"""
SELECT device, COUNT(*) sessions,
       ROUND(COUNTIF(product_views > 0) / COUNT(*), 3) view,
       ROUND(COUNTIF(add_to_cart > 0) / COUNT(*), 4) cart,
       ROUND(COUNTIF(checkout_steps > 0) / COUNT(*), 4) checkout,
       ROUND(COUNTIF(transactions > 0) / COUNT(*), 4) buy
FROM {S} GROUP BY 1 ORDER BY 2 DESC""")

q("First visits that did not buy: chance of buying later (30 days), by first-visit behavior", f"""
WITH f AS (
  SELECT * FROM {S}
  WHERE seq = 1 AND visit_number = 1 AND transactions = 0
    AND visit_date <= '2017-06-30'),
later AS (
  SELECT f.visitor_id, LOGICAL_OR(s.transactions > 0) bought
  FROM f JOIN {S} s ON s.visitor_id = f.visitor_id AND s.seq > 1
       AND s.visit_ts <= TIMESTAMP_ADD(f.visit_ts, INTERVAL 30 DAY)
  GROUP BY 1)
SELECT
  CASE WHEN checkout_steps > 0 THEN '4 checkout'
       WHEN add_to_cart > 0 THEN '3 cart'
       WHEN product_views > 0 THEN '2 product'
       WHEN pageviews > 1 THEN '1 browse'
       ELSE '0 bounce' END step,
  COUNT(*) visitors, COUNTIF(l.bought) buyers,
  ROUND(100 * COUNTIF(l.bought) / COUNT(*), 2) pct
FROM f LEFT JOIN later l USING (visitor_id)
GROUP BY 1 ORDER BY 1""")

q("Same, by device / US / channel", f"""
WITH f AS (
  SELECT * FROM {S}
  WHERE seq = 1 AND visit_number = 1 AND transactions = 0
    AND visit_date <= '2017-06-30'),
later AS (
  SELECT f.visitor_id, LOGICAL_OR(s.transactions > 0) bought,
         COUNT(*) return_visits
  FROM f JOIN {S} s ON s.visitor_id = f.visitor_id AND s.seq > 1
       AND s.visit_ts <= TIMESTAMP_ADD(f.visit_ts, INTERVAL 30 DAY)
  GROUP BY 1)
SELECT 'device' k, device v, COUNT(*) n, ROUND(100*COUNTIF(l.bought)/COUNT(*),2) pct FROM f LEFT JOIN later l USING (visitor_id) GROUP BY 1,2
UNION ALL
SELECT 'us', CAST(is_us AS STRING), COUNT(*), ROUND(100*COUNTIF(l.bought)/COUNT(*),2) FROM f LEFT JOIN later l USING (visitor_id) GROUP BY 1,2
UNION ALL
SELECT 'channel', channel, COUNT(*), ROUND(100*COUNTIF(l.bought)/COUNT(*),2) FROM f LEFT JOIN later l USING (visitor_id) GROUP BY 1,2
UNION ALL
SELECT 'returned', CAST(l.visitor_id IS NOT NULL AS STRING), COUNT(*), ROUND(100*COUNTIF(l.bought)/COUNT(*),2) FROM f LEFT JOIN later l USING (visitor_id) GROUP BY 1,2
ORDER BY 1, 3 DESC""")
