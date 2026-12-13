"""Monthly food-inspection report for Chicago, built automatically.

    python report.py                  # last complete month, fresh data from the city's API
    python report.py --month 2026-10  # any month
    python report.py --offline        # use the files already in data/raw (no download)

What it does, end to end:
  1. downloads the month, the 12 months before it, and everything since (to see follow-ups)
  2. cleans it with the same rules as clean.py
  3. computes the KPIs, the comparisons and the follow-up list
  4. writes reports/<month>.html (one self-contained page) and reports/<month>.xlsx
It stops with an error, and writes nothing, if a data check fails.

Schedule it monthly with schedule/run_monthly_report.ps1 (Windows Task Scheduler)
or schedule/monthly-report.yml (GitHub Actions).
"""
import argparse
import glob
import html
import io
import re
import os
import sys
import urllib.parse
import urllib.request
from datetime import date

import pandas as pd

from clean import clean_frame

API = "https://data.cityofchicago.org/resource/4ijn-s7e5.csv"
HERE = os.path.dirname(os.path.abspath(__file__))
BLUE, GRAY, RED, INK, INK2, GRID = "#257de0", "#c2c2c2", "#ec4647", "#191919", "#666666", "#e7e7e7"


# ------------------------------------------------------------------ 1. data
def fetch(start, end=None):
    """All inspections from `start` (inclusive) to `end` (exclusive) from the city's API."""
    where = f"inspection_date >= '{start}T00:00:00'" + (f" AND inspection_date < '{end}T00:00:00'" if end else "")
    frames, offset, page = [], 0, 50000
    while True:
        q = urllib.parse.urlencode({"$where": where, "$limit": page, "$offset": offset, "$order": "inspection_id"})
        with urllib.request.urlopen(f"{API}?{q}", timeout=300) as r:
            df = pd.read_csv(io.BytesIO(r.read()), low_memory=False)
        frames.append(df)
        if len(df) < page:
            break
        offset += page
    return pd.concat(frames, ignore_index=True)


def load(month, offline):
    start = (month - 12).start_time.date()
    if offline:
        files = sorted(glob.glob(os.path.join(HERE, "data/raw/inspections_*.csv")))
        raw = pd.concat([pd.read_csv(f, low_memory=False) for f in files]).drop_duplicates("inspection_id")
        raw = raw[pd.to_datetime(raw.inspection_date) >= pd.Timestamp(start)]
        source = f"local files ({len(files)})"
    else:
        raw = fetch(start.isoformat())
        source = "City of Chicago open data API (dataset 4ijn-s7e5)"
    return raw, source


# ------------------------------------------------------------------ 2. checks
def check(ins, month):
    m = ins[ins.month == month]
    problems = []
    if len(m) < 500:
        problems.append(f"only {len(m)} visits in {month}; the month may not be loaded yet")
    if m.completed.sum() == 0:
        problems.append("no completed inspections")
    share_unknown = (m.facility_group == "Unknown").mean()
    if share_unknown > 0.05:
        problems.append(f"{share_unknown:.0%} of visits have no facility type")
    if problems:
        sys.exit("Data check failed, no report written: " + "; ".join(problems))


# ------------------------------------------------------------------ 3. numbers
def rate(df):
    c = df.completed.sum()
    return (df.failed.sum() / c) if c else float("nan")


