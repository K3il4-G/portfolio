// qClean: every export file in the folder, combined and cleaned.
// Load as: Connection only. The two queries below build on it.
let
    // The folder named on the Settings sheet (cell B3, named FolderPath)
    Folder   = Excel.CurrentWorkbook(){[Name = "FolderPath"]}[Content]{0}[Column1],
    Files    = Folder.Files(Folder),
    Exports  = Table.SelectRows(Files, each Text.StartsWith([Name], "online-retail-") and [Extension] = ".csv"),
    Parsed   = Table.AddColumn(Exports, "Data", each
                   Table.PromoteHeaders(
                       Csv.Document([Content], [Delimiter = ",", Columns = 8, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
                       [PromoteAllScalars = true])),
    Combined = Table.Combine(Parsed[Data]),

    // "en-US": the files use a decimal point, whatever the computer's language
    Typed = Table.TransformColumnTypes(Combined, {
                {"Invoice", type text}, {"StockCode", type text}, {"Description", type text},
                {"Quantity", Int64.Type}, {"InvoiceDate", type datetime}, {"Price", type number},
                {"Customer ID", Int64.Type}, {"Country", type text}}, "en-US"),

    // 1. Lines recorded twice
    NoDuplicates = Table.Distinct(Typed),

    // 2. Codes that are not products (Settings sheet, tblExclude) and bad-debt invoices (A...)
    Exclude  = List.Buffer(Excel.CurrentWorkbook(){[Name = "tblExclude"]}[Content][code]),
    Products = Table.SelectRows(NoDuplicates, each
                   not List.Contains(Exclude, [StockCode]) and not Text.StartsWith([Invoice], "A")),

    // 3. 85123a and 85123A are the same product
    UpperCodes = Table.TransformColumns(Products, {{"StockCode", each Text.Upper(Text.Trim(_)), type text}}),

    // 4. Cancellations (invoice starts with C) are returns
    WithType = Table.AddColumn(UpperCodes, "type", each
                   if Text.StartsWith([Invoice], "C") then "Return" else "Sale", type text),

    // 5. Keep lines with a value: sales with a positive quantity, returns with a negative one
    Valid = Table.SelectRows(WithType, each [Price] > 0 and
                (([type] = "Sale" and [Quantity] > 0) or ([type] = "Return" and [Quantity] < 0))),

    // 6. Month and value. Returns stay negative, so a plain sum is net of returns
    WithMonth = Table.AddColumn(Valid, "month", each Date.StartOfMonth(Date.From([InvoiceDate])), type date),
    WithValue = Table.AddColumn(WithMonth, "net_value", each [Quantity] * [Price], type number)
in
    WithValue
