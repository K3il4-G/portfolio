"""Clean the City of Chicago food inspection data.

Input : data/raw/inspections_*.csv   (from get_data.py, the city's open data API)
Output: data/clean/inspections.csv   one row per inspection, tidy columns
        data/clean/violations.csv    one row per violation found (parsed from free text)
        data/clean/cleaning_log.csv  every rule, how many rows it changed, an example

Every rule is a small function registered in RULES, so the same cleaning runs
in the monthly report (report.py imports clean_frame).

Run:  ..\\..\\.venv\\Scripts\\python.exe clean.py
"""
import glob
import re
from difflib import SequenceMatcher

import pandas as pd

LOG = []


def log(rule, changed, before="", after="", note=""):
    LOG.append(dict(rule=rule, rows_changed=int(changed), example_before=str(before)[:80],
                    example_after=str(after)[:80], note=note))


def _example(old, new):
    """First value that a rule changed, as (before, after)."""
    diff = old.fillna("<missing>").astype(str) != new.fillna("<missing>").astype(str)
    if not diff.any():
        return 0, "", ""
    i = diff.idxmax()
    return int(diff.sum()), ("<missing>" if pd.isna(old[i]) else old[i]), ("<missing>" if pd.isna(new[i]) else new[i])


# ------------------------------------------------------------------ rules
def trim_text(d):
    """Strip spaces, collapse double spaces, empty strings -> missing."""
    n, ex = 0, ("", "")
    for c in ["dba_name", "aka_name", "facility_type", "risk", "address", "city", "state",
              "inspection_type", "results"]:
        old = d[c]
        new = old.str.strip().str.replace(r"\s+", " ", regex=True).replace("", pd.NA)
        changed = old.fillna("") != new.fillna("")
        n += int(changed.sum())
        if c == "dba_name" and changed.any():
            i = changed.idxmax()
            ex = (repr(old[i]), repr(new[i]))
        d[c] = new
    log("Trim and collapse spaces in text fields", n, ex[0], ex[1], "All text columns")
    return d


def fix_city(d):
    """Chicago typed many ways (CCHICAGO, 312CHICAGO, chicago.) -> CHICAGO.
    A Chicago ZIP code (606xx) also settles a missing or garbled city."""
    old = d.city.copy()
    up = old.str.upper().str.replace(r"[^A-Z ]", "", regex=True).str.strip()

    def is_chicago(c):
        return isinstance(c, str) and ("CHICAGO" in c or SequenceMatcher(None, c, "CHICAGO").ratio() >= 0.8)

    chicago_zip = d.zip.astype("string").str.startswith("606").fillna(False)
    new = up.where(~up.map(is_chicago).astype(bool), "CHICAGO")
    new = new.where(~(chicago_zip & (new.isna() | (new.str.len() < 4))), "CHICAGO")
    d["city"] = new
    n, b, a = _example(old, new)
    typos = old[(new == "CHICAGO") & old.notna() & (old.str.upper() != "CHICAGO")]
    if len(typos):
        b = typos.value_counts().index[0]          # show a real typo, not just a change of case
    log("Standardize Chicago spellings in city", n, b, a, "Fuzzy match to CHICAGO, or a 606xx ZIP")
    d["outside_chicago"] = d.city.ne("CHICAGO") & d.city.notna()
    log("Flag addresses outside Chicago", d.outside_chicago.sum(), note="Kept, but flagged (e.g. EVANSTON, OAK PARK)")
    return d


def fill_state(d):
    old = d.state.copy()
    d["state"] = d.state.where(~(d.state.isna() & (d.city == "CHICAGO")), "IL")
    n, b, a = _example(old, d.state)
    log("Fill missing state for Chicago addresses", n, b, a)
    return d


def fix_zip(d):
    old = d.zip.copy()
    d["zip"] = d.zip.astype("Int64").astype("string").str.zfill(5)
    log("ZIP code as 5-character text", old.notna().sum(), old.dropna().iloc[0], d.zip.dropna().iloc[0], "Was read as a number (60601.0)")
    return d


