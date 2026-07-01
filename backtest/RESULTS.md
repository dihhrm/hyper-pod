# Resultados dos Backtests — BTC/USDC Pod

Rodado em 2026-06-30 com os dados de `data/raw/`. Engines em `backtest/` (stdlib).
Práticas aplicadas: execução no bar seguinte (sem lookahead), custos reais da HL
(taker 4,5bps + slip 1,5bps; maker líq. 1,2bps), funding horário da HL, split
in-sample/out-of-sample + varredura de robustez. **Só métricas OOS decidem.**

## Placar

| # | Estratégia | CAGR (full) | Sharpe OOS | MaxDD | Robustez OOS | Gate (design) |
|---|---|---|---|---|---|---|
| 03 | Funding-Carry / Delta-Neutral | **+15,4%** | 14,7* | 0,8% | 15/18 | ✅ passa (com ressalva*) |
| 01 | Trend-Following (Donchian+ATR) | +6,0% | 0,32 | 5,9% | 6/24 | ❌ reprova OOS |
| 02 | Grid / Market-Making (baseline) | **−19,8%** | −1,15 | 25,1% | 0/8 | ❌ reprova (perde otimista) |

\* O Sharpe de ~14 do carry é **artefato da suposição de hedge perfeito** (variância ~0).
Não é realista para produção — ver ressalva abaixo. A métrica honesta é o **CAGR ~15%**.

## 03 — Funding-Carry (RECOMENDADO como base de renda)
- IS CAGR 20,7% / OOS 7,4% / full 15,4%; MaxDD <1%; 15/18 combinações positivas OOS.
- Sanity-check: CAGR ≈ funding médio anualizado (+14,67%) → consistente.
- O baseline "sempre-dentro" rende ~igual (15,7%): em BTC o funding é estruturalmente
  positivo, então o gating de saída agrega pouco aqui (agregaria mais em ativos que viram sinal).
- **Ressalva crítica (risco):** a simulação assume hedge perp+spot perfeito e sem custo de
  manutenção → variância e drawdown subestimados, Sharpe inflado. Riscos reais NÃO modelados:
  reversão de funding, liquidação de uma perna em gap, slippage de rebalanceamento, basis risk.
  Expectativa realista líquida: **~8–15% APY** com cauda negativa sobrevivível, não 15% "grátis".

## 01 — Trend-Following (NÃO promover ainda)
- IS sólido (Sharpe 1,14, Calmar 2,74) mas **degrada OOS** (Sharpe 0,32, robustez 6/24=25%).
- Reprova nosso gate (Sharpe OOS ≥1,0 e robustez ≥70%). O período OOS (≈fim 2024→2026) é
  range-bound/choppy — exatamente a fraqueza conhecida do breakout.
- Sizing conservador (risco 0,75%/trade, lev ≤3x) → CAGR baixo mas é o Sharpe que reprova.
- Próximo passo se quiser insistir: testar em 1d (HL full 2022→2026), reforçar filtro de
  regime, ou aceitar que é um motor secundário "ligado só em tendência forte (ADX alto)".

## 02 — Grid / Market-Making (REJEITAR este desenho)
- Perde **mesmo no cenário otimista** (sem adverse selection): −19,8% CAGR, 0/8 OOS.
- As 1868 round-trips de spread são "100% vencedoras", mas o livro sangra nas **liquidações
  forçadas ao romper a banda** (o killer "breakout atravessa o grid") + funding sobre o
  inventário long. Com book real (adverse selection) seria pior.
- Conclusão: **não vale gastar com L2 book** para este desenho. Um grid direcional puro em
  BTC perp não funciona no regime atual. Alternativas se quiser MM: grid **delta-neutro**
  (hedge do inventário) ou MM passivo de verdade com modelagem de fila — outro projeto.

## Recomendações
1. **Promover #03 (Funding-Carry) para paper trading** como base de renda do pod — porém
   reimplementando as DUAS pernas de verdade (perp+spot), com buffer de margem, saída
   automática na virada de funding e teste dos 3 cenários de cauda do design. Tratar o
   Sharpe reportado como não-realista; dimensionar pela cauda, não pela média.
2. **#01 (Trend) fica em banco de reserva:** reprovou o gate OOS. Só faz sentido como motor
   secundário acionado em tendência forte, ou após re-teste em 1d. Não alocar capital agora.
3. **#02 (Grid) arquivar o desenho atual.** Não comprar dados de L2 para ele.

> Honestidade metodológica: estes números são de engines simples (stdlib), úteis para
> triagem e para reprovar o que claramente não funciona. Antes de capital real, a
> estratégia sobrevivente (#03) precisa de um backtest de duas pernas com modelagem de
> liquidação/basis, e paper trading com a infra real da HL.
