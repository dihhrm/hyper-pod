#!/usr/bin/env python3
"""Otimização + validação de EDGE do Funding-Carry (duas pernas), BTC.

Modelo realista: long Q BTC spot (Binance) + short Q BTC perp (HL). Delta=0 em BTC,
preço do BTC cancela. Retorno diário = funding_recebido - Δbasis/spot - custos.
A variância (logo o Sharpe) vem do BASIS real (perp-spot) + funding, não do preço.

Bateria (boas práticas quant):
  1. Walk-forward rolante (treina, testa, rola) -> Sharpe OOS é o que vale.
  2. Overfitting: degradação IS->OOS, plateau de parâmetros, Deflated Sharpe Ratio.
  3. Monte Carlo: bootstrap dos retornos OOS (distribuição de Sharpe/CAGR/MaxDD).
  4. Null/permutação: entradas aleatórias (mesmo tempo-no-mercado) -> p-value do edge.
Alvo: Sharpe OOS >= 1.2 com evidência de que NÃO é overfitting/sorte.
"""
import common as C, math, random
random.seed(42)

DAY=86_400_000
COST_BPS = 4*(C.TAKER_BPS+C.SLIP_BPS)   # abrir+fechar 2 pernas ~24 bps por ciclo
ANN=math.sqrt(365)

# ----------------------------------------------------------------- dados diários
def load_daily():
    perp=C.load_candles("candles_BTC_1d.csv.gz")               # HL perp (short)
    spot=C.load_candles("binance_spot_BTCUSDT_1d.csv.gz")      # Binance spot (long)
    ft,fr=C.load_funding("funding_BTC_1h.csv.gz")
    fday={}
    for i in range(len(ft)):
        d=ft[i]-ft[i]%DAY; fday[d]=fday.get(d,0.0)+fr[i]        # soma horária -> diária
    P={perp["ts"][i]-perp["ts"][i]%DAY:perp["c"][i] for i in range(len(perp["ts"]))}
    S={spot["ts"][i]-spot["ts"][i]%DAY:spot["c"][i] for i in range(len(spot["ts"]))}
    days=sorted(d for d in P if d in S and d in fday)
    return days,[P[d] for d in days],[S[d] for d in days],[fday[d] for d in days]

DAYS,PERP,SPOT,FUND = load_daily()

def daily_returns(idx, win, min_edge):
    """Retornos diários da estratégia no intervalo de índices idx (lista)."""
    rets=[]; in_pos=False
    for k in range(len(idx)):
        i=idx[k]
        if i==0: rets.append(0.0); continue
        est=sum(FUND[max(0,i-win):i])/max(1,min(win,i))   # média móvel, só até i-1
        r=0.0
        if in_pos:
            dbasis=((PERP[i]-SPOT[i])-(PERP[i-1]-SPOT[i-1]))/SPOT[i-1]
            r=FUND[i]-dbasis                                # funding recebido - Δbasis
        want = est>min_edge
        if want!=in_pos: r-=COST_BPS/1e4                    # custo de transição
        in_pos=want
        rets.append(r)
    return rets

def stats(rets):
    r=[x for x in rets]
    if len(r)<5: return {}
    m=sum(r)/len(r); var=sum((x-m)**2 for x in r)/len(r); sd=math.sqrt(var)
    sharpe=m/sd*ANN if sd>0 else float('nan')
    eq=1.0; peak=1.0; mdd=0.0
    for x in r:
        eq*=1+x; peak=max(peak,eq); mdd=max(mdd,(peak-eq)/peak)
    yrs=len(r)/365
    cagr=eq**(1/yrs)-1 if yrs>0 else float('nan')
    return {"sharpe":sharpe,"cagr":cagr,"mdd":mdd,"mean":m,"sd":sd,"n":len(r),"eq":eq}

