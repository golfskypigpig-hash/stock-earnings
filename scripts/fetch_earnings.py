import json
import os
import time
import calendar
from datetime import datetime, timezone
import requests
import yfinance as yf

API_KEY = os.environ["FINNHUB_API_KEY"]

# เงื่อนไขการกรอง (ปรับตัวเลขได้ตามต้องการ)
MIN_MARKET_CAP = 2_000_000_000   # 2 พันล้านดอลลาร์ (ขนาดกลาง Mid-Cap ขึ้นไป)
MIN_YEARS_OLD = 5                # เปิดกิจการ/IPO มาแล้วมากกว่า 5 ปี
MAX_TO_CHECK = 120               # จำกัดจำนวนหุ้นที่ดึงข้อมูลลึกต่อรอบ เพื่อไม่ให้รันนานเกินไป

now = datetime.now(timezone.utc)
year, month = now.year, now.month
last_day = calendar.monthrange(year, month)[1]

from_date = f"{year}-{month:02d}-01"
to_date = f"{year}-{month:02d}-{last_day:02d}"

# 1. ดึงปฏิทินงบทั้งเดือนปัจจุบันจาก Finnhub
res = requests.get(
    "https://finnhub.io/api/v1/calendar/earnings",
    params={"from": from_date, "to": to_date, "token": API_KEY},
    timeout=30,
)
res.raise_for_status()
raw_events = res.json().get("earningsCalendar", [])

# เอาเฉพาะหุ้นสหรัฐฯ ที่มีตัวย่อปกติ (ไม่เอาตัวย่อยาว/มีจุด) และเรียงเอาไม่ซ้ำ
seen = set()
candidates = []
for item in raw_events:
    sym = item.get("symbol", "").upper().strip()
    if not sym or sym in seen or "." in sym or len(sym) > 5:
        continue
    seen.add(sym)
    candidates.append(item)

hour_map = {
    "bmo": "ก่อนตลาดเปิด (BMO)",
    "amc": "หลังตลาดปิด (AMC)",
    "dmh": "ระหว่างตลาดเปิด (DMH)",
}

passed = []
checked = 0

for item in candidates:
    if checked >= MAX_TO_CHECK:
        break
    sym = item["symbol"].upper().strip()
    checked += 1

    try:
        # 2. เช็คอายุบริษัท (จากวัน IPO ใน Finnhub)
        prof_res = requests.get(
            "https://finnhub.io/api/v1/stock/profile2",
            params={"symbol": sym, "token": API_KEY},
            timeout=15,
        )
        profile = prof_res.json() if prof_res.ok else {}
        ipo_str = profile.get("ipo", "")
        if not ipo_str:
            time.sleep(1.05)  # กันติดลิมิต Finnhub 60 ครั้ง/นาที
            continue

        ipo_date = datetime.strptime(ipo_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        age_years = (now - ipo_date).days / 365.25
        if age_years <= MIN_YEARS_OLD:
            time.sleep(1.05)
            continue

        # 3 & 4. เช็คขนาดบริษัท (Market Cap) และกระแสเงินสด (Free Cash Flow) ด้วย yfinance
        ticker = yf.Ticker(sym)
        info = ticker.info or {}
        mcap = info.get("marketCap") or 0
        fcf = info.get("freeCashflow")

        if mcap < MIN_MARKET_CAP:
            time.sleep(1.05)
            continue

        if fcf is None or fcf <= 0:
            time.sleep(1.05)
            continue

        passed.append({
            "symbol": sym,
            "name": profile.get("name") or info.get("shortName") or sym,
            "date": item.get("date", ""),
            "time": hour_map.get(item.get("hour", ""), "ยังไม่ระบุเวลา"),
            "ageYears": round(age_years, 1),
            "marketCapB": round(mcap / 1e9, 2),
            "fcfM": round(fcf / 1e6, 1),
            "epsEstimate": item.get("epsEstimate"),
        })
    except Exception:
        pass

    time.sleep(1.05)

passed.sort(key=lambda x: x["date"])

os.makedirs("docs", exist_ok=True)
with open("docs/earnings.json", "w", encoding="utf-8") as f:
    json.dump(
        {
            "updatedAt": now.strftime("%Y-%m-%d %H:%M UTC"),
            "range": f"{from_date} ถึง {to_date}",
            "checked": checked,
            "events": passed,
        },
        f,
        ensure_ascii=False,
        indent=2,
    )

print(f"Checked {checked} stocks, passed {len(passed)} stocks.")
