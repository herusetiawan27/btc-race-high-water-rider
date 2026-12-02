"""High-Water Rider - a cbBTC breakout bot for the make.fun 24h bars race.

Strategy (long only, one position, paper USDC):

- Patience first. The bot sends no order until it has seen 121 bars. An
  entry needs the close to break the highest close of the previous 120
  bars AND to sit above the close of bar 120, the window's early
  reference: the day must prove it is trending up, not just twitch.
- Staged entry. A breakout buys 55% of equity. The rest follows only
  once the trade has had room to breathe: after 12 bars without any
  close 0.25% under the entry price, or as soon as the close is 0.15%
  above the entry. A breakout that immediately sags is never averaged
  up, so a false start costs a half-size loss, not a full one.
- Loss bench. Two losing exits in a row bench the bot for 300 bars:
  in a market that keeps faking breakouts, the cheapest trade is the
  one not taken, and a string of small losses is the signal to stop
  paying for them.
- Adaptive exit. While a position is open the exit line is the lowest
  close of the previous 120 bars. Once the close is 1.0% above the
  entry, the line tightens to the lowest close of the previous 60 bars:
  a trade that has proven itself gets less room to give gains back.
- Profit lock. Once the close is 1.5% above the entry, a fall of 0.4%
  from the highest close since entry closes the trade and banks it.

Everything is a function of the bars and the account the harness sends:
no clock, no files, no randomness, so two runs answer byte for byte
the same. Orders carry max_slippage_bps 150, far above the modelled
slippage plus impact at these sizes (~20 bps), so ordinary fills pass
and only a violent gap at the fill open skips the order.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
SLIPPAGE_BPS = 150

CHANNEL_IN = 120        # bars in the entry channel
REFERENCE_BAR = 120     # the close of this bar is the window reference
FIRST_TRANCHE = 0.55    # share of equity bought on the breakout
BENCH_AFTER = 2         # consecutive losing exits that trigger the bench
BENCH_BARS = 300        # bars sat out after BENCH_AFTER losing exits
ADD_RISE = 0.0015       # add the rest once the close is this far above entry
ADD_AFTER = 12          # ... or after this many bars without a sag
SAG = 0.0025            # a close this far under entry cancels the add
ARM_GAIN = 0.010        # gain that arms the tighter exit channel
CHANNEL_OUT = 120       # exit channel before the trade proves itself
CHANNEL_OUT_TIGHT = 60  # exit channel once armed
LOCK_GAIN = 0.015       # gain that arms the profit lock
LOCK_TRAIL = 0.004      # fall from the peak close that banks the profit


class Rider:
    def __init__(self):
        self.closes = []          # every CBBTC close, in order
        self.reference = None     # close of bar REFERENCE_BAR
        self.holding = False
        self.peak = 0.0           # highest close since the entry decision
        self.held = 0             # bars since the entry decision
        self.added = True         # whether the second tranche is in
        self.sagged = False       # a close under entry - SAG since entry
        self.entry_eq = 0         # equity (quote units) at the entry decision
        self.losses = 0           # consecutive exits under their entry equity
        self.bench = 0            # bars of entry pause still to serve

    # -- helpers ---------------------------------------------------------
    def entry_price(self, state):
        """Average cost per unit of the open position, as a float price in
        the bar's own integer scale (fees included, as the account reports
        the position's cost)."""
        pos = state.positions.get(SYMBOL)
        if pos is None or pos.qty == 0:
            return None
        sym = state.symbols[SYMBOL]
        num = pos.cost * 10 ** (sym["qty_scale"] + sym["price_scale"])
        den = pos.qty * 10 ** state.hello["capital"]["quote_scale"]
        return num / den

    def buy(self, state, notional):
        room = state.weight_room(SYMBOL)
        amount = int(min(notional, state.cash, room))
        if amount < 1_000_000:  # below the 1 USDC minimum buy
            return None
        return {"side": "buy", "symbol": SYMBOL,
                "notional_quote_units": amount, "max_slippage_bps": SLIPPAGE_BPS}

    def sell_all(self, state):
        pos = state.positions.get(SYMBOL)
        if pos is None or pos.qty == 0:
            return None
        return {"side": "sell", "symbol": SYMBOL, "qty": pos.qty,
                "max_slippage_bps": SLIPPAGE_BPS}

    # -- the per-bar decision --------------------------------------------
    def decide(self, state, batch):
        bar = None
        for b in batch["bars"]:
            if b["symbol"] == SYMBOL:
                bar = b
        if bar is None:
            return []  # no CBBTC bar this minute: nothing to decide on
        close = int(bar["c"])
        self.closes.append(close)
        if len(self.closes) == REFERENCE_BAR + 1:
            self.reference = close

        pos = state.positions.get(SYMBOL)
        if pos is not None and pos.qty > 0:
            return self.decide_holding(state, close)
        self.holding = False
        return self.decide_flat(state, close)

    def note_exit(self, state):
        """Score an exit against the equity recorded at its entry: a loss
        feeds the bench counter, a win clears it."""
        if state.equity < self.entry_eq:
            self.losses += 1
            if self.losses >= BENCH_AFTER:
                self.bench = BENCH_BARS
                self.losses = 0
        else:
            self.losses = 0

    def decide_flat(self, state, close):
        if self.bench > 0:
            self.bench -= 1
            return []  # serving the loss bench: no new entries
        if len(self.closes) <= CHANNEL_IN or self.reference is None:
            return []  # channel and reference not complete yet
        window = self.closes[-CHANNEL_IN - 1:-1]
        if close <= max(window):
            return []  # no breakout
        if close <= self.reference:
            return []  # the window itself is not trending up
        order = self.buy(state, state.equity * FIRST_TRANCHE)
        if order is None:
            return []
        self.holding = True
        self.peak = float(close)
        self.held = 0
        self.added = False
        self.sagged = False
        self.entry_eq = state.equity
        return [order]

    def decide_holding(self, state, close):
        self.held += 1
        if close > self.peak:
            self.peak = float(close)
        entry = self.entry_price(state)
        if entry is None:
            return []
        if close < entry * (1 - SAG):
            self.sagged = True
        # Exits first: the channel low, tightened once the trade is proven.
        n_out = CHANNEL_OUT_TIGHT if close >= entry * (1 + ARM_GAIN) else CHANNEL_OUT
        if len(self.closes) > n_out:
            low = min(self.closes[-n_out - 1:-1])
            if close < low:
                order = self.sell_all(state)
                if order:
                    self.note_exit(state)
                return [order] if order else []
        # Profit lock: bank a proven gain that starts falling from its peak.
        if close >= entry * (1 + LOCK_GAIN) and close <= self.peak * (1 - LOCK_TRAIL):
            order = self.sell_all(state)
            if order:
                self.note_exit(state)
            return [order] if order else []
        # Second tranche: only into a trade that is behaving.
        if not self.added:
            ripe = close >= entry * (1 + ADD_RISE)
            seasoned = self.held >= ADD_AFTER and not self.sagged
            if ripe or seasoned:
                order = self.buy(state, state.cash)
                if order is not None:
                    self.added = True
                    return [order]
                self.added = True  # nothing buyable (room/cash): stop asking
        return []


RIDER = Rider()


def on_batch(state, batch):
    return RIDER.decide(state, batch)


if __name__ == "__main__":
    makefun_bars.run(on_batch)
