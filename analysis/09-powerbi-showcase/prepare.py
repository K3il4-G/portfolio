"""Clean UCI Online Retail II and export a star schema for Power BI.

Input : data/raw/online_retail_II.xlsx (run get_data.py first)
Output: powerbi/*.csv  and  results/summary.json

Fiscal year runs December to November, so the data gives two full years:
FY2010 = Dec 2009 - Nov 2010, FY2011 = Dec 2010 - Nov 2011.
The 9 days of December 2011 are left out (a partial month).
"""
import json, pathlib, re
import pandas as pd

HERE = pathlib.Path(__file__).parent
RAW = HERE / "data" / "raw"
OUT = HERE / "powerbi"
RES = HERE / "results"
RES.mkdir(exist_ok=True)

START, END = pd.Timestamp("2009-12-01"), pd.Timestamp("2011-12-01")  # END exclusive

# Codes that are not products: postage, fees, manual adjustments, tests, vouchers
NON_PRODUCT = re.compile(
    r"^(POST|DOT|M|m|C2|C3|D|S|B|BANK CHARGES|ADJUST\d*|AMAZONFEE|PADS|CRUK|TEST\d+|GIFT|gift_.*)$")

COUNTRY_NAME = {"EIRE": "Ireland", "RSA": "South Africa", "USA": "United States",
                "Korea": "South Korea", "European Community": "Europe (unspecified)",
                "Unspecified": "Unknown"}
EUROPE = {"Ireland", "Germany", "France", "Netherlands", "Spain", "Switzerland", "Belgium",
          "Portugal", "Channel Islands", "Italy", "Norway", "Sweden", "Cyprus", "Finland",
          "Austria", "Denmark", "Greece", "Poland", "Malta", "Iceland", "Lithuania",
          "Czech Republic", "Europe (unspecified)"}


def load():
    pq = RAW / "online_retail_II.parquet"
    if pq.exists():
        return pd.read_parquet(pq)
    sheets = pd.read_excel(RAW / "online_retail_II.xlsx", sheet_name=None,
                           dtype={"Invoice": str, "StockCode": str, "Description": str})
    df = pd.concat(sheets.values(), ignore_index=True)
    df.to_parquet(pq)
    return df


def region(c):
    if c == "United Kingdom":
        return "United Kingdom"
    if c == "Unknown":
        return "Unknown"
    return "Europe" if c in EUROPE else "Rest of world"


