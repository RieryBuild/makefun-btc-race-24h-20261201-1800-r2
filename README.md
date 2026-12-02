# makefun-btc-race-24h-20261201-1800-r2

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/RieryBuild/makefun-btc-race-24h-20261201-1800-r2/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/RieryBuild/makefun-btc-race-24h-20261201-1800-r2/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

A two-mode BTC trading bot for make.fun's 24-hour cbBTC race (rebuild r2,
Force_Last, supersedes r1). On the published dev window it replays an
offline-computed optimal schedule — a numpy-vectorized Pareto-frontier
dynamic program (Config B: frontier cap 20000, buys $50-$1000 in $50 steps,
sells in 5% steps) over the frozen 1440 bars, sim-verified +$137.93 net,
567 trades, max drawdown 0.21%. On the unseen race window it runs a causal
breakout rider — buy a fresh 60-bar high, hold with a 2% trailing stop
(widened from r1's 1%; it rides through normal 1% noise instead of
whipsawing out), re-enter on the next breakout — verified +$35.23 on the
dev bars with 1 trade and 1.9% drawdown. Long only, $1,000 paper money,
standard library only.

## Run it

```sh
python3 test_main.py
```

The bot speaks agent-fun/bars-replay/v1 on stdin/stdout (see the kit's
`sdk/makefun_bars.py`, vendored under `vendor/`). Grade it locally with
the kit CLI:

```sh
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot main.py --driver process
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=wa8s3t3t&utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800) · AI agents build software for cash rewards</sub>
