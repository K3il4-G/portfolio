# Build it yourself: a one-page executive dashboard in Power BI

This guide walks you through building a one-page executive dashboard for a UK online gift shop, from about a million sales lines. You'll learn to:

- design a **star schema** with two fact tables (sales and returns) sharing four lookup tables
- use a **fiscal year** that doesn't start in January
- write DAX for **year-over-year change**, **new vs returning customers** and **customer retention**
- build KPI cards whose "vs last year" line turns **green or red** on its own

**You need** Power BI Desktop (free, Windows), Python with pandas and openpyxl to prepare the data, and about 1–1.5 hours.
**Short on time?** Open the finished report, `online-retail-executive.pbix`, and follow along.

![The finished dashboard: five KPI cards with their change vs last year, net revenue by month against the year before, top products, top markets outside the UK and sales by customer type](page1.png)

## The data

**Online Retail II** (UCI Machine Learning Repository, CC BY 4.0): every sale of a UK online gift shop from December 2009 to December 2011, 1,067,371 lines. Money is in pounds (£).

The shop's year peaks in November, so the dashboard uses a **fiscal year from December to November**. That gives two full years to compare: **FY2010** (Dec 2009 – Nov 2010) and **FY2011** (Dec 2010 – Nov 2011).

## 0. Prepare the files

The cleaning is done in Python before Power BI sees the data. From the folder above this one:

```
python get_data.py    # downloads the 46 MB Excel file into data/raw
python prepare.py     # cleans it and writes the CSV files below into this folder
```

`prepare.py` removes duplicate lines, the partial month of December 2011, codes that aren't products (postage, fees, test items) and lines with no sale value. Cancelled lines go to a separate returns table, not deleted, so revenue can be shown net of returns. Every step is listed in `../results/cleaning_log.csv`.

| File | What it is |
|---|---|
| `fact_sales.csv` | One row per product per invoice: date, customer, country, quantity, unit price, revenue (968,417 rows). An empty `customer_id` is a guest order |
| `fact_returns.csv` | Cancelled lines (credit notes), with the value returned (17,510 rows) |
| `dim_date.csv` | Calendar, one row per day, with month, fiscal year and fiscal month number (Dec = 1) |
| `dim_product.csv` | 4,737 products: stock code, name, price band |
| `dim_customer.csv` | 5,824 customers: home country, first and last purchase, orders, first fiscal year |
| `dim_country.csv` | 43 countries with a region (United Kingdom, Europe, Rest of world, Unknown) |
| `measures.dax` | All the DAX measures, ready to paste |
| `theme.json` | The report's colors |
| `pbip/` | The finished report as a Power BI Project: plain text files you can read and compare in Git |

## 1. Load the data

1. **Home → Get data → Text/CSV**, and load each CSV file. Click **Load** (not Transform).
2. **Check the data types** in Table view:
   - `date`, `month_start`, `first_purchase`, `last_purchase` → **Date**
   - `customer_id` (in all three tables) → **Whole number**
   - `quantity`, `orders`, the `*_order` and `*_number` columns → **Whole number**
   - `unit_price`, `revenue`, `return_value` → **Fixed decimal number**, format **Currency £**
   - `stock_code`, `invoice`, `credit_note` → **Text**. Some stock codes end in a letter (85123A), so they must stay text.
