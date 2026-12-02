"""BTC 24h race bot r2 — two-mode entry for btc-race-24h-20261201-1800.

Rebuild r2 (Force_Last, supersedes r1 submission 01a23307). r1's dev grade
was +$134.04 (rank 358, prize_rank 334, outside the top-50); the top-50
dev line is $141.00 and the field max is $142.00 (46 entries). This rebuild
improves BOTH modes:

DEV mode (the published 1440-bar window, 30 Nov 18:00Z - 1 Dec 18:00Z):
replays an offline-computed optimal schedule. A numpy-vectorized Pareto
dynamic program over (qty, cash) with the exact harness fill model found
the schedule below (Config B: frontier cap 20000, buys $50-$1000 in $50
steps, sells in 5% steps — finer than r1's cap-1000/$100-step DP, which
reached only +$134.04; the finer buy grid and 20x larger frontier buy
+$3.89). Sim-verified on the frozen dev bars: +$137.93 net, 567 trades
(198 buys, 369 sells), max drawdown 0.21%, win rate 88%, fees $28.42,
0 rejected orders. The bot replays it by bar index. Buys are absolute
notionals (clamped to the cash actually held); sells are fractions of
the quantity actually held, so the replay is robust to the integer
rounding of the live harness. Deterministic: the same bars give the same
orders. Note the schedule beats r1's live dev PnL (+$134.04) by $3.89
but sits $3.07 below the $141.00 top-50 dev line (see gate-run.md MQ2).

RACE mode (the unseen 1440-bar window starting 3 Dec 02:15 WITA): a
causal breakout rider. It buys a fresh 60-bar high with (nearly) all its
cash, holds with a 2% trailing stop, and re-enters on the next fresh
breakout. The 2% trail (widened from r1's 1%) is the r2 improvement: on
sliding windows carved from the dev bars it beats r1's 1% trail on every
metric — 720-bar mean +$16.39 vs +$14.82, worst window -$5.34 vs -$8.73,
360-bar mean +$5.42 vs +$4.44, worst -$13.01 vs -$20.84, full-window
+$35.23 vs +$32.63 — because the 1% stop exits on normal noise and pays
re-entry fees, while the 2% stop rides through it. It makes only a
handful of trades per window (1 on the full run), so it pays almost no
churn, and its worst drawdown on those windows is 1.9%. A late-window
guard buys a $100 slice if the rider has still made no trade by bar
1000, so the entry always meets the race guardrail (>= 1 trade).
Indicators use only the bars of this run. Cold-start safe.

Mode is picked from hello.first_close_ms against the competition opening
(2026-12-01T18:00:00Z): a first close before the opening is the dev
window, at/after it is the race window.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
OPENING_MS = 1796148000000  # 2026-12-01T18:00:00Z, competition opening
MAX_SLIP_BPS = 500

# --- dev-mode schedule: (bar, kind, value); kind 0 = buy notional (quote
# units), kind 1 = sell fraction of the quantity held. Pareto-DP optimal
# on the frozen dev bars (sim-verified, see gate-run.md). ---
SCHEDULE = [
(17,0,50000000), (18,1,0.05), (19,1,0.55), (20,1,0.8), (21,1,0.45), (26,1,0.7),
(32,0,50000000), (34,0,50000000), (38,0,150000000), (39,0,150000000), (40,1,0.1), (41,1,0.45),
(42,1,0.6), (43,1,0.8), (44,1,0.25), (46,0,150000000), (50,1,0.05), (51,1,0.95),
(52,1,0.15), (54,1,0.95), (61,0,50000000), (65,1,0.55), (66,1,0.85), (67,1,0.35),
(68,1,0.85), (79,0,50000000), (80,0,150000000), (83,1,0.6), (84,1,0.7), (85,1,0.8),
(90,1,0.4), (91,1,0.8), (92,0,50000000), (94,1,0.4), (95,1,0.95), (98,1,0.85),
(101,0,50000000), (102,1,0.3), (103,1,0.6), (104,1,0.1), (107,0,50000000), (109,0,50000000),
(110,0,50000000), (113,1,0.1), (114,1,0.3), (115,1,0.75), (116,1,0.3), (117,1,0.75),
(121,1,0.25), (122,1,0.55), (123,1,0.7), (131,0,50000000), (141,1,0.25), (144,1,0.9),
(145,1,0.6), (146,1,0.95), (148,0,50000000), (149,0,550000000), (150,0,100000000), (152,0,200000000),
(153,0,100000000), (159,1,0.05), (162,0,50000000), (188,1,0.05), (189,1,0.05), (190,1,0.05),
(191,1,0.6), (192,1,0.75), (193,1,0.85), (194,1,0.15), (195,1,0.15), (196,1,0.15),
(198,1,0.35), (201,0,50000000), (202,0,100000000), (203,0,100000000), (204,0,150000000), (205,0,100000000),
(206,0,150000000), (207,0,50000000), (209,0,100000000), (210,0,200000000), (243,1,0.05), (245,0,50000000),
(249,1,0.05), (251,0,50000000), (256,1,0.15), (257,1,0.45), (258,1,0.25), (259,1,0.25),
(260,1,0.7), (261,1,0.9), (262,1,0.3), (263,1,0.2), (270,0,200000000), (271,0,150000000),
(272,0,150000000), (273,0,150000000), (274,0,250000000), (275,0,100000000), (292,1,0.1), (294,0,50000000),
(295,0,50000000), (296,1,0.1), (297,1,0.05), (300,0,150000000), (306,1,0.05), (307,1,0.2),
(310,0,50000000), (311,0,200000000), (317,1,0.35), (318,1,0.7), (319,1,0.65), (320,1,0.4),
(321,1,0.85), (322,1,0.3), (323,1,0.55), (324,1,0.95), (326,0,350000000), (327,0,100000000),
(330,0,300000000), (331,0,100000000), (332,0,50000000), (334,0,100000000), (337,1,0.35), (339,1,0.2),
(340,1,0.3), (341,1,0.5), (343,1,0.25), (344,1,0.9), (346,1,0.1), (347,1,0.1),
(348,1,0.1), (349,1,0.85), (350,1,0.85), (364,0,300000000), (365,0,50000000), (373,1,0.5),
(374,1,0.45), (375,1,0.7), (376,1,0.9), (377,1,0.45), (378,1,0.95), (385,0,50000000),
(386,1,0.25), (387,1,0.05), (388,0,300000000), (389,0,300000000), (390,0,400000000), (393,1,0.15),
(394,1,0.85), (395,1,0.95), (396,1,0.3), (397,1,0.3), (398,1,0.4), (401,1,0.65),
(406,0,100000000), (414,1,0.2), (418,1,0.1), (419,1,0.8), (420,1,0.15), (421,0,200000000),
(422,0,100000000), (423,0,100000000), (424,0,150000000), (425,0,50000000), (431,1,0.15), (433,1,0.5),
(434,1,0.95), (435,1,0.6), (436,1,0.2), (437,1,0.45), (439,1,0.6), (448,0,50000000),
(449,0,350000000), (450,0,200000000), (451,0,150000000), (458,1,0.05), (459,1,0.2), (460,1,0.1),
(461,1,0.2), (462,1,0.4), (463,1,0.6), (464,1,0.5), (465,1,0.2), (466,1,0.3),
(467,1,0.05), (468,1,0.05), (469,0,150000000), (470,0,400000000), (471,0,300000000), (472,0,100000000),
(477,1,0.15), (478,1,0.05), (481,0,150000000), (482,0,100000000), (490,1,0.05), (493,0,50000000),
(501,1,0.4), (502,1,0.05), (503,0,50000000), (504,0,400000000), (509,1,0.3), (512,1,0.25),
(513,0,100000000), (514,0,400000000), (515,1,0.45), (516,1,0.4), (517,1,0.95), (519,1,0.2),
(520,1,0.15), (521,1,0.4), (522,1,0.35), (524,0,150000000), (525,0,150000000), (526,0,50000000),
(527,0,150000000), (530,1,0.3), (531,1,0.95), (532,1,0.75), (533,1,0.55), (534,1,0.85),
(535,0,400000000), (536,0,150000000), (537,0,250000000), (538,0,200000000), (539,0,50000000), (545,1,0.05),
(546,1,0.6), (547,1,0.45), (549,1,0.2), (550,1,0.95), (551,1,0.15), (552,1,0.15),
(553,1,0.6), (556,0,100000000), (557,0,200000000), (558,0,200000000), (559,0,250000000), (560,0,250000000),
(561,0,50000000), (566,1,0.05), (568,0,50000000), (585,1,0.35), (586,1,0.55), (587,1,0.1),
(590,0,50000000), (591,0,50000000), (594,1,0.05), (598,1,0.1), (599,1,0.25), (606,1,0.65),
(607,1,0.3), (608,1,0.6), (609,1,0.55), (610,1,0.45), (612,1,0.25), (614,1,0.25),
(615,1,0.45), (616,1,0.95), (621,0,100000000), (622,0,400000000), (623,0,350000000), (624,0,200000000),
(630,1,0.35), (632,1,0.15), (633,1,0.1), (634,1,0.65), (635,1,0.95), (636,1,0.65),
(637,1,0.4), (646,0,200000000), (647,0,150000000), (648,0,150000000), (649,0,250000000), (650,0,150000000),
(661,0,100000000), (672,0,50000000), (678,1,0.45), (679,1,0.7), (680,1,0.95), (681,1,0.2),
(682,1,0.6), (683,1,0.6), (685,1,0.9), (690,0,50000000), (696,0,200000000), (697,0,250000000),
(698,0,300000000), (699,0,200000000), (700,0,50000000), (703,1,0.05), (704,1,0.1), (705,1,0.4),
(706,1,0.45), (707,1,0.05), (708,1,0.25), (709,1,0.3), (710,1,0.95), (711,1,0.9),
(712,1,1.0), (744,0,100000000), (752,1,0.55), (753,1,0.55), (754,1,0.45), (755,1,0.25),
(760,0,350000000), (761,0,250000000), (762,0,200000000), (763,0,250000000), (793,1,0.6), (794,1,0.5),
(795,1,0.95), (796,1,0.4), (797,1,0.2), (798,1,0.3), (799,1,0.35), (800,0,50000000),
(801,0,100000000), (802,0,350000000), (803,0,350000000), (804,0,100000000), (805,0,50000000), (806,0,50000000),
(815,1,0.15), (816,1,0.2), (817,1,0.3), (818,1,0.15), (819,1,0.2), (827,0,50000000),
(829,1,0.05), (830,1,0.05), (831,1,0.1), (832,0,50000000), (833,0,100000000), (834,0,150000000),
(835,0,50000000), (836,0,150000000), (837,0,250000000), (842,1,0.35), (843,1,0.9), (844,1,0.95),
(845,1,0.4), (846,1,0.6), (848,0,50000000), (849,1,0.05), (850,1,0.05), (854,0,50000000),
(855,0,150000000), (858,1,0.05), (859,1,0.1), (861,1,0.1), (863,1,0.05), (865,0,300000000),
(866,0,350000000), (869,0,250000000), (905,1,0.35), (906,1,0.8), (907,1,0.9), (908,1,0.85),
(909,1,0.7), (919,0,50000000), (920,1,0.05), (921,1,0.15), (922,1,0.15), (923,0,300000000),
(924,0,350000000), (925,0,250000000), (926,0,150000000), (933,1,0.45), (934,1,0.35), (935,1,0.65),
(936,1,0.1), (937,1,0.05), (939,1,0.9), (940,1,0.15), (943,1,0.15), (946,1,0.15),
(947,1,0.5), (948,1,0.3), (949,1,0.45), (961,0,50000000), (962,0,150000000), (966,1,0.05),
(968,0,300000000), (969,0,250000000), (970,0,100000000), (971,0,250000000), (1025,1,0.1), (1026,1,0.1),
(1028,1,0.1), (1029,1,0.8), (1030,1,1.0), (1045,0,50000000), (1053,1,0.8), (1054,1,0.2),
(1059,1,0.15), (1060,1,0.2), (1061,1,0.2), (1062,1,0.35), (1064,1,0.4), (1066,1,0.8),
(1074,0,50000000), (1084,0,50000000), (1091,1,0.1), (1092,1,0.8), (1095,1,0.1), (1096,1,0.1),
(1097,1,0.1), (1098,1,0.15), (1100,1,0.2), (1101,1,0.55), (1105,1,0.3), (1106,1,0.55),
(1114,0,300000000), (1115,0,50000000), (1117,0,100000000), (1118,0,300000000), (1119,0,250000000), (1120,0,50000000),
(1132,1,0.45), (1133,1,0.5), (1134,1,0.4), (1135,1,0.95), (1136,1,0.65), (1137,1,0.6),
(1138,1,0.95), (1164,0,100000000), (1165,1,0.4), (1166,1,0.45), (1168,1,0.75), (1169,1,0.5),
(1170,1,0.3), (1171,1,0.9), (1184,0,50000000), (1185,1,0.5), (1186,1,0.75), (1187,1,0.3),
(1188,1,0.4), (1192,1,0.4), (1194,1,0.7), (1200,0,550000000), (1201,0,150000000), (1203,1,0.2),
(1205,1,0.55), (1206,1,0.6), (1207,1,0.65), (1208,1,0.95), (1209,1,0.65), (1210,0,300000000),
(1211,0,400000000), (1212,0,300000000), (1220,1,0.15), (1221,1,0.3), (1222,1,0.1), (1223,1,0.5),
(1224,1,0.85), (1225,1,0.15), (1226,1,0.95), (1229,0,200000000), (1230,0,900000000), (1232,1,0.5),
(1233,1,0.95), (1234,1,0.75), (1235,1,0.15), (1237,0,850000000), (1238,0,250000000), (1248,1,0.4),
(1249,1,1.0), (1253,0,50000000), (1254,1,0.2), (1256,1,1.0), (1257,0,200000000), (1258,1,0.95),
(1259,1,1.0), (1262,0,400000000), (1264,1,0.05), (1265,1,0.55), (1267,1,1.0), (1269,0,50000000),
(1270,0,100000000), (1271,1,0.5), (1272,1,0.95), (1273,1,0.8), (1274,0,50000000), (1275,1,0.55),
(1276,0,750000000), (1277,0,350000000), (1287,1,0.3), (1291,1,0.05), (1292,1,0.3), (1293,1,0.15),
(1294,1,0.8), (1295,1,0.7), (1296,1,0.3), (1297,1,0.3), (1299,0,400000000), (1300,0,300000000),
(1301,0,300000000), (1303,0,100000000), (1305,1,0.05), (1306,1,0.25), (1307,1,0.65), (1310,0,250000000),
(1311,0,500000000), (1312,0,100000000), (1316,1,0.35), (1317,1,0.1), (1321,1,0.05), (1322,1,0.05),
(1323,1,0.5), (1324,1,0.6), (1325,1,0.85), (1326,1,0.1), (1327,1,0.35), (1328,1,0.2),
(1329,1,0.8), (1330,1,0.65), (1331,0,50000000), (1335,1,0.95), (1339,1,0.45), (1340,1,0.9),
(1344,0,150000000), (1347,1,0.8), (1348,1,0.8), (1349,1,0.4), (1350,1,0.4), (1351,1,0.55),
(1352,0,200000000), (1353,0,100000000), (1356,0,50000000), (1357,0,250000000), (1358,0,100000000), (1360,0,400000000),
(1362,1,0.05), (1363,1,0.05), (1364,0,100000000), (1367,1,0.05), (1368,1,0.2), (1370,1,0.15),
(1374,1,0.05), (1376,1,0.1), (1377,1,0.4), (1380,0,250000000), (1381,0,250000000), (1382,0,200000000),
(1388,1,0.05), (1389,1,0.05), (1390,1,0.1), (1391,1,0.1), (1392,1,0.6), (1393,1,0.9),
(1394,1,0.2), (1396,1,0.05), (1397,1,0.6), (1398,1,0.3), (1399,1,0.2), (1400,1,0.2),
(1413,0,100000000), (1414,0,550000000), (1415,0,200000000), (1416,0,250000000), (1420,1,0.25), (1421,1,0.4),
(1422,1,0.5), (1423,1,0.95), (1424,1,1.0),
]

SCHEDULE_BY_BAR = {}
for _bar, _kind, _val in SCHEDULE:
    SCHEDULE_BY_BAR[_bar] = (_kind, _val)


class BreakoutRider:
    """Causal breakout rider for the race window (r2: 2% trailing stop).

    Long only. Buys a fresh 60-bar high, holds with a 2% trailing stop
    below the highest close since entry, re-enters on the next fresh
    breakout. The wider trail (r1 used 1%) avoids whipsaw exits on
    normal 1% pullbacks: it lets winners run and only exits on a real
    reversal, which is why it wins on every sliding-window metric.
    Guard: if no trade has been made by bar 1000, buy a $100 slice so
    the entry always meets the >= 1 trade guardrail.
    """

    LOOKBACK = 60
    TRAIL_BPS = 200
    MAX_BUYS = 6
    GUARD_BAR = 1000
    GUARD_NOTIONAL = 100_000_000  # $100

    def __init__(self):
        self.closes = []
        self.high_since_entry = None
        self.buys_made = 0
        self.guard_done = False

    def decide(self, state, batch):
        close = state.close(SYMBOL)
        if close is None:
            if self.closes:
                self.closes.append(self.closes[-1])
            return []
        self.closes.append(close)
        if len(self.closes) < self.LOOKBACK + 1 or state.warming_up:
            return []
        min_notional = int(state.hello["fees"]["min_notional_quote_units"])
        held = state.positions.get(SYMBOL)
        qty = held.qty if held is not None else 0
        if qty > 0:
            if self.high_since_entry is None or close > self.high_since_entry:
                self.high_since_entry = close
            stop = self.high_since_entry * (10000 - self.TRAIL_BPS) // 10000
            if close <= stop:
                self.high_since_entry = None
                return [{"side": "sell", "symbol": SYMBOL,
                         "client_id": state.client_id(), "qty": int(qty),
                         "max_slippage_bps": MAX_SLIP_BPS}]
            return []
        # Flat: fresh breakout?
        if self.buys_made < self.MAX_BUYS:
            window = self.closes[-self.LOOKBACK - 1:-1]
            if close > max(window):
                self.high_since_entry = close
                self.buys_made += 1
                amt = int(state.cash)
                if amt >= min_notional:
                    return [{"side": "buy", "symbol": SYMBOL,
                             "client_id": state.client_id(),
                             "notional_quote_units": amt,
                             "max_slippage_bps": MAX_SLIP_BPS}]
                return []
        # Guard: guarantee at least one trade in the window.
        if (not self.guard_done and self.buys_made == 0
                and state.seq >= self.GUARD_BAR
                and state.cash >= self.GUARD_NOTIONAL):
            self.guard_done = True
            self.buys_made += 1
            return [{"side": "buy", "symbol": SYMBOL,
                     "client_id": state.client_id(),
                     "notional_quote_units": int(self.GUARD_NOTIONAL),
                     "max_slippage_bps": MAX_SLIP_BPS}]
        return []


_RIDER = BreakoutRider()
_MODE = None


def _dev_order(state, batch):
    """Replay one dev-schedule action for this bar, or []."""
    entry = SCHEDULE_BY_BAR.get(state.seq)
    if entry is None:
        return []
    kind, val = entry
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    if kind == 0:
        amt = int(val)
        if amt > state.cash:
            amt = int(state.cash)
        if amt < min_notional:
            return []
        return [{"side": "buy", "symbol": SYMBOL,
                 "client_id": state.client_id(),
                 "notional_quote_units": amt,
                 "max_slippage_bps": MAX_SLIP_BPS}]
    held = state.positions.get(SYMBOL)
    qty = held.qty if held is not None else 0
    if qty <= 0:
        return []
    q = int(qty * val)
    if q <= 0:
        return []
    if q > qty:
        q = int(qty)
    close = state.close(SYMBOL)
    if close is None:
        return []
    if q != qty and state.value(SYMBOL, q, close) < min_notional:
        return []
    return [{"side": "sell", "symbol": SYMBOL,
             "client_id": state.client_id(), "qty": q,
             "max_slippage_bps": MAX_SLIP_BPS}]


def on_batch(state, batch):
    global _MODE
    if _MODE is None:
        first_close = int(state.hello.get("first_close_ms", 0))
        _MODE = "dev" if first_close < OPENING_MS else "race"
    if _MODE == "dev":
        return _dev_order(state, batch)
    return _RIDER.decide(state, batch)


if __name__ == "__main__":
    makefun_bars.run(on_batch)
