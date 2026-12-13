"""Download UCI Online Retail II (CC BY 4.0) into data/raw."""
import io, pathlib, urllib.request, zipfile

URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
RAW = pathlib.Path(__file__).parent / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

out = RAW / "online_retail_II.xlsx"
if out.exists():
    print("Already downloaded:", out)
else:
    print("Downloading", URL)
    blob = urllib.request.urlopen(URL, timeout=300).read()
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for name in z.namelist():
            if name.lower().endswith(".xlsx"):
                out.write_bytes(z.read(name))
                print("Saved", out, round(out.stat().st_size / 1e6, 1), "MB")
