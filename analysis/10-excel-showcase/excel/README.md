# Build it yourself: a product range review in Excel

This guide walks you through building an Excel workbook that answers a classic retail question: **which products carry the business, and which ones could go?** It reads an online shop's raw monthly sales exports from a folder, cleans them with Power Query, and ranks every product by net revenue (sales minus returns). Products are then split into **ABC classes**:
- **A**: the products that make the first 80% of revenue
- **B**: the next 15%
- **C**: the long tail

The workbook is built to be reused. Next month, you save one more file in the folder, click **Refresh All**, and every table, formula and chart updates. You'll learn to:

- combine and clean a **folder of CSV files with Power Query**, with every rule as a named step
- keep settings (folder path, excluded codes, class limits) in **input cells**, not inside formulas
- classify with **XLOOKUP**'s approximate match, and summarize with **SUMIFS** and **COUNTIFS**
- use **dynamic arrays** that grow when a new month arrives
- build a **pivot table** with slicers, and a **What-If Analysis Data Table**

**You need** Excel for Microsoft 365 or Excel 2021+ (for XLOOKUP and dynamic arrays), Python with pandas and openpyxl to create the files, and about 1.5–2 hours.
**Short on time?** Open the finished workbook, `product-range-review.xlsx`, and look at the queries (**Data → Queries & Connections**) and formulas as you read.

![The finished dashboard: net revenue £9,330,919, 3,810 products, 828 A products making 80% of revenue, net revenue by month and class, and the concentration curve](dashboard.png)

## The data

The same UK online gift shop as the [Power BI showcase](../../09-powerbi-showcase/powerbi/README.md): **Online Retail II** (UCI Machine Learning Repository, CC BY 4.0), money in pounds (£). This time it arrives the way a business usually gets it: **one raw CSV export per month**, December 2010 to November 2011.

The files are deliberately not cleaned in advance. They contain duplicate lines, cancellations, postage and fee lines, zero prices, and the same product code in upper and lower case (85123A and 85123a). Power Query handles all of it.

## 0. Create the files

First run `get_data.py` in `analysis/09-powerbi-showcase`, which downloads the source file. Then, from `analysis/10-excel-showcase`:

```
python make_exports.py          # writes monthly-exports/ (Dec 2010 – Oct 2011) and new-month/ (Nov 2011)
python make_start_workbook.py   # writes excel/product-range-review-START.xlsx, with this folder's path filled in
```

November is held back in `new-month/` on purpose: you add it at the end to test the refresh.

