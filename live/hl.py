"""Acesso a dados reais (Hyperliquid + Binance spot) e brokers de execução.

Dados de mercado usam só stdlib (urllib) -> roda sem instalar nada em modo paper.
Execução real (LiveBroker) importa o SDK oficial da Hyperliquid sob demanda.
"""
import json, urllib.request, time

HL_INFO = "https://api.hyperliquid.xyz/info"
BINANCE_SPOT = "https://api.binance.com/api/v3/ticker/price"

# ----------------------------------------------------------------- market data
def _post(url, payload):
    body = json.dumps(payload).encode()
    req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())

def _get(url):
    with urllib.request.urlopen(url, timeout=20) as r:
        return json.loads(r.read())

def funding_apr(coin, window_h, info_url=HL_INFO):
    """Média do funding horário na janela, anualizada (8760h)."""
    start = int(time.time() * 1000) - window_h * 3_600_000
    hist = _post(info_url, {"type": "fundingHistory", "coin": coin, "startTime": start})
    if not hist:
        return 0.0
    rates = [float(h["fundingRate"]) for h in hist]
    return sum(rates) / len(rates) * 8760

def perp_mid(coin, info_url=HL_INFO):
    return float(_post(info_url, {"type": "allMids"})[coin])

def hl_spot_mid(pair, info_url=HL_INFO):
    """Mid do par spot da HL (ex.: '@142'=UBTC/USDC mainnet, '@50'=BTC/USDC testnet)."""
    return float(_post(info_url, {"type": "allMids"})[pair])

def spot_price(symbol):
    """Spot Binance — usado só como cross-check no dashboard."""
    return float(_get(f"{BINANCE_SPOT}?symbol={symbol}")["price"])

def round_sz(qty, sz_decimals=5):
    return round(qty, sz_decimals)

# ----------------------------------------------------------------- brokers
class PaperBroker:
    """Não envia ordens. Reporta fills ao preço de mercado para contabilidade paper."""
    mode = "paper"
    def enter(self, qty, perp_px, spot_px):
        return {"leg_perp": ("short", qty, perp_px), "leg_spot": ("long", qty, spot_px)}
    def exit(self, qty, perp_px, spot_px):
        return {"leg_perp": ("buy", qty, perp_px), "leg_spot": ("sell", qty, spot_px)}

def _ok(resp):
    """Extrai (sz, px) de uma resposta de ordem do SDK; levanta se não preencheu."""
    if resp.get("status") != "ok":
        raise RuntimeError(f"ordem rejeitada: {resp}")
    st = resp["response"]["data"]["statuses"][0]
    if "filled" in st:
        return float(st["filled"]["totalSz"]), float(st["filled"]["avgPx"])
    if "error" in st:
        raise RuntimeError(f"ordem com erro: {st['error']}")
    raise RuntimeError(f"ordem não preencheu (IOC sem fill): {st}")  # resting/cancelado

class LiveBroker:
    """Execução real na Hyperliquid: AMBAS as pernas (short perp + long UBTC spot) na mesma
    conta cross-margin. Quantidade casada -> delta≈0. Unwind seguro se uma perna falhar.
    """
    mode = "live"
    def __init__(self, cfg):
        import os
        from hyperliquid.exchange import Exchange       # import sob demanda
        from eth_account import Account
        key = os.environ["HL_PRIVATE_KEY"]              # falha cedo se ausente
        self.coin = cfg.asset
        self.pair = cfg.spot_pair_active                # @142 (main) / @50 (testnet)
        self.slip = cfg.exec_slip_bps / 1e4
        self.ex = Exchange(Account.from_key(key), cfg.api_url)  # url default já correta

    def _spot_ioc(self, is_buy, qty, ref_px):
        px = ref_px * (1 + self.slip) if is_buy else ref_px * (1 - self.slip)
        return self.ex.order(self.pair, is_buy, qty, px, {"limit": {"tif": "Ioc"}})

    def enter(self, qty, perp_px, spot_px):
        qty = round_sz(qty)
        # 1) short perp
        rp = self.ex.market_open(self.coin, False, qty)
        try:
            _ok(rp)
        except Exception as e:
            raise RuntimeError(f"falha ao abrir perp: {e}")
        # 2) long UBTC spot — se falhar, desfaz o perp (sem exposição nua)
        try:
            rs = self._spot_ioc(True, qty, spot_px); _ok(rs)
        except Exception as e:
            self.ex.market_close(self.coin)             # UNWIND da perna perp
            raise RuntimeError(f"perna spot falhou, perp revertido: {e}")
        return {"leg_perp": ("short", qty, perp_px, rp), "leg_spot": ("long", qty, spot_px, rs)}

    def exit(self, qty, perp_px, spot_px):
        qty = round_sz(qty)
        rp = self.ex.market_close(self.coin)            # fecha o perp
        rs = self._spot_ioc(False, qty, spot_px)        # vende o UBTC
        try: _ok(rs)
        except Exception as e: rs = {"WARN": f"venda UBTC não confirmada: {e}", "resp": rs}
        return {"leg_perp": ("close", qty, perp_px, rp), "leg_spot": ("sell", qty, spot_px, rs)}

def make_broker(cfg):
    return LiveBroker(cfg) if cfg.mode == "live" else PaperBroker()
