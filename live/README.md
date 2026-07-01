# live/ — executor do pod funding-carry

Executa a estratégia validada (`backtest/RESULTS_live.md`) com **dados reais**, em paper
(default, seguro) ou live. Linguagem: **Python** — reusa a lógica de gate do backtest, usa o
SDK oficial da HL para ordens, e roda sem instalar nada em modo paper.

## Arquitetura (desacoplada, alta coesão)
```
config.py     parâmetros (defaults = funding_carry_live.yaml) + overrides por env
strategy.py   LÓGICA PURA do gate (decide enter/exit/hold) — sem I/O, testável
hl.py         dados reais (HL funding/perp + Binance spot) e brokers (paper/live)
engine.py     loop: lê -> decide -> executa -> contabiliza PnL -> persiste state.json
server.py     HTTP stdlib: serve dashboard + /api/state
dashboard.html  UI terminal dark, polling de /api/state
run.py        entrypoint (CLI/flags); junta engine + server
```
Fluxo de dependência: `run → engine → {hl, strategy}`; `server → engine`. `strategy` não
depende de nada (núcleo puro). Estado num único JSON; sem DB, sem framework.

## Rodar
```bash
python3 run.py            # paper + dashboard http://localhost:8787
python3 run.py --once     # 1 tick com dados reais e imprime o estado
```
Deploy local/servidor 24/7: ver `../deploy/README.md`.

## Comportamento esperado agora
Funding do BTC está ~2–3%/ano (< hurdle de 8%) → o pod fica **ARMED_FLAT** (não opera).
É o correto: só aloca quando o carry paga o custo. O dashboard mostra o funding vs hurdle
em tempo real; quando cruzar, o gate abre a posição delta-neutra sozinho.

## Modo live (execução real)
1. `pip install -r requirements.txt`  2. `export HL_PRIVATE_KEY=0x...`
3. **Smoke-test na testnet** (valida assinatura/envio/unwind, sem tocar mainnet):
   - faucet de fundos: https://app.hyperliquid-testnet.xyz/drip
   - `python3 smoke_testnet.py` → abre/fecha cada perna com nocional mínimo e imprime os fills.
   - URL de testnet (`https://api.hyperliquid-testnet.xyz`) já vem por **default** na config.
4. **Pod na testnet:** `python3 run.py --mode live --testnet --yes-live`
5. **Mainnet:** `python3 run.py --mode live --yes-live`

Ambas as pernas são enviadas na **própria HL, na mesma conta cross-margin**:
- **short perp** via `market_open(BTC, is_buy=False, q)`;
- **long spot UBTC/USDC** (`@142`) via limit IOC marketável (banda `POD_EXEC_SLIP_BPS`).

Quantidade casada `q` (delta≈0). Se a perna spot falhar, o perp é **revertido na hora**
(unwind) — nunca fica exposição direcional nua. O basis exibido é `perp − UBTC` (venue real),
com cross-check do spot Binance só para monitorar o *bridge basis* do UBTC.
