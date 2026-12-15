# Second-Leg Sniper 0911

[![make.fun](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/berkahmuse/second-leg-sniper-0911/rank.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/berkahmuse/second-leg-sniper-0911/reward.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)

Entry for the make.fun bounty [Pump.fun 6H Paper Sprint (Dec 15)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815) — paper trading only, no real funds.

## Strategy: second-leg launch sniper

Most fresh pump.fun mints die on their first leg. This bot never chases that
first vertical move. For each fresh mint (age roughly 250–3200 slots) it waits
for:

1. a real first thrust (peak price well above launch),
2. a healthy retrace/pullback from that peak that still holds above launch,
3. a confirmed turn back up off the retrace trough with net buy flow behind it.

Only then does it enter — on the second leg, not at the first-leg top. Size is
laddered in clips (the harness caps each order at 1% of real reserves) up to a
per-coin budget near 1 SOL when the curve is deep enough to allow it. Exits are
a take-profit / stop-loss pair, a trailing stop once a trade has worked, a time
stop, and a stale-flow stop. If the run ages with too few coins traded, entry
thresholds ease so the round-trip guardrail still gets met.

Deterministic: no clock, no unseeded randomness, no network. Python entrypoint
at `main.py`, using the vendored make.fun bot shim in `vendor/makefun_bot.py`.

## License

MIT — see [LICENSE](LICENSE).
