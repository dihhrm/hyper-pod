#!/usr/bin/env python3
"""Funding-Carry — versão 'net de frições', orientada a LIVE.

Refinamentos sobre bt3_opt.py:
  1. Base de capital REAL = notional_spot + margem_perp (não notional puro) + custo de
     borrow/financiamento do spot. Reflete o retorno-sobre-capital que se vê na conta.
  2. Regra DURA de saída: sai (flat) quando a média móvel de funding vira <= exit_thr;
     re-entra só quando > enter_thr. Proteção de regime (o risco nº 1).
  3. Validação honesta de alta frequência: basis HORÁRIO (HL perp 1h x spot 1h) -> Sharpe
     mais realista. + stress de regime de funding negativo (regra ON vs OFF).
Mantém: walk-forward + Monte Carlo. Alvo: Sharpe OOS >= 1,2 LÍQUIDO de frições.
"""
import common as C, math, random
random.seed(7)
DAY=86_400_000; HMS=3_600_000

# --------- config de produção (poucos parâmetros, sem curve-fitting de timing) ---------
LIVE=dict(lev_perp=3.0,           # alavancagem da perna perp -> margem = notional/3
          spot_borrow_apr=0.05,   # custo anual de financiar o spot (USDC), conservador
          win=7,                  # janela da média móvel de funding (dias)
          # HURDLE absoluto: só harvesta carry quando o funding ANUALIZADO trailing supera
          # o custo de carry. enter ~8%/ano, exit ~5%/ano (histerese). Mantém FLAT em regime
          # comprimido (como o atual ~2,7%/ano) em vez de sangrar net de borrow.
          enter=0.08/365,         # ~0,000219/dia  (8%/ano)
          exit_thr=0.05/365,      # ~0,000137/dia  (5%/ano)
          cost_bps=4*(C.TAKER_BPS+C.SLIP_BPS))  # abrir+fechar 2 pernas ~24 bps

def cap_factor(cfg): return 1.0 + 1.0/cfg["lev_perp"]   # capital/notional

# ----------------------------------------------------------------- loaders
def daily():
    perp=C.load_candles("candles_BTC_1d.csv.gz")
    spot=C.load_candles("binance_spot_BTCUSDT_1d.csv.gz")
    ft,fr=C.load_funding("funding_BTC_1h.csv.gz")
    fday={}
    for i in range(len(ft)): d=ft[i]-ft[i]%DAY; fday[d]=fday.get(d,0.0)+fr[i]
    P={perp["ts"][i]-perp["ts"][i]%DAY:perp["c"][i] for i in range(len(perp["ts"]))}
    S={spot["ts"][i]-spot["ts"][i]%DAY:spot["c"][i] for i in range(len(spot["ts"]))}
    days=sorted(d for d in P if d in S and d in fday)
    return days,[P[d] for d in days],[S[d] for d in days],[fday[d] for d in days]

def hourly():
    perp=C.load_candles("candles_BTC_1h.csv.gz")
    spot=C.load_candles("binance_spot_BTCUSDT_1h.csv.gz")
    ft,fr=C.load_funding("funding_BTC_1h.csv.gz")
    F={ft[i]-ft[i]%HMS:fr[i] for i in range(len(ft))}
    P={perp["ts"][i]-perp["ts"][i]%HMS:perp["c"][i] for i in range(len(perp["ts"]))}
    S={spot["ts"][i]-spot["ts"][i]%HMS:spot["c"][i] for i in range(len(spot["ts"]))}
    hrs=sorted(t for t in P if t in S and t in F)
    return hrs,[P[t] for t in hrs],[S[t] for t in hrs],[F[t] for t in hrs]

DAYS,PERP,SPOT,FUND = daily()

def returns_live(idx, P, S, FU, cfg, per_year, fund_arr=None):
    """Retornos sobre CAPITAL (não notional), líquido de borrow, com saída dura."""
    rets=[]; in_pos=False; on=0
    borrow_per=cfg["spot_borrow_apr"]/per_year
    cf=cap_factor(cfg)
    src=fund_arr if fund_arr is not None else FU
    bars_per_day = per_year/365                          # 1 (diário) ou 24 (horário)
    win=int(cfg["win"]*bars_per_day)                     # janela em barras
    fscale=1.0/bars_per_day                              # limiar diário -> por-barra
    enter_eff=cfg["enter"]*fscale; exit_eff=cfg["exit_thr"]*fscale
    for k in range(len(idx)):
        i=idx[k]
        if i==0: rets.append(0.0); continue
        mm=sum(src[max(0,i-win):i])/max(1,min(win,i))
        r=0.0
        if in_pos:
            dbasis=((P[i]-S[i])-(P[i-1]-S[i-1]))/S[i-1]
            r=(src[i]-dbasis-borrow_per)              # funding - Δbasis - borrow (no notional)
        # saída dura: fora se mm<=exit; entra só se mm>enter (histerese)
        want = mm>enter_eff if not in_pos else mm>exit_eff
        if want!=in_pos: r-=cfg["cost_bps"]/1e4
        in_pos=want
        if in_pos: on+=1
        rets.append(r/cf)                              # escala notional -> capital
    return rets, (on/max(1,len(idx)))

def stats(r, per_year):
    r=[x for x in r]
    if len(r)<5: return {}
    m=sum(r)/len(r); sd=math.sqrt(sum((x-m)**2 for x in r)/len(r))
    sh=m/sd*math.sqrt(per_year) if sd>0 else float('nan')
    eq=1.0;peak=1.0;mdd=0.0
    for x in r: eq*=1+x; peak=max(peak,eq); mdd=max(mdd,(peak-eq)/peak)
    yrs=len(r)/per_year; cagr=eq**(1/yrs)-1 if yrs>0 and eq>0 else float('nan')
    return {"sharpe":sh,"cagr":cagr,"mdd":mdd,"n":len(r)}

