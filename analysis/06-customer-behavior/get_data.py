"""Download the Hotel Booking Demand data (Antonio, de Almeida & Nunes, 2019,
Data in Brief 22) from the TidyTuesday copy into data/raw/hotels.csv."""
import os
import urllib.request

URL = "https://raw.githubusercontent.com/rfordatascience/tidytuesday/master/data/2020/2020-02-11/hotels.csv"
os.makedirs("data/raw", exist_ok=True)
urllib.request.urlretrieve(URL, "data/raw/hotels.csv")
print("saved data/raw/hotels.csv", os.path.getsize("data/raw/hotels.csv") // 1024, "KB")
