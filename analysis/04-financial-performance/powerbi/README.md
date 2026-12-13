# Build it yourself: a profitability report in Power BI

This guide walks you through building a three-page Power BI report on the AdventureWorks sample company: where the profit comes from, which resellers lose money, and how the year did against budget. You'll learn to:

- load CSV files and make their paths portable with a parameter
- build a small **star schema** (facts in the middle, lookup tables around them)
- write **DAX measures** for margins, running totals and ranks
- build a scatter chart, a "whale curve", a waterfall and a budget matrix

**You need** Power BI Desktop (free, Windows) and about 1–2 hours.
**Short on time?** Open the finished report, `AdventureWorks-profitability.pbix`, and follow along. Step 1.4 explains how to point it at this folder on your computer.

![Page 1 of the finished report: sales, gross margin and profit after freight, margin by category and channel, and the sales forecast](page1.png)

## What's in this folder

| File | What it is |
|---|---|
| `fact_sales.csv` | Sales by month, channel, product, reseller and country (68,070 rows) |
| `dim_product.csv` | Products with model, subcategory, category, standard cost, dealer and list price |
| `dim_reseller.csv` | The 635 resellers, their type and country |
| `dim_month.csv` | Calendar, one row per month (Jan 2011 – May 2014) |
| `budget_vs_actual.csv` | General ledger budget vs actual, USA Operations, by account |
| `forecast.csv` | Sales forecast for Dec 2013 – May 2014, with a low/high range |
| `measures.dax` | All the DAX measures, ready to paste |
| `theme.json` | The report's colors |
| `pbip/` | The same report as a Power BI Project: plain text files you can read and compare in Git |

The CSV files are produced from Microsoft's AdventureWorks DW database by `build_powerbi_kit.py` in the folder above.

## 1. Load the data

1. **Home → Get data → Text/CSV**, and load each CSV file, one at a time. In the preview, click **Load** (not Transform).
2. **Check the data types** in Table view. Power BI guesses them, and a wrong guess breaks sums and dates:
   - `month` columns → **Date**
   - `sales`, `product_cost`, `freight`, `actual`, `budget`, `low`, `high`, `gross_profit`, prices and costs → **Fixed decimal number** (exact for money), format **Currency**
   - `product_key`, `reseller_key` → **Whole number**
3. **View → Themes → Browse for themes** → `theme.json`, so every visual starts with the same colors.
4. **Make the paths portable.** Each query remembers the full path of its file, which breaks on any other computer. Replace it with a parameter:
   - **Home → Transform data → Manage Parameters → New**: name `DataFolder`, type **Text**, value = the full path of this folder, ending in `\`.
   - For each query: **Advanced Editor**, and in the `Source` line replace `File.Contents("C:\...\fact_sales.csv")` with `File.Contents(DataFolder & "fact_sales.csv")`.
   - From now on, moving the files means changing one value: **Transform data → Edit parameters**.

## 2. Build the model

In **Model view**, drag each column onto the matching column. All relationships are **many-to-one, single direction**, from the fact table (many rows) to the lookup table (one row per key):

| From | To |
|---|---|
| `fact_sales[product_key]` | `dim_product[product_key]` |
| `fact_sales[reseller_key]` | `dim_reseller[reseller_key]` |
| `fact_sales[month]` | `dim_month[month]` |
| `forecast[month]` | `dim_month[month]` |

Then:
- Select `dim_month` → **Table tools → Mark as date table** → column `month`. Time-intelligence functions need a marked date table.
- Select `dim_month[month_name]` → **Sort by column** → `month_number`. Otherwise months sort alphabetically: Apr, Aug, Dec…

`budget_vs_actual` stays on its own. It's a separate accounting record at account level, not at product or reseller level.

**Why single direction?** Filters then always flow one way, from the lookup tables to the facts. The measures stay predictable, and you avoid ambiguous paths between tables.

## 3. Add the measures

Keep measures in a table of their own, so they're easy to find: **Home → Enter data** → name the table `_Measures` → **Load**. Select it, then **Modeling → New measure**, and paste each measure from `measures.dax`, one at a time.

Formats: `%` measures as **Percentage** (1 decimal), money measures as **Currency** (0 decimals).

Two measures worth reading closely:
- `Profit after Freight` subtracts shipping as well as product cost. That's what turns many resellers from profitable to loss-making.
- `Running Profit after Freight` adds up profit from the most to the least profitable reseller. Plotted, it gives the "whale curve" on page 2.

## 4. Build the three pages

### Page 1 · Profitability
- **Cards** (top row): `Sales`, `Gross Margin %`, `Profit after Freight`, `Margin after Freight %`.
- **Clustered bar chart**: Y axis `dim_product[category]`, legend `fact_sales[channel]`, X axis `Gross Margin %`. Online margins sit around 40%, and reseller bikes fall below zero.
- **Line chart**: X axis `dim_month[month]`, Y axis `Sales` and `Forecast Sales`. Show `Forecast Low` and `Forecast High` as an error band (Analytics pane → Error bars) or as two dashed lines.
- **Slicer**: `fact_sales[channel]`.

### Page 2 · Resellers
![Page 2: resellers by sales and profit, the whale curve and the reseller table](page2.png)
- **Scatter chart**: X `Sales`, Y `Profit after Freight`, Values `dim_reseller[reseller]`, Legend `dim_reseller[business_type]`. Every dot below zero is a reseller that costs money.
- **Line chart (whale curve)**: X axis `dim_reseller[reseller]`, Y `Running Profit after Freight`. Sort the axis by `Profit after Freight`, descending, and turn the X-axis labels off. The curve climbs above total profit, then falls back: the drop is what the loss-making resellers cost.
- **Table**: `reseller`, `business_type`, `Sales`, `Profit after Freight`, `Margin after Freight %`, `Reseller Profit Rank`. Conditional formatting (Font color → Rules: red when < 0) on the profit columns.
- **Cards**: `Profitable Resellers`, `Losing Resellers`.

### Page 3 · Budget vs actual
![Page 3: budget vs actual matrix and the operating expense variance waterfall](page3.png)
- **Matrix**: Rows `pl_line` then `line_group`; Values `Ledger Budget`, `Ledger Actual`, `Variance`, `Variance %`. Conditional formatting on `Variance` (icons or font color, based on `Variance Is Favorable`). Over budget is good for sales and bad for costs, and that measure knows the difference.
- **Waterfall chart**: Category `line_group`, Y `Variance`, filtered to `pl_line = Operating Expenses`. It shows which expense groups went over budget.
- **Text box**: "USA Operations, 12 budget periods (Dec 2010 – Nov 2011)".

## 5. Check your numbers

If these match, your model and measures are right:

| Check | Expected |
|---|---|
| `Sales`, all data | $107,356,470 |
| `Gross Margin %`, online / reseller | 41.1% / 0.6% |
| `Profit after Freight`, reseller | −$1,545,584 |
| `Profitable Resellers` (all months) | 238 |
| Operating profit variance (Net Sales − Cost of Sales − Operating Expenses) | −$1,290,335 |

If a number is off, check the relationships first (direction and the columns joined), then the data types.

## Going further

- Add a **drill-through** page for one reseller: right-click a dot in the scatter chart → Drill through → its monthly sales and margin.
- Replace the fixed forecast table with Power BI's built-in forecast (line chart → Analytics pane → Forecast) and compare the two.
- Publish the report to the Power BI Service and set a scheduled refresh.
