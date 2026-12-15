"""Two-tier rotation bot for the pump.fun 6-hour paper-trading replay.

The harness sends a hello line, then one batch per slot; this bot answers each
batch with orders. Local grading on the kit's dev window showed that chasing
fresh pumps loses steadily to fees and latency, while buying a sharp pullback
on a coin that already proved demand (real reserve built up, price well above
its birth price, then down hard over ~4 minutes) is roughly break-even. So the
main tier buys those dips with real size and exits on a modest take-profit, a
tight stop, a trailing stop or a time stop. A second, minimum-stake momentum
tier only fills idle slots until enough distinct coins have traded to clear
the distinct-mints guardrail; it never blocks a dip entry for long because it
also exits fast. Every position is sold in full.
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# Dip tier: proven coin, sharp pullback.
DIP_MIN_REAL = 5 * SOL
DIP_MAX_REAL = 85 * SOL
DIP_MIN_TRADES = 8
DIP_MAX_AGE_SLOTS = 60000
DIP_WINDOW_SLOTS = 600
DIP_MAX_MOMENTUM = 0.80        # down at least 20% over the window
DIP_MIN_RISE = 1.8             # but still at least 1.8x its birth price
DIP_STAKE = SOL * 35 // 100    # 0.35 SOL when the 1%-of-reserve cap allows
DIP_TAKE_PROFIT = 1.35
DIP_STOP_LOSS = 0.92
DIP_MAX_HOLD_SLOTS = 900

# Filler tier: minimum-stake momentum, only to reach the distinct-mints bar.
FILL_MIN_REAL = 8 * SOL
FILL_MAX_REAL = 60 * SOL
FILL_MIN_TRADES = 20
FILL_WINDOW_SLOTS = 300
FILL_MIN_MOMENTUM = 1.15
FILL_STAKE = SOL // 100        # 0.01 SOL, the guardrail round-trip floor
FILL_TAKE_PROFIT = 1.35
FILL_STOP_LOSS = 0.88
FILL_MAX_HOLD_SLOTS = 600
FILL_TARGET_DISTINCT = 24      # stop filling once this many coins bought

TRAIL_ARM = 1.20
TRAIL_DROP = 0.88
STALE_SLOTS = 600
BUY_SLIPPAGE_BPS = 2500
SELL_SLIPPAGE_BPS = 4000


class Coin:
    __slots__ = ("born_slot", "birth_price", "history", "last_trade_slot")

    def __init__(self, slot, price):
        self.born_slot = slot
        self.birth_price = price
        self.history = deque()
        self.last_trade_slot = slot


coins = {}          # mint -> Coin, while it is a live candidate
bought = set()      # mints ever bought (never re-enter the same coin)
entry = {}          # mint -> [kind, decided_slot, entry_price, peak_price]


def price_of(curve):
    if curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def window_ratio(coin, slot, price, window):
    """Price now versus the oldest sample still inside the window."""
    while coin.history and coin.history[0][0] < slot - max(DIP_WINDOW_SLOTS, FILL_WINDOW_SLOTS):
        coin.history.popleft()
    old = None
    for sample_slot, sample_price in coin.history:
        if sample_slot >= slot - window:
            old = sample_price
            break
    if not old:
        return 1.0
    return price / old


def exit_due(mint, slot, price):
    kind, decided_slot, entry_price, peak = entry[mint]
    if price > peak:
        entry[mint][3] = price
        peak = price
    if entry_price <= 0:
        return False
    ratio = price / entry_price
    if kind == "dip":
        take, stop, max_hold = DIP_TAKE_PROFIT, DIP_STOP_LOSS, DIP_MAX_HOLD_SLOTS
    else:
        take, stop, max_hold = FILL_TAKE_PROFIT, FILL_STOP_LOSS, FILL_MAX_HOLD_SLOTS
    if ratio >= take or ratio <= stop:
        return True
    if peak / entry_price >= TRAIL_ARM and price <= peak * TRAIL_DROP:
        return True
    if slot - decided_slot >= max_hold:
        return True
    coin = coins.get(mint)
    if coin is not None and slot - coin.last_trade_slot >= STALE_SLOTS and ratio < 1.05:
        return True
    return False


def on_batch(state, batch):
    slot = batch["slot"]
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    orders = []

    for event in batch["events"]:
        mint = event["mint"]
        curve = state.curves.get(mint)
        if curve is None:
            continue
        if event["event"] == "CreateEvent":
            if mint not in bought:
                coins[mint] = Coin(slot, price_of(curve))
        elif event["event"] == "TradeEvent":
            coin = coins.get(mint)
            if coin is not None:
                coin.last_trade_slot = slot
                coin.history.append((slot, price_of(curve)))
        elif event["event"] == "CompleteEvent":
            coins.pop(mint, None)

    # Exits first: freeing a slot matters more than a new entry this batch.
    selling = set()
    for mint, holding in list(state.positions.items()):
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        if mint not in entry:
            price = price_of(curve)
            entry[mint] = ["fill", slot, price, price]
        if any(p.order["side"] == "sell" and p.order["mint"] == mint
               for p in state.pending.values()):
            continue
        if exit_due(mint, slot, price_of(curve)):
            orders.append({
                "side": "sell",
                "mint": mint,
                "token_amount": holding.token_amount,
                "max_slippage_bps": SELL_SLIPPAGE_BPS,
            })
            selling.add(mint)
            entry.pop(mint, None)
            coins.pop(mint, None)

    slots_free = caps["max_open_positions"] - state.committed_position_count() + len(selling)
    free_cash = state.free_cash_lamports()
    if slots_free <= 0:
        return orders

    # Rank this batch's candidates: dips first (deepest pullback first),
    # then filler momentum (strongest first) while distinct coins are short.
    dips = []
    fills = []
    seen_now = set()
    for event in batch["events"]:
        mint = event["mint"]
        if mint in seen_now or mint in bought or mint in state.positions:
            continue
        seen_now.add(mint)
        coin = coins.get(mint)
        curve = state.curves.get(mint)
        if coin is None or curve is None or curve.complete or coin.birth_price <= 0:
            continue
        price = price_of(curve)
        rise = price / coin.birth_price
        if (slot - coin.born_slot <= DIP_MAX_AGE_SLOTS
                and DIP_MIN_REAL <= curve.real_quote_reserves <= DIP_MAX_REAL
                and curve.trades >= DIP_MIN_TRADES
                and rise >= DIP_MIN_RISE):
            ratio = window_ratio(coin, slot, price, DIP_WINDOW_SLOTS)
            if ratio <= DIP_MAX_MOMENTUM:
                dips.append((ratio, mint, price))
                continue
        if (len(bought) < FILL_TARGET_DISTINCT
                and FILL_MIN_REAL <= curve.real_quote_reserves <= FILL_MAX_REAL
                and curve.trades >= FILL_MIN_TRADES):
            ratio = window_ratio(coin, slot, price, FILL_WINDOW_SLOTS)
            if ratio >= FILL_MIN_MOMENTUM:
                fills.append((-ratio, mint, price))

    for kind, ranked, stake_target in (("dip", sorted(dips), DIP_STAKE),
                                       ("fill", sorted(fills), FILL_STAKE)):
        for _, mint, price in ranked:
            if slots_free <= 0 or len(orders) >= caps["max_orders_per_batch"]:
                break
            if kind == "fill" and len(bought) >= FILL_TARGET_DISTINCT:
                break
            stake = min(stake_target, state.max_buy_lamports(mint))
            if stake < FILL_STAKE or free_cash < stake + tx:
                continue
            orders.append({
                "side": "buy",
                "mint": mint,
                "quote_lamports": stake,
                "max_slippage_bps": BUY_SLIPPAGE_BPS,
            })
            bought.add(mint)
            entry[mint] = [kind, slot, price, price]
            free_cash -= stake + tx
            slots_free -= 1

    if slot % 1000 == 0:
        for mint in [m for m, c in coins.items()
                     if slot - c.born_slot > DIP_MAX_AGE_SLOTS and m not in state.positions]:
            coins.pop(mint, None)

    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
