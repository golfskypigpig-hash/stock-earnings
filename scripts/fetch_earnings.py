import os
import json
from datetime import datetime, timedelta
import requests

API_KEY = os.environ["FINNHUB_API_KEY"]

WATCHLIST = ["ASML", "HUBS", "NVDA", "MU", "EOSE", "ORCL", "GOOGL", "AMD", "SNDK"]

today = datetime.utcnow().date()
end_date = today + timedelta(days=30)

url = "https://finnhub.io/api/v1/calendar/earnings"
params = {
    "from": today.isoformat(),
    "to": end_date.isoformat(),
    "token": API_KEY,
}

res = requests.get(url, params=params, timeout=30)
res.raise_for_status()
data = res.json().get("earningsCalendar", [])

hour_map = {
    "bmo": "ก่อนตลาดเปิด (BMO)",
    "amc": "หลังตลาดปิด (AMC)",
    "dmh": "ระหว่างตลาดเปิด (DMH)",
}

filtered = []
for item in data:
    sym = item.get("symbol", "").upper()
    if sym in WATCHLIST:
        filtered.append({
            "symbol": sym,
            "date": item.get("date", ""),
            "time": hour_map.get(item.get("hour", ""), "ยังไม่ระบุเวลา"),
            "epsEstimate": item.get("epsEstimate"),
            "revenueEstimate": item.get("revenueEstimate"),
        })

filtered.sort(key=lambda x: x["date"])

output = {
    "updatedAt": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
    "range": f"{today.isoformat()} ถึง {end_date.isoformat()}",
    "events": filtered,
}

os.makedirs("docs", exist_ok=True)
with open("docs/earnings.json", "w", encoding="utf-8") as f:
    json.dump(output, f, ensure_ascii=False, indent=2)

print(f"Found {len(filtered)} earnings events.")
