"""Download the Chinook sample database (SQLite, v1.4.5) to data/chinook.sqlite.
Source: https://github.com/lerocha/chinook-database (MIT licence)."""
import os
import urllib.request

URL = "https://github.com/lerocha/chinook-database/releases/download/v1.4.5/Chinook_Sqlite.sqlite"
os.makedirs("data", exist_ok=True)
urllib.request.urlretrieve(URL, "data/chinook.sqlite")
print("saved data/chinook.sqlite", os.path.getsize("data/chinook.sqlite") // 1024, "KB")
