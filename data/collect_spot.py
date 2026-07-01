#!/usr/bin/env python3
"""Coleta Binance SPOT BTCUSDT (perna long do cash-and-carry). stdlib only."""
import csv, gzip, json, os, sys, time, urllib.request
from datetime import datetime, timezone
BASE="https://api.binance.com"; SYM="BTCUSDT"
RAW=os.path.join(os.path.dirname(os.path.abspath(__file__)),"raw")
STEP={"1h":3_600_000,"1d":86_400_000}
def ms(d): return int(datetime.strptime(d,"%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()*1000)
def u(m): return datetime.fromtimestamp(m/1000,timezone.utc)
def get(p,retries=5):
    for a in range(retries):
        try:
            with urllib.request.urlopen(BASE+p,timeout=30) as r: return json.loads(r.read())
        except Exception as e: print("retry",e,flush=True); time.sleep(2**a)
    raise RuntimeError("fail")
def run(interval,start,end):
    out=os.path.join(RAW,f"binance_spot_BTCUSDT_{interval}.csv.gz")
    span=STEP[interval]*1000; rows=[]; seen=set(); t=start
    while t<end:
        we=min(t+span,end)
        data=get(f"/api/v3/klines?symbol={SYM}&interval={interval}&startTime={t}&endTime={we}&limit=1000")
        for k in data:
            if k[0] not in seen: seen.add(k[0]); rows.append([k[0],k[1],k[2],k[3],k[4],k[5]])
        t=we if not data else max(we,data[-1][0]+STEP[interval])
        time.sleep(0.2)
    rows.sort()
    with gzip.open(out,"wt",newline="") as f:
        w=csv.writer(f); w.writerow(["time_ms","open","high","low","close","volume"]); w.writerows(rows)
    print(f"WROTE {out} rows={len(rows)} {u(rows[0][0]):%Y-%m-%d}..{u(rows[-1][0]):%Y-%m-%d}",flush=True)
if __name__=="__main__":
    run(sys.argv[1], ms(sys.argv[2]), ms(sys.argv[3]))