def wf_daily(cfg):
    n=len(DAYS); train=365; test=180; oos=[]; start=0; ons=0
    # sem otimização de timing (o null test provou que não há skill); WF só valida estabilidade
    while start+train+1<n:
        te=list(range(start+train,min(start+train+test,n)))
        if len(te)<20: break
        r,fr=returns_live(te,PERP,SPOT,FUND,cfg,365); oos+=r; ons+=fr*len(te); start+=test
    return oos, (ons/max(1,len(oos)))

def mc(rets,per_year,B=5000):
    n=len(rets);shs=[];cg=[];md=[]
    for _ in range(B):
        s=[rets[random.randrange(n)] for _ in range(n)];st=stats(s,per_year)
        shs.append(st["sharpe"]);cg.append(st["cagr"]);md.append(st["mdd"])
    shs.sort();cg.sort();md.sort();pct=lambda a,q:a[int(q*len(a))]
    return dict(sh05=pct(shs,.05),sh50=pct(shs,.5),plt12=sum(x<1.2 for x in shs)/B,
                cg05=pct(cg,.05),mdd95=pct(md,.95))

if __name__=="__main__":
    cfg=LIVE
    print(f"CONFIG LIVE: lev_perp={cfg['lev_perp']} borrow={cfg['spot_borrow_apr']*100:.0f}%/ano "
          f"win={cfg['win']}d  HURDLE enter>{cfg['enter']*365*100:.0f}%/ano exit<{cfg['exit_thr']*365*100:.0f}%/ano  "
          f"capital={cap_factor(cfg):.2f}x notional")

    rf,frac=returns_live(list(range(len(DAYS))),PERP,SPOT,FUND,cfg,365); full=stats(rf,365)
    print(f"\n[DIÁRIO full, net de frições] Sharpe={full['sharpe']:.2f} APY(s/capital)={full['cagr']*100:.1f}% "
          f"MaxDD={full['mdd']*100:.1f}% tempo_no_mercado={frac*100:.0f}%")
    # sensibilidade ao borrow do spot (self-funded vs alavancado)
    for b in (0.0,0.05,0.10):
        s=stats(returns_live(list(range(len(DAYS))),PERP,SPOT,FUND,dict(cfg,spot_borrow_apr=b),365)[0],365)
        print(f"   borrow={b*100:>2.0f}%/ano -> APY={s['cagr']*100:4.1f}%  Sharpe={s['sharpe']:.2f}")

    oos,fro=wf_daily(cfg); mo=stats(oos,365)
    print(f"[DIÁRIO walk-forward OOS]    Sharpe={mo['sharpe']:.2f} APY={mo['cagr']*100:.1f}% MaxDD={mo['mdd']*100:.1f}% "
          f"n={mo['n']} tempo_no_mercado={fro*100:.0f}%")
    m=mc(oos,365)
    print(f"   MonteCarlo: Sharpe p05={m['sh05']:.2f} p50={m['sh50']:.2f} P(SR<1.2)={m['plt12']*100:.1f}%  APY p05={m['cg05']*100:.1f}% MaxDD p95={m['mdd95']*100:.1f}%")

    # ---- validação honesta de alta frequência (basis horário) ----
    HRS,HP,HS,HF=hourly()
    hr,frh=returns_live(list(range(len(HRS))),HP,HS,HF,cfg,24*365)
    mh=stats(hr,24*365)
    bvar=[((HP[i]-HS[i])-(HP[i-1]-HS[i-1]))/HS[i-1]*1e4 for i in range(1,len(HRS))]
    bsd=math.sqrt(sum(x*x for x in bvar)/len(bvar))
    fann=sum(HF)/len(HF)*8760*100
    print(f"\n[HORÁRIO {len(HRS)}h, {C.u(HRS[0]):%Y-%m-%d}..{C.u(HRS[-1]):%Y-%m-%d}] funding_médio={fann:.1f}%/ano  Δbasis_h sd={bsd:.1f}bps")
    print(f"   Sharpe(horário)={mh['sharpe']:.2f}  APY={mh['cagr']*100:.1f}%  MaxDD={mh['mdd']*100:.1f}%  "
          f"tempo_no_mercado={frh*100:.0f}%  <- regime atual comprimido: gate mantém ~flat")

    # ---- stress de regime isolado: 30d positivos (lead-in) + 180d funding NEGATIVO ----
    lead=30; bear=180
    Fx=[0.0005]*lead + [-0.0006]*bear          # bear de funding ~ -22%/ano sustentado
    Px=[PERP[-1]]*(lead+bear); Sx=[SPOT[-1]]*(lead+bear)   # preço estável: isola o funding
    idx_all=list(range(lead+bear))
    cfg_off=dict(cfg, enter=-9.0, exit_thr=-9.0)           # nunca sai (sem proteção)
    def eqf(r):
        e=1.0
        for x in r: e*=1+x
        return e
    e_off=eqf(returns_live(idx_all,Px,Sx,Fx,cfg_off,365)[0])
    e_on =eqf(returns_live(idx_all,Px,Sx,Fx,cfg,365)[0])
    print(f"\n[STRESS regime: 30d+ depois 180d funding -22%/ano]  SEM regra={e_off:.3f}  COM regra dura={e_on:.3f}")
    print(f"   => proteção evita {(e_on-e_off)*100:.1f} p.p. de perda; sem a regra o carry vira sangria.")