# ----------------------------------------------------------------- 1. walk-forward
GRID=[(w,me) for w in (3,7,14,30) for me in (0.0,0.00005,0.0001)]
def wf():
    n=len(DAYS); train=365; test=180; oos=[]; picks=[]
    start=0
    while start+train+1 < n:
        tr=list(range(start,start+train))
        te=list(range(start+train,min(start+train+test,n)))
        if len(te)<20: break
        best=None
        for p in GRID:
            s=stats(daily_returns(tr,*p)).get("sharpe",-9)
            if s==s and (best is None or s>best[0]): best=(s,p)
        oos+=daily_returns(te,*best[1]); picks.append(best[1])
        start+=test
    return oos,picks

# ----------------------------------------------------------------- 2. deflated sharpe
def psr(sr, n, sr_star=0.0, skew=0.0, kurt=3.0):
    # Probabilistic Sharpe Ratio (sr anualizado -> de-anualiza p/ por-período)
    sr_p=sr/ANN
    z=(sr_p-sr_star/ANN)*math.sqrt(n-1)/math.sqrt(1-skew*sr_p+(kurt-1)/4*sr_p**2)
    return 0.5*(1+math.erf(z/math.sqrt(2)))
def deflated_sharpe(sr, n, trials, var_sr_across_trials):
    # haircut por múltiplas tentativas (Bailey & López de Prado)
    # emax: máximo esperado de Sharpe (anualizado) sob hipótese nula com `trials` tentativas
    emax=math.sqrt(var_sr_across_trials)*((1-0.5772)*_z(1-1/trials)+0.5772*_z(1-1/(trials*math.e)))
    return psr(sr,n,sr_star=emax)   # emax já está em unidade anual (psr de-anualiza internamente)
