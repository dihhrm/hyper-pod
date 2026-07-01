"""Configuração do pod (defaults = funding_carry_live.yaml). Overrides via env.

Sem dependência de parser YAML: defaults no código, segredos/ajustes via variáveis
de ambiente. Fonte única e legível.
"""
import os
from dataclasses import dataclass

def _load_dotenv():
    """Carrega live/.env (KEY=VALUE) sem dependência. Não sobrescreve env já definido.
    Ignora linhas vazias/comentadas e remove comentário inline ` # ...`."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not os.path.exists(path):
        return
    for line in open(path):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.split(" #", 1)[0].strip().strip('"').strip("'")
        os.environ.setdefault(k.strip(), v)

_load_dotenv()

def _f(k, d): return float(os.getenv(k, d))
def _b(k, d): return os.getenv(k, str(d)).lower() in ("1", "true", "yes")

@dataclass(frozen=True)
class Config:
    asset: str = os.getenv("POD_ASSET", "BTC")
    spot_pair: str = os.getenv("POD_SPOT_PAIR", "@142")           # mainnet: UBTC/USDC
    spot_pair_testnet: str = os.getenv("POD_SPOT_PAIR_TESTNET", "@50")  # testnet: BTC/USDC
    spot_symbol: str = os.getenv("POD_SPOT_SYMBOL", "BTCUSDT")    # Binance spot (só cross-check)
    exec_slip_bps: float = _f("POD_EXEC_SLIP_BPS", 50.0)         # banda marketável do IOC spot

    # URLs (defaults corretos sem precisar de .env)
    url_mainnet: str = os.getenv("POD_HL_URL", "https://api.hyperliquid.xyz")
    url_testnet: str = os.getenv("POD_HL_TESTNET_URL", "https://api.hyperliquid-testnet.xyz")

    # ---- gate de funding (hurdle absoluto; ver RESULTS_live.md) ----
    enter_above_apr: float = _f("POD_ENTER_APR", 0.08)   # entra se funding trailing > 8%/ano
    exit_below_apr: float = _f("POD_EXIT_APR", 0.05)     # sai se < 5%/ano (histerese)
    hard_exit_on_negative: bool = _b("POD_HARD_EXIT", True)
    funding_window_h: int = int(os.getenv("POD_WINDOW_H", "168"))  # 7 dias

    # ---- capital / risco ----
    capital_usd: float = _f("POD_CAPITAL_USD", 10_000)
    lev_perp: float = _f("POD_LEV_PERP", 3.0)
    daily_dd_kill: float = _f("POD_DD_KILL", 0.03)

    # ---- custos (para PnL paper) ----
    cycle_cost_bps: float = _f("POD_CYCLE_BPS", 24.0)
    spot_borrow_apr: float = _f("POD_SPOT_BORROW_APR", 0.05)

    # ---- operação ----
    mode: str = os.getenv("POD_MODE", "paper")           # paper | live
    testnet: bool = _b("POD_TESTNET", False)             # live em testnet (validação)
    poll_seconds: int = int(os.getenv("POD_POLL_S", "60"))
    port: int = int(os.getenv("POD_PORT", "8787"))

    @property
    def api_url(self) -> str:
        return self.url_testnet if self.testnet else self.url_mainnet

    @property
    def info_url(self) -> str:
        return self.api_url + "/info"

    @property
    def spot_pair_active(self) -> str:
        return self.spot_pair_testnet if self.testnet else self.spot_pair

    @property
    def cap_factor(self) -> float:
        return 1.0 + 1.0 / self.lev_perp

    @property
    def notional_usd(self) -> float:
        return self.capital_usd / self.cap_factor

CFG = Config()