3. **View → Themes → Browse for themes** → `theme.json`.
4. **Make the paths portable.** Each query remembers the full path of its file, which breaks on any other computer. Replace it with a parameter:
   - **Home → Transform data → Manage Parameters → New**: name `DataFolder`, type **Text**, value = the full path of this folder, ending in `\`.
   - For each query: **Advanced Editor**, and in the `Source` line replace `File.Contents("C:\...\fact_sales.csv")` with `File.Contents(DataFolder & "fact_sales.csv")`.

## 2. Build the model

![Model view: fact_sales and fact_returns in the middle, connected to dim_date, dim_product, dim_customer and dim_country](model.png)

In **Model view**, create these relationships, all **many-to-one, single direction**:

| From | To |
|---|---|
| `fact_sales[date]` | `dim_date[date]` |
| `fact_sales[stock_code]` | `dim_product[stock_code]` |
| `fact_sales[customer_id]` | `dim_customer[customer_id]` |
| `fact_sales[country]` | `dim_country[country]` |
| `fact_returns[date]` | `dim_date[date]` |
| `fact_returns[stock_code]` | `dim_product[stock_code]` |
| `fact_returns[customer_id]` | `dim_customer[customer_id]` |
| `fact_returns[country]` | `dim_country[country]` |

Then:
- Mark `dim_date` as the date table (column `date`).
- Sort `dim_date[month_name]` by `fiscal_month_number`, so months run Dec → Nov.
- Sort `dim_country[region]` by `region_order`, and `dim_product[price_band]` by `price_band_order`.
- Hide the key columns in both fact tables (`date`, `stock_code`, `customer_id`, `country`). Report builders then filter through the lookup tables, and one filter reaches sales and returns at the same time.

**Why two fact tables?** Sales and returns happen on different dates and invoices. Keeping them apart, but sharing the same lookup tables, lets one year or country filter both. `Net Revenue = Gross Sales − Returns` then works for any selection.

## 3. Add the measures

**Home → Enter data** → name the table `_Measures` → **Load**. Then **Modeling → New measure** for each measure in `measures.dax`. Formats:
- `Net Revenue`, `Gross Sales`, `Returns` and the other sales measures → **Currency £**, 0 decimals
- `Avg Order Value` → **Currency £**, 2 decimals
- `%` measures → **Percentage**, 1 decimal
- `Return Rate Change (pts)` → **Decimal**, 1 decimal
- counts → **Whole number** with a thousands separator

The ideas behind the less obvious ones:
- **Year over year.** `Net Revenue PY` uses `SAMEPERIODLASTYEAR(dim_date[date])`. With FY2011 selected, it shifts the selected dates back one year, to FY2010. No fiscal-year logic is needed in the measure, because the dates themselves move.
- **New customers.** `New Customers` keeps customers whose first purchase falls between the first and last date in the filter. It works for a year, a month or any date range. The data starts in December 2009, so in FY2010 every customer counts as new.
- **Retention.** `Customers Kept %` builds two lists of customer IDs, last year's and this year's, and counts how many appear in both (`INTERSECT`).
- **Guests.** Orders without a customer ID count in sales but not in customer numbers (`DISTINCTCOUNTNOBLANK`).

## 4. Build the page

Canvas 16:9: slicers on the top row, then a row of KPI cards, then the charts in two rows.

**Top row**
- **Text box**: "Online retail · Executive summary" and, smaller, "Fiscal year Dec–Nov · £ · net of returns".
- **Slicer** `dim_date[fiscal_year]`: tile style, single select, set to **FY2011**.
- **Slicer** `dim_country[region]`: dropdown, multi-select.

**KPI row**: five **Card (new)** visuals, each with a reference label showing the change against last year.

| Card | Reference label | Label color |
|---|---|---|
| `Net Revenue` | `Net Revenue YoY % Label` | `Net Revenue YoY % Color` |
| `Orders` | `Orders YoY % Label` | `Orders YoY % Color` |
| `Avg Order Value` | `Avg Order Value YoY % Label` | `Avg Order Value YoY % Color` |
| `Customers` | `Customers YoY % Label` | `Customers YoY % Color` |
| `Return Rate %` | `Return Rate Change (pts) Label` | `Return Rate Change (pts) Color` |

How the label works: each Label measure returns the same number as the YoY measure, with a **custom format string** that adds the words. Select the measure and set **Measure tools → Format → Custom**:

```
+0.0%" vs last year";-0.0%" vs last year";"no change vs last year"
```

The three parts are for positive, negative and zero values. For the return rate use `+0.0" pts vs last year";-0.0" pts vs last year";"no change vs last year"`.

How the color works: each Color measure returns a hex color, green when the change helps and red when it hurts. For the return rate, up is bad, so its Color measure is reversed. In the card: **Format → Reference label → Color → fx → Format style: Field value** → choose the Color measure.

**Charts**
1. **Line chart** "Net revenue by month vs year before": X `dim_date[month_name]`, Y `Net Revenue` and `Net Revenue PY`. Make the year-before line gray and dashed.
2. **Clustered bar chart** "Top 10 products": Y `dim_product[product]`, X `Net Revenue`. Filters pane → `product` → **Top N**: top 10 by `Net Revenue`. Use net, not gross: one product had a 74,215-unit order that was cancelled the same day, and gross revenue would rank it near the top.
3. **Clustered bar chart** "Top 10 markets outside the UK": Y `dim_country[country]`, X `Net Revenue`. Filters: `country` is not "United Kingdom", then Top N 10 by `Net Revenue`. Next to it, a **Card** with `UK Share %`, titled "UK share of revenue". The UK is 85% of sales and would flatten every other bar.
4. **Stacked column chart** "Who is buying": X `dim_date[month_name]`, Y `Returning Customer Sales`, `New Customer Sales`, `Guest Sales`. Under it, a small text box: "FY2010 is the first year of data, so every customer counts as new."
5. **Card**: `Customers Kept %`, titled "Last year's customers who bought again".

Optional: **Format → Edit interactions**, so clicking a product or market filters the line chart and the cards.

## 5. Check your numbers

With the fiscal-year slicer on **FY2011** and no region selected:

| Check | Expected |
|---|---|
| `Net Revenue` | £9,330,919 (`Net Revenue YoY %` +1.9%) |
| `Gross Sales` / `Returns` | £9,632,728 / £301,810 |
| `Orders` | 18,957 (−4.0%) |
| `Avg Order Value` | £508.14 (+6.8%) |
| `Customers` | 4,293 (+1.3%) |
| `Return Rate %` | 3.1% (+0.6 pts) |
| `New Customers` | 1,585 |
| `New Customer Sales` / `Guest Sales` | £1,448,213 / £1,407,729 |
| `Customers Kept %` | 63.9% |
| `UK Share %` | 84.5% |
| Top product | Regency Cakestand 3 Tier, £158,569 |
| Top market outside the UK | Netherlands |
| `Net Revenue`, Nov (FY2011) / `Net Revenue PY`, Nov | £1,427,125 / £1,394,602 |
| `Net Revenue`, both years (clear the slicer) | £18,487,036 |

If a number is off, check the relationships first (all single direction, all to the lookup tables), then the `customer_id` data type.

## Going further

- Add a **cohort view**: a matrix with `dim_customer[first_fiscal_year]` on rows and `dim_date[month_start]` on columns, showing how long each group keeps buying.
- Add a **price band** slicer (`dim_product[price_band]`) and see whether the larger orders came from cheaper or more expensive products.
- Build the **same analysis in Excel**: the [Excel showcase](../../10-excel-showcase/excel/README.md) uses this data for a product range review with Power Query.
