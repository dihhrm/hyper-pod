# Backtest Setup — Estratégia 2: Grid / Market-Making (Mean-Reversion em Range)

> Herda `00-conventions.md`. Estratégia passiva que monetiza a lateralidade do BTC e o
> **rebate de maker** da Hyperliquid. É a mais sensível à microestrutura ⇒ exige backtest
> event-driven, não vetorizado simples.

---

## 1. Objetivo do backtest

Validar que a captura de spread + rebate de maker supera os custos de **adverse selection**
e o risco de inventário direcional, **em diferentes regimes** (range vs. breakout).

## 2. Instrumento e dados

- BTC/USDC perp.
- **Dados de book/BBO são obrigatórios** (tick ou 1s). OHLCV não basta: o edge está no
  preenchimento de ordens passivas, que depende do fluxo no melhor bid/ask.
- Se não houver book histórico granular, modelar fills com um proxy conservador (ver §5)
  e tratar o resultado como **limite superior otimista**, não como verdade.

## 3. Lógica da estratégia

**Grid**
- Escada de ordens limit (maker) em torno de um preço de referência (mid/VWAP/EMA).
- Config inicial conservadora: **10 níveis**, **banda auto ±5%**, espaçamento uniforme
  (testar espaçamento por ATR como variante), cap de inventário em **10% do equity**.
- Cada fill de compra arma a venda no nível acima (e vice-versa) ⇒ lucro = spread do grid.

**Timing opcional (mean-reversion overlay)**
- Inclinar o grid (mais ordens de compra) quando **RSI(14) < 25** / toque na banda inferior
  de Bollinger / preço abaixo do VWAP; inverter no extremo oposto. Testar com e sem.

**Re-centragem / proteção**
- Se o preço sai da banda ±5%: cancelar ordens obsoletas e re-centrar OU acionar stop de
  range global (ver risco). Definir qual no teste — re-centrar em tendência forte é o que
  mais machuca.

## 4. Parâmetros (orçamento ≤ 4 otimizados)

| Param | Papel | Valores a testar | Otimizar? |
|---|---|---|---|
| `n_levels` | nº de níveis do grid | 6, 10, 14 | sim |
| `band` | largura da banda | ±3%, ±5%, ±8% | sim |
| `spacing` | uniforme vs. ATR | {uniforme, ATR} | sim |
| `inv_cap` | cap de inventário (% equity) | 10%, 20% | sim |
| `regime_off` | desligar em tendência | ADX>30 ⇒ pausa | sim (1 de cada vez) |

## 5. Custos e execução — o ponto crítico

- **Fees:** ordens são **maker** ⇒ aplicar fee maker `0,015%` **menos rebate** `0,0030%`.
  O rebate é parte central do edge; modelá-lo explicitamente por fill.
- **Adverse selection (não-negociável):** assumir que parte dos fills ocorre justamente
  quando o preço continua contra você. Modelo mínimo: um fill passivo só "vale" se o preço
  tocou o nível **e** atravessou por ≥ X ticks (senão, assumir não preenchido). Sem isso,
  o backtest superestima brutalmente o PnL.
- **Fills parciais** e fila no book: assumir prioridade de fila pessimista.
- **Funding horário** sobre o inventário líquido aberto em cada virada de hora.

## 6. Sizing / risco

- Tamanho por nível pequeno e uniforme; soma ≤ `inv_cap` do equity.
- Alavancagem efetiva ≤ 2x sobre o inventário máximo.
- **Stop de range global** obrigatório: se o preço rompe a banda e o inventário fica
  direcional contra a tendência, há um stop que zera a posição (limita o "pegar faca").
- Kill-switch: pausar grid se drawdown > 10% ou se ADX/realized-vol indicar breakout.

## 7. Validação

- **Event-driven** (não vetorizado): simular ordem-a-ordem com o book.
- Walk-forward, métricas OOS.
- Reportar PnL **decomposto**: (a) spread capturado, (b) rebate, (c) PnL de inventário
  (geralmente negativo em tendência). Se (a)+(b) não cobre (c) + custos, a estratégia
  só funciona em range puro — declarar isso explicitamente.

## 8. Gate de aprovação específico

- **Sharpe OOS ≥ 1,5** (estratégias de MM precisam ser mais consistentes que direcionais).
- **Max Drawdown OOS ≤ 10%**.
- Lucrativa **líquida de rebate** mesmo num mês de breakout incluído no OOS (resiliência).
- Rebate não pode ser >70% do PnL líquido (senão é uma aposta no programa de rebate, não
  numa estratégia).
- Sobrevive a stress: -1 tick de spread efetivo e adverse selection mais agressiva.

## 9. Riscos/pitfalls específicos desta estratégia

- **Modo de falha nº 1: breakout atravessa o grid** ⇒ inventário direcional contra a
  tendência. O stop de range e o `regime_off` são parte da estratégia.
- **Backtest otimista por construção:** sem book real e sem adverse selection, qualquer
  grid "lucra". Tratar resultados sem dados de book como hipótese, não como prova.
- **Dependência de latência:** o edge real exige baixa latência p/ refresh de ordens;
  um backtest não captura isso — validar em paper trading com infra real antes de escalar.
- **Risco regulatório/econômico do rebate:** o programa de rebate pode mudar; estressar o
  cenário com rebate = 0.
