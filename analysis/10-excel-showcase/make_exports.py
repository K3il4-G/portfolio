"""Excel showcase kit: raw monthly export files + expected numbers.

Reads the Online Retail II download from ../09-powerbi-showcase/data/raw
(run that folder's get_data.py first). Writes:
  monthly-exports/online-retail-YYYY-MM.csv   raw lines, as the shop's system exports them (Dec 2010 - Oct 2011)
  new-month/online-retail-2011-11.csv         November, to add later and show the refresh
  results/expected.json                       the numbers the workbook should show
"""
import json, pathlib, re
import pandas as pd

HERE = pathlib.Path(__file__).parent
SRC = HERE.parent / "09-powerbi-showcase" / "data" / "raw"
NON_PRODUCT = re.compile(
    r"^(POST|DOT|M|m|C2|C3|D|S|B|BANK CHARGES|ADJUST\d*|AMAZONFEE|PADS|CRUK|TEST\d+|GIFT|gift_.*)$")
BANDS = [("A", 0.80), ("B", 0.95), ("C", 10.0)]
THRESHOLDS = [0, 50, 100, 250, 500, 1000, 2000]


def load():
    pq = SRC / "online_retail_II.parquet"
    if pq.exists():
        return pd.read_parquet(pq)
    sheets = pd.read_excel(SRC / "online_retail_II.xlsx", sheet_name=None,
                           dtype={"Invoice": str, "StockCode": str, "Description": str})
    return pd.concat(sheets.values(), ignore_index=True)


def clean(raw, exclude):
    """Same steps as the Power Query query qClean."""
    df = raw.drop_duplicates()
    df = df[~df.StockCode.isin(exclude) & ~df.Invoice.str.startswith("A")].copy()
    df["StockCode"] = df.StockCode.str.strip().str.upper()
    df["type"] = df.Invoice.str.startswith("C").map({True: "Return", False: "Sale"})
    keep = ((df.type == "Sale") & (df.Quantity > 0) & (df.Price > 0)) | \
           ((df.type == "Return") & (df.Quantity < 0) & (df.Price > 0))
    df = df[keep].copy()
    df["month"] = df.InvoiceDate.dt.to_period("M").dt.start_time
    df["units"] = df.Quantity                      # returns stay negative
    df["net_value"] = df.Quantity * df.Price       # so a plain sum is net of returns
    return df


def summarize(df):
    p = df.groupby("StockCode").agg(units=("units", "sum"), net_value=("net_value", "sum"))
    p["sales"] = df[df.type == "Sale"].groupby("StockCode").net_value.sum()
    p["returns"] = -df[df.type == "Return"].groupby("StockCode").net_value.sum()
    p = p.fillna(0).reset_index().sort_values(["net_value", "StockCode"], ascending=[False, True]).set_index("StockCode")
    total = p.net_value.sum()
    p["cum_share"] = p.net_value.cumsum() / total
    p["class"] = p.cum_share.apply(lambda c: next(k for k, up in BANDS if c <= up))
    out = {"lines_in_files": None, "clean_lines": len(df), "products": len(p),
           "gross_sales": round(df[df.type == "Sale"].net_value.sum(), 2),
           "returns": round(-df[df.type == "Return"].net_value.sum(), 2),
           "net_revenue": round(total, 2)}
    for k in "ABC":
        c = p[p["class"] == k]
        out[f"class_{k}"] = {"products": len(c), "share_of_products": round(len(c) / len(p), 4),
                             "net_value": round(c.net_value.sum(), 2), "share_of_revenue": round(c.net_value.sum() / total, 4)}
    out["scenario"] = [{"min_revenue": t, "products_below": int((p.net_value < t).sum()),
                        "share_of_products": round((p.net_value < t).mean(), 4),
                        "revenue_at_risk": round(p.net_value[p.net_value < t].sum(), 2),
                        "share_of_revenue": round(p.net_value[p.net_value < t].sum() / total, 4)} for t in THRESHOLDS]
    out["tblMonthly_rows"] = int(df.groupby(["month", "StockCode", "type"]).ngroups)
    out["negative_or_zero_net"] = int((p.net_value <= 0).sum())
    out["top5"] = p.net_value.head(5).round(2).to_dict()
    m = df.groupby(["month"]).net_value.sum()
    out["monthly_net"] = {str(k.date()): round(v, 2) for k, v in m.items()}
    card = df[df.StockCode == "85123A"]
    out["card_85123A"] = {"rank": int(p.index.get_loc("85123A")) + 1, "class": p.loc["85123A", "class"],
                          "net_value": round(p.loc["85123A", "net_value"], 2), "units": int(p.loc["85123A", "units"]),
                          "return_rate": round(p.loc["85123A", "returns"] / p.loc["85123A", "sales"], 4),
                          "monthly": {str(k.date()): round(v, 2) for k, v in card.groupby("month").net_value.sum().items()}}
    return out, p


def main():
    raw = load()
    raw = raw[(raw.InvoiceDate >= "2010-12-01") & (raw.InvoiceDate < "2011-12-01")].copy()
    raw["Customer ID"] = raw["Customer ID"].astype("Int64")
    exclude = sorted(c for c in raw.StockCode.dropna().unique() if NON_PRODUCT.match(c))

    exp_dir, new_dir, res = HERE / "monthly-exports", HERE / "new-month", HERE / "results"
    for d in (exp_dir, new_dir, res):
        d.mkdir(exist_ok=True)
    month = raw.InvoiceDate.dt.to_period("M")
    for per, part in raw.groupby(month):
        folder = new_dir if str(per) == "2011-11" else exp_dir
        part.to_csv(folder / f"online-retail-{per}.csv", index=False, date_format="%Y-%m-%d %H:%M:%S")

    first11 = raw[raw.InvoiceDate < "2011-11-01"]
    e11, _ = summarize(clean(first11, exclude)); e11["lines_in_files"] = len(first11)
    e12, p = summarize(clean(raw, exclude)); e12["lines_in_files"] = len(raw)
    out = {"exclude_codes": exclude, "dec_to_oct": e11, "dec_to_nov": e12}
    (res / "expected.json").write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    print(json.dumps(out, indent=1, default=str))
    print(p.net_value.describe())


if __name__ == "__main__":
    main()
