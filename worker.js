// Kindle dashboard data worker (draft, not deployed)
// Returns the same JSON shape as the current data.json, fetched on request.
// Secrets (set in Cloudflare dashboard, never in code): KMA_SERVICE_KEY, EXIM_AUTH_KEY
// Without keys: weather falls back to Open-Meteo, fx stays null (same as now).

const LAT = 37.4292, LON = 126.9876; // Gwacheon
const WCODE = {0:"맑음",1:"대체로 맑음",2:"부분적으로 흐림",3:"흐림",45:"안개",48:"안개",
  51:"약한 이슬비",53:"이슬비",55:"강한 이슬비",61:"약한 비",63:"비",65:"강한 비",
  71:"약한 눈",73:"눈",75:"강한 눈",77:"싸락눈",80:"소나기",81:"소나기",82:"강한 소나기",
  85:"눈 소나기",86:"눈 소나기",95:"뇌우",96:"뇌우",99:"뇌우"};
const SKY = {"1":"맑음","3":"구름 많음","4":"흐림"};
const PTY = {"0":"","1":"비","2":"비/눈","3":"눈","4":"소나기"};
const CURRENCIES = [["USD","미국 달러"],["EUR","유로"],["JPY(100)","일본 엔 (100)"],
  ["GBP","영국 파운드"],["CNY","중국 위안"],["AUD","호주 달러"]];

function kstNow() { return new Date(Date.now() + 9 * 3600 * 1000); }
function fmt(d) {
  const p = n => String(n).padStart(2, "0");
  return `${d.getUTCFullYear()}-${p(d.getUTCMonth()+1)}-${p(d.getUTCDate())} ${p(d.getUTCHours())}:${p(d.getUTCMinutes())}`;
}
function ymd(d) {
  const p = n => String(n).padStart(2, "0");
  return `${d.getUTCFullYear()}${p(d.getUTCMonth()+1)}${p(d.getUTCDate())}`;
}

// KMA Lambert conformal conic grid conversion (same as update.py)
function grid(lat, lon) {
  const RE = 6371.00877, GRID = 5.0, SLAT1 = 30.0, SLAT2 = 60.0;
  const OLON = 126.0, OLAT = 38.0, XO = 43, YO = 136, D = Math.PI / 180.0;
  const re = RE / GRID, slat1 = SLAT1 * D, slat2 = SLAT2 * D;
  const olon = OLON * D, olat = OLAT * D;
  let sn = Math.tan(Math.PI * 0.25 + slat2 * 0.5) / Math.tan(Math.PI * 0.25 + slat1 * 0.5);
  sn = Math.log(Math.cos(slat1) / Math.cos(slat2)) / Math.log(sn);
  let sf = Math.tan(Math.PI * 0.25 + slat1 * 0.5);
  sf = Math.pow(sf, sn) * Math.cos(slat1) / sn;
  let ro = Math.tan(Math.PI * 0.25 + olat * 0.5);
  ro = re * sf / Math.pow(ro, sn);
  let ra = Math.tan(Math.PI * 0.25 + lat * D * 0.5);
  ra = re * sf / Math.pow(ra, sn);
  let theta = lon * D - olon;
  if (theta > Math.PI) theta -= 2.0 * Math.PI;
  if (theta < -Math.PI) theta += 2.0 * Math.PI;
  theta *= sn;
  return [Math.floor(ra * Math.sin(theta) + XO + 1.5),
          Math.floor(ro - ra * Math.cos(theta) + YO + 1.5)];
}

