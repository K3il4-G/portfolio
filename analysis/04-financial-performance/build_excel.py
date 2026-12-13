"""Step 5: the Excel version of the analysis, with live formulas.

Writes excel/AdventureWorks-profitability.xlsx. Every calculated column is
an Excel formula (margins, variances, rankings, running totals, the
forecast), so the workbook can be checked and reused, not just read.
"""
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from analyze import DATA, bike_models, forecast

HERE = Path(__file__).resolve().parent
OUT = HERE / "excel" / "AdventureWorks-profitability.xlsx"
OUT.parent.mkdir(exist_ok=True)

NAVY = "1E3A5F"
HEAD = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor=NAVY)
INPUT_FILL = PatternFill("solid", fgColor="EEF4FB")
TOTAL_FONT = Font(bold=True)
THIN = Border(top=Side(style="thin", color="999999"))
RED_FONT = Font(color="C0392B")
GREEN_FONT = Font(color="1E7B4F")
USD = '#,##0;[Red]-#,##0'
PCT = '0.0%;[Red]-0.0%'

wb = Workbook()


def header(ws, row, names, widths=None):
    for j, n in enumerate(names, 1):
        c = ws.cell(row=row, column=j, value=n)
        c.font, c.fill = HEAD, HEAD_FILL
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    if widths:
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
    ws.row_dimensions[row].height = 30


def title(ws, text, note):
    ws["A1"] = text
    ws["A1"].font = Font(bold=True, size=14, color=NAVY)
    ws["A2"] = note
    ws["A2"].font = Font(italic=True, color="666666")


# ------------------------------------------------------------------ Read me
ws = wb.active
ws.title = "Read me"
ws.column_dimensions["A"].width = 110
lines = [
    ("AdventureWorks: Financial Performance & Profitability", Font(bold=True, size=16, color=NAVY)),
    ("Keila Payares · Portfolio project", Font(italic=True, color="666666")),
    ("", None),
    ("Data: Microsoft's AdventureWorks data warehouse sample (MIT license). AdventureWorks is a fictional bike maker.", None),
    ("Period: January 2011 to November 2013 (the months both sales channels have complete data). Amounts in US dollars.", None),
    ("", None),
    ("Sheets", Font(bold=True)),
    ("P&L by channel: sales, product cost and freight by channel and year; margins are formulas.", None),
    ("Bike pricing: price paid by resellers vs standard cost, per bike model, and the price needed to break even.", None),
    ("Resellers: profit after freight for each of the 635 resellers, ranked, with a running total (the whale curve).", None),
    ("Budget vs Actual: the 2011 general ledger for USA Operations, by account, with variances and a P&L summary built with SUMIFS.", None),
    ("Forecast: monthly sales and a 3-month run-rate forecast for the next six months, with its likely range.", None),
    ("", None),
    ("Blue cells are inputs taken from the data; everything else is calculated by Excel formulas.", None),
    ("Built with Python (openpyxl) from the SQL results in analysis/04-financial-performance.", None),
]
for i, (t, f) in enumerate(lines, 1):
    ws.cell(row=i, column=1, value=t)
    if f:
        ws.cell(row=i, column=1).font = f

# ----------------------------------------------------------- P&L by channel
ws = wb.create_sheet("P&L by channel")
title(ws, "Profit and loss by sales channel", "Gross profit = sales − product cost. Profit after freight = gross profit − freight.")
p = pd.read_csv(DATA / "profitability.csv")
cy = p.groupby(["channel", "year"])[["sales", "product_cost", "freight"]].sum().reset_index()
cols = ["Channel", "Year", "Sales", "Product cost", "Gross profit", "Gross margin", "Freight",
        "Profit after freight", "Margin after freight"]
header(ws, 4, cols, [12, 8, 15, 15, 15, 12, 13, 17, 14])
r = 5
for _, row in cy.iterrows():
    ws.cell(r, 1, row.channel)
    ws.cell(r, 2, int(row.year))
    for j, k in [(3, "sales"), (4, "product_cost"), (7, "freight")]:
        c = ws.cell(r, j, round(float(row[k]), 2))
        c.fill, c.number_format = INPUT_FILL, USD
    ws.cell(r, 5, f"=C{r}-D{r}").number_format = USD
    ws.cell(r, 6, f"=IF(C{r}=0,\"\",E{r}/C{r})").number_format = PCT
    ws.cell(r, 8, f"=E{r}-G{r}").number_format = USD
    ws.cell(r, 9, f"=IF(C{r}=0,\"\",H{r}/C{r})").number_format = PCT
    r += 1