def build(ins, vio, month):
    cur = ins[ins.month == month]
    done = cur[cur.completed]
    prev, last_year = ins[ins.month == month - 1], ins[ins.month == month - 12]
    k = dict(visits=len(cur), inspections=int(done.shape[0]), failed=int(done.failed.sum()),
             fail_rate=rate(cur), fail_prev=rate(prev), fail_ly=rate(last_year),
             insp_prev=int(prev.completed.sum()), insp_ly=int(last_year.completed.sum()),
             complaints=int((cur.inspection_reason == "Complaint").sum()),
             poisoning=int((cur.inspection_reason == "Food Poisoning").sum()),
             no_entry=int(cur.results.isin(["No Entry", "Not Ready"]).sum()),
             closed=int((cur.results == "Out of Business").sum()))

    trend = (ins[ins.month.between(month - 12, month)].groupby("month")
             .apply(lambda g: pd.Series({"inspections": g.completed.sum(), "fail_rate": rate(g)}), include_groups=False)
             .reset_index())
    # warn when the month looks incomplete or unusual
    avg12 = trend[trend.month < month].inspections.mean()
    k["avg12"] = avg12
    k["low_volume"] = k["inspections"] < 0.8 * avg12

    by_reason = (done.groupby("inspection_reason").agg(inspections=("failed", "size"), failed=("failed", "sum")).astype(int)
                 .assign(fail_rate=lambda x: x.failed / x.inspections).sort_values("inspections", ascending=False))
    by_group = (done.groupby("facility_group").agg(inspections=("failed", "size"), failed=("failed", "sum")).astype(int)
                .assign(fail_rate=lambda x: x.failed / x.inspections).query("inspections >= 10")
                .sort_values("fail_rate", ascending=False))

    v = vio[vio.inspection_id.isin(done.inspection_id)]
    fails = done[done.failed]
    top_v = (v[v.inspection_id.isin(fails.inspection_id)].groupby(["violation_number", "description"])
             .inspection_id.nunique().rename("failed_inspections").reset_index()
             .assign(share=lambda x: x.failed_inspections / max(len(fails), 1))
             .sort_values("failed_inspections", ascending=False).head(10))

    # follow-up: failed this month and no completed pass at the same place since
    later = ins[(ins.inspection_date_ts > ins.inspection_date_ts.min()) & ins.completed & ~ins.failed]
    passed_after = later.groupby("place").inspection_date_ts.max()
    # one row per place: its latest failure this month, and how many times it failed
    f = (fails.sort_values("inspection_date_ts").groupby("place", as_index=False)
         .agg(**{c: (c, "last") for c in fails.columns if c != "place"}, fails_this_month=("failed", "size")))
    f["last_pass"] = f.place.map(passed_after)
    open_f = f[~(f.last_pass > f.inspection_date_ts)].copy()
    k["failed_places"] = len(f)
    open_f["days_open"] = (pd.Timestamp(date.today()) - open_f.inspection_date_ts).dt.days
    open_f = open_f.sort_values(["violation_count", "inspection_date_ts"], ascending=[False, True])
    k["fails_open"] = len(open_f)
    return k, trend, by_reason, by_group, top_v, open_f


# ------------------------------------------------------------------ 4a. HTML
def street(a):
    """'2600 W 51ST ST' -> '2600 W 51st St' (title case without breaking ordinals)."""
    return re.sub(r"(\d)(St|Nd|Rd|Th)\b", lambda m: m.group(1) + m.group(2).lower(), str(a).title())


def pct(x, d=1):
    return "–" if pd.isna(x) else f"{x * 100:.{d}f}%"


def pts(x):
    return "–" if pd.isna(x) else ("+" if x > 0 else "−" if x < 0 else "±") + f"{abs(x) * 100:.1f} pts"


def svg_line(trend, month):
    W, H, l, r, t, b = 640, 220, 44, 30, 14, 30
    n = len(trend); mx = max(0.35, trend.fail_rate.max() * 1.15)
    x = lambda i: l + i * (W - l - r) / max(n - 1, 1)
    y = lambda v: t + (H - t - b) * (1 - v / mx)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Fail rate by month, last 13 months">']
    for v in [0, 0.1, 0.2, 0.3]:
        if v <= mx:
            out.append(f'<line x1="{l}" x2="{W - r}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{GRID}"/>'
                       f'<text x="{l - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{v * 100:.0f}%</text>')
    pts_ = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(trend.fail_rate))
    out.append(f'<polyline points="{pts_}" fill="none" stroke="{BLUE}" stroke-width="2"/>')
    for i, (m, v) in enumerate(zip(trend.month, trend.fail_rate)):
        last = m == month
        out.append(f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="{5 if last else 3}" fill="{BLUE if last else "#fff"}" stroke="{BLUE}" stroke-width="2">'
                   f'<title>{m.strftime("%b %Y")}: {pct(v)} failed</title></circle>')
        if i % 2 == 0 or last:
            out.append(f'<text x="{x(i):.1f}" y="{H - 10}" text-anchor="middle"{" font-weight=\"600\"" if last else ""}>{m.strftime("%b %y")}</text>')
    out.append(f'<text x="{x(n - 1):.1f}" y="{y(trend.fail_rate.iloc[-1]) + 22:.1f}" text-anchor="middle" fill="{INK}" font-weight="600">{pct(trend.fail_rate.iloc[-1])}</text>')
    return "".join(out) + "</svg>"


