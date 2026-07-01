#!/usr/bin/env python3
"""Backtest 02 — Grid / Market-Making (baseline OHLCV) em BTC perp, dados 1m Binance.

ATENÇÃO: baseline OTIMISTA por construção. Sem L2 book, assume-se que toda ordem maker
tocada é preenchida (ignora adverse selection e fila). Trata-se de LIMITE SUPERIOR, não
de estimativa fiel — ver design/backtesting/02. Captura spread + rebate de maker; modela
inventário, funding horário e stop/recenter ao romper a banda.
"""
import common as C

def run(bars, fund, levels, band, alloc, stop_mult):
    o,h,l,c,ts=bars["o"],bars["h"],bars["l"],bars["c"],bars["ts"]
    eq=1.0; curve=[(ts[0],eq)]; rts=[]
    anchor=c[0]
    grid=[anchor*(1-band+ (2*band)*j/levels) for j in range(levels+1)]
    held=[False]*(levels+1)
    unit_notional=alloc*eq/levels
    maker=C.MAKER_NET_BPS/1e4; taker=(C.TAKER_BPS+C.SLIP_BPS)/1e4
    prev=c[0]
    for i in range(1,len(c)):
        lo,hi=l[i],h[i]
        # ---- buys: níveis abaixo tocados ----
        for j in range(levels+1):
            if not held[j] and lo<=grid[j]<=prev:
                usize=unit_notional/grid[j]
                eq-=unit_notional*maker          # custo maker líquido
                held[j]=True
        # ---- sells: unidade vendida um nível acima ----
        for j in range(levels):
            if held[j] and hi>=grid[j+1]:
                usize=unit_notional/grid[j]
                eq+=usize*(grid[j+1]-grid[j]) - unit_notional*maker
                rts.append(usize*(grid[j+1]-grid[j])); held[j]=False
        # ---- funding horário sobre inventário líquido (long) ----
        if i%60==0:
            inv=sum(unit_notional for j in range(levels+1) if held[j])
            eq-=fund.get(ts[i]-ts[i]%3_600_000,0.0)*inv
        # ---- stop / recenter ao romper a banda ----
        if c[i]>anchor*(1+band*stop_mult) or c[i]<anchor*(1-band*stop_mult):
            for j in range(levels+1):
                if held[j]:
                    usize=unit_notional/grid[j]
                    eq+=usize*(c[i]-grid[j]) - unit_notional*taker  # liquida a mercado
                    held[j]=False
            anchor=c[i]; grid=[anchor*(1-band+(2*band)*j/levels) for j in range(levels+1)]
            unit_notional=alloc*eq/levels
        prev=c[i]
        if i%60==0: curve.append((ts[i],eq))
    return curve, rts

if __name__=="__main__":
    bars=C.load_candles("binance_BTCUSDT_1m.csv.gz")
    ft,fr=C.load_funding("funding_BTC_1h.csv.gz")
    fund={ft[i]:fr[i] for i in range(len(ft))}
    n=len(bars["ts"]); split=int(n*0.6)
    def seg(a,b): return {k:bars[k][a:b] for k in bars}
    grid_params=[(L,b,a,sm) for L in (10,14) for b in (0.03,0.05)
                 for a in (0.5,1.0) for sm in (1.0,)]
    IS=seg(0,split); OOS=seg(split,n)
    best=None
    for p in grid_params:
        cur,rt=run(IS,fund,*p); m=C.metrics(cur,rt)
        sh=m.get("Sharpe",float('-inf'))
        if sh==sh and (best is None or sh>best[0]): best=(sh,p)
    bp=best[1]
    cur_is,rt_is=run(IS,fund,*bp);  m_is=C.metrics(cur_is,None)
    cur_oos,rt_oos=run(OOS,fund,*bp); m_oos=C.metrics(cur_oos,None)
    cur_all,rt_all=run(bars,fund,*bp); m_all=C.metrics(cur_all,None)
    pos_oos=sum(1 for p in grid_params if C.metrics(*run(OOS,fund,*p)).get("CAGR",0)>0)
    print("=== BT02 Grid/MM (BASELINE OTIMISTA - sem L2 book) ===")
    print(f"melhor params IS: levels={bp[0]} band=±{bp[1]*100:.0f}% alloc={bp[2]} stop={bp[3]}")
    print("IN-SAMPLE :\n"+C.fmt(m_is))
    print("OUT-SAMPLE:\n"+C.fmt(m_oos))
    print("FULL 12m  :\n"+C.fmt(m_all))
    print(f"round-trips(full)={len(rt_all)}  robustez: {pos_oos}/{len(grid_params)} com CAGR OOS>0")