last = r - 1
r += 1
for ch in ["Online", "Reseller"]:
    ws.cell(r, 1, f"{ch} total").font = TOTAL_FONT
    for j, colL in [(3, "C"), (4, "D"), (7, "G")]:
        ws.cell(r, j, f"=SUMIFS({colL}$5:{colL}${last},$A$5:$A${last},\"{ch}\")").number_format = USD
    ws.cell(r, 5, f"=C{r}-D{r}").number_format = USD
    ws.cell(r, 6, f"=E{r}/C{r}").number_format = PCT
    ws.cell(r, 8, f"=E{r}-G{r}").number_format = USD
    ws.cell(r, 9, f"=H{r}/C{r}").number_format = PCT
    r += 1
ws.cell(r, 1, "Company").font = TOTAL_FONT
for j in [3, 4, 5, 7, 8]:
    L = get_column_letter(j)
    c = ws.cell(r, j, f"=SUM({L}{r-2}:{L}{r-1})")
    c.number_format, c.font, c.border = USD, TOTAL_FONT, THIN
ws.cell(r, 6, f"=E{r}/C{r}").number_format = PCT
ws.cell(r, 9, f"=H{r}/C{r}").number_format = PCT
ws.cell(r + 1, 1, "Reseller share of sales")
ws.cell(r + 1, 3, f"=C{r-1}/C{r}").number_format = PCT
ws.freeze_panes = "A5"

# ------------------------------------------------------------- Bike pricing
ws = wb.create_sheet("Bike pricing")
title(ws, "Reseller bikes: price vs standard cost, per model",
      "Break-even price covers the standard cost plus freight (freight assumption in cell C3).")
ws["A3"], ws["C3"] = "Freight as % of sales", 0.025
ws["C3"].number_format, ws["C3"].fill = "0.0%", INPUT_FILL
bm = bike_models()
header(ws, 5, ["Model", "Type", "Bikes sold", "Avg price", "Std cost", "Profit per bike", "Gross margin",
               "Break-even price", "Price change needed", "Profit given away"], [16, 15, 11, 12, 12, 14, 12, 15, 15, 16])
r = 6
for _, b in bm.iterrows():
    ws.cell(r, 1, b.model)
    ws.cell(r, 2, b.subcategory)
    for j, v, f in [(3, int(b.units), "#,##0"), (4, round(b.price, 2), USD), (5, round(b.cost, 2), USD)]:
        c = ws.cell(r, j, v)
        c.fill, c.number_format = INPUT_FILL, f
    ws.cell(r, 6, f"=D{r}-E{r}").number_format = USD
    ws.cell(r, 7, f"=F{r}/D{r}").number_format = PCT
    ws.cell(r, 8, f"=E{r}/(1-$C$3)").number_format = USD
    ws.cell(r, 9, f"=MAX(0,H{r}/D{r}-1)").number_format = PCT
    ws.cell(r, 10, f"=MAX(0,-F{r})*C{r}").number_format = USD
    r += 1
ws.cell(r, 1, "Total").font = TOTAL_FONT
ws.cell(r, 3, f"=SUM(C6:C{r-1})").number_format = "#,##0"
c = ws.cell(r, 10, f"=SUM(J6:J{r-1})")
c.number_format, c.font = USD, TOTAL_FONT
ws.cell(r + 1, 1, "Models sold below cost")
ws.cell(r + 1, 3, f"=COUNTIF(F6:F{r-1},\"<0\")")
ws.conditional_formatting.add(f"F6:G{r-1}", CellIsRule(operator="lessThan", formula=["0"], font=RED_FONT))
ws.freeze_panes = "A6"

# ---------------------------------------------------------------- Resellers
ws = wb.create_sheet("Resellers")
title(ws, "Profit after freight by reseller (whale curve)",
      "Sorted from most to least profitable. The running total peaks where the loss-makers start.")
