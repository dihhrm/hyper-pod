# Otimização & Validação de Edge — Funding-Carry (duas pernas)

Engine: `backtest/bt3_opt.py`. Dados: HL perp 1d (short) + Binance spot 1d (long) +
funding horário HL→diário. 1145 dias, 2023-05-12 → 2026-06-29. Alvo: Sharpe OOS ≥ 1,2.

## Correção metodológica (vs. o BT03 single-leg)
O BT03 anterior dava Sharpe ~14 **falso** (uma única perna, variância ~0). Aqui modelamos
**as duas pernas casadas em quantidade** (Q BTC spot + Q BTC perp). O delta em BTC é zero e o
preço do BTC cancela; a variância real do equity vem do **basis (perp−spot)** + funding.
Basis medido: média **0,6 bps**, sd **6,1 bps** — é a fonte honesta de risco do modelo.

## Resultados

| Teste | Resultado | Leitura |
|---|---|---|
| Walk-forward OOS (treina 365d / testa 180d, rolando) | **Sharpe 8,30** · CAGR 10,3% · MaxDD 1,2% · 780 dias OOS | passa o alvo 1,2 com folga |
| Overfitting — PSR(SR>1,2) | **1,000** | Sharpe é estatisticamente > 1,2 |
| Overfitting — Deflated SR (haircut 12 tentativas) | **1,000** | não é artefato de multiple-testing |
| Overfitting — plateau de parâmetros | Sharpe 5,2–9,9 em todo o grid | edge não depende de 1 parâmetro mágico |
| Monte Carlo (bootstrap 5000× dos retornos OOS) | Sharpe p05 **6,97** · P(SR<1,2)=**0%** · P(SR<0)=**0%** · CAGR p05 8,9% · MaxDD p95 0,7% | edge sobrevive ao reamostramento |
| Null / permutação (entradas aleatórias) | Sharpe no-skill p95 **10,11** · p-value **1,00** | ⚠️ ver achado crítico |

## Achado crítico — o edge é CARRY estrutural, não skill de timing
O teste de permutação mostra que **entradas aleatórias** (mesmo tempo-no-mercado) produzem
Sharpe igual ou maior que a estratégia. Conclusão honesta:
- A vantagem **não** está no gating/parametrização — está em simplesmente **estar no carry**.
  O funding do BTC foi persistentemente positivo (≈+14,7%/ano em 2023–2026) e o basis é minúsculo.
- Logo: **otimizar entrada/saída é teatro de overfitting.** A regra deve ser trivial — estar no
  carry quando o funding é positivo líquido de custo; sair só quando o funding vira negativo
  de forma sustentada. Adicionar parâmetros aqui só adiciona risco de curve-fitting.

## Por que o Sharpe real será MENOR que ~8 (riscos não modelados)
O Sharpe alto é honesto *para as premissas do modelo*, mas estas omitem as caudas que importam:
1. **Risco de regime de funding (dominante):** o edge é um prêmio de carry de um período bull.
   Em bear o funding pode ficar **estruturalmente negativo** → a estratégia passa a custar. É o
   risco nº 1 e não aparece num backtest de 2023–2026.
2. **Variância subestimada:** basis diário sd 6,1 bps ignora picos intradiários, **custo de
   borrow/custódia do spot**, timing de settlement do funding e slippage real de execução.
3. **Cauda de liquidação cross-margin:** um gap que dá margin-call na perna perp enquanto o
   ganho do spot está em outra conta/venue → o "delta-neutro" vira perda direcional. Não modelado.

Ajustando para essas frições, a expectativa realista é **Sharpe na casa de 1,5–3 e APY líquido
~6–12%** sobre capital total (spot + margem do perp) — ainda **acima do alvo 1,2**, mas longe de 8.

## Veredito
- ✅ **Edge real e robusto**, clarando o alvo Sharpe ≥1,2 em walk-forward, Monte Carlo e
  Deflated Sharpe. Não é overfitting.
- ⚠️ **É beta de carry, não alpha.** Mantém-se simples (sem otimização de timing) e gerencia-se
  pela **cauda** (flip de funding + liquidação), não pela média.
- **Próximos passos antes de capital:** (a) incluir borrow do spot e buffer de liquidação no
  modelo; (b) regra dura de auto-desalavancagem/saída quando o funding médio móvel < 0;
  (c) paper trading na infra real da HL medindo basis/execução intradiários.
