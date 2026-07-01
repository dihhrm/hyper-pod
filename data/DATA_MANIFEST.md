# Data Manifest — BTC/USDC Trading Pod

Inventário dos dados coletados para rodar os backtests de `design/backtesting/`.
Tudo em `data/raw/` como CSV gzip. Coletores: `collect_hl.py`, `collect_binance.py`.
QA: `validate.py`. Coletado em 2026-06-30.

---

## 1. Fonte da verdade: Hyperliquid (`/info` API)

| Arquivo | Conteúdo | Cobertura | Status |
|---|---|---|---|
| `candles_BTC_1d.csv.gz` | OHLCV diário | 2022-01-01 → 2026-06-30 (1642) | ✅ completo |
| `candles_BTC_4h.csv.gz` | OHLCV 4h | 2024-03-19 → 2026-06-30 (4996) | ⚠️ limite da API |
| `candles_BTC_1h.csv.gz` | OHLCV 1h | 2025-12-04 → 2026-06-30 (4982) | ⚠️ limite da API |
| `funding_BTC_1h.csv.gz` | Funding **horário** | 2023-05-12 → 2026-06-29 (26880) | ✅ completo |

**Limitação central descoberta:** o endpoint `candleSnapshot` da Hyperliquid retém
apenas os **~5000 candles mais recentes por intervalo** e ignora `startTime` mais antigo.
Logo a HL nativamente só dá: 1d desde 2022, 4h ~833 dias, 1h ~208 dias, 1m ~3,5 dias.
Funding tem histórico completo desde o início da mainnet (mai/2023).

Schema candles: `time_ms,open,high,low,close,volume,trades`
Schema funding: `time_ms,funding_rate_hourly,premium` (funding já é **por hora**, não 8h).

## 2. Fonte de referência: Binance USDⓈ-M (BTCUSDT perp)

Usada **apenas** para preencher o histórico sub-diário que a HL não retém — pré-autorizado
pelas convenções (`00-conventions.md` §2). Marcada como `binance_ref`. Não substitui a HL.

| Arquivo | Conteúdo | Cobertura | Status |
|---|---|---|---|
| `binance_BTCUSDT_1h.csv.gz` | OHLCV 1h | 2022-01-01 → 2026-06-30 (39385) | ✅ completo |
| `binance_BTCUSDT_1m.csv.gz` | OHLCV 1m | 2025-06-30 → 2026-06-30 (525601) | ✅ completo |
| `binance_BTCUSDT_funding_8h.csv.gz` | Funding 8h | 2022-01-01 → 2026-06-30 (4924) | ✅ completo |

**Fidelidade validada:** cross-check HL × Binance em 1642 closes diários sobrepostos →
spread médio **3,1 bps**, mediano **1,5 bps**. A série Binance é um proxy fiel do preço
para o período pré-listagem da HL. Resample para 4h/15m/5m feito no backtest a partir do 1h/1m.

## 3. Cobertura por backtest

- **01 Trend-Following (4h primário, 1d/1h sensib.):** ✅ pronto.
  - 1d HL completo (2022→2026, ambos regimes). 4h HL desde 2024-03. Para walk-forward
    longo em 4h/1h, usar Binance 1h (2022→2026) resampleado, com 1d HL como verdade nativa.
- **03 Funding-Carry / Delta-Neutral:** ✅ pronto.
  - Funding **horário** HL completo desde mai/2023 (o edge; média **+14,67% anualizado**,
    range -0,082%..+0,060%/h). Preço das pernas via HL 1h + Binance 1h. Variante cross-venue
    usa funding 8h da Binance.
- **02 Grid / Market-Making:** ⚠️ **parcial — falta L2 book** (ver §4).
  - Baseline executável: grid sobre Binance 1m (proxy OHLCV) — tratado como **limite superior
    otimista** por construção (sem adverse selection real), conforme o próprio design doc.
  - Backtest fiel exige L2 book da HL (S3), que é **requester-pays** → decisão do usuário.

## 4. Gap conhecido: L2 order book (para Grid/MM fiel)

- Fonte: `s3://hyperliquid-archive/market_data/[date]/[hour]/l2Book/BTC.lz4` (**requester-pays**).
- Credenciais AWS presentes neste ambiente (conta `028282962565`), mas **o download é
  cobrado na conta do usuário** → não baixei nada sem autorização.
- Custo estimado de uma **amostra representativa** (~30 dias cobrindo regimes range + breakout,
  ≈720 arquivos): da ordem de **< US$ 1** em transfer. Histórico completo (anos) = TB → caro.
- **Decisão (2026-06-30):** rodar o **baseline OHLCV** (Binance 1m) agora; amostrar L2 só
  depois, para *validar* o grid antes de alocar capital. Nenhum custo AWS incorrido até aqui.
  Comando de referência para a amostragem futura:
  `aws s3 cp s3://hyperliquid-archive/market_data/<YYYYMMDD>/<H>/l2Book/BTC.lz4 . --request-payer requester`

## 5. Reprodutibilidade

- Recoletar: `python3 collect_hl.py ...` / `python3 collect_binance.py ...` (ver docstrings).
- QA: `python3 validate.py` (gaps, dups, zeros, cross-check). Última execução: 0 gaps, 0 dups,
  0 OHLC inválido em todos os arquivos.
- Libs: coleta usa só stdlib. Backtest precisará de `pandas`/`pyarrow` (instalar no ambiente
  do engine; `pip install pandas` não persistiu neste shell — fazer no venv do projeto).
