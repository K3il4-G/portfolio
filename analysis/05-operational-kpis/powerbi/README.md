# Build it yourself: an operational KPI report in Power BI

This guide walks you through building a three-page Power BI report on New York City's 311 service requests: how fast each agency closes them, how much work is waiting, when volumes look abnormal, and how many heating complaints to expect next winter. You'll learn to:

- model **daily facts** with date and agency lookup tables
- write **year-over-year** measures with `SAMEPERIODLASTYEAR`
- show a **month-end value** (a backlog), not a sum
- chart a **normal range with alerts**, and a **forecast with its uncertainty band**

**You need** Power BI Desktop (free, Windows) and about 1–2 hours.
**Short on time?** Open the finished report, `NYC311-operational-kpis.pbix`, and follow along. Step 1.4 explains how to point it at this folder on your computer.

![Page 1 of the finished report: 311 scorecard with requests and closing speed by agency](page1.png)

## What's in this folder

| File | What it is |
|---|---|
| `fact_daily.csv` | Requests per day, agency and request group (heat / other), with how many were closed within 1, 3, 7 and 30 days (17,551 rows) |
| `dim_agency.csv` | The 8 agencies plus "Other", with a readable name and sort order |
| `dim_date.csv` | Calendar, one row per day (Jan 2017 – May 2022), with month and week ending |
| `backlog_monthly.csv` | Open requests at each month end, by agency |
| `alerts_weekly.csv` | Weekly requests, expected level, normal range and alert flag, by agency |
| `alert_episodes.csv` | The 31 alerts, with their main driver and what happened |
| `heat_daily.csv` | Housing heat requests per day, with Central Park temperature |
| `heat_forecast.csv` | Weekly heat forecast for Nov 2021 – May 2022, with its range |
| `measures.dax` | All the DAX measures, ready to paste |
| `theme.json` | The report's colors |
| `pbip/` | The same report as a Power BI Project: plain text files you can read and compare in Git |

The 12.5 million requests behind these files were summarized in BigQuery, and the expected levels and forecast were calculated in Python (`analyze.py` and `build_powerbi_kit.py` in the folder above). Power BI only has to show them.

## 1. Load the data

1. **Home → Get data → Text/CSV**, and load each CSV file. Click **Load** (not Transform).
2. **Check the data types** in Table view:
   - `date`, `month_start`, `week_ending`, `start`, `end` → **Date**
   - counts → **Whole number**
   - `temp_mean_c`, `expected`, `lower`, `upper`, `p10`, `p50`, `p90`, `share_above_capacity`, `change` → **Decimal number**
   - `flag` → **True/False**
