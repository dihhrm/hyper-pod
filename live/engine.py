"""Loop de orquestração: lê dados reais -> decide (gate) -> executa -> persiste estado.

Contabilidade de PnL em modo paper: funding recebido + mark-to-market do basis - borrow
- custos, exatamente como o modelo de backtest/bt3_live.py. Estado num único JSON (sem DB).
"""
import json, os, time, threading
from datetime import datetime, timezone

import hl
from strategy import decide, ENTER, EXIT

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(HERE, "state", "state.json")

def _now(): return datetime.now(timezone.utc)
def _iso(t): return t.strftime("%Y-%m-%d %H:%M:%S UTC")

class Engine:
    def __init__(self, cfg, broker):
        self.cfg, self.broker = cfg, broker
        self.lock = threading.Lock()
        self.s = {
            "mode": cfg.mode, "asset": cfg.asset, "started_at": _iso(_now()),
            "status": "STARTING", "gate_reason": "", "in_position": False,
            "funding_apr": 0.0, "perp": 0.0, "spot": 0.0, "basis_bps": 0.0,
            "spot_xcheck": 0.0, "xcheck_bps": 0.0,
            "equity": cfg.capital_usd, "capital": cfg.capital_usd, "pnl": 0.0,
            "notional": cfg.notional_usd, "qty": 0.0, "entry": None,
            "ticks": 0, "trades": [], "last_update": "", "killed": False,
            "hurdle_enter": cfg.enter_above_apr, "hurdle_exit": cfg.exit_below_apr,
        }
        self._basis_prev = None
        self._last_t = None
        self._day_start_equity = cfg.capital_usd
        self._day = _now().date()

    # ---------------------------------------------------------------- helpers
    def _log(self, msg):
        line = f"[{_iso(_now())}] {msg}"
        print(line, flush=True)
        with open(os.path.join(HERE, "state", "pod.log"), "a") as f:
            f.write(line + "\n")

    def _trade(self, kind, reason):
        self.s["trades"].insert(0, {
            "t": _iso(_now()), "kind": kind, "reason": reason,
            "funding_apr": round(self.s["funding_apr"], 4),
            "perp": self.s["perp"], "spot": self.s["spot"],
            "equity": round(self.s["equity"], 2)})
        self.s["trades"] = self.s["trades"][:50]

    def _save(self):
        self.s["last_update"] = _iso(_now())
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.s, f, indent=2)
        os.replace(tmp, STATE_FILE)

    def snapshot(self):
        with self.lock:
            return dict(self.s)

    # ---------------------------------------------------------------- pnl paper
    def _accrue(self, now_t, perp, spot):
        """Funding recebido + MTM do basis - borrow desde o último tick (modo paper)."""
        if not self.s["in_position"] or self._last_t is None:
            return
        dt_h = (now_t - self._last_t) / 3600.0
        notional = self.s["notional"]
        funding = notional * self.s["funding_apr"] / 8760.0 * dt_h
        borrow = notional * self.cfg.spot_borrow_apr / 8760.0 * dt_h
        basis = perp - spot
        dmtm = 0.0
        if self._basis_prev is not None:
            dmtm = -notional * (basis - self._basis_prev) / spot
        self.s["equity"] += funding + dmtm - borrow

    def _cost(self):
        half = self.s["notional"] * self.cfg.cycle_cost_bps / 2 / 1e4
        self.s["equity"] -= half

    # ---------------------------------------------------------------- tick
    def tick(self):
        cfg = self.cfg
        funding = hl.funding_apr(cfg.asset, cfg.funding_window_h, cfg.info_url)
        perp = hl.perp_mid(cfg.asset, cfg.info_url)
        spot = hl.hl_spot_mid(cfg.spot_pair_active, cfg.info_url)  # venue real de execução
        try:                                             # cross-check Binance (não-crítico)
            xcheck = hl.spot_price(cfg.spot_symbol)
        except Exception:
            xcheck = 0.0
        now_t = time.time()
        with self.lock:
            self._accrue(now_t, perp, spot)
            self.s.update(funding_apr=funding, perp=perp, spot=spot,
                          spot_xcheck=xcheck,
                          xcheck_bps=((spot - xcheck) / xcheck * 1e4) if xcheck else 0.0,
                          basis_bps=(perp - spot) / spot * 1e4,
                          pnl=self.s["equity"] - self.s["capital"], ticks=self.s["ticks"] + 1)
            # kill-switch de drawdown diário
            if _now().date() != self._day:
                self._day, self._day_start_equity = _now().date(), self.s["equity"]
            dd = 1 - self.s["equity"] / self._day_start_equity
            if dd > cfg.daily_dd_kill and self.s["in_position"]:
                self._do(EXIT, f"kill-switch: drawdown diário {dd:.1%}")
                self.s["killed"] = True
            elif not self.s["killed"]:
                d = decide(self.s["in_position"], funding, cfg)
                self.s["gate_reason"] = d.reason
                if d.action in (ENTER, EXIT):
                    self._do(d.action, d.reason)
                else:
                    self.s["status"] = "IN_POSITION" if self.s["in_position"] else "ARMED_FLAT"
            self._basis_prev = perp - spot
            self._last_t = now_t
            self._save()

    def _do(self, action, reason):
        perp, spot = self.s["perp"], self.s["spot"]
        if action == ENTER:
            qty = self.s["notional"] / perp
            fills = self.broker.enter(qty, perp, spot)
            self._cost()
            self.s.update(in_position=True, qty=qty, status="IN_POSITION",
                          entry={"perp": perp, "spot": spot, "basis": perp - spot, "t": _iso(_now())})
            self._trade("ENTER", reason); self._log(f"ENTER qty={qty:.5f} {reason} fills={fills}")
        else:  # EXIT
            fills = self.broker.exit(self.s["qty"], perp, spot)
            self._cost()
            self.s.update(in_position=False, qty=0.0, status="ARMED_FLAT", entry=None)
            self._basis_prev = None
            self._trade("EXIT", reason); self._log(f"EXIT {reason} fills={fills}")

    # ---------------------------------------------------------------- run
    def run_forever(self):
        self._log(f"pod up: mode={self.cfg.mode} asset={self.cfg.asset} "
                  f"capital=${self.cfg.capital_usd:.0f} hurdle={self.cfg.enter_above_apr:.0%}")
        while True:
            try:
                self.tick()
            except Exception as e:           # nunca derruba o loop por erro transitório
                self._log(f"ERRO tick: {e}")
            time.sleep(self.cfg.poll_seconds)