rp = pd.read_csv(DATA / "reseller_profit.csv")
header(ws, 4, ["Reseller", "Type", "Country", "Orders", "Sales", "Gross profit", "Profit after freight",
               "Margin after freight", "Rank", "Running total", "Bikes share of sales", "Touring bikes share"],
       [30, 20, 15, 9, 14, 14, 16, 13, 8, 15, 13, 13])
r = 5
for _, x in rp.iterrows():
    ws.cell(r, 1, x.reseller)
    ws.cell(r, 2, x.business_type)
    ws.cell(r, 3, x.country)
    for j, v, f in [(4, int(x.orders), "#,##0"), (5, round(x.sales, 2), USD), (6, round(x.gross_profit, 2), USD),
                    (7, round(x.contribution, 2), USD), (11, round(x.bike_share, 4), "0%"), (12, round(x.touring_share, 4), "0%")]:
        c = ws.cell(r, j, v)
        c.fill, c.number_format = INPUT_FILL, f
    ws.cell(r, 8, f"=G{r}/E{r}").number_format = PCT
    ws.cell(r, 9, f"=RANK(G{r},$G$5:$G${4 + len(rp)})")
    ws.cell(r, 10, f"=SUM($G$5:G{r})").number_format = USD
    r += 1
last = r - 1
ws.conditional_formatting.add(f"G5:H{last}", CellIsRule(operator="lessThan", formula=["0"], font=RED_FONT))
s0 = last + 2
summary = [("Resellers", f"=COUNTA(A5:A{last})", "#,##0"),
           ("Profitable after freight", f"=COUNTIF(G5:G{last},\">0\")", "#,##0"),
           ("Losing money", f"=COUNTIF(G5:G{last},\"<=0\")", "#,##0"),
           ("Profit from profitable resellers", f"=SUMIF(G5:G{last},\">0\")", USD),
           ("Losses from the rest", f"=SUMIF(G5:G{last},\"<=0\")", USD),
           ("Total profit after freight", f"=SUM(G5:G{last})", USD),
           ("Peak of the running total", f"=MAX(J5:J{last})", USD)]
for i, (lbl, f, nf) in enumerate(summary):
    ws.cell(s0 + i, 1, lbl).font = TOTAL_FONT
    ws.cell(s0 + i, 7, f).number_format = nf
ws.auto_filter.ref = f"A4:L{last}"
ws.freeze_panes = "B5"

# --------------------------------------------------------- Budget vs Actual
ws = wb.create_sheet("Budget vs Actual")
title(ws, "Budget vs actual, USA Operations, 12 budget periods (Dec 2010 – Nov 2011)",
      "Sign: '+' adds to its P&L line, '−' is subtracted (returns and discounts reduce net sales).")
b = pd.read_csv(DATA / "budget_vs_actual.csv")
header(ws, 4, ["P&L line", "Group", "Account", "Sign", "Budget", "Actual", "Variance", "Variance %"],
       [20, 24, 26, 6, 14, 14, 14, 11])
r = 5
for _, x in b.iterrows():
    ws.cell(r, 1, x.pl_line)
    ws.cell(r, 2, x.line_group)
    ws.cell(r, 3, x.account)
    ws.cell(r, 4, x.sign)
    for j, v in [(5, round(x.budget, 2)), (6, round(x.actual, 2))]:
        c = ws.cell(r, j, v)
        c.fill, c.number_format = INPUT_FILL, USD
    ws.cell(r, 7, f"=F{r}-E{r}").number_format = USD
    ws.cell(r, 8, f"=IF(E{r}=0,\"\",G{r}/E{r})").number_format = PCT
    r += 1
last = r - 1
r += 1
ws.cell(r, 1, "Summary P&L").font = Font(bold=True, size=12, color=NAVY)
r += 1
header_row = r
for j, n in enumerate(["Line", "", "", "", "Budget", "Actual", "Variance", "Variance %", "Effect on profit"], 1):
    c = ws.cell(r, j, n)
    c.font, c.fill = HEAD, HEAD_FILL