| File | What it is |
|---|---|
| `product-range-review-START.xlsx` | Starter workbook: Read me, Settings (folder path, codes that aren't products, class limits) and the layouts of Dashboard, Product card and Scenario. Yellow cells are inputs |
| `queries/qClean.pq` | Power Query: combines and cleans every export file in the folder |
| `queries/tblMonthly.pq` | Power Query: net revenue by month, product and type (sale / return) |
| `queries/tblProducts.pq` | Power Query: one row per product, sorted by net revenue |
| `../monthly-exports/` | 11 raw export files, December 2010 – October 2011 (454,196 lines) |
| `../new-month/` | November 2011, to add at the end |
| `../results/expected.json` | Every number the workbook should show, calculated separately in Python |

**If your Excel is in Spanish**, use the formulas in the "Spanish Excel" column: Spanish Excel uses translated function names and `;` between arguments.

## 1. Open the starter workbook

1. Open `product-range-review-START.xlsx` and **save it as** `product-range-review.xlsx`.
2. On **Settings**, check that cell B3 is the full path of the `monthly-exports` folder. The cell is named `FolderPath`, and the queries read the folder from it. If you move the files, this is the only thing to change.

The other two tables on Settings are inputs too:
- **`tblExclude`** lists the codes that aren't products (postage, fees, discounts, test items, gift vouchers). If a new fee code appears next year, add a row here, not in the query.
- **`tblClassBands`** sets the class limits (80% and 95%). Change one, and every class in the workbook updates.

## 2. Power Query: load and clean

1. **First, privacy levels:** **Data → Get Data → Query Options → Current Workbook → Privacy → Ignore the Privacy Levels**. The query reads both a cell in this workbook (the folder path) and the folder itself, and Excel's default privacy check blocks combining two sources with a "Formula.Firewall" error.
2. **Data → Get Data → From Other Sources → Blank Query.** In the Power Query editor: **Home → Advanced Editor**, paste all of `queries/qClean.pq`, click **Done**, and name the query `qClean`.
3. Do the same for `tblMonthly.pq` (name `tblMonthly`) and `tblProducts.pq` (name `tblProducts`).
4. **Home → Close & Load To…**:
   - `qClean` → **Only Create Connection** (the other two queries build on it)
   - `tblMonthly` → **Table**, **New worksheet**
   - `tblProducts` → **Table**, **New worksheet**
   - Rename the two new sheets `tblMonthly` and `tblProducts`. The tables already have those names.
5. For each of the three queries: **Data → Queries & Connections → right-click → Properties** → uncheck **Enable background refresh**. Refresh All then waits for the data before it updates the pivot table.

![The qClean query in the Power Query editor, with its applied steps](power-query.png)

Open `qClean` and click through the **Applied Steps** to see each rule work:

| Step | What it does |
|---|---|
| `Exports` | Keeps only files named `online-retail-*.csv` in the folder |
| `Typed` | Sets the data types with the **"en-US" culture**. The files use a decimal point, and on a computer set to Spanish, 2.55 would otherwise be read as 255 |
| `NoDuplicates` | Removes lines recorded twice |
| `Products` | Removes the codes listed in `tblExclude`, and bad-debt invoices (starting with A) |
| `UpperCodes` | Makes 85123a and 85123A the same product |
| `WithType` | Marks cancellations (invoices starting with C) as returns |
| `Valid` | Keeps sales with a positive quantity and returns with a negative one, both with a price |
| `WithValue` | Adds `net_value` = quantity × price. Returns stay negative, so a plain sum is already net of returns |

Expected: `tblMonthly` has **32,781 rows**, `tblProducts` **3,764 rows**, and the first product is `22423` REGENCY CAKESTAND 3 TIER.

## 3. Formula columns in tblProducts

Click the first empty cell to the right of the `net_value` header (G1), type the header, then the formula in G2. The table extends and fills the whole column. **Formula columns added next to a query table are kept on every refresh**, and they fill new rows automatically.

| Column | Formula (English) | Spanish Excel | Format |
|---|---|---|---|
| `share` | `=[@net_value]/SUM([net_value])` | `=[@net_value]/SUMA([net_value])` | % 2 decimals |
| `cum_share` | `=SUM(INDEX([net_value],1):[@net_value])/SUM([net_value])` | `=SUMA(INDICE([net_value];1):[@net_value])/SUMA([net_value])` | % 1 decimal |
| `class` | `=XLOOKUP([@cum_share],tblClassBands[up_to],tblClassBands[class],"C",1)` | `=BUSCARX([@cum_share];tblClassBands[up_to];tblClassBands[class];"C";1)` | |
| `rank` | `=ROW()-1` | `=FILA()-1` | |
| `return_rate` | `=IFERROR([@returns]/[@sales],0)` | `=SI.ERROR([@returns]/[@sales];0)` | % 1 decimal |

How they work:
- **`cum_share`** is a running total: `INDEX([net_value],1):[@net_value]` is the range from the first row down to the current one. The query sorted products from highest to lowest revenue, so this is "the share of revenue made by this product and every product above it".
- **`class`** uses XLOOKUP's last argument, `1`: "exact match, or the next larger value". A product whose running total is 63% gets the first limit at or above 63%, which is 80%, so it's an A. At 90% it gets 95%, a B.

Format `units` as a number, and `sales`, `returns` and `net_value` as **£ currency** with no decimals.

## 4. Class column in tblMonthly

Bring each product's class into the monthly table, so the pivot table can use it. In the first empty column of `tblMonthly`, header `class`:

| English | Spanish Excel |
|---|---|
| `=XLOOKUP([@stock_code],tblProducts[stock_code],tblProducts[class],"-")` | `=BUSCARX([@stock_code];tblProducts[stock_code];tblProducts[class];"-")` |

## 5. Pivot table

1. Click in `tblMonthly` → **Insert → PivotTable** → **New worksheet**, and name the sheet `Pivot`.
2. **Rows**: `month` (Excel groups it into years and months). **Columns**: `class`. **Values**: `net_value` (Sum), number format £ with no decimals.
3. **Insert → Slicer**: `class` and `type`. The `type` slicer shows sales and returns separately.
4. **PivotChart → Stacked Column**, titled "Net revenue by month and class". Colors: A blue `#257DE0`, B aqua `#00B894`, C gray `#C2C2C2`. Move it to the **Dashboard** sheet.

## 6. Product card

Type a stock code in B3 of the **Product card** sheet, and the card fills in.

![The product card for 85123A, with its details and monthly net revenue](product-card.png)

| Cell | English | Spanish Excel | Format |
|---|---|---|---|
| B5 | `=XLOOKUP($B$3,tblProducts[stock_code],tblProducts[description],"Not found")` | `=BUSCARX($B$3;tblProducts[stock_code];tblProducts[description];"Not found")` | |
| B6 | `=XLOOKUP($B$3,tblProducts[stock_code],tblProducts[rank],"")` | `=BUSCARX($B$3;tblProducts[stock_code];tblProducts[rank];"")` | |
| B7 | same with `tblProducts[class]` | | |
| B8 | same with `tblProducts[net_value]` | | £ |
| B9 | same with `tblProducts[units]` | | number |
| B10 | same with `tblProducts[return_rate]` | | % 1 decimal |
| B11 | same with `tblProducts[share]` | | % 2 decimals |
| A15 | `=SORT(UNIQUE(tblMonthly[month]))` | `=ORDENAR(UNICOS(tblMonthly[month]))` | mmm yyyy |
| B15 | `=SUMIFS(tblMonthly[net_value],tblMonthly[stock_code],$B$3,tblMonthly[month],A15#)` | `=SUMAR.SI.CONJUNTO(tblMonthly[net_value];tblMonthly[stock_code];$B$3;tblMonthly[month];A15#)` | £ |
| B12 | `=XLOOKUP(MAX(B15#),B15#,A15#)` | `=BUSCARX(MAX(B15#);B15#;A15#)` | mmm yyyy |

A15 and B15 are **dynamic arrays**: each formula **spills** into as many rows as there are months, and a new month adds a row by itself. `A15#` means "the whole spilled range that starts in A15". B12 then uses XLOOKUP the other way round: find the highest value in the revenue column and return the month next to it.

B3 is formatted as text, so a code like 22423 isn't turned into a number (the codes in the table are text, and a number wouldn't match).

