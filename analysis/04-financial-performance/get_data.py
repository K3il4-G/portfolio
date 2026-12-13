"""Step 1: download Microsoft's AdventureWorks data warehouse sample and load
the tables this project needs into a local SQLite database.

Source: github.com/microsoft/sql-server-samples (MIT license), release
"adventureworks", AdventureWorksDW-data-warehouse-install-script.zip.
The files are pipe-delimited UTF-8 without headers; column names and types
are read from the install script (instawdbdw.sql) inside the same zip.

Writes data/adventureworks.db (not committed: rebuilt by this script).
"""
import re
import sqlite3
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "data" / "raw"
DB = HERE / "data" / "adventureworks.db"
URL = ("https://github.com/microsoft/sql-server-samples/releases/download/"
       "adventureworks/AdventureWorksDW-data-warehouse-install-script.zip")

TABLES = ["DimDate", "DimProduct", "DimProductSubcategory", "DimProductCategory",
          "DimCustomer", "DimGeography", "DimReseller", "DimSalesTerritory",
          "DimEmployee", "DimPromotion", "DimCurrency", "FactInternetSales",
          "FactResellerSales", "FactSalesQuota", "FactFinance", "DimAccount",
          "DimScenario", "DimOrganization", "DimDepartmentGroup", "FactCurrencyRate"]
# Images and personal details (fictional, but not needed) are left out
DROP = {"LargePhoto", "EmployeePhoto", "SalesTerritoryImage", "Title", "FirstName",
        "MiddleName", "LastName", "Suffix", "EmailAddress", "Phone", "AddressLine1",
        "AddressLine2", "BirthDate", "EmergencyContactName", "EmergencyContactPhone",
        "LoginID", "EmployeeNationalIDAlternateKey", "ParentEmployeeNationalIDAlternateKey",
        "NameStyle", "BaseRate"}
SQLTYPE = {"int": "INTEGER", "smallint": "INTEGER", "tinyint": "INTEGER", "bigint": "INTEGER",
           "bit": "INTEGER", "money": "REAL", "float": "REAL", "real": "REAL",
           "decimal": "REAL", "numeric": "REAL"}


def fetch():
    RAW.mkdir(parents=True, exist_ok=True)
    z = RAW / "awdw.zip"
    if not z.exists():
        print("Downloading AdventureWorksDW (~20 MB) ...")
        urllib.request.urlretrieve(URL, z)
    with zipfile.ZipFile(z) as zf:
        for name in zf.namelist():
            base = Path(name).name
            if base == "instawdbdw.sql" or base[:-4] in TABLES:
                (RAW / base).write_bytes(zf.read(name))


def schema():
    ddl = (RAW / "instawdbdw.sql").read_text(encoding="utf-8-sig", errors="replace")
    out = {}
    for m in re.finditer(r"CREATE TABLE \[dbo\]\.\[(\w+)\]\((.*?)\n\)", ddl, re.S):
        cols = re.findall(r"^\s*\[(\w+)\] \[(\w+)\]", m.group(2), re.M)
        out[m.group(1)] = cols
    return out


def load():
    cols_by_table = schema()
    DB.unlink(missing_ok=True)
    con = sqlite3.connect(DB)
    for t in TABLES:
        cols = cols_by_table[t]
        keep = [i for i, (c, _) in enumerate(cols) if c not in DROP]
        types = [SQLTYPE.get(cols[i][1].lower(), "TEXT") for i in keep]
        con.execute(f"CREATE TABLE {t} (" + ", ".join(
            f"{cols[i][0]} {ty}" for i, ty in zip(keep, types)) + ")")
        rows, bad = [], 0
        for line in (RAW / f"{t}.csv").read_text(encoding="utf-8-sig").split("\n"):
            if not line.strip():
                continue
            f = line.rstrip("\r").split("|")
            if len(f) != len(cols):
                bad += 1
                continue
            row = []
            for i, ty in zip(keep, types):
                v = f[i]
                row.append(None if v == "" else int(v) if ty == "INTEGER" else
                           float(v) if ty == "REAL" else v)
            rows.append(row)
        con.executemany(f"INSERT INTO {t} VALUES ({','.join('?' * len(keep))})", rows)
        print(f"  {t:24s} {len(rows):7,} rows" + (f"  ({bad} malformed lines skipped)" if bad else ""))
    con.commit()
    con.close()


if __name__ == "__main__":
    fetch()
    print("Loading into SQLite ...")
    load()
    print(f"Done: {DB}")