FACILITY_GROUPS = [   # first match wins; checked on the upper-case facility type
    ("Daycare & children's services", r"ADULT DAY|SENIOR DAY", True),   # exclusion handled below
    ("Daycare & children's services", r"DAY ?CARE|CHILD|PRESCHOOL|NURSERY", False),
    ("School", r"SCHOOL|SHCOOL|CHARTER|COLLEGE|UNIVERSITY|ACADEMY", False),
    ("Care home, hospital & senior meals", r"LONG TERM|NURSING|HOSPITAL|ASSISTED|SENIOR|ADULT|GOLDEN DINER|REHAB|HOSPICE|SHELTER", False),
    ("Mobile vendor", r"MOBIL|TRUCK|CART|PUSHCART|VENDOR", False),
    ("Bakery", r"BAKERY|PASTRY|DONUT|DOUGHNUT", False),
    ("Bar & liquor", r"LIQUOR|TAVERN|\bBAR\b|NIGHT ?CLUB|LOUNGE|BREW|WINE", False),
    ("Grocery & convenience", r"GROCERY|CONVENIEN|FOOD MART|MARKET|GAS STATION|DOLLAR|PHARMACY|DRUG", False),
    ("Catering & events", r"CATER|BANQUET|EVENT|FESTIVAL", False),
    ("Shared kitchen", r"SHARED KITCHEN|COMMI|INCUBATOR", False),
    ("Wholesale & processing", r"WHOLESALE|WAREHOUSE|DISTRIBUT|SLAUGHTER|PROCESS|PACKING|ROASTER", False),
    ("Restaurant & café", r"RESTAURANT|CAFE|COFFEE|DINER|GRILL|TEA|JUICE|SHAKE|ICE CREAM|DESSERT|KIOSK|HOT DOG|CANDY|SMOOTHIE|HERBAL", False),
]


def group_facility(d):
    """183 facility-type spellings -> 12 groups."""
    up = d.facility_type.str.upper()
    grp = pd.Series(pd.NA, index=d.index, dtype="string")
    for name, pat, is_exclusion in FACILITY_GROUPS:
        hit = up.str.contains(pat, regex=True, na=False) & grp.isna()
        if is_exclusion:   # adult/senior day care belongs with care homes, not children
            grp[hit] = "Care home, hospital & senior meals"
        else:
            grp[hit] = name
    grp[grp.isna() & up.notna()] = "Other"
    grp[up.isna()] = "Unknown"
    d["facility_group"] = grp
    log("Group facility types", up.notna().sum(), f"{d.facility_type.nunique()} spellings",
        f"{grp.nunique()} groups", "Keyword rules; the original type is kept")
    return d


def parse_risk(d):
    """'Risk 1 (High)' -> risk_level 1 / risk 'High'; 'All' has no level."""
    m = d.risk.str.extract(r"Risk (\d) \((\w+)\)")
    d["risk_level"] = pd.to_numeric(m[0]).astype("Int64")
    old = d.risk.copy()
    d["risk"] = m[1].astype("string")
    log("Split risk into level and label", old.notna().sum(), old.dropna().iloc[0], f"{d.risk_level.dropna().iloc[0]} / {d.risk.dropna().iloc[0]}",
        f"{int((old == 'All').sum())} rows say 'All' and become missing")
    return d


def classify_inspection(d):
    """Inspection type -> base reason + a re-inspection flag. Results that are
    not an inspection outcome (no entry, out of business ...) are flagged."""
    t = d.inspection_type.str.upper()
    d["reinspection"] = t.str.contains("RE-INSP|REINSP", regex=True, na=False)
    base = (t.str.replace(r"\s*RE-?INSPECTION", "", regex=True)
             .str.replace("SHORT FORM COMPLAINT", "COMPLAINT").str.replace("SUSPECTED FOOD POISONING", "FOOD POISONING")
             .str.title())
    d["inspection_reason"] = base
    log("Split inspection type into reason + re-inspection flag", d.reinspection.sum(),
        "Canvass Re-Inspection", "Canvass + re-inspection")
    outcome = d.results.isin(["Pass", "Pass w/ Conditions", "Fail"])
    d["completed"] = outcome & ~t.str.contains("NON-INSPECTION|NOT READY|CONSULTATION", regex=True, na=False)
    d["failed"] = d.results.eq("Fail") & d.completed
    log("Flag visits that were not a completed inspection", (~d.completed).sum(),
        note="No entry, out of business, not ready, non-inspections: kept, but out of pass/fail rates")
    return d


def name_key(d):
    """One key per business name: MCDONALD'S, McDonald's Restaurant #14173 -> MCDONALDS."""
    up = d.dba_name.str.upper()
    k = (up.str.replace(r"[’'`]", "", regex=True)
           .str.replace(r"\(.*?\)", " ", regex=True)
           .str.replace(r"#\s*\w+|\bNO\.?\s*\d+\b|\bSTORE\s*\d+\b", " ", regex=True)
           .str.replace(r"[^A-Z0-9& ]", " ", regex=True)
           .str.replace(r"\b(INC|LLC|CORP|CO|LTD|THE|RESTAURANT|REST)\b", " ", regex=True)
           .str.replace(r"\b\d{3,}[A-Z]?\b", " ", regex=True)    # store numbers (keeps the 7 of 7-ELEVEN)
           .str.replace(r"\s+", " ", regex=True).str.strip()
           .str.replace(r"\s[A-Z]$", "", regex=True))            # a stray store letter left at the end
    d["business_key"] = k.where(k.str.len() > 0, up)
    # display name: the most common spelling under each key, without its store number
    plain = d.dba_name.str.replace(r"\s*(#\s*\w+|\b\d{3,}[A-Za-z]?\b).*$", "", regex=True).str.strip()
    plain = plain.where(plain.str.len() > 0, d.dba_name)
    disp = plain.groupby(d.business_key).agg(lambda s: s.value_counts().index[0])
    d["business_name"] = d.business_key.map(disp)
    log("Match spellings of the same business name", (d.dba_name != d.business_name).sum(),
        "McDONALD'S RESTAURANT # 14173", "MCDONALD'S",
        f"{d.dba_name.nunique():,} names -> {d.business_key.nunique():,} businesses")
    return d