3. **View → Themes → Browse for themes** → `theme.json`.
4. **Make the paths portable.** Each query remembers the full path of its file, which breaks on any other computer. Replace it with a parameter:
   - **Home → Transform data → Manage Parameters → New**: name `DataFolder`, type **Text**, value = the full path of this folder, ending in `\`.
   - For each query: **Advanced Editor**, and in the `Source` line replace `File.Contents("C:\...\fact_daily.csv")` with `File.Contents(DataFolder & "fact_daily.csv")`.

## 2. Build the model

In **Model view**, create these relationships, all **many-to-one, single direction**:

| From | To |
|---|---|
| `fact_daily[date]` | `dim_date[date]` |
| `fact_daily[agency]` | `dim_agency[agency]` |
| `backlog_monthly[agency]` | `dim_agency[agency]` |
| `alerts_weekly[agency]` | `dim_agency[agency]` |
| `alert_episodes[agency]` | `dim_agency[agency]` |
| `heat_daily[date]` | `dim_date[date]` |

Then:
- Mark `dim_date` as the date table (column `date`). `SAMEPERIODLASTYEAR` needs it.
- Sort `dim_agency[agency_name]` by `sort_order`, and `dim_date[month_name]` by `month_number`.

`heat_forecast` stays on its own: its weeks are in the future, after the last date in the data.

One agency table filters five tables, so a single agency slicer works on every page.

## 3. Add the measures

**Home → Enter data** → name the table `_Measures` → **Load**. Then **Modeling → New measure** for each measure in `measures.dax`. Format `%` measures as **Percentage** (1 decimal), and counts as **Whole number** with a thousands separator.

Three patterns worth understanding:
- **A rate, not an average of rates.** `Closed in 7 Days %` divides the total closed by the total received, so busy days weigh more than quiet ones.
- **Year before.** `Requests Year Before` wraps `Requests` in `CALCULATE(…, SAMEPERIODLASTYEAR(dim_date[date]))`. Whatever dates are selected, it looks at the same dates one year earlier.
- **A month-end value.** A backlog can't be added up across months: 100 open in January plus 100 open in February is not 200. `Open Requests` finds the last month in the filter and returns that month's value only.

## 4. Build the three pages

### Page 1 · Scorecard
- **Slicer**: `dim_date[date]` (Between), set to 1 Nov 2020 – 31 Oct 2021.
- **Cards**: `Requests`, `Requests vs Year Before %`, `Closed in 7 Days %`, `Closed in 7 Days Change (pts)`.
- **Table**: `dim_agency[agency_name]`, `Requests`, `Requests vs Year Before %`, `Closed in 7 Days %`, `Closed in 7 Days Change (pts)`, `Valid Close Time %`. Filter out "Other agencies". Conditional formatting (font color) on the change column: red below 0, green above.
- **Line chart**: X `dim_date[month_start]`, Y `Closed in 7 Days %`, legend `dim_agency[agency_name]`. Pick a few agencies with the slicer below, or the lines get crowded.
- **Slicer**: `dim_agency[agency_name]` (tiles).

### Page 2 · Backlog and alerts
![Page 2: backlog by agency, weekly requests against the normal range with alerts, and the alert table](page2.png)
- **Line chart (backlog)**: X `backlog_monthly[month_start]` (from Jan 2018), Y `Open Requests`, legend `dim_agency[agency_name]`.
- **Card**: `Open a Year or More`.
- **Line chart (alerts)**: X `alerts_weekly[week_ending]`, Y `Weekly Requests` and `Alert Marker`. Draw `Normal Range Low` and `Normal Range High` as an error band (Analytics pane → Error bars on `Expected`), or as two thin gray lines. Format `Alert Marker` with no line and red markers only: a dot appears only in weeks outside the normal range.
- **Slicer**: `dim_agency[agency_name]`, single select, default Sanitation.
- **Table**: `alert_episodes` → `start`, `name`, `change`, `driver`, `driver_year_before`, `driver_now`, `what_happened`.
- **Card**: `Alerts`.

### Page 3 · Heat season
![Page 3: heat requests against temperature, and the weekly forecast with the capacity line](page3.png)
- **Scatter chart**: X `heat_daily[temp_mean_c]` (Don't summarize), Y `heat_daily[heat_requests]` (Don't summarize), Values `heat_daily[date]`. Colder days, more complaints.
- **Line chart**: X `heat_forecast[week_ending]`, Y `Forecast`, `Forecast Low`, `Forecast High`, `Capacity Line`. Make Low and High thin gray (or an error band), and Capacity Line dashed red.
- **Cards**: `Forecast` (season total of the weekly median), `Weeks Likely Above Capacity`.
- **Text box**: "Housing heat and hot-water requests. Capacity line: about 8,000 a week; above it, fewer requests are closed within 3 days."

## 5. Check your numbers

| Check | Expected |
|---|---|
| `Requests`, all dates | 12,544,872 |
| `Requests`, Nov 2020 – Oct 2021 | 2,727,945 |
| `Closed in 7 Days %`, Nov 2020 – Oct 2021 | 80.7% (80.8% the year before) |
| `Open Requests`, Parks, Oct 2021 | 146,650 |
| `Alerts` | 31 |
| `Forecast`, all weeks | 175,881 |
| `Weeks Likely Above Capacity` | 8.4 |

`Forecast` adds up the median of each week. That's lower than the median of the whole season's total (about 186,000, the number on the project page), because weekly medians don't add up to a seasonal median.

## Going further

- Add a **tooltip page**: hover over an agency in the table to see its 12-month trend.
- Turn `Closed in 7 Days %` into a **KPI visual** with a target, such as 85%.
- Build the alert rule in DAX instead of importing it: flag a week when requests are far above the same week last year, and compare your alerts with the 31 in `alert_episodes`.
