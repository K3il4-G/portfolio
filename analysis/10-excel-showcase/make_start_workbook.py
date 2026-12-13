"""Build the starter workbook: settings, input cells and sheet layouts.
Queries, formulas, pivot and charts are added by hand in Excel (see excel/README.md)."""
import pathlib
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.workbook.defined_name import DefinedName

HERE = pathlib.Path(__file__).parent
OUT = HERE / "excel" / "product-range-review-START.xlsx"
OUT.parent.mkdir(exist_ok=True)

NAVY, INK2 = "1F3A5F", "666666"
INPUT = PatternFill("solid", fgColor="FFF4C2")
TITLE, H2, NOTE, BOLD = Font(size=16, bold=True, color=NAVY), Font(size=12, bold=True, color=NAVY), Font(italic=True, color=INK2), Font(bold=True)

EXCLUDE = [("AMAZONFEE", "Amazon fee"), ("B", "Bad debt adjustment"), ("BANK CHARGES", "Bank charges"),
           ("C2", "Carriage"), ("C3", "Carriage"), ("CRUK", "Charity commission"), ("D", "Discount"),
           ("DOT", "Dotcom postage"), ("M", "Manual adjustment"), ("m", "Manual adjustment"),
           ("PADS", "Price adjustment"), ("POST", "Postage"), ("S", "Samples"),
           ("ADJUST", "Adjustment"), ("ADJUST2", "Adjustment"), ("TEST001", "Test item"), ("TEST002", "Test item"),
           ("GIFT", "Gift voucher")] + [(f"gift_0001_{v}", f"Gift voucher £{v}") for v in range(10, 100, 10)]

wb = Workbook()

# ---- Read me
ws = wb.active; ws.title = "Read me"
lines = [("Product range review", TITLE), ("", None),
         ("What it does", H2),
         ("Loads the shop's monthly sales exports from a folder, cleans them with Power Query, and ranks every product by net revenue (sales minus returns).", None),
         ("Products are split into classes: A = the products that make the first 80% of revenue, B = the next 15%, C = the rest.", None),
         ("", None), ("How to update it each month", H2),
         ("1. Save the new month's export (online-retail-YYYY-MM.csv) in the folder named on the Settings sheet.", None),
         ("2. Data > Refresh All. Every table, pivot table, formula and chart updates.", None),
         ("", None), ("Sheets", H2),
         ("Dashboard: the headline numbers and charts.", None),
         ("Product card: type a stock code to see one product.", None),
         ("Scenario: what happens if the range keeps only products above a minimum revenue.", None),
         ("Pivot: net revenue by month and class.", None),
         ("tblProducts / tblMonthly: the data, written by Power Query on every refresh. Formula columns added to the right of a table are kept.", None),
         ("Settings: the export folder, codes that are not products, and the class limits. Yellow cells are inputs.", None),
         ("", None), ("Data: Online Retail II, UCI Machine Learning Repository (CC BY 4.0). Money in £.", NOTE)]
for i, (t, f) in enumerate(lines, 1):
    ws.cell(i, 1, t).font = f or Font()
ws.column_dimensions["A"].width = 120

# ---- Settings
ws = wb.create_sheet("Settings")
ws["A1"] = "Settings"; ws["A1"].font = TITLE
ws["A3"] = "Folder with the monthly export files"; ws["A3"].font = BOLD
ws["B3"] = str((HERE / "monthly-exports").resolve()); ws["B3"].fill = INPUT
ws["B4"] = "Change this if you move the files. Power Query reads every online-retail-*.csv in it."; ws["B4"].font = NOTE
ws["A6"] = "Codes that are not products"; ws["A6"].font = H2
ws["A7"] = "code"; ws["B7"] = "what it is"
for r, (c, m) in enumerate(EXCLUDE, 8):
    ws.cell(r, 1, c).fill = INPUT; ws.cell(r, 2, m)
