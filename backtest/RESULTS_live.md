# Funding-Carry — Refinamentos para LIVE & Decisão Go/No-Go

Engine: `backtest/bt3_live.py`. Config de produção: `backtest/funding_carry_live.yaml`.
Refinamentos sobre `bt3_opt.py`: (1) base de capital real (spot + margem perp) + borrow do
spot; (2) regra dura de saída + hurdle de funding; (3) validação horária + stress de regime.

## Resultados net de frições

| Visão | Sharpe | APY (s/ capital) | MaxDD | Tempo no mercado |
|---|---|---|---|---|
| Diário full (2023-2026) | 5,77 | 6,7% | 1,5% | 73% |
| **Diário walk-forward OOS** | **3,33** | **3,3%** | 1,5% | 73% |
| Monte Carlo (p05) | 2,10 | 2,1% | 1,0% (p95) | — |
| **Horário recente (2025-12→2026-06)** | **−2,42** | **−2,1%** | 1,2% | 25% |

Sensibilidade ao borrow do spot (decisivo p/ a economia live):
`borrow 0% → APY 9,7% / Sharpe 8,0` · `5% → 6,7% / 5,8` · `10% → 3,8% / 3,4`.

## Os dois achados que mandam na decisão

**1. O edge é robusto — e NÃO é overfitting.** OOS Sharpe 3,33 (alvo ≥1,2 batido),
Monte Carlo com P(Sharpe<1,2)=0,3%, Deflated Sharpe=1,0 (sobrevive ao haircut de multiple-
testing), plateau de parâmetros. Estatisticamente o carry tem vantagem real *no histórico*.

**2. MAS o regime virou contra — o risco nº 1 materializou-se.** O funding do BTC comprimiu:

| Período | Funding anualizado |
|---|---|
| 2023–2026 | +14,7% |
| desde 2025 | +8,1% |
| desde 2026-01 | +3,1% |
| desde 2026-04 | +2,7% |

No período horário recente o funding médio foi **3,6%/ano** — abaixo do custo de carry.
Resultado: **net negativo (−2,1% APY, Sharpe −2,42)** mesmo com o gate cortando o tempo no
mercado para 25%. Ou seja: a estratégia que brilha no backtest 2023-2025 **perde dinheiro
se ligada hoje**.

## Proteções implementadas (e que funcionam)
- **Hurdle de entrada (8%/ano):** só harvesta quando o carry paga o custo. Reduziu o tempo
  no mercado no regime atual de ~94% para 25% (e deveria ir a ~0 com confirmação mais longa).
- **Regra dura de saída:** no stress de 180d de funding −22%/ano, evita **9,1 p.p.** de perda
  (sem ela: equity 0,91; com ela: 1,00). Transforma um cenário de sangria em ~breakeven.
- **Base de capital real + borrow:** corrige o APY otimista do single-leg para 3–10% conforme
  o custo do capital no spot (minimizar o borrow é a maior alavanca de retorno).

## Decisão para LIVE: ARMAR, mas FLAT (não alocar size agora)
1. **Subir o pod em modo `ARMED_BUT_FLAT`:** ele monitora o funding e só abre posição quando a
   média móvel cruza o hurdle de 8%/ano. **No regime atual (~3,6%/ano) ele fica flat** — que é
   a decisão correta, não uma falha.
2. **Paper trading agora** para validar execução e basis intradiário enquanto o funding está baixo.
3. **Minimizar o borrow do spot** (colateral USDC próprio): é o que separa 3,8% de ~10% APY.
4. **Gatilho de alocação real:** quando o funding realizado recuperar e sustentar > 8%/ano,
   o gate libera capital automaticamente. Até lá, capital fica em reserva/yield de USDC.

> Conclusão honesta: a estratégia tem edge real e robusto, passou em todos os testes
> estatísticos e está pronta para LIVE — mas o LIVE responsável hoje é **ligar gated e esperar
> o regime de funding**, não despejar capital num carry que no momento não paga o custo.
