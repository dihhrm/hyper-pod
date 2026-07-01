# Runbook — rodar o pod live em TESTNET (validação local antes do deploy)

Objetivo: validar assinatura, envio de ordens, parsing de fills, unwind, o loop do gate e o
dashboard — tudo na **testnet da Hyperliquid**, sem risco de capital real. Shell: **fish**.

## 0. Pré-requisitos
- Python 3 (testado em 3.14) — já instalado.
- Uma **carteira EVM descartável** (NÃO use a chave dos seus fundos reais).
- Fundos de teste da HL (faucet).

## 1. Carteira de testnet + fundos
1. Abra https://app.hyperliquid-testnet.xyz/trade e conecte uma carteira EVM (ex.: MetaMask
   com uma conta nova/descartável).
2. Pegue os fundos de teste no faucet: https://app.hyperliquid-testnet.xyz/drip (mock USDC).
3. Exporte a **chave privada** dessa carteira (`0x...`). Vai no `.env` (passo 3), nunca no git.
   - Opcional (hardening): use uma *API wallet* da HL em vez da chave principal.

## 2. Ambiente local
```fish
cd /Users/diego/dev/my-projects/hyper_bot/live
python3 -m venv .venv
source .venv/bin/activate.fish          # ativação no fish
pip install -r requirements.txt          # SDK da HL + eth-account (só p/ live)
```

## 3. Configuração (.env)
```fish
cp .env.example .env
```
Edite o `.env` e deixe assim (o pod carrega o `.env` sozinho — sem `export`):
```
POD_MODE=live
POD_TESTNET=true
HL_PRIVATE_KEY=0xSUA_CHAVE_DE_TESTNET
POD_CAPITAL_USD=500
POD_PORT=8787
```
A URL de testnet (`https://api.hyperliquid-testnet.xyz`) e o par spot (`@50`) já são default.

## 4. Smoke-test do encanamento (faça PRIMEIRO)
```fish
python3 smoke_testnet.py
```
Esperado: imprime a rede (TESTNET), abre e fecha a perna **perp** (OK filled), tenta a perna
**spot mock** (buy/sell IOC) e os saldos antes/depois. Valida assinatura + envio + parsing.
> Nota: o spot de BTC na testnet (`@50`) é um MOCK (~$6k, szDecimals=0), não espelha o BTC
> real — aqui validamos o encanamento, não a economia. A neutralidade delta já está no backtest
> e roda fiel só na MAINNET (UBTC/USDC).

## 5. Rodar o pod completo na testnet
```fish
python3 run.py --yes-live                # testnet herdado do .env; --yes-live confirma live
```
- Abra o dashboard: http://localhost:8787
- Com o funding atual (~2–3%/ano < hurdle 8%), o status fica **ARMED_FLAT** — correto: o pod
  só abre posição quando o carry paga o custo.

### 5a. (Opcional) Forçar um ENTER para ver o ciclo
Para exercitar a abertura na testnet, baixe o hurdle temporariamente:
```fish
POD_ENTER_APR=0.01 POD_EXIT_APR=0.005 python3 run.py --yes-live
```
O gate vai tentar abrir as duas pernas. Na testnet, a perna spot mock (`@50`, szDecimals=0)
provavelmente rejeita a quantidade casada → o **unwind** fecha o perp automaticamente (você vê
no `state/pod.log`). Isso valida o caminho de segurança. A execução casada fiel ocorre na
mainnet com UBTC.

## 6. Critérios de sucesso (antes do deploy)
- [ ] `smoke_testnet.py`: perp abre e fecha com `OK filled`; o parser não quebra.
- [ ] `run.py --yes-live` sobe, dashboard responde, status coerente com o funding real da testnet.
- [ ] Log (`state/pod.log`) sem exceções no loop; `state/state.json` atualizando a cada tick.
- [ ] (5a) Ao forçar ENTER, o unwind dispara e não sobra posição perp órfã.

## 7. Próximo passo
Com tudo verde, siga para o deploy 24/7 em `deploy/README.md` (systemd no Hetzner), começando
em `paper` ou `--testnet`, e só então mainnet com **nocional mínimo**.
```fish
deactivate    # sair do venv quando terminar
```
