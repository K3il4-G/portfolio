// tblProducts: one row per product, sorted by net revenue (highest first).
// Load as: Table, on a new sheet. The table gets the query's name.
let
    Source = qClean,

    // Most common description for each code
    WithDesc = Table.AddColumn(Source, "d", each Text.Upper(Text.Trim(if [Description] = null then "" else [Description])), type text),
    DescCount = Table.Group(WithDesc, {"StockCode", "d"}, {{"n", each Table.RowCount(_), Int64.Type}}),
    DescTop = Table.Group(DescCount, {"StockCode"}, {{"description", each Table.Max(_, "n")[d], type text}}),

    Totals = Table.Group(Source, {"StockCode"}, {
                 {"units",     each List.Sum([Quantity]), Int64.Type},
                 {"sales",     each List.Sum(Table.SelectRows(_, each [type] = "Sale")[net_value]), type number},
                 {"returns",   each - List.Sum(Table.SelectRows(_, each [type] = "Return")[net_value]), type number},
                 {"net_value", each List.Sum([net_value]), type number}}),
    NoNulls = Table.ReplaceValue(Totals, null, 0, Replacer.ReplaceValue, {"sales", "returns"}),

    Joined   = Table.NestedJoin(NoNulls, {"StockCode"}, DescTop, {"StockCode"}, "D", JoinKind.LeftOuter),
    Expanded = Table.ExpandTableColumn(Joined, "D", {"description"}),
    Renamed  = Table.RenameColumns(Expanded, {{"StockCode", "stock_code"}}),
    Ordered  = Table.ReorderColumns(Renamed, {"stock_code", "description", "units", "sales", "returns", "net_value"}),
    Sorted   = Table.Sort(Ordered, {{"net_value", Order.Descending}, {"stock_code", Order.Ascending}})
in
    Sorted