def _z(p):
    # inversa da normal padrão (Acklam approx)
    a=[-39.6968302866538,220.946098424521,-275.928510446969,138.357751867269,-30.6647980661472,2.50662827745924]
    b=[-54.4760987982241,161.585836858041,-155.698979859887,66.8013118877197,-13.2806815528857]
    c=[-7.78489400243029e-3,-0.322396458041136,-2.40075827716184,-2.54973253934373,4.37466414146497,2.93816398269878]
    d=[7.78469570904146e-3,0.32246712907004,2.445134137143,3.75440866190742]
    pl=0.02425
    if p<pl:
        q=math.sqrt(-2*math.log(p)); return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5])/((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p<=1-pl:
        q=p-0.5; r=q*q; return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q/(((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)
    q=math.sqrt(-2*math.log(1-p)); return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5])/((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)

# ----------------------------------------------------------------- 3. monte carlo bootstrap
def mc_bootstrap(rets, B=5000):
    n=len(rets); shs=[]; cagrs=[]; mdds=[]
    for _ in range(B):
        sample=[rets[random.randrange(n)] for _ in range(n)]
        s=stats(sample); shs.append(s["sharpe"]); cagrs.append(s["cagr"]); mdds.append(s["mdd"])
    shs.sort(); cagrs.sort(); mdds.sort()
    pct=lambda a,q:a[int(q*len(a))]
    return {"sh_p05":pct(shs,0.05),"sh_p50":pct(shs,0.5),"sh_p95":pct(shs,0.95),
            "p_sh_lt_1_2":sum(1 for x in shs if x<1.2)/B,"p_sh_lt_0":sum(1 for x in shs if x<0)/B,
            "cagr_p05":pct(cagrs,0.05),"mdd_p95":pct(mdds,0.95)}

# ----------------------------------------------------------------- 4. null/permutação
def mc_null(idx, in_frac, sr_actual, B=2000):
    """Entradas aleatórias com mesmo tempo-no-mercado -> distribuição de Sharpe sob no-skill."""
    n=len(idx); k=int(in_frac*n); beat=0; shs=[]
    base=[]  # retorno diário 'estar no mercado' (funding-Δbasis) sem gating
    for j in range(1,len(idx)):
        i=idx[j]; dbasis=((PERP[i]-SPOT[i])-(PERP[i-1]-SPOT[i-1]))/SPOT[i-1]
        base.append(FUND[i]-dbasis)
    for _ in range(B):
        on=set(random.sample(range(len(base)),min(k,len(base))))
        rr=[base[j] if j in on else 0.0 for j in range(len(base))]
        s=stats(rr).get("sharpe",0); shs.append(s)
        if s>=sr_actual: beat+=1
    return beat/B, sorted(shs)[int(0.95*B)]

if __name__=="__main__":
    print(f"dados diários alinhados: {len(DAYS)} dias  "
          f"{C.u(DAYS[0]*1+0):%Y-%m-%d}..{C.u(DAYS[-1]):%Y-%m-%d}")
    basis=[(PERP[i]-SPOT[i])/SPOT[i]*1e4 for i in range(len(DAYS))]
    bm=sum(basis)/len(basis); bsd=math.sqrt(sum((x-bm)**2 for x in basis)/len(basis))
    print(f"basis(perp-spot): média={bm:.1f}bps  sd={bsd:.1f}bps  (fonte real da variância)")

    full=stats(daily_returns(list(range(len(DAYS))),7,0.0))
    print(f"\n[full, params fixos w7] Sharpe={full['sharpe']:.2f} CAGR(notional)={full['cagr']*100:.1f}% MaxDD={full['mdd']*100:.1f}%")

    oos,picks=wf()
    mo=stats(oos)
    in_frac=sum(1 for x in oos if x!=0)/len(oos)
    print("\n=== WALK-FORWARD (out-of-sample concatenado) ===")
    print(f"n_dias_OOS={mo['n']}  Sharpe={mo['sharpe']:.2f}  CAGR(notional)={mo['cagr']*100:.1f}%  "
          f"MaxDD={mo['mdd']*100:.1f}%  tempo_no_mercado={in_frac*100:.0f}%")
    from collections import Counter
    print("params escolhidos por janela:", Counter(picks).most_common())

    # deflated sharpe
    srs=[stats(daily_returns(list(range(len(DAYS))),*p)).get("sharpe",0) for p in GRID]
    vsr=sum((x-sum(srs)/len(srs))**2 for x in srs)/len(srs)
    ds=deflated_sharpe(mo['sharpe'], mo['n'], len(GRID), vsr if vsr>0 else 1e-6)
    p1=psr(mo['sharpe'], mo['n'], 1.2)
    print(f"\n=== OVERFITTING ===")
    print(f"PSR(SR>0)={psr(mo['sharpe'],mo['n']):.3f}  PSR(SR>1.2)={p1:.3f}  "
          f"DeflatedSR(haircut {len(GRID)} trials)={ds:.3f}")
    print(f"dispersão Sharpe entre params: min={min(srs):.2f} max={max(srs):.2f} (plateau se baixa)")

    mc=mc_bootstrap(oos)
    print(f"\n=== MONTE CARLO (bootstrap {5000}x dos retornos OOS) ===")
    print(f"Sharpe p05={mc['sh_p05']:.2f} p50={mc['sh_p50']:.2f} p95={mc['sh_p95']:.2f}  "
          f"P(Sharpe<1.2)={mc['p_sh_lt_1_2']*100:.1f}%  P(Sharpe<0)={mc['p_sh_lt_0']*100:.1f}%")
    print(f"CAGR p05={mc['cagr_p05']*100:.1f}%  MaxDD p95={mc['mdd_p95']*100:.1f}%")

    pval,null95=mc_null(list(range(len(DAYS))), in_frac, mo['sharpe'])
    print(f"\n=== NULL / PERMUTAÇÃO (entradas aleatórias, mesmo tempo-no-mercado) ===")
    print(f"Sharpe sob no-skill: p95={null95:.2f}   p-value(actual>=null)={pval:.4f}")
