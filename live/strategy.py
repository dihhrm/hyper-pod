"""Lógica PURA do gate funding-carry. Sem I/O, sem estado externo -> testável.

Espelha a máquina de estado validada em backtest/bt3_live.py:
  FLAT  -> ENTER  quando funding_apr > enter_above_apr
  IN_POS-> EXIT   quando funding_apr < exit_below_apr  (ou <=0 se hard_exit)
  caso contrário HOLD.
"""
from dataclasses import dataclass

ENTER, EXIT, HOLD = "enter", "exit", "hold"

@dataclass(frozen=True)
class Decision:
    action: str      # ENTER | EXIT | HOLD
    reason: str

def decide(in_position: bool, funding_apr: float, cfg) -> Decision:
    if not in_position:
        if funding_apr > cfg.enter_above_apr:
            return Decision(ENTER, f"funding {funding_apr:.1%} > hurdle {cfg.enter_above_apr:.0%}")
        return Decision(HOLD, f"flat: funding {funding_apr:.1%} <= hurdle {cfg.enter_above_apr:.0%}")
    if cfg.hard_exit_on_negative and funding_apr <= 0:
        return Decision(EXIT, f"funding negativo {funding_apr:.1%} (saída dura)")
    if funding_apr < cfg.exit_below_apr:
        return Decision(EXIT, f"funding {funding_apr:.1%} < saída {cfg.exit_below_apr:.0%}")
    return Decision(HOLD, f"posicionado: funding {funding_apr:.1%}")
