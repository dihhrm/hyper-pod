#!/usr/bin/env python3
"""Coletor de dados históricos da Hyperliquid (stdlib only).

Coleta candles (OHLCV) e funding horário para um coin via /info endpoint,
paginando por janelas de tempo e salvando CSV gzip em data/raw/.

Uso:
  python3 collect_hl.py candles BTC 1m  2025-01-01 2026-06-30
  python3 collect_hl.py candles BTC 1h  2022-01-01 2026-06-30
  python3 collect_hl.py funding BTC      2023-01-01 2026-06-30
"""
import csv, gzip, json, os, sys, time, urllib.request, warnings
from datetime import datetime, timezone
warnings.filterwarnings("ignore")

def u(ms_ts):  # ms -> "YYYY-MM-DD" UTC
    return datetime.fromtimestamp(ms_ts / 1000, timezone.utc)

API = "https://api.hyperliquid.xyz/info"
RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "raw")
os.makedirs(RAW, exist_ok=True)

# candles por request (limite prático da API ~5000) e ms por intervalo
INTERVAL_MS = {"1m":60_000,"5m":300_000,"15m":900_000,"1h":3_600_000,
               "4h":14_400_000,"1d":86_400_000}
PAGE = 5000

def ms(date_str):
    return int(datetime.strptime(date_str, "%Y-%m-%d")
               .replace(tzinfo=timezone.utc).timestamp() * 1000)

def post(payload, retries=5):
    body = json.dumps(payload).encode()
    for attempt in range(retries):
        try:
            req = urllib.request.Request(API, body,
                  {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except Exception as e:
            wait = 2 ** attempt
            print(f"  retry {attempt+1}/{retries} after {wait}s ({e})", flush=True)
            time.sleep(wait)
    raise RuntimeError("max retries exceeded")

def collect_candles(coin, interval, start, end):
    step = INTERVAL_MS[interval] * PAGE
    out = os.path.join(RAW, f"candles_{coin}_{interval}.csv.gz")
    seen, rows = set(), []
    t = start
    while t < end:
        win_end = min(t + step, end)
        data = post({"type":"candleSnapshot","req":{
            "coin":coin,"interval":interval,"startTime":t,"endTime":win_end}})
        for c in data:
            if c["t"] not in seen:
                seen.add(c["t"])
                rows.append([c["t"], c["o"], c["h"], c["l"], c["c"], c["v"], c["n"]])
        last = data[-1]["t"] if data else None
        print(f"  {interval} {u(t/1000):%Y-%m-%d} "
              f"-> +{len(data)} rows (total {len(rows)})", flush=True)
        # avança: se a API devolveu menos que uma página, pula a janela inteira
        t = max(win_end, (last + INTERVAL_MS[interval]) if last else win_end)
        time.sleep(0.4)
    rows.sort()
    with gzip.open(out, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_ms","open","high","low","close","volume","trades"])
        w.writerows(rows)
    print(f"WROTE {out}  rows={len(rows)}  "
          f"range={u(rows[0][0]/1000):%Y-%m-%d}.."
          f"{u(rows[-1][0]/1000):%Y-%m-%d}", flush=True)

def collect_funding(coin, start, end):
    out = os.path.join(RAW, f"funding_{coin}_1h.csv.gz")
    seen, rows = set(), []
    t = start
    while t < end:
        data = post({"type":"fundingHistory","coin":coin,
                     "startTime":t,"endTime":end})
        if not data:
            break
        new = 0
        for r in data:
            if r["time"] not in seen:
                seen.add(r["time"]); new += 1
                rows.append([r["time"], r["fundingRate"], r["premium"]])
        last = data[-1]["time"]
        print(f"  funding {u(t/1000):%Y-%m-%d} "
              f"-> +{new} (total {len(rows)})", flush=True)
        if last < t + 3_600_000:   # sem avanço -> fim
            break
        t = last + 3_600_000
        time.sleep(0.4)
    rows.sort()
    with gzip.open(out, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_ms","funding_rate_hourly","premium"])
        w.writerows(rows)
    print(f"WROTE {out}  rows={len(rows)}  "
          f"range={u(rows[0][0]/1000):%Y-%m-%d}.."
          f"{u(rows[-1][0]/1000):%Y-%m-%d}", flush=True)

if __name__ == "__main__":
    kind = sys.argv[1]
    if kind == "candles":
        _, _, coin, interval, s, e = sys.argv
        collect_candles(coin, interval, ms(s), ms(e))
    elif kind == "funding":
        _, _, coin, s, e = sys.argv
        collect_funding(coin, ms(s), ms(e))
    else:
        sys.exit("kind must be candles|funding")
