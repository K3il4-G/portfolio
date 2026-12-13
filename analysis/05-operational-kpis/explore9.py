"""Ninth look: what drove the flagged weeks (top request types vs the same week a year earlier)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "common"))
from bq import get_client  # noqa: E402

client = get_client()
EVENTS = [("DPR", "2018-11-12"), ("DEP", "2020-07-27"), ("DPR", "2020-08-03"),
          ("NYPD", "2020-06-15"), ("DEP", "2021-08-30"), ("DSNY", "2020-12-14"),
          ("Other", "2020-07-13"), ("DPR", "2021-03-22")]
for ag, start in EVENTS:
    cond = "agency NOT IN ('NYPD','HPD','DOT','DSNY','DEP','DPR','DOB','DOHMH')" if ag == "Other" else f"agency = '{ag}'"
    df = client.query(f"""
    SELECT IF({cond.replace('agency', 'agency')}, '', '') x, agency, complaint_type,
      COUNTIF(created_date BETWEEN '{start}' AND DATE_ADD('{start}', INTERVAL 6 DAY)) this_week,
      COUNTIF(created_date BETWEEN DATE_SUB('{start}', INTERVAL 364 DAY) AND DATE_SUB('{start}', INTERVAL 358 DAY)) year_before
    FROM `keila-portfolio.ops.requests` WHERE {cond}
      AND created_date BETWEEN DATE_SUB('{start}', INTERVAL 364 DAY) AND DATE_ADD('{start}', INTERVAL 6 DAY)
    GROUP BY 1, 2, 3 ORDER BY this_week DESC LIMIT 5""").to_dataframe()
    print(f"\n{ag} week of {start}")
    print(df.drop(columns="x").to_string(index=False))