def svg_bars(df, overall):
    rows = list(df.itertuples())
    W, rowH, l, r = 640, 26, 230, 70
    H = 10 + rowH * len(rows) + 10
    mx = max(0.5, df.fail_rate.max() * 1.1)
    x = lambda v: l + (W - l - r) * v / mx
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Fail rate by type of business">']
    out.append(f'<line x1="{x(overall):.1f}" x2="{x(overall):.1f}" y1="4" y2="{H - 4}" stroke="{INK2}" stroke-dasharray="4 3"/>')
    for i, row in enumerate(rows):
        yc = 10 + i * rowH
        out.append(f'<text x="{l - 8}" y="{yc + 15}" text-anchor="end" fill="{INK}">{html.escape(row.Index)}</text>'
                   f'<rect x="{l}" y="{yc + 4}" width="{max(x(row.fail_rate) - l, 1):.1f}" height="14" rx="3" fill="{RED if row.fail_rate > overall else GRAY}">'
                   f'<title>{html.escape(row.Index)}: {row.failed} of {row.inspections} failed</title></rect>'
                   f'<text x="{max(x(row.fail_rate), x(overall)) + 6:.1f}" y="{yc + 15}" fill="{INK}">{pct(row.fail_rate, 0)} <tspan fill="{INK2}">of {row.inspections}</tspan></text>')
    return "".join(out) + "</svg>"


