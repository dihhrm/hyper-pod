#!/usr/bin/env python3
"""Backtest 03 — Funding-Carry / Delta-Neutral em BTC (Hyperliquid).

Posição: short perp HL + long spot (delta~0). O PnL de preço se cancela; o ganho é o
funding HORÁRIO recebido pelo short quando o funding é positivo. Gating por estimativa
de funding (média móvel, sem lookahead) com custo de abrir/fechar o par. Custos = taker
conservador nas duas pernas (entrada+saída). Funding real HL 2023-05..2026-06.
"""
import common as C

NOTIONAL = 1.0                       # notional por perna = 1x equity (alavancagem baixa)
CYCLE_BPS = 4*(C.TAKER_BPS+C.SLIP_BPS)  # abrir+fechar as 2 pernas (in+out) ~24 bps

def run(ts, rate, win, min_edge, exit_thr):
    """win=janela da média (h); min_edge/exit_thr em fração horária."""
    eq=1.0; curve=[(ts[0],eq)]; cycles=[]; in_pos=False; entry_eq=0.0
    for i in range(win, len(ts)):
        est=sum(rate[i-win:i])/win          # estimativa só com dados até i-1
        if in_pos:
            eq+=rate[i]*NOTIONAL*eq          # short recebe funding positivo
        # transições (decisão com info até i, aplica no próximo passo)
        if not in_pos and est>min_edge:
            eq-=NOTIONAL*eq*CYCLE_BPS/2/1e4  # custo de abrir o par
            in_pos=True; entry_eq=eq
        elif in_pos and est<exit_thr:
            eq-=NOTIONAL*eq*CYCLE_BPS/2/1e4  # custo de fechar o par
            cycles.append(eq/entry_eq-1); in_pos=False
        curve.append((ts[i],eq))
    return curve, cycles

if __name__=="__main__":
    ts,rate=C.load_funding("funding_BTC_1h.csv.gz")
    n=len(ts); split=int(n*0.6)
    grid=[(w,me,ex) for w in (8,24,72)
          for me in (0.0, 0.00001, 0.00002) for ex in (0.0,-0.00001)]
    def seg(a,b): return ts[a:b], rate[a:b]
    # IS -> melhor por Sharpe; OOS com os mesmos params
    tsi,ri=seg(0,split); tso,ro=seg(split,n)
    best=None
    for p in grid:
        cur,cy=run(tsi,ri,*p); m=C.metrics(cur,cy)
        sh=m.get("Sharpe",float('-inf'))
        if sh==sh and (best is None or sh>best[0]): best=(sh,p)
    bp=best[1]
    cur_is,cy_is=run(tsi,ri,*bp);  m_is =C.metrics(cur_is,cy_is)
    cur_oos,cy_oos=run(tso,ro,*bp); m_oos=C.metrics(cur_oos,cy_oos)
    cur_all,cy_all=run(ts,rate,*bp); m_all=C.metrics(cur_all,cy_all)
    # baseline "sempre dentro" (sem gating) para mostrar o valor da regra de saída
    cur_naive,cy_naive=run(ts,rate,72,-1,-9); m_naive=C.metrics(cur_naive,cy_naive)
    pos_oos=sum(1 for p in grid if C.metrics(*run(tso,ro,*p)).get("CAGR",0)>0)
    print("=== BT03 Funding-Carry / Delta-Neutral (HL funding horário) ===")
    print(f"melhor params IS: win={bp[0]}h min_edge={bp[1]:.5f} exit_thr={bp[2]:.5f}")
    print("IN-SAMPLE :\n"+C.fmt(m_is))
    print("OUT-SAMPLE:\n"+C.fmt(m_oos))
    print("FULL 23-26:\n"+C.fmt(m_all))
    print("BASELINE sempre-dentro:\n"+C.fmt(m_naive))
    print(f"ciclos(full)={len(cy_all)}  robustez: {pos_oos}/{len(grid)} com CAGR OOS>0")
