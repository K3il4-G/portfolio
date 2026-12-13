// tblMonthly: one row per month, product and type (Sale / Return).
// Load as: Table, on a new sheet. The table gets the query's name.
let
    Source  = qClean,
    Grouped = Table.Group(Source, {"month", "StockCode", "type"}, {
                  {"units",     each List.Sum([Quantity]), Int64.Type},
                  {"net_value", each List.Sum([net_value]), type number},
                  {"orders",    each List.Count(List.Distinct([Invoice])), Int64.Type}}),
    Renamed = Table.RenameColumns(Grouped, {{"StockCode", "stock_code"}}),
    Sorted  = Table.Sort(Renamed, {{"month", Order.Ascending}, {"stock_code", Order.Ascending}})
in
    Sorted