t = Table(displayName="tblExclude", ref=f"A7:B{7 + len(EXCLUDE)}")
t.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True); ws.add_table(t)
ws["D6"] = "Class limits"; ws["D6"].font = H2
for j, h in enumerate(["class", "up_to", "meaning"]):
    ws.cell(7, 4 + j, h)
bands = [("A", 0.80, "Products that make the first 80% of net revenue"),
         ("B", 0.95, "The next 15%"),
         ("C", 2.00, "The rest. Above 100% because products with more returns than sales push the running total past 100%")]
for r, (c, u, m) in enumerate(bands, 8):
    ws.cell(r, 4, c); x = ws.cell(r, 5, u); x.number_format = "0%"; x.fill = INPUT; ws.cell(r, 6, m)
t = Table(displayName="tblClassBands", ref="D7:F10")
t.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True); ws.add_table(t)
for col, w in zip("ABCDEF", [38, 70, 3, 8, 9, 60]):
    ws.column_dimensions[col].width = w

# ---- Dashboard (layout only)
ws = wb.create_sheet("Dashboard", 1)
ws["A1"] = "Product range review"; ws["A1"].font = TITLE
ws["A2"] = "Net revenue = sales minus returns, in £."; ws["A2"].font = NOTE
ws["A3"] = "Data through"; ws["A3"].font = Font(color=INK2); ws["B3"].font = BOLD
kpis = ["Net revenue", "Products sold", "A products", "Revenue from A", "C products", "Revenue from C"]
for j, k in enumerate(kpis):
    c = ws.cell(5, 1 + j, k); c.font = Font(color=INK2)
    ws.cell(6, 1 + j).font = Font(size=20, bold=True, color=NAVY)
    ws.cell(7, 1 + j).font = Font(color=INK2)

for col in "ABCDEF":
    ws.column_dimensions[col].width = 19

# ---- Product card (layout only)
ws = wb.create_sheet("Product card", 2)
ws["A1"] = "Product card"; ws["A1"].font = TITLE
ws["A3"] = "Stock code"; ws["A3"].font = BOLD
ws["B3"] = "85123A"; ws["B3"].fill = INPUT; ws["B3"].number_format = "@"; ws["C3"] = "← type a stock code"; ws["C3"].font = NOTE
for r, lab in enumerate(["Product", "Rank by net revenue", "Class", "Net revenue", "Units sold (net)",
                         "Return rate", "Share of total revenue", "Best month"], 5):
    ws.cell(r, 1, lab)
ws["A14"] = "Month"; ws["B14"] = "Net revenue"; ws["A14"].font = BOLD; ws["B14"].font = BOLD
ws.column_dimensions["A"].width = 24; ws.column_dimensions["B"].width = 42

# ---- Scenario (layout only; the Data Table input cell must be on this sheet)
ws = wb.create_sheet("Scenario", 3)
ws["A1"] = "Scenario: trim the long tail"; ws["A1"].font = TITLE
ws["A3"] = "Keep only products that earn at least (£ a year)"; ws["A3"].font = BOLD
ws["B3"] = 250; ws["B3"].fill = INPUT; ws["B3"].number_format = "£#,##0"
for r, lab in enumerate(["Products below the line", "Share of the range", "Revenue they bring", "Share of revenue"], 5):
    ws.cell(r, 1, lab)
ws["A10"] = "Minimum revenue"; ws["B10"] = "Share of the range"; ws["C10"] = "Share of revenue"
for c in ("A10", "B10", "C10"):
    ws[c].font = BOLD
for r, v in enumerate([0, 50, 100, 250, 500, 1000, 2000], 12):
    ws.cell(r, 1, v).number_format = "£#,##0"
ws.column_dimensions["A"].width = 46; ws.column_dimensions["B"].width = 20; ws.column_dimensions["C"].width = 18

wb.defined_names["FolderPath"] = DefinedName("FolderPath", attr_text="Settings!$B$3")
wb.defined_names["MinRevenue"] = DefinedName("MinRevenue", attr_text="Scenario!$B$3")
wb.save(OUT)
print("Saved", OUT)
