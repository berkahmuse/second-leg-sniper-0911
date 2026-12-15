# Local grade (dev window)

Command: `node cli/makefun.mjs grade-local --kit . --bot <repo> --driver process --worktree --json`

Final parameters: thrust >= 2.2x launch, real reserve >= 15 SOL, retrace
22-45% from peak holding above launch, recovery >= 10% off trough with net
buy flow, age 250-3200 slots, ladder budget 1.2 SOL/coin in <=0.4 SOL clips,
take-profit +12%, stop-loss -18%, trailing stop armed +8% / -10% from best.

Result: net PnL +0.678211132 SOL, fills 107, distinct coins 42, round trips
42, max drawdown 4.375%, return +6.78%. Top-3 coins contribute 0.686 SOL of
gains (42.6% share); net without top-3 is -0.008 SOL. Guardrails met
(>=20 round trips, drawdown <= 50%, net > 0 vs hold-cash 0). Two executions
reproduced (l1 reproduced: true).

Variants tried (net SOL): loose v1 -0.681; reserve>=15/thrust2.2 -0.073;
TP20/SL-12 -0.987; thrust3/reserve25 +0.295; quick TP8/SL-15 -0.067;
budget0.8 -0.209; deep retrace 18%/recovery10% +0.573; combo thrust3+deep
+0.443; mid thrust2.6 +0.426; deep+quickTP +0.127; deep+budget1.2 +0.650;
combo+budget1.2 +0.479; recovery13% +0.586; retrace22-45% +0.678 (final).
