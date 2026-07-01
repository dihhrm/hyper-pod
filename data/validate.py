#!/usr/bin/env python3
"""QA dos dados coletados (stdlib). Gaps, duplicatas, zeros e cross-check HL x Binance."""
import gzip, csv, glob, os, statistics
from datetime import datetime, timezone

RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "raw")
STEP = {"1m":60_000,"5m":300_000,"15m":900_000,"1h":3_600_000,"4h":14_400_000,"1d":86_400_000}
def u(m): return datetime.fromtimestamp(m/1000, timezone.utc)

def load(fn):
    with gzip.open(fn,"rt") as f:
        r=list(csv.reader(f)); return r[0], r[1:]

def check_candles(fn):
    iv = fn.split("_")[-1].replace(".csv.gz","")
    _, rows = load(fn)
    ts = [int(x[0]) for x in rows]
    step = STEP.get(iv)
    gaps = sum(1 for i in range(1,len(ts)) if ts[i]-ts[i-1] != step) if step else -1
    dups = len(ts)-len(set(ts))
    bad = sum(1 for x in rows if any(float(v)<=0 for v in x[1:5]))  # OHLC>0
    print(f"  {os.path.basename(fn):34s} n={len(rows):>7} {u(ts[0]):%Y-%m-%d}..{u(ts[-1]):%Y-%m-%d} "
          f"gaps={gaps} dups={dups} bad_ohlc={bad}")
    return {iv: {int(x[0]): float(x[4]) for x in rows}}  # close by ts

def check_funding(fn, hourly=True):
    _, rows = load(fn)
    rates = [float(x[1]) for x in rows]
    per = "hourly" if hourly else "8h"
    periods_yr = 24*365 if hourly else 3*365
    ann = statistics.mean(rates)*periods_yr*100
    print(f"  {os.path.basename(fn):34s} n={len(rows):>7} mean_{per}={statistics.mean(rates):+.6f} "
          f"~ann={ann:+.2f}%  min={min(rates):+.5f} max={max(rates):+.5f}")

print("=== CANDLES ===")
hl_closes, bn_closes = {}, {}
for fn in sorted(glob.glob(f"{RAW}/candles_BTC_*.csv.gz")):
    hl_closes.update(check_candles(fn))
for fn in sorted(glob.glob(f"{RAW}/binance_BTCUSDT_1*.csv.gz")):
    bn_closes.update(check_candles(fn))

print("=== FUNDING ===")
check_funding(f"{RAW}/funding_BTC_1h.csv.gz", hourly=True)
check_funding(f"{RAW}/binance_BTCUSDT_funding_8h.csv.gz", hourly=False)

print("=== CROSS-CHECK HL vs Binance (1d closes, overlap) ===")
hl = hl_closes.get("1d", {}); bn = bn_closes.get("1d", {})
if not bn:  # se 1d binance nao coletado, reamostra 1h->1d por bucket diario
    bn1h = bn_closes.get("1h", {})
    daily = {}
    for ts in sorted(bn1h):
        day = ts - (ts % 86_400_000); daily[day] = bn1h[ts]  # ultimo close do dia
    bn = daily
common = sorted(set(hl) & set(bn))
if common:
    sp = [abs(hl[t]-bn[t])/bn[t]*1e4 for t in common]  # bps
    print(f"  overlap_days={len(common)} mean_abs_spread={statistics.mean(sp):.1f}bps "
          f"median={statistics.median(sp):.1f}bps max={max(sp):.1f}bps")
