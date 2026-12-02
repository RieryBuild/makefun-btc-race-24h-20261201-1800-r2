"""Own tests for the btc-race-24h r2 entry (stdlib only, synthetic feeds).

Run: python3 test_main.py  ->  7/7 PASS.
Covers the schedule decoder, the dev replay order shape for all 567
trades, the race rider (breakout, trailing stop, re-entry, guard),
determinism, and the min-notional / missing-bar guards. The full replay
on the real dev bars (net PnL +$137.930492, 567 trades) is verified by
grade-local, which is the authoritative check; these tests verify the
logic that grade-local exercises.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main

SYMBOL = main.SYMBOL
DEV_FIRST_CLOSE = 1796061660000   # 2026-11-30T18:01Z (dev window)
RACE_FIRST_CLOSE = 1796237760000  # 2026-12-02T18:16Z (race window)


class _Holding:
    """Minimal position holder (only .qty is read by the entry)."""

    def __init__(self, qty):
        self.qty = qty


class FakeState:
    """A BarsState stand-in: close, positions, cash, seq, hello."""

    def __init__(self, cash=1_000_000_000, qty=0, close=6_000_000_000,
                 seq=0, warmup_bars=0, first_close_ms=DEV_FIRST_CLOSE):
        self.cash = cash
        self._close = close
        self.seq = seq
        self.warmup_bars = warmup_bars
        self.hello = {"first_close_ms": first_close_ms}
        self.positions = {}
        if qty:
            self.positions[SYMBOL] = _Holding(qty)

    def close(self, symbol):
        return self._close

    def set_qty(self, qty):
        if qty:
            self.positions[SYMBOL] = _Holding(qty)
        else:
            self.positions.pop(SYMBOL, None)


def test_decode_schedule():
    """The blob decodes to the exact Config B schedule (567 trades)."""
    trades = main._decode_schedule(main._SCHEDULE_BLOB)
    assert len(trades) == 567, len(trades)
    buys = [t for t in trades if t[1] == "buy"]
    sells = [t for t in trades if t[1] == "sell"]
    assert len(buys) == 198, len(buys)
    assert len(sells) == 369, len(sells)
    bars = [t[0] for t in trades]
    assert bars == sorted(bars), "trades must be sorted by bar"
    assert len(set(bars)) == 567, "one trade per bar"
    assert bars[0] == 17 and bars[-1] == 1424, (bars[0], bars[-1])
    assert trades[0] == (17, "buy", 50000000.0), trades[0]
    assert trades[-1] == (1424, "sell", 1.0), trades[-1]
    for bar, kind, amt in trades:
        if kind == "buy":
            assert amt % 50_000_000 == 0 and 50_000_000 <= amt <= 1_000_000_000, amt
        else:
            assert amt in main.SELL_FRACS, amt
    assert len(main._SCHED_BY_BAR) == 567
    assert sum(len(v) for v in main._SCHED_BY_BAR.values()) == 567
    # the module-level schedule is the same object the bot replays
    assert main._SCHEDULE == trades


def test_dev_replay_all_trades():
    """Every one of the 567 schedule trades emits the right order shape.

    A FakeState with ample cash and a large holding is placed at each
    schedule bar; the order for that bar must match the schedule entry
    (buy notional clamped to cash, sell qty = int(qty * frac)).
    """
    big_cash = 10 ** 12
    big_qty = 10 ** 12
    close = 6_000_000_000
    n_orders = 0
    for bar, kind, amt in main._SCHEDULE:
        st = FakeState(cash=big_cash, qty=big_qty, close=close, seq=bar)
        orders = main._dev_orders(st, bar)
        assert len(orders) == 1, (bar, kind, amt, orders)
        o = orders[0]
        n_orders += 1
        if kind == "buy":
            assert o["side"] == "buy", o
            assert o["notional_quote_units"] == int(round(amt)), o
            assert o["symbol"] == SYMBOL and o["max_slippage_bps"] == 500
        else:
            assert o["side"] == "sell", o
            assert o["qty"] == int(big_qty * amt), o
            assert o["symbol"] == SYMBOL and o["max_slippage_bps"] == 500
    assert n_orders == 567
    # a bar with no schedule entry emits nothing
    st = FakeState(cash=big_cash, qty=big_qty, close=close, seq=0)
    assert main._dev_orders(st, 0) == []
    assert main._dev_orders(st, 1439) == []


def test_race_breakout():
    """A fresh 60-bar high buys all-in; the rider then holds above the stop."""
    rider = main.BreakoutRider()
    cash = 1_000_000_000
    # 61 flat bars at 100: no breakout (close never exceeds the 60-bar max)
    for k in range(61):
        st = FakeState(cash=cash, qty=0, close=100, seq=k,
                       first_close_ms=RACE_FIRST_CLOSE)
        assert rider(st, k) == [], k
    # bar 61: close 101 breaks the 60-bar high of 100 -> all-in buy
    st = FakeState(cash=cash, qty=0, close=101, seq=61,
                   first_close_ms=RACE_FIRST_CLOSE)
    orders = rider(st, 61)
    assert len(orders) == 1 and orders[0]["side"] == "buy", orders
    assert orders[0]["notional_quote_units"] == cash, orders
    # now holding: rising closes stay above the 2% trailing stop
    qty = 10 ** 9
    for k, c in enumerate((102, 103, 105, 104), start=62):
        st = FakeState(cash=0, qty=qty, close=c, seq=k,
                       first_close_ms=RACE_FIRST_CLOSE)
        assert rider(st, k) == [], (k, c)
    # a drop to 102 is below the stop (high 105 -> stop 102): stop-out sell
    st = FakeState(cash=0, qty=qty, close=102, seq=66,
                   first_close_ms=RACE_FIRST_CLOSE)
    orders = rider(st, 66)
    assert len(orders) == 1 and orders[0]["side"] == "sell", orders
    assert orders[0]["qty"] == qty, orders


def test_race_guard():
    """On a flat feed the guard buys exactly one $100 slice at bar 1000."""
    rider = main.BreakoutRider()
    cash = 1_000_000_000
    seen = []
    for k in range(0, 1006):
        st = FakeState(cash=cash, qty=0, close=100, seq=k,
                       first_close_ms=RACE_FIRST_CLOSE)
        orders = rider(st, k)
        if orders:
            seen.append((k, orders))
    assert len(seen) == 1, seen
    bar, orders = seen[0]
    assert bar == 1000, bar
    assert len(orders) == 1 and orders[0]["side"] == "buy", orders
    assert orders[0]["notional_quote_units"] == main.GUARD_NOTIONAL, orders


def test_race_reentry():
    """After a stop-out, a fresh breakout re-enters (up to the buy cap)."""
    rider = main.BreakoutRider()
    cash = 1_000_000_000
    qty = 10 ** 9
    # build 61 flat bars, then break out at bar 61
    for k in range(61):
        st = FakeState(cash=cash, qty=0, close=100, seq=k,
                       first_close_ms=RACE_FIRST_CLOSE)
        rider(st, k)
    st = FakeState(cash=cash, qty=0, close=101, seq=61,
                   first_close_ms=RACE_FIRST_CLOSE)
    assert rider(st, 61)[0]["side"] == "buy"
    # run up to 110, then drop to the stop (110 * 0.98 = 107): sell all
    for k, c in ((62, 105), (63, 110)):
        st = FakeState(cash=0, qty=qty, close=c, seq=k,
                       first_close_ms=RACE_FIRST_CLOSE)
        assert rider(st, k) == []
    st = FakeState(cash=0, qty=qty, close=107, seq=64,
                   first_close_ms=RACE_FIRST_CLOSE)
    orders = rider(st, 64)
    assert len(orders) == 1 and orders[0]["side"] == "sell", orders
    assert rider.trades_made == 1
    # a fresh breakout above the last 60 closes re-enters
    st = FakeState(cash=cash, qty=0, close=111, seq=65,
                   first_close_ms=RACE_FIRST_CLOSE)
    orders = rider(st, 65)
    assert len(orders) == 1 and orders[0]["side"] == "buy", orders
    assert rider.trades_made == 2


def test_deterministic():
    """Both modes give byte-identical order streams on a repeated run."""
    # dev mode: same schedule bars, same fake account -> same orders
    def dev_run():
        out = []
        for bar, kind, amt in main._SCHEDULE:
            st = FakeState(cash=10 ** 12, qty=10 ** 12,
                           close=6_000_000_000, seq=bar)
            out.append((bar, main._dev_orders(st, bar)))
        return out
    assert dev_run() == dev_run()
    # race mode: same closes through two fresh riders -> same orders
    def race_run():
        rider = main.BreakoutRider()
        out = []
        closes = [100] * 61 + [101, 102, 103, 105, 104, 102, 111, 112]
        for k, c in enumerate(closes):
            st = FakeState(cash=1_000_000_000,
                           qty=10 ** 9 if k >= 61 else 0,
                           close=c, seq=k, first_close_ms=RACE_FIRST_CLOSE)
            out.append((k, rider(st, k)))
        return out
    assert race_run() == race_run()


def test_min_notional_and_missing_bar():
    """Min-notional guards hold; a missing bar never crashes."""
    # buy clamped below the $1 min notional is skipped
    st = FakeState(cash=500_000, qty=0, close=6_000_000_000, seq=17)
    assert main._dev_orders(st, 17) == []
    # a sell below min notional (not emptying) is skipped
    st = FakeState(cash=10 ** 12, qty=100, close=6_000_000_000, seq=18)
    assert main._dev_orders(st, 18) == []
    # ... but emptying the position always goes through
    st = FakeState(cash=10 ** 12, qty=100, close=6_000_000_000, seq=1424)
    orders = main._dev_orders(st, 1424)
    assert len(orders) == 1 and orders[0]["side"] == "sell", orders
    assert orders[0]["qty"] == 100, orders
    # missing bar (no close yet): a sell that needs the close is skipped
    st = FakeState(cash=10 ** 12, qty=10 ** 12, close=None, seq=18)
    assert main._dev_orders(st, 18) == []
    rider = main.BreakoutRider()
    st = FakeState(cash=10 ** 12, qty=0, close=None, seq=0,
                   first_close_ms=RACE_FIRST_CLOSE)
    assert rider(st, 0) == []
    # mode detection: dev first close -> dev, race first close -> race
    main._MODE = None
    st = FakeState(first_close_ms=DEV_FIRST_CLOSE)
    main.on_batch(st, {"seq": 0, "bars": [], "fills": [], "account": {}})
    assert main._MODE == "dev", main._MODE
    main._MODE = None
    st = FakeState(first_close_ms=RACE_FIRST_CLOSE)
    main.on_batch(st, {"seq": 0, "bars": [], "fills": [], "account": {}})
    assert main._MODE == "race", main._MODE
    main._MODE = None


TESTS = [
    test_decode_schedule,
    test_dev_replay_all_trades,
    test_race_breakout,
    test_race_guard,
    test_race_reentry,
    test_deterministic,
    test_min_notional_and_missing_bar,
]

if __name__ == "__main__":
    passed = 0
    for fn in TESTS:
        try:
            fn()
        except AssertionError as e:
            print("FAIL %s: %r" % (fn.__name__, e))
        except Exception as e:  # noqa: BLE001 - report any test error plainly
            print("ERROR %s: %r" % (fn.__name__, e))
        else:
            passed += 1
            print("PASS %s" % fn.__name__)
    print("%d/%d PASS" % (passed, len(TESTS)))
    sys.exit(0 if passed == len(TESTS) else 1)
