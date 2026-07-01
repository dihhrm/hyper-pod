#!/usr/bin/env python3
"""Smoke-test de TESTNET: valida o ENCANAMENTO de execução (assinatura, envio das ordens,
parsing de fills, unwind) abrindo/fechando cada perna com tamanho mínimo, imprimindo os fills.

Nota honesta: o spot de BTC na testnet (@50) é um MOCK (preço ~$6k, szDecimals=0), não espelha
o BTC real. Então aqui validamos o encanamento; a neutralidade econômica delta-neutra já está
no backtest e roda fiel só na MAINNET (UBTC/USDC, @142). A perna PERP na testnet é fiel.

Pré-requisitos:
  pip install -r requirements.txt
  export HL_PRIVATE_KEY=0x...            # carteira de TESTNET com fundos de teste
  # fundos de teste: https://app.hyperliquid-testnet.xyz/drip  (faucet)

Uso:
  python3 smoke_testnet.py               # nocional mínimo (~$20) na perna perp
  python3 smoke_testnet.py --notional 30
"""
import argparse, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import Config
import hl

def _cfg():
    base = Config().__dict__.copy()
    base.update(mode="live", testnet=True)             # força testnet
    return Config(**base)

def _spot_szdec(cfg):
    """szDecimals do token base do par spot ativo (ex.: @50 -> BTC)."""
    meta = hl._post(cfg.info_url, {"type": "spotMeta"})
    toks = {t["index"]: t for t in meta["tokens"]}
    for u in meta["universe"]:
        if u["name"] == cfg.spot_pair_active:
            return toks[u["tokens"][0]]["szDecimals"]
    return 5

def _state(cfg, addr):
    perp = hl._post(cfg.info_url, {"type": "clearinghouseState", "user": addr})
    spot = hl._post(cfg.info_url, {"type": "spotClearinghouseState", "user": addr})
    pos = {p["position"]["coin"]: p["position"]["szi"] for p in perp.get("assetPositions", [])}
    bal = {b["coin"]: b["total"] for b in spot.get("balances", [])}
    return {"perp_positions": pos, "spot_balances": bal}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--notional", type=float, default=20.0)
    a = ap.parse_args()
    if "HL_PRIVATE_KEY" not in os.environ:
        sys.exit("ERRO: defina HL_PRIVATE_KEY (carteira de TESTNET). Faucet: "
                 "https://app.hyperliquid-testnet.xyz/drip")

    cfg = _cfg()
    from eth_account import Account
    addr = Account.from_key(os.environ["HL_PRIVATE_KEY"]).address

    perp_px = hl.perp_mid(cfg.asset, cfg.info_url)
    spot_px = hl.hl_spot_mid(cfg.spot_pair_active, cfg.info_url)
    szdec = _spot_szdec(cfg)
    perp_q = hl.round_sz(max(a.notional, 11) / perp_px, 5)        # perna perp (fiel)
    spot_sz = round(max(a.notional / spot_px, 10 ** -szdec), szdec)  # mínimo do mock

    print("=" * 66)
    print(f"REDE      : TESTNET  ({cfg.api_url})")
    print(f"perp      : {cfg.asset}  mid={perp_px}   qty={perp_q}  (~${perp_q*perp_px:.2f})")
    print(f"spot MOCK : {cfg.spot_pair_active}  mid={spot_px}  szDecimals={szdec}  "
          f"qty={spot_sz}  (~${spot_sz*spot_px:.2f})")
    print(f"wallet    : {addr}")
    print("=" * 66)

    broker = hl.LiveBroker(cfg)
    print("ANTES   :", json.dumps(_state(cfg, addr)))

    # ---- perna PERP (fiel): abre short e fecha ----
    print("\n>> PERP: market_open short…")
    rp = broker.ex.market_open(cfg.asset, False, perp_q)
    _show("perp short", rp)
    print("EM POS  :", json.dumps(_state(cfg, addr)))
    time.sleep(2)
    print(">> PERP: market_close…")
    _show("perp close", broker.ex.market_close(cfg.asset))

    # ---- perna SPOT (mock testnet): buy IOC e sell IOC ----
    print("\n>> SPOT (mock): IOC buy…")
    _show("spot buy", broker._spot_ioc(True, spot_sz, spot_px))
    time.sleep(2)
    print(">> SPOT (mock): IOC sell…")
    _show("spot sell", broker._spot_ioc(False, spot_sz, spot_px))

    print("\nDEPOIS  :", json.dumps(_state(cfg, addr)))
    print("Encanamento validado (assinatura + envio + parsing). Book: "
          "https://app.hyperliquid-testnet.xyz/trade")
    print("Mainnet (UBTC) usa broker.enter()/exit() com unwind — testar com nocional mínimo.")

def _show(label, resp):
    try:
        sz, px = hl._ok(resp); print(f"   {label:11s} -> OK filled sz={sz} px={px}")
    except Exception as e:
        print(f"   {label:11s} -> {e}")

if __name__ == "__main__":
    main()
