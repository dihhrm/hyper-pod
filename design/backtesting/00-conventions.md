# Backtesting — Convenções Compartilhadas (Hyperliquid BTC/USDC)

> Regras comuns a TODAS as estratégias do pod. Cada arquivo de estratégia herda este
> documento e só descreve o que é específico dela. Objetivo: rigor sem overengineering.

---

## 1. Instrumento e venue

- **Ativo:** `BTC` perp (BTC/USDC) na Hyperliquid. Um pod = um ativo = uma estratégia.
- **Spot BTC** só é necessário na estratégia de funding-carry (perna de hedge).
- **Tick / lot:** usar os valores reais do endpoint `meta` da Hyperliquid (`szDecimals`,
  tick de preço). Não inventar — puxar do contrato no momento da coleta de dados.

## 2. Dados mínimos a coletar

| Dado | Granularidade | Por quê |
|---|---|---|
| OHLCV BTC perp | 1m (base), reamostrar p/ 5m/15m/1h/4h/1d | sinais e execução |
| **Funding history** (hourly) | 1h | custo/edge real da HL (não usar proxy de 8h) |
| Order book / BBO snapshots | tick ou 1s (se viável) | só p/ grid/market-making e modelagem de slippage |
| Mark price + oracle price | 1m | liquidação e PnL realista de perp |

- **Janela mínima:** ≥ 24 meses se houver histórico; senão, todo o histórico disponível
  do BTC perp na HL **+** complemento de uma CEX de referência (Binance/Bybit) para
  o período pré-listagem, marcando claramente a origem da fonte.
- **Período obrigatório:** incluir pelo menos um regime de **tendência forte** e um de
  **range/choppy** (ex.: alta de 2024–2025 + correções de 2025–2026). Um backtest que
  só viu um regime não vale.

## 3. Modelo de custos (não-negociável)

Backtest sem custos reais é marketing, não pesquisa. Sempre aplicar:

- **Fees HL perp:** maker `0,015%` / taker `0,045%` como base. Modelar o **rebate de
  maker** (~`0,0030%`) apenas se a estratégia for genuinamente passiva (grid/MM).
  - Conservador: assumir tier base. Não assumir desconto de volume até comprovar volume.
- **Funding:** aplicar o funding **horário real** ao PnL de qualquer posição aberta na
  virada da hora. Sinal importa (long paga funding positivo; short recebe).
- **Slippage:** mínimo de `1–2 ticks` para ordens taker pequenas; escalar com tamanho
  vs. profundidade do book. Para grid/MM, modelar fills parciais e adverse selection.
- **Latência:** assumir atraso realista entre sinal→ordem→fill (ex.: 250–750ms). Sinal
  na barra `t` só pode ser executado no open da barra `t+1` (ver §4).

## 4. Anti-viés (lookahead / survivorship / overfitting)

- **Sem lookahead:** decisão usa apenas dados *fechados* até `t`; execução no `open` de
  `t+1`. Indicadores nunca usam o close da barra que ainda está formando.
- **Walk-forward obrigatório:** otimizar em janela in-sample, validar em out-of-sample
  rolante (ex.: treino 6m → teste 2m, avançando 2m). Reportar **só** métricas OOS.
- **Orçamento de parâmetros:** máximo de **2–4 parâmetros otimizados** por estratégia.
  Mais que isso = overfitting quase garantido com o histórico curto de cripto.
- **Grid de busca grosseiro:** preferir poucos valores espaçados (ex.: Donchian 20/30/55)
  a varredura fina. Plateau de robustez > pico isolado de performance.
- **Sem otimização de stop+entrada+filtro simultânea** no mesmo passo: fixar dois, varrer um.

## 5. Sizing e risco (padrão do pod)

- **Capital de teste:** definir um equity nominal fixo (ex.: 100k USDC) por pod.
- **Risco por trade:** dimensionar por volatilidade (ATR), não por valor fixo. Alvo de
  risco por trade ≤ `0,5–1,0%` do equity.
- **Alavancagem:** baixa por padrão (≤ 2–3x efetivo). Liquidação deve ser evento de cauda,
  nunca parte do plano. Modelar margem e preço de liquidação da HL explicitamente.
- **Kill-switch:** drawdown diário e total que pausa o pod (ver acceptance por estratégia).

## 6. Métricas reportadas (todas OOS, líquidas de custo)

Obrigatórias: **CAGR, Sharpe, Sortino, Max Drawdown, Calmar (CAGR/MDD), win rate,
profit factor, nº de trades, turnover, custo total pago (fees+funding+slippage) como % do PnL bruto.**

- Reportar também **PnL bruto vs. líquido** lado a lado — se o custo come >40% do bruto,
  a estratégia é frágil.
- Curva de equity + distribuição de retornos por trade + heatmap de robustez de parâmetros.

## 7. Gate de aprovação (antes de paper trading)

Uma estratégia só avança para paper trading se, **out-of-sample**:
1. Sharpe OOS ≥ limiar da estratégia (ver cada arquivo).
2. Max Drawdown OOS dentro do limite da estratégia.
3. Resultado **estável** em ≥ 70% das janelas walk-forward (não depende de 1 janela sortuda).
4. Performance sobrevive a um **stress de custos** (2x slippage, +1 tick): ainda lucrativa.
5. Sanity check: PnL não vem de < 5 trades nem de um único evento.

## 8. Stack sugerido (simples de propósito)

- Engine: `vectorbt` ou `backtesting.py` para protótipo; mover p/ event-driven só se
  a estratégia exigir microestrutura (grid/MM). Não construir engine própria no início.
- Dados: SDK oficial da Hyperliquid (`info` endpoints) + cache local em Parquet.
- Reprodutibilidade: seed fixa, versionar config (YAML) + commit hash dos dados.
