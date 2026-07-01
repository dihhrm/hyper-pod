# Backtest Setup — Estratégia 1: Trend-Following (Donchian + ATR)

> Herda `00-conventions.md`. Estratégia direcional que captura os movimentos amplos do
> BTC no regime de alta volatilidade de 2026. Esta é a **#1 / ponto de partida do pod**.

---

## 1. Objetivo do backtest

Validar que um sistema de breakout de canal com saída por volatilidade gera retorno
ajustado a risco positivo **out-of-sample**, e identificar a faixa de parâmetros robusta
(plateau), não o pico de performance.

## 2. Instrumento e timeframe

- BTC/USDC perp.
- **Timeframe de sinal:** `4h` (primário). Testar `1h` e `1d` como sensibilidade.
- **Filtro de tendência:** timeframe maior (`1d`).
- Direcional **long e short** (perp permite ambos). Testar variante long-only como controle.

## 3. Lógica da estratégia

**Entrada**
- Long: close rompe a máxima do canal **Donchian(N_entry)**.
- Short: close rompe a mínima do canal Donchian(N_entry).
- **Filtro de regime (reduz whipsaw):**
  - Só long se preço > linha média do Donchian(55) no `1d`; só short se abaixo.
  - **ADX(14) > 25** no timeframe de sinal (sem tendência ⇒ não opera).

**Saída**
- Stop inicial: `entry ∓ k_atr × ATR(N_atr)`.
- Trailing stop por ATR (chandelier exit) OU rompimento do Donchian oposto de período menor.
- Sem alvo fixo de lucro — deixar a tendência correr (trend-following clássico).

**Posição:** uma por vez no ativo. Reversão fecha e abre na direção oposta (testar também
"flat entre sinais" como variante mais conservadora).

## 4. Parâmetros (orçamento ≤ 4 otimizados)

| Param | Papel | Valores a testar | Otimizar? |
|---|---|---|---|
| `N_entry` | janela Donchian de entrada | 20, 30, 55 | sim |
| `N_atr` | janela do ATR | 14, 22 | sim |
| `k_atr` | multiplicador do stop | 2.0, 3.0, 4.0 | sim |
| `ADX_min` | corte de regime | 20, 25 (ou off) | sim (1 de cada vez) |
| `N_filter` | Donchian de tendência (1d) | 55 | **fixo** |

Regra: otimizar no máximo 3–4 simultaneamente; preferir plateau (valores vizinhos com
performance parecida) a um pico isolado.

## 5. Custos e execução (além do `00`)

- Entradas/saídas por **breakout são tipicamente taker** ⇒ usar fee `0,045%` + slippage
  ≥ 1–2 ticks. Não assumir rebate de maker aqui.
- Sinal no close de `t` ⇒ execução no open de `t+1`. Gaps contam contra você.
- Aplicar funding horário enquanto a posição estiver aberta (tendências seguram posição
  por dias ⇒ funding acumulado é material; não ignorar).

## 6. Sizing / risco

- Risco por trade = `0,75%` do equity, derivado da distância do stop ATR:
  `size = (equity × 0,0075) / (k_atr × ATR)`.
- Alavancagem efetiva resultante ≤ 3x; se exceder, reduzir size (cap rígido).
- Kill-switch: pausar pod se drawdown > 20% (alinhado ao MDD esperado da literatura).

## 7. Validação

- Walk-forward rolante (treino 6m / teste 2m, passo 2m), métricas só OOS.
- Reportar performance **separada por regime** (meses ADX>25 vs. ADX<25) — o backtest
  precisa mostrar que o filtro de regime realmente corta os meses ruins.

## 8. Gate de aprovação específico

- **Sharpe OOS ≥ 1,0** e **Calmar ≥ 0,5**.
- **Max Drawdown OOS ≤ 25%**.
- Profit factor ≥ 1,3; ≥ 30 trades no OOS agregado.
- Sobrevive ao stress de custos (2x slippage). 
- Referência de sanidade (não meta): literatura 2026 reporta Donchian em BTC com
  CAGR ~30–48% e Sharpe ~1,5 em ensembles — desconfiar se o seu resultado for muito acima.

## 9. Riscos/pitfalls específicos desta estratégia

- **Whipsaw em range** é o modo de falha nº 1 ⇒ o filtro ADX/Donchian(55) é parte da
  estratégia, não opcional. Testar com e sem para quantificar o ganho.
- **Overfitting de `k_atr`**: stops muito justos inflam win rate no in-sample e quebram OOS.
- **Funding subestimado**: posições longas em bull pagam funding por dias; medir o drag.
- **Poucos trades**: 4h gera poucos sinais ⇒ cuidado com significância estatística;
  agregar walk-forwards antes de concluir.
