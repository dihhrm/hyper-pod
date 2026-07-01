#!/usr/bin/env python3
"""Coletor de referência Binance USDⓈ-M (BTCUSDT perp), stdlib only.

Preenche o histórico sub-diário que a API da Hyperliquid NAO retém
(candleSnapshot só devolve ~5000 candles por intervalo). Fonte marcada
como 'binance_ref' — usada como série de preço longa para backtest e como
segunda perna no cross-venue funding-carry. NAO substitui a verdade da HL.

Uso:
  python3 collect_binance.py klines  1h 2022-01-01 2026-06-30
  python3 collect_binance.py klines  1m 2025-06-30 2026-06-30
  python3 collect_binance.py funding    2022-01-01 2026-06-30
"""
import csv, gzip, json, os, sys, time, urllib.request, warnings
from datetime import datetime, timezone
warnings.filterwarnings("ignore")

FAPI = "https://fapi.binance.com"
SYMBOL = "BTCUSDT"
RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "raw")
os.makedirs(RAW, exist_ok=True)
INTERVAL_MS = {"1m":60_000,"5m":300_000,"15m":900_000,"1h":3_600_000,
               "4h":14_400_000,"1d":86_400_000}

def ms(d): return int(datetime.strptime(d,"%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()*1000)
def u(m):  return datetime.fromtimestamp(m/1000, timezone.utc)

def get(path, retries=5):
    for a in range(retries):
        try:
            with urllib.request.urlopen(FAPI+path, timeout=30) as r:
                return json.loads(r.read())
        except Exception as e:
            print(f"  retry {a+1}/{retries} ({e})", flush=True); time.sleep(2**a)
    raise RuntimeError("max retries")

def klines(interval, start, end):
    out = os.path.join(RAW, f"binance_BTCUSDT_{interval}.csv.gz")
    span = INTERVAL_MS[interval]*1500
    rows, seen, t = [], set(), start
    while t < end:
        we = min(t+span, end)
        data = get(f"/fapi/v1/klines?symbol={SYMBOL}&interval={interval}"
                   f"&startTime={t}&endTime={we}&limit=1500")
        for k in data:
            if k[0] not in seen:
                seen.add(k[0]); rows.append([k[0],k[1],k[2],k[3],k[4],k[5],k[8]])
        if not data: t = we
        else: t = max(we, data[-1][0]+INTERVAL_MS[interval])
        if len(rows) % 30000 < 1500:
            print(f"  {interval} {u(t):%Y-%m-%d} total={len(rows)}", flush=True)
        time.sleep(0.25)
    rows.sort()
    with gzip.open(out,"wt",newline="") as f:
        w=csv.writer(f); w.writerow(["time_ms","open","high","low","close","volume","trades"]); w.writerows(rows)
    print(f"WROTE {out} rows={len(rows)} {u(rows[0][0]):%Y-%m-%d}..{u(rows[-1][0]):%Y-%m-%d}", flush=True)

def funding(start, end):
    out = os.path.join(RAW, "binance_BTCUSDT_funding_8h.csv.gz")
    rows, seen, t = [], set(), start
    while t < end:
        data = get(f"/fapi/v1/fundingRate?symbol={SYMBOL}&startTime={t}&endTime={end}&limit=1000")
        if not data: break
        for r in data:
            if r["fundingTime"] not in seen:
                seen.add(r["fundingTime"]); rows.append([r["fundingTime"], r["fundingRate"]])
        last = data[-1]["fundingTime"]
        if last < t: break
        t = last + 1
        print(f"  funding {u(t):%Y-%m-%d} total={len(rows)}", flush=True)
        time.sleep(0.25)
    rows.sort()
    with gzip.open(out,"wt",newline="") as f:
        w=csv.writer(f); w.writerow(["time_ms","funding_rate_8h"]); w.writerows(rows)
    print(f"WROTE {out} rows={len(rows)} {u(rows[0][0]):%Y-%m-%d}..{u(rows[-1][0]):%Y-%m-%d}", flush=True)

if __name__=="__main__":
    if sys.argv[1]=="klines":
        klines(sys.argv[2], ms(sys.argv[3]), ms(sys.argv[4]))
    elif sys.argv[1]=="funding":
        funding(ms(sys.argv[2]), ms(sys.argv[3]))
