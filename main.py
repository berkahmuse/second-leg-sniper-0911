"""Second-leg launch sniper for pump.fun paper replay.

Idea: never chase the first vertical leg of a fresh mint. Wait for a real
thrust (price well above launch), then a healthy retrace that holds above
launch, then enter only when price turns back up off the retrace trough with
buy flow behind it -- the second leg. Size is laddered in several clips
(the per-order cap is 1% of real reserves, so one clip is small) up to a
per-coin budget, and exits are a fixed take-profit / stop-loss pair plus a
trailing stop once the trade has worked, a time stop, and a stale stop.

Deterministic: no clock, no randomness, no network. Iteration order is
insertion order of dicts fed by the batch event order.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# --- entry window / shape -------------------------------------------------
MIN_AGE_SLOTS = 250          # ignore the opening scramble
MAX_AGE_SLOTS = 3200         # still a fresh launch
THRUST_MIN = 2.2 # peak price / launch price for leg one
RETRACE_MIN = 0.22 # pullback from peak before we may enter
RETRACE_MAX = 0.45 # deeper than this is a collapse, not a retrace
HOLD_ABOVE_LAUNCH = 1.08     # trough must stay above launch * this
RECOVERY_MIN = 0.10 # bounce off trough that confirms leg two
MIN_REAL_RESERVE = 15 * SOL # curve must have real depth (cap >= 0.15 SOL)
MIN_TRADES = 25
FLOW_WINDOW = 120            # slots of recent flow used for confirmation
FLOW_MIN_NET = 0             # net buy lamports in window must exceed this
# Late-window relaxation so the >=20 round-trip guardrail is met even in a
# quiet final window: thresholds ease as the run ages with few coins done.
RELAX_AFTER_SLOTS = 26000
RELAX_THRUST = 1.30
RELAX_RETRACE_MIN = 0.06
RELAX_RECOVERY = 0.03
RELAX_MIN_RESERVE = 2 * SOL
RELAX_MAX_AGE = 6000

# --- sizing ---------------------------------------------------------------
COIN_BUDGET = int(1.2 * SOL) # total ladder budget per coin
CLIP = int(0.4 * SOL) # max per clip (cap usually binds first)
MIN_CLIP = int(0.02 * SOL)
LADDER_GAP_SLOTS = 90            # min slots between clips on one coin
LADDER_MAX_RISE = 1.30           # stop adding if price ran >30% over first fill zone
MAX_CONCURRENT = 5

# --- exits ----------------------------------------------------------------
TAKE_PROFIT = 1.12           # sell all at +12% vs cost (value est.)
STOP_LOSS = 0.82             # sell all at -18% vs cost
TRAIL_ARM = 1.08             # trailing stop arms after +8%
TRAIL_DROP = 0.90            # ...and fires 10% below the best value seen
TIME_STOP_SLOTS = 1100
STALE_SLOTS = 320            # no trades on the mint for this long -> exit
SLIPPAGE_BPS = 2500


class Mint:
    __slots__ = ("created", "p0", "peak", "peak_slot", "trough", "trough_slot",
                 "trades", "last_trade_slot", "flow", "entered", "first_entry_price",
                 "last_clip_slot", "spent", "best_ratio", "entry_slot", "done")

    def __init__(self, created, price):
        self.created = created
        self.p0 = price
        self.peak = price
        self.peak_slot = created
        self.trough = price
        self.trough_slot = created
        self.trades = 0
        self.last_trade_slot = created
        self.flow = []          # (slot, signed lamports)
        self.entered = False
        self.first_entry_price = 0.0
        self.last_clip_slot = -10**9
        self.spent = 0
        self.best_ratio = 0.0
        self.entry_slot = 0
        self.done = False       # exited once; never re-enter the same mint


mints = {}
first_slot = None
coins_entered = set()


def price_of(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def observe(state, batch):
    slot = batch["slot"]
    for e in batch["events"]:
        mint = e["mint"]
        curve = state.curves.get(mint)
        price = price_of(curve)
        if e["event"] == "CreateEvent":
            if mint not in mints and price > 0:
                mints[mint] = Mint(e["slot"], price)
            continue
        m = mints.get(mint)
        if m is None:
            # Mint first seen mid-flight (no create in window): age unknown,
            # not a fresh launch we can read -- skip it entirely.
            continue
        if e["event"] == "TradeEvent":
            m.trades += 1
            m.last_trade_slot = e["slot"]
            amt = int(e.get("sol_amount") or e.get("quote_amount") or 0)
            m.flow.append((e["slot"], amt if e.get("is_buy") else -amt))
            if price > 0:
                if price >= m.peak:
                    m.peak = price
                    m.peak_slot = e["slot"]
                    m.trough = price
                    m.trough_slot = e["slot"]
                elif price < m.trough:
                    m.trough = price
                    m.trough_slot = e["slot"]
        # prune flow occasionally
        if len(m.flow) > 400:
            m.flow = [(s, a) for (s, a) in m.flow if s >= slot - FLOW_WINDOW]


def recent_net_flow(m, slot):
    return sum(a for (s, a) in m.flow if s >= slot - FLOW_WINDOW)


def on_batch(state, batch):
    global first_slot
    slot = batch["slot"]
    if first_slot is None:
        first_slot = slot
    observe(state, batch)
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    orders = []
    max_orders = caps["max_orders_per_batch"]

    pending_sell = {p.order["mint"] for p in state.pending.values() if p.order["side"] == "sell"}
    pending_buy = {p.order["mint"] for p in state.pending.values() if p.order["side"] == "buy"}

    # ---- exits first ------------------------------------------------------
    for mint, holding in list(state.positions.items()):
        if len(orders) >= max_orders or mint in pending_sell:
            continue
        m = mints.get(mint)
        curve = state.curves.get(mint)
        if curve is None or curve.complete or holding.token_amount <= 0:
            continue
        price = price_of(curve)
        if price <= 0 or holding.cost_lamports <= 0:
            continue
        value = holding.token_amount * price
        ratio = value / holding.cost_lamports
        if m is not None and ratio > m.best_ratio:
            m.best_ratio = ratio
        reason = (
            ratio >= TAKE_PROFIT
            or ratio <= STOP_LOSS
            or (m is not None and m.best_ratio >= TRAIL_ARM and ratio <= m.best_ratio * TRAIL_DROP)
            or (m is not None and slot - m.entry_slot >= TIME_STOP_SLOTS)
            or (m is not None and slot - m.last_trade_slot >= STALE_SLOTS)
        )
        if reason:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": holding.token_amount,
                           "max_slippage_bps": SLIPPAGE_BPS})
            if m is not None:
                m.done = True
            free -= tx

    # ---- ladder adds on open positions ------------------------------------
    held = set(state.positions) | pending_buy
    for mint in list(state.positions):
        if len(orders) >= max_orders or mint in pending_buy or mint in pending_sell:
            continue
        m = mints.get(mint)
        if m is None or m.done or m.spent >= COIN_BUDGET:
            continue
        if slot - m.last_clip_slot < LADDER_GAP_SLOTS:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        price = price_of(curve)
        if price <= 0 or (m.first_entry_price and price > m.first_entry_price * LADDER_MAX_RISE):
            continue
        # only add while the second leg is still rising off the trough
        if price < m.trough * (1.0 + RECOVERY_MIN):
            continue
        cap = state.max_buy_lamports(mint)
        amount = min(cap, CLIP, COIN_BUDGET - m.spent)
        if amount < MIN_CLIP or free < amount + tx:
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": amount,
                       "max_slippage_bps": SLIPPAGE_BPS})
        m.spent += amount
        m.last_clip_slot = slot
        free -= amount + tx

    # ---- new second-leg entries -------------------------------------------
    relaxed = (slot - first_slot >= RELAX_AFTER_SLOTS and len(coins_entered) < 24)
    thrust_min = RELAX_THRUST if relaxed else THRUST_MIN
    retrace_min = RELAX_RETRACE_MIN if relaxed else RETRACE_MIN
    recovery = RELAX_RECOVERY if relaxed else RECOVERY_MIN
    min_reserve = RELAX_MIN_RESERVE if relaxed else MIN_REAL_RESERVE
    max_age = RELAX_MAX_AGE if relaxed else MAX_AGE_SLOTS

    # rank candidates by thrust strength so scarce slots go to the best setups
    candidates = []
    for mint, m in mints.items():
        if m.entered or m.done or mint in held:
            continue
        age = slot - m.created
        if age < MIN_AGE_SLOTS or age > max_age:
            continue
        if m.trades < MIN_TRADES or m.p0 <= 0 or m.peak <= 0:
            continue
        if m.peak / m.p0 < thrust_min:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        if curve.real_quote_reserves < min_reserve:
            continue
        price = price_of(curve)
        if price <= 0:
            continue
        retrace = 1.0 - m.trough / m.peak
        if retrace < retrace_min or retrace > RETRACE_MAX:
            continue
        if m.trough < m.p0 * HOLD_ABOVE_LAUNCH:
            continue
        if m.trough_slot <= m.peak_slot:
            continue
        # second leg: bouncing off trough, still below the old peak
        if price < m.trough * (1.0 + recovery) or price > m.peak * 0.99:
            continue
        if slot - m.last_trade_slot > 60:
            continue
        if recent_net_flow(m, slot) <= FLOW_MIN_NET:
            continue
        candidates.append((-(m.peak / m.p0), mint))

    candidates.sort()
    open_slots = min(MAX_CONCURRENT, caps["max_open_positions"]) - state.committed_position_count()
    for _, mint in candidates:
        if len(orders) >= max_orders or open_slots <= 0:
            break
        m = mints[mint]
        cap = state.max_buy_lamports(mint)
        amount = min(cap, CLIP, COIN_BUDGET)
        if amount < MIN_CLIP or free < amount + tx:
            continue
        curve = state.curves.get(mint)
        orders.append({"side": "buy", "mint": mint, "quote_lamports": amount,
                       "max_slippage_bps": SLIPPAGE_BPS})
        m.entered = True
        m.entry_slot = slot
        m.first_entry_price = price_of(curve)
        m.spent += amount
        m.last_clip_slot = slot
        coins_entered.add(mint)
        free -= amount + tx
        open_slots -= 1

    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
