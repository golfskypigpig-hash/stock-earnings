import calendar
import json
import os
import time
from datetime import datetime, timezone
import requests
import yfinance as yf

API_KEY = os.environ["FINNHUB_API_KEY"]
MAX_TO_CHECK = 120  # จำนวนสูงสุดที่สแกนต่อรอบ เพื่อไม่ให้ Action รันนานเกินไป

now = datetime.now(timezone.utc)
year, month = now.year, now.month
last_day = calendar.monthrange(year, month)[1]

from_date = f"{year}-{month:02d}-01"
to_date = f"{year}-{month:02d}-{last_day:02d}"
current_month_prefix = f"{year}-{month:02d}-"

res = requests.get(
    "https://finnhub.io/api/v1/calendar/earnings",
    params={"from": from_date, "to": to_date, "token": API_KEY},
    timeout=30,
)
res.raise_for_status()
raw_events = res.json().get("earningsCalendar", [])

seen = set()
candidates = []
for item in raw_events:
    sym = (item.get("symbol") or "").upper().strip()
    ev_date = (item.get("date") or "").strip()
    if not sym or not ev_date or sym in seen or "." in sym or len(sym) > 5:
        continue
    if not ev_date.startswith(current_month_prefix):
        continue
    seen.add(sym)
    candidates.append(item)

hour_map = {
    "bmo": "ก่อนตลาดเปิด (BMO)",
    "amc": "หลังตลาดปิด (AMC)",
    "dmh": "ระหว่างตลาดเปิด (DMH)",
}

events = []
checked = 0

for item in candidates:
    if checked >= MAX_TO_CHECK:
        break
    sym = (item.get("symbol") or "").upper().strip()
    checked += 1

    name = sym
    sector = "Other"
    mcap_b = None
    fcf_m = None
    total_cash_b = None
    total_debt_b = None
    avg_surprise_pct = None

    try:
        prof_res = requests.get(
            "https://finnhub.io/api/v1/stock/profile2",
            params={"symbol": sym, "token": API_KEY},
            timeout=15,
        )
        profile = prof_res.json() if prof_res.ok else {}
        name = profile.get("name") or sym
        sector = profile.get("finnhubIndustry") or "Other"
    except Exception:
        pass

    try:
        earn_res = requests.get(
            "https://finnhub.io/api/v1/stock/earnings",
            params={"symbol": sym, "token": API_KEY},
            timeout=15,
        )
        if earn_res.ok:
            hist = earn_res.json() or []
            surprises = [
                h.get("surprisePercent")
                for h in hist[:4]
                if h.get("surprisePercent") is not None
            ]
            if surprises:
                avg_surprise_pct = round(sum(surprises) / len(surprises), 2)
    except Exception:
        pass

    try:
        info = yf.Ticker(sym).info or {}
        name = info.get("shortName") or name
        sector = info.get("sector") or sector
        if info.get("marketCap"):
            mcap_b = round(info["marketCap"] / 1e9, 2)
        if info.get("freeCashflow") is not None:
            fcf_m = round(info["freeCashflow"] / 1e6, 1)
        if info.get("totalCash") is not None:
            total_cash_b = round(info["totalCash"] / 1e9, 2)
        if info.get("totalDebt") is not None:
            total_debt_b = round(info["totalDebt"] / 1e9, 2)
    except Exception:
        pass

    events.append({
        "symbol": sym,
        "name": name,
        "sector": sector,
        "date": item.get("date", ""),
        "time": hour_map.get(item.get("hour", ""), "ยังไม่ระบุเวลา"),
        "epsEstimate": item.get("epsEstimate"),
        "marketCapB": mcap_b,
        "fcfM": fcf_m,
        "cashB": total_cash_b,
        "debtB": total_debt_b,
        "avgSurprisePct": avg_surprise_pct,
    })

    time.sleep(1.1)

events.sort(key=lambda x: x["date"])

os.makedirs("docs", exist_ok=True)
with open("docs/earnings.json", "w", encoding="utf-8") as f:
    json.dump(
        {
            "updatedAt": now.strftime("%Y-%m-%d %H:%M UTC"),
            "range": f"{from_date} ถึง {to_date}",
            "checked": checked,
            "events": events,
        },
        f,
        ensure_ascii=False,
        indent=2,
    )

print(f"Month {current_month_prefix[:-1]} | Checked {checked}, saved {len(events)}.")