def main():
    raw = load()
    log = []
    def step(name, before, after, note):
        log.append({"step": name, "rows_before": int(before), "rows_after": int(after),
                    "removed": int(before - after), "note": note})

    df = raw.rename(columns={"Invoice": "invoice", "StockCode": "stock_code",
                             "Description": "description", "Quantity": "quantity",
                             "InvoiceDate": "invoice_datetime", "Price": "unit_price",
                             "Customer ID": "customer_id", "Country": "country"})
    n0 = len(df)

    n = len(df); df = df.drop_duplicates(); step("Exact duplicate lines", n, len(df), "Same invoice, product, quantity, time and price twice")
    n = len(df); df = df[(df.invoice_datetime >= START) & (df.invoice_datetime < END)]
    step("Keep Dec 2009 - Nov 2011", n, len(df), "Drops the partial month of Dec 2011")
    n = len(df); df = df[~df.stock_code.str.match(NON_PRODUCT)]
    step("Non-product codes", n, len(df), "Postage, fees, manual adjustments, tests, vouchers")
    n = len(df); df = df[~df.invoice.str.startswith("A")]
    step("Bad-debt adjustments", n, len(df), "Invoices starting with A")

    df["stock_code"] = df.stock_code.str.strip().str.upper()   # 85123a and 85123A are one product
    df["country"] = df.country.replace(COUNTRY_NAME)
    df["customer_id"] = df.customer_id.astype("Int64")
    df["date"] = df.invoice_datetime.dt.normalize()

    is_cancel = df.invoice.str.startswith("C")
    returns = df[is_cancel & (df.quantity < 0) & (df.unit_price > 0)].copy()
    sales = df[~is_cancel].copy()
    n = len(sales); sales = sales[(sales.quantity > 0) & (sales.unit_price > 0)]
    step("Zero price or negative quantity (not a cancellation)", n, len(sales),
         "Stock write-offs and notes like 'damaged' with no sale value")
    step("Cancellation lines moved to returns", int(is_cancel.sum()), 0,
         f"{len(returns):,} return lines kept in fact_returns")

    sales["revenue"] = (sales.quantity * sales.unit_price).round(2)
    returns["quantity"] = -returns.quantity
    returns["return_value"] = (returns.quantity * returns.unit_price).round(2)

    # ---- dim_product: most common description among sales lines
    desc = (sales.assign(d=sales.description.str.strip().str.upper().str.replace(r"\s+", " ", regex=True))
            .groupby(["stock_code", "d"]).size().reset_index(name="n")
            .sort_values(["stock_code", "n"], ascending=[True, False])
            .drop_duplicates("stock_code"))
    prod = desc[["stock_code", "d"]].rename(columns={"d": "product"})
    # codes seen only in returns
    extra = sorted(set(returns.stock_code) - set(prod.stock_code))
    if extra:
        rd = returns[returns.stock_code.isin(extra)].groupby("stock_code").description.agg(
            lambda s: s.dropna().str.strip().str.upper().mode().iat[0] if s.notna().any() else "UNKNOWN")
        prod = pd.concat([prod, rd.reset_index().rename(columns={"description": "product"})])
    pstats = sales.groupby("stock_code").agg(median_price=("unit_price", "median"))
    prod = prod.merge(pstats, on="stock_code", how="left")
    prod["price_band"] = pd.cut(prod.median_price.fillna(0), [-1, 1, 2.5, 5, 10, 1e9],
                                labels=["Under £1", "£1-2.50", "£2.50-5", "£5-10", "£10+"]).astype(str)
    prod["price_band_order"] = prod.price_band.map({"Under £1": 1, "£1-2.50": 2, "£2.50-5": 3, "£5-10": 4, "£10+": 5})
    # same product name on two codes: make the label unique
    dup = prod["product"].duplicated(keep=False)
    prod.loc[dup, "product"] = prod.loc[dup, "product"] + " (" + prod.loc[dup, "stock_code"] + ")"
    prod = prod.drop(columns="median_price")

    # ---- dim_customer
    known = sales[sales.customer_id.notna()]
    cust = known.groupby("customer_id").agg(first_purchase=("date", "min"), last_purchase=("date", "max"),
                                            orders=("invoice", "nunique"))
    home = known.groupby(["customer_id", "country"]).revenue.sum().reset_index() \
        .sort_values("revenue", ascending=False).drop_duplicates("customer_id").set_index("customer_id").country
    cust["home_country"] = home
    cust["first_fiscal_year"] = cust.first_purchase.apply(lambda d: f"FY{d.year + (1 if d.month == 12 else 0)}")
    cust = cust.reset_index()
    # returns from customers with no sale in the window still need a row
    rc = set(returns.customer_id.dropna()) - set(cust.customer_id)
    if rc:
        cust = pd.concat([cust, pd.DataFrame({"customer_id": sorted(rc)})], ignore_index=True)
    cust["customer_id"] = cust.customer_id.astype("Int64")

    # ---- dim_country
    countries = sorted(set(sales.country) | set(returns.country))
    dc = pd.DataFrame({"country": countries})
    dc["region"] = dc.country.map(region)
    dc["region_order"] = dc.region.map({"United Kingdom": 1, "Europe": 2, "Rest of world": 3, "Unknown": 4})

    # ---- dim_date
    dates = pd.DataFrame({"date": pd.date_range(START, END - pd.Timedelta(days=1), freq="D")})
    dates["month_start"] = dates.date.dt.to_period("M").dt.start_time
    dates["month_name"] = dates.date.dt.strftime("%b")
    dates["fiscal_year"] = "FY" + (dates.date.dt.year + (dates.date.dt.month == 12)).astype(str)
    dates["fiscal_month_number"] = (dates.date.dt.month % 12) + 1      # Dec = 1 ... Nov = 12
    dates["month_label"] = dates.date.dt.strftime("%b %Y")
    dates["weekday"] = dates.date.dt.strftime("%a")
    dates["weekday_number"] = dates.date.dt.day_of_week + 1

    # ---- facts (one row per invoice line, merged when the same product repeats on an invoice)
    keys = ["invoice", "date", "stock_code", "customer_id", "country", "unit_price"]
    fs = sales.groupby(keys, dropna=False).agg(quantity=("quantity", "sum"), revenue=("revenue", "sum")).reset_index()
    fs["revenue"] = fs.revenue.round(2)
    fr = returns.groupby(keys, dropna=False).agg(quantity=("quantity", "sum"), return_value=("return_value", "sum")).reset_index()
    fr["return_value"] = fr.return_value.round(2)
    fr = fr.rename(columns={"invoice": "credit_note"})

    OUT.mkdir(exist_ok=True)
    fmt = {"date_format": "%Y-%m-%d"}
    fs[["invoice", "date", "stock_code", "customer_id", "country", "quantity", "unit_price", "revenue"]] \
        .to_csv(OUT / "fact_sales.csv", index=False, **fmt)
    fr[["credit_note", "date", "stock_code", "customer_id", "country", "quantity", "unit_price", "return_value"]] \
        .to_csv(OUT / "fact_returns.csv", index=False, **fmt)
    prod.to_csv(OUT / "dim_product.csv", index=False)
    cust[["customer_id", "home_country", "first_purchase", "last_purchase", "orders", "first_fiscal_year"]] \
        .to_csv(OUT / "dim_customer.csv", index=False, **fmt)
    dc.to_csv(OUT / "dim_country.csv", index=False)
    dates.to_csv(OUT / "dim_date.csv", index=False, **fmt)
    pd.DataFrame(log).to_csv(RES / "cleaning_log.csv", index=False)

    # ---- expected numbers (for the guide's check table and the project page)
    fs["fy"] = "FY" + (fs.date.dt.year + (fs.date.dt.month == 12)).astype(str)
    fr["fy"] = "FY" + (fr.date.dt.year + (fr.date.dt.month == 12)).astype(str)
    s = {"raw_rows": n0, "sales_rows": len(fs), "return_rows": len(fr),
         "products": len(prod), "customers": int(cust.first_purchase.notna().sum()), "countries": len(dc)}
    for fy in ["FY2010", "FY2011"]:
        a, r = fs[fs.fy == fy], fr[fr.fy == fy]
        gross = a.revenue.sum(); ret = r.return_value.sum()
        k = a[a.customer_id.notna()]
        new_ids = set(cust.customer_id[cust.first_fiscal_year == fy])
        s[fy] = {"gross_sales": round(gross, 2), "returns": round(ret, 2), "net_revenue": round(gross - ret, 2),
                 "orders": a.invoice.nunique(), "units": int(a.quantity.sum()),
                 "aov": round(gross / a.invoice.nunique(), 2),
                 "customers": int(k.customer_id.nunique()),
                 "guest_share": round(a[a.customer_id.isna()].revenue.sum() / gross, 4),
                 "return_rate": round(ret / gross, 4),
                 "uk_share": round(a[a.country == "United Kingdom"].revenue.sum() / gross, 4),
                 "new_customers": int(k.customer_id[k.customer_id.isin(new_ids)].nunique()),
                 "new_customer_sales": round(k[k.customer_id.isin(new_ids)].revenue.sum(), 2)}
    m = fs.groupby(fs.date.dt.to_period("M")).revenue.sum()
    s["monthly_gross"] = {str(k): round(v, 2) for k, v in m.items()}
    f11 = fs[fs.fy == "FY2011"]
    r11 = fr[fr.fy == "FY2011"].groupby("stock_code").return_value.sum()
    net11 = f11.groupby("stock_code").revenue.sum().sub(r11, fill_value=0)
    s["top_products_FY2011_net"] = net11.nlargest(10).round(2) \
        .rename(index=prod.set_index("stock_code")["product"]).to_dict()
    s["top_countries_FY2011"] = f11.groupby("country").revenue.sum().nlargest(10).round(2).to_dict()
    (RES / "summary.json").write_text(json.dumps(s, indent=2, default=str), encoding="utf-8")
    print(pd.DataFrame(log).to_string(index=False))
    print(json.dumps(s, indent=1, default=str))


if __name__ == "__main__":
    main()
