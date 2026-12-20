#!/usr/bin/env python3
"""Fetch Gwacheon weather (KMA) + exchange rates (Korea Exim Bank), write data.json.

Keys come from environment variables (GitHub Actions secrets):
  KMA_SERVICE_KEY  - data.go.kr service key for 기상청 단기예보 조회서비스
  EXIM_AUTH_KEY    - Korea Exim Bank Open API authkey
Without a KMA key, weather falls back to Open-Meteo so the page never goes blank.
"""
import json
import math
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0 (kindle_dash dashboard updater)"}
LAT, LON = 37.4292, 126.9876  # Gwacheon


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def grid(lat, lon):
    """KMA Lambert conformal conic grid conversion."""
    RE, GRID = 6371.00877, 5.0
    SLAT1, SLAT2 = 30.0, 60.0
    OLON, OLAT = 126.0, 38.0
    XO, YO = 43, 136
    DEGRAD = math.pi / 180.0
    re = RE / GRID
    slat1, slat2 = SLAT1 * DEGRAD, SLAT2 * DEGRAD
    olon, olat = OLON * DEGRAD, OLAT * DEGRAD
    sn = math.tan(math.pi * 0.25 + slat2 * 0.5) / math.tan(math.pi * 0.25 + slat1 * 0.5)
    sn = math.log(math.cos(slat1) / math.cos(slat2)) / math.log(sn)
    sf = math.tan(math.pi * 0.25 + slat1 * 0.5)
    sf = (sf ** sn) * math.cos(slat1) / sn
    ro = math.tan(math.pi * 0.25 + olat * 0.5)
    ro = re * sf / (ro ** sn)
    ra = math.tan(math.pi * 0.25 + lat * DEGRAD * 0.5)
    ra = re * sf / (ra ** sn)
    theta = lon * DEGRAD - olon
    if theta > math.pi:
        theta -= 2.0 * math.pi
    if theta < -math.pi:
        theta += 2.0 * math.pi
    theta *= sn
    x = ra * math.sin(theta) + XO
    y = ro - ra * math.cos(theta) + YO
    return int(x + 1.5), int(y + 1.5)


SKY = {"1": "맑음", "3": "구름 많음", "4": "흐림"}
PTY = {"0": "", "1": "비", "2": "비/눈", "3": "눈", "4": "소나기"}


def weather_kma(key):
    nx, ny = grid(LAT, LON)
    now = datetime.now(KST)
    # village forecast base times: 02,05,08,11,14,17,20,23 (available ~10 min later)
    base = now - timedelta(minutes=15)
    hours = [2, 5, 8, 11, 14, 17, 20, 23]
    bh = max([h for h in hours if h <= base.hour], default=None)
    if bh is None:
        base -= timedelta(days=1)
        bh = 23
    base_date = base.strftime("%Y%m%d")
    base_time = f"{bh:02d}00"
    params = urllib.parse.urlencode({
        "serviceKey": key, "pageNo": 1, "numOfRows": 1000, "dataType": "JSON",
        "base_date": base_date, "base_time": base_time, "nx": nx, "ny": ny,
    })
    url = ("https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst?"
           + params)
    j = json.loads(get(url))
    items = j["response"]["body"]["items"]["item"]
    today = now.strftime("%Y%m%d")
    tomorrow = (now + timedelta(days=1)).strftime("%Y%m%d")
    cur_hour = now.strftime("%H00")
    vals = {}
    for it in items:
        vals.setdefault((it["fcstDate"], it["category"]), []).append(
            (it["fcstTime"], it["fcstValue"]))

    def pick(date, cat, nearest=False):
        rows = sorted(vals.get((date, cat), []))
        if not rows:
            return None
        if nearest:
            future = [r for r in rows if r[0] >= cur_hour]
            return (future[0] if future else rows[-1])[1]
        return rows[0][1]

    def extremes(date):
        tmn = pick(date, "TMN")
        tmx = pick(date, "TMX")
        temps = [float(v) for _, v in vals.get((date, "TMP"), [])]
        lo = round(float(tmn)) if tmn else (round(min(temps)) if temps else None)
        hi = round(float(tmx)) if tmx else (round(max(temps)) if temps else None)
        return lo, hi

    sky = SKY.get(pick(today, "SKY", nearest=True), "")
    pty = PTY.get(pick(today, "PTY", nearest=True), "")
    desc = pty if pty else sky
    today_lo, today_hi = extremes(today)
    tom_lo, tom_hi = extremes(tomorrow)
    pops = [int(v) for _, v in vals.get((today, "POP"), [])]
    return {
        "temp": round(float(pick(today, "TMP", nearest=True))),
        "desc": desc,
        "humidity": int(pick(today, "REH", nearest=True)),
        "today_max": today_hi, "today_min": today_lo,
        "rain_prob": max(pops) if pops else 0,
        "tomorrow_max": tom_hi, "tomorrow_min": tom_lo,
        "source": "기상청",
    }


