import pandas as pd, numpy as np
d = pd.read_csv("data/raw/hotels.csv")
print(d.shape); print(d.isna().sum()[d.isna().sum()>0])
print(d.groupby("hotel").is_canceled.agg(["size","mean"]))
print(d.groupby(["arrival_date_year"]).is_canceled.agg(["size","mean"]))
for c in ["deposit_type","market_segment","distribution_channel","customer_type","is_repeated_guest","required_car_parking_spaces","total_of_special_requests","previous_cancellations","meal"]:
    print(d.groupby(c).is_canceled.agg(["size","mean"]).round(3))
print(d.groupby(d.country.eq("PRT")).is_canceled.agg(["size","mean"]))
print(d.groupby(d.reserved_room_type!=d.assigned_room_type).is_canceled.agg(["size","mean"]))
print(d.groupby(d.booking_changes.clip(0,3)).is_canceled.agg(["size","mean"]))
nr = d[d.deposit_type=="Non Refund"]
print(nr.market_segment.value_counts().head(), nr.country.value_counts().head(), nr.hotel.value_counts(), nr.lead_time.describe(), nr.total_of_special_requests.value_counts())
print(d.reservation_status.value_counts())
print(d.lead_time.describe(), d.adr.describe())
