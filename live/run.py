#!/usr/bin/env python3
"""Entrypoint do pod. Roda o engine (dados reais) + dashboard.

Exemplos:
  python run.py                      # paper + dashboard em :8787 (default, seguro)
  python run.py --once               # um único tick e sai (teste/CI)
  python run.py --port 9000          # outra porta
  python run.py --mode live --yes-live   # execução REAL (exige HL_PRIVATE_KEY no env)
"""
import argparse, os, sys, threading

# garante que hl/strategy/engine/server resolvam quando rodado de qualquer CWD
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import Config
import hl, engine as eng, server as srv

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["paper", "live"], default=os.getenv("POD_MODE", "paper"))
    ap.add_argument("--port", type=int, default=int(os.getenv("POD_PORT", "8787")))
    ap.add_argument("--interval", type=int, default=int(os.getenv("POD_POLL_S", "60")))
    ap.add_argument("--capital", type=float, default=None)
    ap.add_argument("--once", action="store_true", help="um tick e sai")
    ap.add_argument("--no-serve", action="store_true", help="sem dashboard")
    ap.add_argument("--yes-live", action="store_true", help="confirma execução real")
    # default herda do .env/POD_TESTNET para não sobrescrever a rede sem querer
    ap.add_argument("--testnet", action="store_true",
                    default=os.getenv("POD_TESTNET", "").lower() in ("1", "true", "yes"),
                    help="live em testnet (validação)")
    a = ap.parse_args()

    over = {"mode": a.mode, "port": a.port, "poll_seconds": a.interval, "testnet": a.testnet}
    if a.capital is not None:
        over["capital_usd"] = a.capital
    cfg = _merge(over)

    if cfg.mode == "live" and not a.yes_live:
        sys.exit("RECUSADO: --mode live exige --yes-live e HL_PRIVATE_KEY no ambiente.")

    broker = hl.make_broker(cfg)
    engine = eng.Engine(cfg, broker)

    if a.once:
        engine.tick()
        print(__import__("json").dumps(engine.snapshot(), indent=2))
        return

    t = threading.Thread(target=engine.run_forever, daemon=True)
    t.start()
    if a.no_serve:
        t.join()
    else:
        srv.serve(engine, cfg.port)

def _merge(over):
    """Config é frozen dataclass; recria com overrides de CLI."""
    base = Config().__dict__.copy()
    base.update(over)
    return Config(**base)

if __name__ == "__main__":
    main()