WCODE = {0: "맑음", 1: "대체로 맑음", 2: "부분적으로 흐림", 3: "흐림", 45: "안개",
         48: "안개", 51: "약한 이슬비", 53: "이슬비", 55: "강한 이슬비",
         61: "약한 비", 63: "비", 65: "강한 비", 71: "약한 눈", 73: "눈",
         75: "강한 눈", 77: "싸락눈", 80: "소나기", 81: "소나기", 82: "강한 소나기",
         85: "눈 소나기", 86: "눈 소나기", 95: "뇌우", 96: "뇌우", 99: "뇌우"}


def weather_fallback():
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code"
        "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"
        "&timezone=Asia%2FSeoul&forecast_days=2"
    )
    j = json.loads(get(url))
    c, d = j["current"], j["daily"]
    return {
        "temp": round(c["temperature_2m"]),
        "desc": WCODE.get(c["weather_code"], ""),
        "feels": round(c["apparent_temperature"]),
        "humidity": c["relative_humidity_2m"],
        "today_max": round(d["temperature_2m_max"][0]),
        "today_min": round(d["temperature_2m_min"][0]),
        "rain_prob": d["precipitation_probability_max"][0],
        "tomorrow_max": round(d["temperature_2m_max"][1]),
        "tomorrow_min": round(d["temperature_2m_min"][1]),
        "source": "Open-Meteo (기상청 키 대기 중)",
    }


CURRENCIES = [("USD", "미국 달러"), ("EUR", "유로"), ("JPY(100)", "일본 엔 (100)"),
              ("GBP", "영국 파운드"), ("CNY", "중국 위안"), ("AUD", "호주 달러")]


def exchange(key):
    now = datetime.now(KST)
    for back in range(0, 8):
        day = now - timedelta(days=back)
        params = urllib.parse.urlencode({
            "authkey": key, "searchdate": day.strftime("%Y%m%d"), "data": "AP01",
        })
        url = "https://oapi.koreaexim.go.kr/site/program/financial/exchangeJSON?" + params
        rows = json.loads(get(url))
        if rows and rows[0].get("result") == 1:
            by_unit = {r["cur_unit"]: r for r in rows}
            fx = []
            for unit, name in CURRENCIES:
                r = by_unit.get(unit)
                if r:
                    fx.append({"unit": unit, "name": name,
                               "rate": r["deal_bas_r"]})
            return fx, day.strftime("%Y-%m-%d")
    raise RuntimeError("no exchange data in last 8 days")


def main():
    try:
        old = json.load(open("data.json", encoding="utf-8"))
    except Exception:
        old = {}
    data = {"updated": datetime.now(KST).strftime("%Y-%m-%d %H:%M")}

    kma_key = os.environ.get("KMA_SERVICE_KEY", "").strip()
    try:
        data["weather"] = weather_kma(kma_key) if kma_key else weather_fallback()
    except Exception as e:
        print(f"weather failed: {e}; keeping previous")
        data["weather"] = old.get("weather")

    exim_key = os.environ.get("EXIM_AUTH_KEY", "").strip()
    if exim_key:
        try:
            data["fx"], data["fx_date"] = exchange(exim_key)
        except Exception as e:
            print(f"exchange failed: {e}; keeping previous")
            data["fx"], data["fx_date"] = old.get("fx"), old.get("fx_date")
    else:
        data["fx"], data["fx_date"] = old.get("fx"), old.get("fx_date")

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("wrote data.json", data["updated"],
          "weather:", (data.get("weather") or {}).get("source"),
          "fx:", len(data.get("fx") or []))


if __name__ == "__main__":
    main()