def fill_coordinates(d):
    """Missing latitude/longitude: borrow them from another visit to the same address."""
    miss = d.latitude.isna()
    ref = d[~miss].groupby("address")[["latitude", "longitude"]].first()
    fill = d.loc[miss, "address"].map(ref.latitude)
    d.loc[miss, "latitude"] = fill
    d.loc[miss, "longitude"] = d.loc[miss, "address"].map(ref.longitude)
    log("Fill missing coordinates from the same address", fill.notna().sum(),
        note=f"{int(miss.sum())} missing; the rest have no other visit with coordinates")
    return d


def fix_license(d):
    bad = d.license_.isna() | (d.license_ == 0)
    d["license"] = d.license_.astype("Int64").astype("string").where(~bad)
    log("License number 0 or missing -> missing", bad.sum(), "0", "<missing>")
    return d


def parse_dates(d):
    d["inspection_date"] = pd.to_datetime(d.inspection_date).dt.date
    log("Dates as dates (not text with a time)", len(d), "2024-01-02T00:00:00.000", "2024-01-02")
    return d


RULES = [trim_text, parse_dates, fix_zip, fix_city, fill_state, fix_license, parse_risk,
         group_facility, classify_inspection, name_key, fill_coordinates]

COLUMNS = ["inspection_id", "inspection_date", "business_name", "dba_name", "aka_name", "business_key",
           "license", "facility_type", "facility_group", "risk_level", "risk", "address", "city", "state",
           "zip", "outside_chicago", "latitude", "longitude", "inspection_type", "inspection_reason",
           "reinspection", "results", "completed", "failed", "violation_count"]


# ------------------------------------------------------------------ violations
VIOL = re.compile(r"(?:^|\|\s*)(\d{1,2})\.\s+(.*?)(?:\s+-\s+Comments:\s*(.*?))?(?=\s*\|\s*\d{1,2}\.\s|$)", re.S)


def parse_violations(d):
    """'55. PHYSICAL FACILITIES ... - Comments: ... | 47. ...' -> one row per violation."""
    rows = []
    for iid, text in zip(d.inspection_id, d.violations):
        if isinstance(text, str):
            for num, desc, comment in VIOL.findall(text):
                rows.append((iid, int(num), desc.strip(), (comment or "").strip()))
    v = pd.DataFrame(rows, columns=["inspection_id", "violation_number", "description", "comment"])
    # one official description per number (the most common wording)
    v["description"] = v.violation_number.map(v.groupby("violation_number").description.agg(lambda s: s.value_counts().index[0]))
    return v


def clean_frame(raw):
    """The full pipeline. Returns (inspections, violations, log)."""
    LOG.clear()
    d = raw.copy()
    n0 = len(d)
    for rule in RULES:
        d = rule(d)
    v = parse_violations(d)
    d["violation_count"] = d.inspection_id.map(v.groupby("inspection_id").size()).fillna(0).astype(int)
    texts = d.violations.notna().sum()
    log("Split violation text into one row per violation", len(v), "55. PHYSICAL FACILITIES ... | 47. ...",
        "inspection_id, number, description, comment", f"From {texts:,} inspections with violation text")
    # checks: nothing lost, ids unique, every violation belongs to an inspection
    assert len(d) == n0, "rows lost"
    assert d.inspection_id.is_unique, "duplicate inspection ids"
    assert v.inspection_id.isin(d.inspection_id).all()
    assert (d.violations.str.count(r"\|").fillna(-1) + 1).clip(lower=0).sum() == len(v), "violation split mismatch"
    return d[COLUMNS], v, pd.DataFrame(LOG)


if __name__ == "__main__":
    import os
    files = sorted(glob.glob("data/raw/inspections_*.csv"))
    raw = pd.concat([pd.read_csv(f, low_memory=False) for f in files]).drop_duplicates("inspection_id")
    ins, vio, lg = clean_frame(raw)
    os.makedirs("data/clean", exist_ok=True)
    ins.to_csv("data/clean/inspections.csv", index=False)
    vio.to_csv("data/clean/violations.csv", index=False)
    lg.to_csv("data/clean/cleaning_log.csv", index=False)
    pd.set_option("display.width", 220); pd.set_option("display.max_colwidth", 60)
    print(lg)
    print(ins.facility_group.value_counts())
    print(ins.shape, vio.shape)