Add a **line chart** of A14:B26 (12 rows, so a 12th month fits), titled "Net revenue by month". Optional: a dropdown on B3 with **Data → Data Validation → List**, source `=INDIRECT("tblProducts[stock_code]")` (Spanish: `=INDIRECTO("tblProducts[stock_code]")`).

## 7. Scenario: trim the long tail

**What if the shop kept only products that earn at least £X a year?** B3 on the **Scenario** sheet is the input, named `MinRevenue`.

![The scenario sheet: products and revenue below a £250 minimum, and the data table for minimums from £0 to £2,000](scenario.png)

| Cell | English | Spanish Excel | Format |
|---|---|---|---|
| B5 | `=COUNTIFS(tblProducts[net_value],"<"&MinRevenue)` | `=CONTAR.SI.CONJUNTO(tblProducts[net_value];"<"&MinRevenue)` | number |
| B6 | `=B5/ROWS(tblProducts[stock_code])` | `=B5/FILAS(tblProducts[stock_code])` | % 1 decimal |
| B7 | `=SUMIFS(tblProducts[net_value],tblProducts[net_value],"<"&MinRevenue)` | `=SUMAR.SI.CONJUNTO(tblProducts[net_value];tblProducts[net_value];"<"&MinRevenue)` | £ |
| B8 | `=B7/SUM(tblProducts[net_value])` | `=B7/SUMA(tblProducts[net_value])` | % 1 decimal |
| B11 | `=B6` | | % |
| C11 | `=B8` | | % |

`"<"&MinRevenue` builds the condition text, for example `"<250"`, from the input cell.

Then the **Data Table**, which answers the question for several minimums at once:
1. Select **A11:C18**. Column A holds the minimums to try, and row 11 holds the formulas to repeat.
2. **Data → What-If Analysis → Data Table** (Spanish: *Análisis de hipótesis → Tabla de datos*) → **Column input cell: B3** → OK.
3. Format B12:C18 as % with 1 decimal.

For each value in A12:A18, Excel puts it in B3, recalculates the two formulas in row 11, and writes the results in that row. The input cell must be on the same sheet as the Data Table, which is why `MinRevenue` lives here and not on Settings.

