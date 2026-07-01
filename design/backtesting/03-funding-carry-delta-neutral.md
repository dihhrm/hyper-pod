# Backtest Setup — Estratégia 3: Funding-Carry / Delta-Neutral

> Herda `00-conventions.md`. Estratégia de renda de baixa exposição direcional que captura
> o **funding horário** da Hyperliquid. Única das três com **duas pernas** (perp + hedge).

---

## 1. Objetivo do backtest

Validar que o funding capturado, **líquido de fees, slippage de rebalanceamento e custo de
financiamento da perna spot**, gera APY positivo e estável, e medir o risco de cauda
(reversão de funding + liquidação de uma perna).

## 2. Estrutura da posição

- **Delta-neutro:** short BTC perp na HL (quando funding > 0) + long BTC spot (HL spot ou
  CEX) de tamanho equivalente. Delta líquido ≈ 0.
- Variante **cross-venue:** short na venue de funding caro, long na venue de funding barato,
  capturando o **diferencial** (ex.: funding HL 0,01% vs. Binance 0,05% ⇒ short Binance /
  long HL). Modelar fees e funding das **duas** venues.
- O backtest deve simular as **duas pernas juntas**; PnL é a soma, não uma só.

## 3. Lógica de entrada/saída

**Entrada**
- Abrir o par quando o **funding esperado** > custo de round-trip (fees das 2 pernas +
  slippage) por uma margem mínima `min_edge`.
- Sinal de funding: usar o funding realizado recente + premium index como estimador
  (sem lookahead — só dados até `t`).

**Saída / flip**
- Fechar (ou inverter) quando o funding **vira de sinal** ou cai abaixo de `min_edge`.
  Esta é a regra mais importante: a reversão de funding é o principal destruidor de PnL.
- Rebalancear o hedge quando o delta sai de uma banda (ex.: |delta| > 2% do notional)
  por causa de PnL/preço — cada rebalance custa fees+slippage; não rebalancear demais.

## 4. Parâmetros (orçamento ≤ 3 otimizados)

| Param | Papel | Valores a testar | Otimizar? |
|---|---|---|---|
| `min_edge` | funding mín. p/ abrir (líquido) | 0,005%, 0,01%/8h-equiv | sim |
| `exit_thr` | corte p/ fechar/flip | 0, -0,005% | sim |
| `delta_band` | banda de rebalance | 1%, 2%, 5% | sim |
| `lev` | alavancagem da perna perp | 1x, 2x (fixo baixo) | **fixo baixo** |

## 5. Custos e execução — o que faz ou quebra a estratégia

- **Funding horário real da HL** (não proxy de 8h): este é o **edge**, tem de vir do
  `fundingHistory`. Aplicar a cada virada de hora sobre o notional do short.
- **Fees das duas pernas** na entrada, saída e em **cada rebalance**. Entradas podem ser
  maker (limit) para reduzir custo — modelar realista, não 100% maker.
- **Custo de carregar a perna spot** (se for via margem/empréstimo) e custo de capital.
- **Slippage** em ambas as pernas; em cross-venue, o risco de execução não-simultânea.
- O PnL de funding é pequeno por hora ⇒ os custos são proporcionalmente grandes. Um modelo
  de custo frouxo transforma uma estratégia perdedora em "vencedora" no papel.

## 6. Sizing / risco

- Alavancagem **baixa e fixa** na perna perp (≤ 2x). Liquidação tem de ser evento de cauda.
- Modelar **explicitamente o preço de liquidação** de cada perna e simular cenários de
  movimento brusco (ex.: ±15% em 1h) para ver se uma perna é liquidada enquanto a outra não.
- Margem segregada por perna; reservar buffer de margem.
- Kill-switch: desarmar o par se funding negativo persistente ou se margem de qualquer
  perna < buffer.

## 7. Validação

- Simular as duas pernas como um único livro. Métricas OOS.
- Reportar **APY líquido** e a decomposição: funding bruto – fees – slippage – custo spot.
- **Stress de cauda obrigatório** (mais importante que Sharpe aqui):
  - Reversão de funding overnight (15 bps pagando ⇒ -10 bps custando).
  - Liquidação de uma perna num gap (delta-neutro vira perda direcional nua).
  - Falha de execução cross-venue (uma perna entra, a outra não).

## 8. Gate de aprovação específico

- **APY líquido OOS ≥ 6%** em BTC (referência 2026: 3–12% líquido em BTC; ceticismo com
  números acima disso para BTC — só mid/long-tail rendem 20–60%).
- **Max Drawdown OOS ≤ 5%** em operação normal.
- Sobrevive aos 3 stress de cauda da §7 sem perda que estoure o equity (a cauda pode ser
  negativa, mas tem de ser sobrevivível e limitada).
- Custos ≤ 50% do funding bruto capturado.

## 9. Riscos/pitfalls específicos desta estratégia

- **Reversão de funding (killer nº 1):** a regra de saída/flip é a estratégia. Backtestar
  variações dela é a parte mais importante do trabalho.
- **Liquidação assimétrica (killer nº 2):** um movimento brusco liquida uma perna e deixa
  a outra ⇒ posição direcional indesejada. Alavancagem baixa + buffer de margem é a defesa.
- **Falsa segurança "market-neutral":** neutro em delta ≠ sem risco. Risco de base, de
  execução, de contraparte (venue) e de margem permanecem.
- **Edge fino:** BTC é o ativo de funding mais "magro". Se o modelo de custo for otimista,
  o sinal positivo do backtest é provavelmente espúrio. Estressar custos é decisivo.
- **Arquitetura do pod:** se o pod for estritamente 1 instrumento, esta estratégia precisa
  ser modelada como módulo de 2 pernas no mesmo ativo (perp + spot/hedge), não como single-leg.