ws.column_dimensions["I"].width = 16
rng = lambda L: f"{L}$5:{L}${last}"  # noqa: E731


def signed_sum(col, line):
    return (f"SUMIFS({rng(col)},{rng('A')},\"{line}\",{rng('D')},\"+\")"
            f"-SUMIFS({rng(col)},{rng('A')},\"{line}\",{rng('D')},\"-\")")


rows = [("Net sales", "Net Sales", True), ("Cost of sales", "Total Cost of Sales", False),
        ("Gross margin", None, True), ("Operating expenses", "Operating Expenses", False),
        ("Operating profit", None, True)]
pos = {}
for lbl, line, up_good in rows:
    r += 1
    pos[lbl] = r
    ws.cell(r, 1, lbl).font = TOTAL_FONT
    for col in ["E", "F"]:
        src = "E" if col == "E" else "F"
        if line:
            f = "=" + signed_sum(src, line)
        elif lbl == "Gross margin":
            f = f"={col}{pos['Net sales']}-{col}{pos['Cost of sales']}"
        else:
            f = f"={col}{pos['Gross margin']}-{col}{pos['Operating expenses']}"
        ws.cell(r, 5 if col == "E" else 6, f).number_format = USD
    ws.cell(r, 7, f"=F{r}-E{r}").number_format = USD
    ws.cell(r, 8, f"=G{r}/E{r}").number_format = PCT
    cond = f"G{r}>0" if up_good else f"G{r}<0"
    ws.cell(r, 9, f"=IF({cond},\"Favorable\",\"Unfavorable\")")
ws.conditional_formatting.add(f"I{header_row + 1}:I{r}", CellIsRule(operator="equal", formula=['"Unfavorable"'], font=RED_FONT))
ws.conditional_formatting.add(f"I{header_row + 1}:I{r}", CellIsRule(operator="equal", formula=['"Favorable"'], font=GREEN_FONT))
ws.freeze_panes = "A5"

# ----------------------------------------------------------------- Forecast
ws = wb.create_sheet("Forecast")
title(ws, "Monthly sales and the 6-month run-rate forecast",
      "Forecast = average of the last 3 months. The range applies the 10th/90th percentile errors of past forecasts (cells F3:F4).")
hist, fc, bt, score, info = forecast()
ws["E3"], ws["F3"] = "Error, 10th percentile", round(info["band_low_q"], 4)
ws["E4"], ws["F4"] = "Error, 90th percentile", round(info["band_high_q"], 4)
ws["E5"], ws["F5"] = "Recent gross margin", round(info["gm_rate_recent"], 4)
for c in ["F3", "F4", "F5"]:
    ws[c].number_format, ws[c].fill = PCT, INPUT_FILL
header(ws, 7, ["Month", "Online", "Resellers", "Total sales", "Forecast", "Low", "High", "Gross profit"],
       [11, 14, 14, 14, 14, 14, 14, 14])
r = 8
for _, x in hist.iterrows():
    ws.cell(r, 1, x.period)
    for j, v in [(2, round(x.online, 2)), (3, round(x.reseller, 2))]:
        c = ws.cell(r, j, v)
        c.fill, c.number_format = INPUT_FILL, USD
    ws.cell(r, 4, f"=B{r}+C{r}").number_format = USD
    r += 1
last_hist = r - 1
for _, x in fc.iterrows():
    ws.cell(r, 1, x.period)
    ws.cell(r, 5, f"=AVERAGE($D${last_hist - 2}:$D${last_hist})").number_format = USD
    ws.cell(r, 6, f"=E{r}/(1+$F$4)").number_format = USD
    ws.cell(r, 7, f"=E{r}/(1+$F$3)").number_format = USD
    ws.cell(r, 8, f"=E{r}*$F$5").number_format = USD
    r += 1
ws.cell(r, 1, "Next 6 months").font = TOTAL_FONT
for j in [5, 8]:
    L = get_column_letter(j)
    c = ws.cell(r, j, f"=SUM({L}{last_hist + 1}:{L}{r - 1})")
    c.number_format, c.font, c.border = USD, TOTAL_FONT, THIN
ws.freeze_panes = "A8"

wb.save(OUT)
print(f"Wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")
