"""Small tests for the cleaning rules: each builds a few messy rows and checks the result.
Run:  python test_clean.py   (no test framework needed)"""
import pandas as pd

from clean import clean_frame

RAW = pd.DataFrame({
    "inspection_id": [1, 2, 3, 4, 5],
    "dba_name": ["MCDONALD'S", "McDonald's Restaurant # 14173", "7-ELEVEN #33753H", "  Joe's   Pizza ", "STARBUCKS COFFEE #2370"],
    "aka_name": [None] * 5,
    "license_": [100.0, 0.0, 300.0, None, 500.0],
    "facility_type": ["Restaurant", "RESTAURANT", "convenience store", "DAYCARE (2 - 6 YEARS)", "ADULT DAYCARE"],
    "risk": ["Risk 1 (High)", "Risk 2 (Medium)", "All", None, "Risk 3 (Low)"],
    "address": ["1 N STATE ST"] * 5,
    "city": ["CCHICAGO", "312CHICAGO", None, "chicago.", "EVANSTON"],
    "state": ["IL", None, None, "IL", "IL"],
    "zip": [60601.0, 60601.0, 60601.0, 60602.0, 60201.0],
    "inspection_date": ["2026-11-03T00:00:00.000"] * 5,
    "inspection_type": ["Canvass", "Canvass Re-Inspection", "Complaint", "Non-Inspection", "License"],
    "results": ["Fail", "Pass", "Pass w/ Conditions", "No Entry", "Fail"],
    "violations": ["55. PHYSICAL FACILITIES - Comments: DIRTY FLOOR. | 38. INSECTS, RODENTS - Comments: MICE.",
                   None, "10. HANDWASHING SINKS - Comments: NO SOAP.", None, None],
    "latitude": [41.88, None, 41.88, 41.88, 42.04],
    "longitude": [-87.63, None, -87.63, -87.63, -87.68],
    "location": [None] * 5,
})

ins, vio, log = clean_frame(RAW)
r = ins.set_index("inspection_id")

assert (r.loc[[1, 2, 3, 4], "city"] == "CHICAGO").all(), "Chicago typos and a 606xx ZIP become CHICAGO"
assert r.loc[5, "city"] == "EVANSTON" and r.loc[5, "outside_chicago"], "real suburbs are kept and flagged"
assert r.loc[2, "state"] == "IL", "state filled for Chicago"
assert r.loc[1, "business_key"] == r.loc[2, "business_key"] == "MCDONALDS", "McDonald's spellings match"
assert r.loc[3, "business_key"] == "7 ELEVEN", "the 7 of 7-Eleven survives, the store number doesn't"
assert r.loc[5, "business_name"] == "STARBUCKS COFFEE", "display name drops the store number"
assert r.loc[4, "dba_name"] == "Joe's Pizza", "extra spaces removed"
assert r.loc[3, "facility_group"] == "Grocery & convenience"
assert r.loc[4, "facility_group"] == "Daycare & children's services"
assert r.loc[5, "facility_group"] == "Care home, hospital & senior meals", "adult day care is not a children's daycare"
assert r.loc[1, "risk_level"] == 1 and r.loc[1, "risk"] == "High"
assert pd.isna(r.loc[3, "risk_level"]), "'All' has no risk level"
assert pd.isna(r.loc[2, "license"]), "license 0 becomes missing"
assert r.loc[2, "reinspection"] and r.loc[2, "inspection_reason"] == "Canvass"
assert not r.loc[4, "completed"], "a non-inspection is not counted"
assert r.loc[1, "failed"] and not r.loc[3, "failed"]
assert r.loc[2, "latitude"] == 41.88, "coordinates borrowed from the same address"
assert r.loc[1, "zip"] == "60601"
assert len(vio) == 3 and vio[vio.inspection_id == 1].violation_number.tolist() == [55, 38]
assert vio.loc[vio.violation_number == 38, "comment"].item() == "MICE."
assert r.loc[1, "violation_count"] == 2 and r.loc[2, "violation_count"] == 0
print("All 21 checks passed.")