Add a **line chart** of A10:C18 without row 11, with the minimum revenue on the X axis: "Products dropped vs revenue lost". Both lines are percentages, so they share one axis.

## 8. Dashboard

| Cell | English | Spanish Excel | Format |
|---|---|---|---|
| B3 | `=MAX(tblMonthly[month])` | `=MAX(tblMonthly[month])` | mmm yyyy |
| A6 | `=SUM(tblProducts[net_value])` | `=SUMA(tblProducts[net_value])` | £ no decimals |
| B6 | `=ROWS(tblProducts[stock_code])` | `=FILAS(tblProducts[stock_code])` | number |
| C6 | `=COUNTIFS(tblProducts[class],"A")` | `=CONTAR.SI.CONJUNTO(tblProducts[class];"A")` | number |
| C7 | `=C6/$B$6` | | custom `0%" of the range"` |
| D6 | `=SUMIFS(tblProducts[net_value],tblProducts[class],"A")/$A$6` | `=SUMAR.SI.CONJUNTO(tblProducts[net_value];tblProducts[class];"A")/$A$6` | % |
| E6 | same as C6 with `"C"` | | number |
| E7 | `=E6/$B$6` | | custom `0%" of the range"` |
| F6 | same as D6 with `"C"` | | % |

The custom format `0%" of the range"` adds words to a number while keeping it a number.

Charts:
1. The **PivotChart** from step 5, with the `class` slicer next to it.
2. **"How concentrated sales are"**: **Insert → Scatter with straight lines**, X = `tblProducts[rank]`, Y = `tblProducts[cum_share]`, Y axis from 0 to 100%. The steeper the start, the fewer products carry the business.

Turn gridlines off (**View → Gridlines**) on Dashboard, Product card and Scenario, so they read like reports, not grids.

## 9. Check your numbers (11 months, Dec 2010 – Oct 2011)

| Check | Expected |
|---|---|
| Net revenue | £7,903,794 |
| Products sold | 3,764 |
| A products | 822 (22% of the range), 80.0% of revenue |
| C products | 1,973 (52% of the range), 5.0% of revenue |
| Product card, 85123A | WHITE HANGING HEART T-LIGHT HOLDER, rank 3, class A, £83,069, 29,581 units, return rate 7.4%, best month Jan 2011 |
| Scenario at £250 | 1,314 products (34.9%), £103,486 (1.3% of revenue) |

## 10. Add a month: the refresh test

This is the step that shows whether the workbook is really reusable.

1. Move `online-retail-2011-11.csv` from `new-month/` into `monthly-exports/`.
2. **Data → Refresh All.** Nothing else.

| Check | Expected after November |
|---|---|
| Data through | Nov 2011 |
| `tblMonthly` rows | 36,257 |
| Net revenue | £9,330,919 (the same total as the Power BI dashboard for FY2011) |
| Products sold | 3,810 |
| A products | 828 (22%), 80.0% of revenue |
| B products | 964 |
| C products | 2,018 (53%), 5.0% of revenue |
| Product card, 85123A | rank 2, £97,408, 34,517 units, return rate 6.4%, best month still Jan 2011 (Nov: £14,339) |
| Scenario at £250 | 1,255 products (32.9%), £95,853 (1.0% of revenue) |
| Data Table, share of range / share of revenue | £0: 0.5% / 0.0% · £50: 15.7% / 0.1% · £100: 22.3% / 0.3% · £250: 32.9% / 1.0% · £500: 43.6% / 2.6% · £1,000: 58.9% / 7.1% · £2,000: 73.7% / 15.8% |

The queries picked up the new file, the formula columns filled the new rows, the spilled month list grew by one, and the pivot table and charts followed.

**Troubleshooting:**
- **The pivot table didn't update:** background refresh is still on for one of the queries (step 2.5). Turn it off and press Refresh All again.
- **#N/A on the product card:** B3 holds a number instead of text. Format B3 as Text and type the code again.

## Going further

- Add a **margin** column: join a price list with unit costs (a second query, merged on `stock_code`), and classify by profit instead of revenue.
- Add an **XYZ classification** for demand stability, from the monthly units' coefficient of variation, and combine it with ABC (an AX product sells a lot, steadily).
- Point the query at a **SharePoint or OneDrive folder** (`SharePoint.Files` instead of `Folder.Files`), so a team can drop files in without opening the workbook.
