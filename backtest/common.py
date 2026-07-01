#!/usr/bin/env python3
"""Utilitários compartilhados de backtest (stdlib only).

Loaders de CSV gzip, resample, custos da Hyperliquid e métricas padrão.
Sem lookahead: as estratégias decidem em t e executam no open de t+1.
"""
import gzip, csv, os, math
from datetime import datetime, timezone

RAW = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "raw")
DAY_MS = 86_400_000

# ---- Custos Hyperliquid (bps = 0,01%) — ver design/backtesting/00-conventions.md ----
TAKER_BPS   = 4.5    # 0,045%
MAKER_BPS   = 1.5    # 0,015%
REBATE_BPS  = 0.3    # 0,0030% rebate de maker
SLIP_BPS    = 1.5    # slippage taker em BTC (muito líquido)
MAKER_NET_BPS = MAKER_BPS - REBATE_BPS   # 1,2 bps custo líquido de maker
TAKER_RT_BPS  = 2 * (TAKER_BPS + SLIP_BPS)  # round-trip taker = 12 bps

def u(m): return datetime.fromtimestamp(m/1000, timezone.utc)

# ---------------------------------------------------------------- loaders
def load_candles(fn):
    """Retorna dict de listas paralelas: ts(ms), o,h,l,c,v."""
    path = os.path.join(RAW, fn)
    ts=[];o=[];h=[];l=[];c=[];v=[]
    with gzip.open(path,"rt") as f:
        r=csv.reader(f); next(r)
        for row in r:
            ts.append(int(row[0])); o.append(float(row[1])); h.append(float(row[2]))
            l.append(float(row[3])); c.append(float(row[4])); v.append(float(row[5]))
    return {"ts":ts,"o":o,"h":h,"l":l,"c":c,"v":v}

def load_funding(fn):
    """Retorna (ts[], rate[]) — funding por período (HL=horário, Binance=8h)."""
    path = os.path.join(RAW, fn)
    ts=[]; rate=[]
    with gzip.open(path,"rt") as f:
        r=csv.reader(f); next(r)
        for row in r:
            ts.append(int(row[0])); rate.append(float(row[1]))
    return ts, rate

def resample(d, factor):
    """Agrega candles por blocos de `factor` barras (ex.: 1h->4h com factor=4)."""
    ts=[];o=[];h=[];l=[];c=[];v=[]
    n=len(d["ts"])
    for i in range(0, n - n % factor, factor):
        ts.append(d["ts"][i]); o.append(d["o"][i])
        h.append(max(d["h"][i:i+factor])); l.append(min(d["l"][i:i+factor]))
        c.append(d["c"][i+factor-1]); v.append(sum(d["v"][i:i+factor]))
    return {"ts":ts,"o":o,"h":h,"l":l,"c":c,"v":v}

# ---------------------------------------------------------------- indicadores
def atr(h,l,c,n):
    tr=[h[0]-l[0]]
    for i in range(1,len(c)):
        tr.append(max(h[i]-l[i], abs(h[i]-c[i-1]), abs(l[i]-c[i-1])))
    out=[None]*len(c); s=sum(tr[:n])/n; out[n-1]=s
    for i in range(n,len(c)):
        s=(s*(n-1)+tr[i])/n; out[i]=s
    return out

def adx(h,l,c,n):
    """ADX clássico de Wilder."""
    plus=[0.0]*len(c); minus=[0.0]*len(c); tr=[0.0]*len(c)
    for i in range(1,len(c)):
        up=h[i]-h[i-1]; dn=l[i-1]-l[i]
        plus[i]=up if (up>dn and up>0) else 0.0
        minus[i]=dn if (dn>up and dn>0) else 0.0
        tr[i]=max(h[i]-l[i], abs(h[i]-c[i-1]), abs(l[i]-c[i-1]))
    def smooth(x):
        out=[None]*len(x); s=sum(x[1:n+1]); out[n]=s
        for i in range(n+1,len(x)): s=s-s/n+x[i]; out[i]=s
        return out
    str_=smooth(tr); sp=smooth(plus); sm=smooth(minus)
    dx=[None]*len(c)
    for i in range(len(c)):
        if str_[i] and str_[i]>0:
            pdi=100*sp[i]/str_[i]; mdi=100*sm[i]/str_[i]
            dx[i]=100*abs(pdi-mdi)/(pdi+mdi) if (pdi+mdi)>0 else 0.0
    out=[None]*len(c); start=2*n
    vals=[dx[i] for i in range(n,start) if dx[i] is not None]
    if len(vals)>=n:
        s=sum(vals[:n])/n; out[start-1]=s
        for i in range(start,len(c)):
            if dx[i] is not None: s=(s*(n-1)+dx[i])/n; out[i]=s
    return out

# ---------------------------------------------------------------- métricas
def _daily_equity(curve):
    """curve: lista (ts_ms, equity) -> (dias[], equity_diaria[]) último valor por dia."""
    by={}
    for ts,eq in curve:
        by[ts - ts % DAY_MS]=eq
    days=sorted(by); return days, [by[d] for d in days]

def metrics(curve, trade_pnls=None):
    days, eq = _daily_equity(curve)
    if len(eq)<3: return {}
    rets=[(eq[i]/eq[i-1]-1) for i in range(1,len(eq)) if eq[i-1]>0]
    n_years=(days[-1]-days[0])/DAY_MS/365 or 1e-9
    cagr=(eq[-1]/eq[0])**(1/n_years)-1 if eq[0]>0 and eq[-1]>0 else float('nan')
    mean=sum(rets)/len(rets) if rets else 0
    var=sum((x-mean)**2 for x in rets)/len(rets) if rets else 0
    sd=math.sqrt(var)
    downs=[x for x in rets if x<0]
    dsd=math.sqrt(sum(x*x for x in downs)/len(downs)) if downs else 0
    sharpe=mean/sd*math.sqrt(365) if sd>0 else float('nan')
    sortino=mean/dsd*math.sqrt(365) if dsd>0 else float('nan')
    peak=-1e18; mdd=0
    for e in eq:
        peak=max(peak,e); mdd=max(mdd,(peak-e)/peak if peak>0 else 0)
    calmar=cagr/mdd if mdd>0 else float('nan')
    out={"CAGR":cagr,"Sharpe":sharpe,"Sortino":sortino,"MaxDD":mdd,
         "Calmar":calmar,"days":len(eq),"final_mult":eq[-1]/eq[0]}
    if trade_pnls is not None and trade_pnls:
        wins=[p for p in trade_pnls if p>0]; losses=[p for p in trade_pnls if p<0]
        out["trades"]=len(trade_pnls)
        out["win_rate"]=len(wins)/len(trade_pnls)
        gp=sum(wins); gl=-sum(losses)
        out["profit_factor"]=gp/gl if gl>0 else float('inf')
    return out

def fmt(m):
    if not m: return "  (sem dados suficientes)"
    s=(f"  CAGR={m['CAGR']*100:6.1f}%  Sharpe={m['Sharpe']:4.2f}  Sortino={m['Sortino']:4.2f}  "
       f"MaxDD={m['MaxDD']*100:4.1f}%  Calmar={m.get('Calmar',float('nan')):4.2f}  "
       f"x={m['final_mult']:.2f}")
    if "trades" in m:
        s+=f"\n  trades={m['trades']}  win={m['win_rate']*100:.0f}%  PF={m['profit_factor']:.2f}"
    return s
