#!/usr/bin/env python3
"""Fetch Gwacheon weather + Korean top news, write data.json for the dashboard."""
import json
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0 (kindle_dash dashboard updater)"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def weather():
    url = (
        "https://api.open-meteo.com/v1/forecast?latitude=37.4292&longitude=126.9876"
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code"
        "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"
        "&timezone=Asia%2FSeoul&forecast_days=2"
    )
    j = json.loads(get(url))
    c, d = j["current"], j["daily"]
    return {
        "temp": round(c["temperature_2m"]),
        "feels": round(c["apparent_temperature"]),
        "humidity": c["relative_humidity_2m"],
        "code": c["weather_code"],
        "today_max": round(d["temperature_2m_max"][0]),
        "today_min": round(d["temperature_2m_min"][0]),
        "rain_prob": d["precipitation_probability_max"][0],
        "tomorrow_max": round(d["temperature_2m_max"][1]),
        "tomorrow_min": round(d["temperature_2m_min"][1]),
    }


def news():
    rss = get("https://news.google.com/rss?hl=ko&gl=KR&ceid=KR:ko")
    root = ET.fromstring(rss)
    items = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        src_el = item.find("source")
        src = (src_el.text or "").strip() if src_el is not None else ""
        if src and title.endswith(" - " + src):
            title = title[: -(len(src) + 3)]
        if title:
            items.append({"title": title, "src": src})
        if len(items) >= 6:
            break
    return items


def main():
    try:
        old = json.load(open("data.json", encoding="utf-8"))
    except Exception:
        old = {}
    data = {"updated": datetime.now(KST).strftime("%Y-%m-%d %H:%M")}
    for key, fn in (("weather", weather), ("news", news)):
        try:
            data[key] = fn()
        except Exception as e:
            print(f"{key} failed: {e}; keeping previous")
            data[key] = old.get(key)
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("wrote data.json", data["updated"])


if __name__ == "__main__":
    main()