async function weatherKma(key) {
  const [nx, ny] = grid(LAT, LON);
  const now = kstNow();
  const base = new Date(now.getTime() - 15 * 60 * 1000);
  const hours = [2,5,8,11,14,17,20,23];
  let bh = null;
  for (const h of hours) if (h <= base.getUTCHours()) bh = h;
  if (bh === null) { base.setUTCDate(base.getUTCDate() - 1); bh = 23; }
  const q = new URLSearchParams({serviceKey: key, pageNo: "1", numOfRows: "1000",
    dataType: "JSON", base_date: ymd(base), base_time: String(bh).padStart(2,"0") + "00",
    nx: String(nx), ny: String(ny)});
  const r = await fetch("https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst?" + q);
  const j = await r.json();
  const items = j.response.body.items.item;
  const today = ymd(now);
  const tomorrow = ymd(new Date(now.getTime() + 86400000));
  const curHour = String(now.getUTCHours()).padStart(2,"0") + "00";
  const vals = {};
  for (const it of items) {
    const k = it.fcstDate + "|" + it.category;
    (vals[k] = vals[k] || []).push([it.fcstTime, it.fcstValue]);
  }
  const pick = (date, cat, nearest) => {
    const rows = (vals[date + "|" + cat] || []).slice().sort();
    if (!rows.length) return null;
    if (nearest) {
      const f = rows.filter(x => x[0] >= curHour);
      return (f.length ? f[0] : rows[rows.length-1])[1];
    }
    return rows[0][1];
  };
  const extremes = date => {
    const tmn = pick(date, "TMN"), tmx = pick(date, "TMX");
    const temps = (vals[date + "|TMP"] || []).map(x => parseFloat(x[1]));
    return [tmn ? Math.round(parseFloat(tmn)) : (temps.length ? Math.round(Math.min(...temps)) : null),
            tmx ? Math.round(parseFloat(tmx)) : (temps.length ? Math.round(Math.max(...temps)) : null)];
  };
  const [todayLo, todayHi] = extremes(today);
  const [tomLo, tomHi] = extremes(tomorrow);
  const pops = (vals[today + "|POP"] || []).map(x => parseInt(x[1], 10));
  const pty = PTY[pick(today, "PTY", true)] || "";
  return {
    temp: Math.round(parseFloat(pick(today, "TMP", true))),
    desc: pty || SKY[pick(today, "SKY", true)] || "",
    humidity: parseInt(pick(today, "REH", true), 10),
    today_max: todayHi, today_min: todayLo,
    rain_prob: pops.length ? Math.max(...pops) : 0,
    tomorrow_max: tomHi, tomorrow_min: tomLo,
    source: "기상청",
  };
}

async function weatherFallback() {
  const url = `https://api.open-meteo.com/v1/forecast?latitude=${LAT}&longitude=${LON}` +
    "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code" +
    "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max" +
    "&timezone=Asia%2FSeoul&forecast_days=2";
  const j = await (await fetch(url)).json();
  const c = j.current, d = j.daily;
  return {
    temp: Math.round(c.temperature_2m),
    desc: WCODE[c.weather_code] || "",
    feels: Math.round(c.apparent_temperature),
    humidity: c.relative_humidity_2m,
    today_max: Math.round(d.temperature_2m_max[0]),
    today_min: Math.round(d.temperature_2m_min[0]),
    rain_prob: d.precipitation_probability_max[0],
    tomorrow_max: Math.round(d.temperature_2m_max[1]),
    tomorrow_min: Math.round(d.temperature_2m_min[1]),
    source: "Open-Meteo (기상청 키 대기 중)",
  };
}

async function exchange(key) {
  const now = kstNow();
  for (let back = 0; back < 8; back++) {
    const day = new Date(now.getTime() - back * 86400000);
    const q = new URLSearchParams({authkey: key, searchdate: ymd(day), data: "AP01"});
    const rows = await (await fetch(
      "https://oapi.koreaexim.go.kr/site/program/financial/exchangeJSON?" + q)).json();
    if (rows && rows.length && rows[0].result === 1) {
      const byUnit = {};
      for (const r of rows) byUnit[r.cur_unit] = r;
      const fx = [];
      for (const [unit, name] of CURRENCIES)
        if (byUnit[unit]) fx.push({unit, name, rate: byUnit[unit].deal_bas_r});
      const s = ymd(day);
      return [fx, `${s.slice(0,4)}-${s.slice(4,6)}-${s.slice(6,8)}`];
    }
  }
  throw new Error("no exchange data in last 8 days");
}

export default {
  async fetch(request, env, ctx) {
    const cache = caches.default;
    const cacheKey = new Request(new URL(request.url).origin + "/data", request);
    const hit = await cache.match(cacheKey);
    if (hit) return hit;

    const data = {updated: fmt(kstNow()), weather: null, fx: null, fx_date: null};
    try {
      data.weather = env.KMA_SERVICE_KEY
        ? await weatherKma(env.KMA_SERVICE_KEY.trim())
        : await weatherFallback();
    } catch (e) {
      try { data.weather = await weatherFallback(); } catch (_) {}
    }
    if (env.EXIM_AUTH_KEY) {
      try { [data.fx, data.fx_date] = await exchange(env.EXIM_AUTH_KEY.trim()); }
      catch (e) {}
    }

    const res = new Response(JSON.stringify(data), {
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Access-Control-Allow-Origin": "*",
        "Cache-Control": "public, max-age=600",
      },
    });
    ctx.waitUntil(cache.put(cacheKey, res.clone()));
    return res;
  },
};