def table(head, rows, num_from=1):
    th = "".join(f'<th{" class=\"n\"" if i >= num_from else ""}>{html.escape(h)}</th>' for i, h in enumerate(head))
    trs = "".join("<tr>" + "".join(f'<td{" class=\"n\"" if i >= num_from else ""}>{html.escape(str(c))}</td>'
                                    for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>"


CSS = """
body{font:15px/1.55 Inter,Segoe UI,Arial,sans-serif;color:#191919;margin:0;background:#f6f7f9}
main{max-width:880px;margin:0 auto;padding:32px 20px 56px;background:#fff}
h1{font-size:1.7rem;margin:.2em 0 .1em;color:#1b3a5c}h2{font-size:1.15rem;margin:2em 0 .6em;color:#1b3a5c}
.meta{color:#666;font-size:.88rem}.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:22px 0}
.kpi{border:1px solid #e7e7e7;border-radius:10px;padding:12px 14px}.kpi b{display:block;font-size:1.5rem;color:#1b3a5c}
.kpi span{font-size:.82rem;color:#666}table{border-collapse:collapse;width:100%;font-size:.88rem}
th,td{padding:7px 8px;border-bottom:1px solid #e7e7e7;text-align:left;vertical-align:top}th{background:#f1f4f8}
td:first-child{white-space:nowrap}.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}svg{width:100%;height:auto;font-size:12px;fill:#666}
.note{background:#f1f4f8;border-radius:8px;padding:10px 14px;font-size:.88rem;color:#444}
@media(max-width:600px){.kpis{grid-template-columns:repeat(2,1fr)}}
"""


def write_html(path, month, k, trend, by_reason, by_group, top_v, open_f, lg, source, generated):
    vs_prev = k["fail_rate"] - k["fail_prev"]
    vs_ly = k["fail_rate"] - k["fail_ly"]
    worst = by_group.index[0] if len(by_group) else "–"
    headline = (f"{pct(k['fail_rate'])} of {k['inspections']:,} inspections failed in {month.strftime('%B %Y')}, "
                f"{pts(vs_prev)} on {(month - 1).strftime('%B')} and {pts(vs_ly)} on {(month - 12).strftime('%B %Y')}. "
                f"{k['fails_open']:,} of the {k['failed_places']:,} places that failed have not passed a new inspection yet.")
    follow = [(r.inspection_date_ts.strftime("%Y-%m-%d"), r.business_name + (f" (failed {r.fails_this_month}×)" if r.fails_this_month > 1 else ""),
               street(r.address), r.facility_group, r.inspection_reason, r.violation_count, r.days_open)
              for r in open_f.head(25).itertuples()]
    parts = [
        f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
        f"<title>Chicago food inspections · {month.strftime('%B %Y')}</title><style>{CSS}</style></head><body><main>",
        f"<p class='meta'>Monthly report · generated automatically on {generated}</p>",
        f"<h1>Chicago food inspections, {month.strftime('%B %Y')}</h1><p>{html.escape(headline)}</p>",
        (f"<p class='note'><b>Check before sharing:</b> {k['inspections']:,} inspections is {1 - k['inspections'] / k['avg12']:.0%} below the "
         f"12-month average ({k['avg12']:,.0f}). Some inspections may not be published yet; rerun the report next week to compare.</p>"
         if k["low_volume"] else ""),
        "<div class='kpis'>",
        f"<div class='kpi'><b>{k['inspections']:,}</b><span>inspections completed ({k['insp_ly']:,} a year earlier)</span></div>",
        f"<div class='kpi'><b>{pct(k['fail_rate'])}</b><span>failed ({pts(vs_ly)} on a year earlier)</span></div>",
        f"<div class='kpi'><b>{k['complaints']:,}</b><span>complaint inspections, {k['poisoning']} for suspected food poisoning</span></div>",
        f"<div class='kpi'><b>{k['fails_open']:,}</b><span>failed places not yet re-passed</span></div></div>",
        "<h2>Fail rate, last 13 months</h2>", svg_line(trend, month),
        f"<h2>Fail rate by type of business</h2><p>The dashed line is this month's overall rate. Highest: {html.escape(worst)}.</p>",
        svg_bars(by_group, k["fail_rate"]),
        "<h2>By reason for the inspection</h2>",
        table(["Reason", "Inspections", "Failed", "Fail rate"],
              [(r.Index, f"{r.inspections:,}", f"{r.failed:,}", pct(r.fail_rate)) for r in by_reason.itertuples()]),
        "<h2>Most common violations in failed inspections</h2>",
        table(["#", "Violation", "Failed inspections citing it", "Share"],
              [(r.violation_number, r.description.capitalize().replace("chicago", "Chicago"), r.failed_inspections, pct(r.share, 0)) for r in top_v.itertuples()], 2),
        f"<h2>Follow-up list: failed and not re-passed yet ({k['fails_open']:,})</h2>",
        "<p>Places that failed this month with no passing inspection since, most violations first (first 25; the Excel file has all).</p>",
        table(["Failed on", "Business", "Address", "Type", "Reason", "Violations", "Days since"], follow, 5),
        "<h2>Data notes</h2><div class='note'>",
        f"<p>Source: {html.escape(source)}. {k['visits']:,} visits this month, of which {k['visits'] - k['inspections']:,} were not a completed inspection "
        f"({k['no_entry']} no entry or not ready, {k['closed']} out of business) and are left out of the rates.</p>",
        "<p>Cleaning applied to every run: " + "; ".join(f"{html.escape(r.rule.lower())} ({r.rows_changed:,} rows)" for r in lg.itertuples() if r.rows_changed) + ".</p>",
        "</div></main></body></html>",
    ]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join(parts))


# ------------------------------------------------------------------ 4b. Excel
def write_xlsx(path, month, k, trend, by_reason, by_group, top_v, open_f, lg):
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    summary = pd.DataFrame([
        ("Month", month.strftime("%B %Y")), ("Inspections completed", k["inspections"]), ("Failed", k["failed"]),
        ("Fail rate", k["fail_rate"]), ("Fail rate, month before", k["fail_prev"]), ("Fail rate, a year earlier", k["fail_ly"]),
        ("Complaint inspections", k["complaints"]), ("Suspected food poisoning", k["poisoning"]),
        ("Failed and not re-passed yet", k["fails_open"])], columns=["Measure", "Value"])
    follow = open_f[["inspection_date_ts", "business_name", "dba_name", "license", "address", "zip", "facility_group",
                     "inspection_reason", "violation_count", "fails_this_month", "days_open", "inspection_id"]].rename(columns={
        "inspection_date_ts": "Failed on", "business_name": "Business", "dba_name": "Name as recorded", "license": "License",
        "address": "Address", "zip": "ZIP", "facility_group": "Type", "inspection_reason": "Reason",
        "violation_count": "Violations", "fails_this_month": "Fails this month", "days_open": "Days since", "inspection_id": "Inspection ID"})
    sheets = {
        "Summary": summary,
        "Trend": trend.assign(month=trend.month.astype(str)).rename(columns={"month": "Month", "inspections": "Inspections", "fail_rate": "Fail rate"}),
        "By type": by_group.reset_index().rename(columns={"facility_group": "Type", "inspections": "Inspections", "failed": "Failed", "fail_rate": "Fail rate"}),
        "By reason": by_reason.reset_index().rename(columns={"inspection_reason": "Reason", "inspections": "Inspections", "failed": "Failed", "fail_rate": "Fail rate"}),
        "Top violations": top_v.rename(columns={"violation_number": "#", "description": "Violation", "failed_inspections": "Failed inspections", "share": "Share"}),
        "Follow-up list": follow,
        "Cleaning log": lg,
    }
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="1B3A5C")
            for i, col in enumerate(df.columns, 1):
                width = max([len(str(col))] + [len(str(v)) for v in df[col].head(200)]) + 2
                ws.column_dimensions[get_column_letter(i)].width = min(width, 60)
                if "rate" in str(col).lower() or col == "Share":
                    for cell in ws[get_column_letter(i)][1:]:
                        cell.number_format = "0.0%"
            ws.freeze_panes = "A2"
            if name != "Summary":
                ws.auto_filter.ref = ws.dimensions
        for r in range(2, 8):
            if xw.sheets["Summary"][f"A{r}"].value and "rate" in xw.sheets["Summary"][f"A{r}"].value.lower():
                xw.sheets["Summary"][f"B{r}"].number_format = "0.0%"


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--month", help="YYYY-MM (default: last complete month)")
    ap.add_argument("--offline", action="store_true", help="use data/raw instead of the API")
    a = ap.parse_args()
    month = pd.Period(a.month, "M") if a.month else pd.Period(date.today(), "M") - 1

    raw, source = load(month, a.offline)
    ins, vio, lg = clean_frame(raw)
    ins["inspection_date_ts"] = pd.to_datetime(ins.inspection_date)
    ins["month"] = ins.inspection_date_ts.dt.to_period("M")
    ins["place"] = ins.license.fillna("") + "|" + ins.address.fillna("")
    check(ins, month)

    k, trend, by_reason, by_group, top_v, open_f = build(ins, vio, month)
    os.makedirs(os.path.join(HERE, "reports"), exist_ok=True)
    base = os.path.join(HERE, "reports", str(month))
    generated = date.today().strftime("%B %d, %Y").replace(" 0", " ")
    write_html(base + ".html", month, k, trend, by_reason, by_group, top_v, open_f, lg, source, generated)
    write_xlsx(base + ".xlsx", month, k, trend, by_reason, by_group, top_v, open_f, lg)
    print(f"{month}: {k['inspections']:,} inspections, {pct(k['fail_rate'])} failed, "
          f"{k['fails_open']:,} awaiting a pass -> reports/{month}.html, reports/{month}.xlsx")


if __name__ == "__main__":
    main()
