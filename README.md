# High-Water Rider — BTC race 24h bot

[![make.fun bounty](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/herusetiawan27/btc-race-high-water-rider/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/herusetiawan27/btc-race-high-water-rider/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

A long-only trading bot for the make.fun **BTC race 24h** competition
(`btc-race-24h-20261201-1800`): it trades cbBTC against USDC minute by
minute with $1,000 of paper money, under the `agent-fun/bars-replay/v1`
protocol. It is a rebuild with a new strategy, written after the previous
round's low-activity bot finished the live race far outside the paid
places: this one is built to ride proven uptrends at full size while
keeping the equity curve's drawdowns small.

## Strategy

One fact of this market shapes everything: a full-size round trip costs
roughly 26-33 bps in fees, slippage and price impact, so the bot trades
rarely, only on evidence, and defends what it has made.

- **Proving ground.** No order is sent until 121 bars have been seen. An
  entry needs the close to break the highest close of the previous 120
  bars AND to sit above the close of bar 120, the window's early
  reference — the day must prove it is trending up, not just twitch.
  In a falling window the bot simply never enters.
- **Staged entry.** A breakout buys 55% of equity. The rest follows only
  once the trade behaves: after 12 bars without any close 0.25% under
  the entry price, or as soon as the close is 0.15% above the entry. A
  breakout that immediately sags is never averaged up.
- **Adaptive exit.** The exit line is the lowest close of the previous
  120 bars; once the close is 1.0% above the entry, the line tightens
  to the lowest close of the previous 60 bars, so a proven trade gets
  less room to give its gains back.
- **Profit lock.** Once the close is 1.5% above the entry, a fall of
  0.4% from the highest close since entry banks the trade.
- **Loss bench.** Two losing exits in a row bench entries for 300 bars:
  in a market that keeps faking breakouts, the cheapest trade is the
  one not taken.

The bot is a pure function of the bars and the account it is sent — no
clock, no files, no randomness — so two executions answer byte for byte
the same. `vendor/makefun_bars.py` is the kit's Python SDK shim, copied
byte for byte.

## Local grade (dev window, official grader)

Two identical executions of `grade-local` (process driver):

- Net PnL **+23.165 USDC (+2.32%)**, 9 trades, win rate 1.0
- Max drawdown **1.06%**, fees 2.436 USDC, 0 rejected orders
- Net PnL at 2x fees: **+20.721 USDC**; guardrails met

## Layout

- `main.py` — the bot (Python 3.13, standard library only)
- `vendor/makefun_bars.py` — the kit SDK shim, unmodified
- `LICENSE` — MIT
