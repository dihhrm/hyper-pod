#!/usr/bin/env python3
"""Backtest 01 — Trend-Following (Donchian + ATR) em BTC perp, timeframe 4h.

Práticas: sinal em t, execução no open de t+1 (sem lookahead); custos taker reais
da HL + slippage; funding horário da HL aplicado à posição aberta; filtro de regime
(ADX + SMA longo); split in-sample/out-of-sample + varredura de robustez de parâmetros.
Preço: Binance 1h->4h (histórico longo 2022-2026, validado fiel à HL).
"""
import common as C

RISK   = 0.0075      # risco-alvo por trade (fração do equity)
LEV_CAP= 3.0         # alavancagem efetiva máxima

def sma(x,n):
    out=[None]*len(x); s=sum(x[:n]); out[n-1]=s/n
    for i in range(n,len(x)): s+=x[i]-x[i-n]; out[i]=s/n
    return out

def run(bars, fund_lookup, N_entry, N_atr, k_atr, ADX_MIN, N_sma):
    o,h,l,c,ts=bars["o"],bars["h"],bars["l"],bars["c"],bars["ts"]
    n=len(c)
    A=C.atr(h,l,c,N_atr); D=C.adx(h,l,c,14); S=sma(c,N_sma)
    eq=1.0; curve=[(ts[0],eq)]; trades=[]
    pos=0; entry=0.0; size=0.0; trail=0.0; notion=0.0
    warm=max(N_entry,N_atr,N_sma,30)
    for i in range(warm, n-1):
        # ----- funding sobre posição aberta na barra i (4 horas) -----
        if pos!=0:
            fb=0.0
            for hh in range(4):
                fb+=fund_lookup.get(ts[i]+hh*3_600_000,0.0)
            eq+=-pos*fb*notion          # long paga funding positivo
        # ----- gestão de saída (trailing stop / reversão), executa intrabar i+1 -----
        if pos!=0:
            if pos>0: trail=max(trail, h[i]-k_atr*A[i])
            else:     trail=min(trail, l[i]+k_atr*A[i])
            don_hi=max(h[i-N_entry:i]); don_lo=min(l[i-N_entry:i])
            exit_px=None
            if pos>0 and (l[i+1]<=trail or c[i]<don_lo): exit_px=min(o[i+1],trail) if l[i+1]<=trail else o[i+1]
            if pos<0 and (h[i+1]>=trail or c[i]>don_hi): exit_px=max(o[i+1],trail) if h[i+1]>=trail else o[i+1]
            if exit_px is not None:
                eq_before=eq
                pnl=pos*size*(exit_px-entry) - notion*C.TAKER_RT_BPS/1e4
                eq+=pnl; trades.append(pnl/eq_before if eq_before>0 else 0.0); pos=0
        # ----- entradas (decisão em i, executa open i+1) -----
        if pos==0 and A[i] and D[i] is not None and S[i] is not None:
            don_hi=max(h[i-N_entry:i]); don_lo=min(l[i-N_entry:i])
            sig=0
            if c[i]>don_hi and D[i]>=ADX_MIN and c[i]>S[i]: sig=1
            elif c[i]<don_lo and D[i]>=ADX_MIN and c[i]<S[i]: sig=-1
            if sig!=0:
                entry=o[i+1]
                size=(eq*RISK)/(k_atr*A[i])             # BTC, risco fixo via ATR
                if size*entry>LEV_CAP*eq: size=LEV_CAP*eq/entry
                notion=size*entry; pos=sig
                trail=entry-k_atr*A[i] if sig>0 else entry+k_atr*A[i]
        curve.append((ts[i],eq))
    return curve, trades

def equity_metrics(curve, trades):
    return C.metrics(curve, trades if trades else None)

if __name__=="__main__":
    raw=C.load_candles("binance_BTCUSDT_1h.csv.gz")
    bars=C.resample(raw,4)                      # 1h -> 4h
    ft,fr=C.load_funding("funding_BTC_1h.csv.gz")
    fund={ft[i]:fr[i] for i in range(len(ft))}  # hour_ts -> rate
    n=len(bars["ts"]); split=int(n*0.6)
    def slice_bars(a,b):
        return {k:bars[k][a:b] for k in bars}
    grid=[(Ne,Na,k,adx,Ns)
          for Ne in (20,30,55) for Na in (14,22) for k in (2.0,3.0)
          for adx in (20,25) for Ns in (100,)]
    # ---- in-sample: escolher melhor por Sharpe ----
    IS=slice_bars(0,split); OOS=slice_bars(split-60,n)  # overlap p/ warmup
    best=None
    for p in grid:
        cur,tr=run(IS,fund,*p); m=equity_metrics(cur,tr)
        sh=m.get("Sharpe",float('-inf'))
        if sh==sh and (best is None or sh>best[0]): best=(sh,p,m)
    bp=best[1]
    cur_is,tr_is=run(IS,fund,*bp);  m_is=equity_metrics(cur_is,tr_is)
    cur_oos,tr_oos=run(OOS,fund,*bp); m_oos=equity_metrics(cur_oos,tr_oos)
    cur_all,tr_all=run(bars,fund,*bp); m_all=equity_metrics(cur_all,tr_all)
    # robustez: fração do grid com CAGR OOS > 0
    pos_oos=0
    for p in grid:
        cu,tr=run(OOS,fund,*p); mm=equity_metrics(cu,tr)
        if mm.get("CAGR",0)>0: pos_oos+=1
    print("=== BT01 Trend-Following (Donchian+ATR) 4h ===")
    print(f"melhor params IS: N_entry={bp[0]} N_atr={bp[1]} k_atr={bp[2]} ADX>={bp[3]} SMA={bp[4]}")
    print("IN-SAMPLE :\n"+C.fmt(m_is))
    print("OUT-SAMPLE:\n"+C.fmt(m_oos))
    print("FULL 22-26:\n"+C.fmt(m_all))
    print(f"robustez: {pos_oos}/{len(grid)} combinações com CAGR OOS > 0")
