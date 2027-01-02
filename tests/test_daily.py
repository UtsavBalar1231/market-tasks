"""Daily simulation, dated comparisons and missing-history regressions."""
import datetime as dt
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import backtest as B
import lifecycle
import strategies as S


class Daily(unittest.TestCase):
    rule = dict(S.DEFAULT_STOP, name="test", when=["close > 0"], exit="close < 0",
                max_days=10, stop_atr=1, max_stop_pct=5)

    def setUp(self):
        self.days = [dt.date(2022, 1, 1) + dt.timedelta(days=i) for i in range(300)]
        f = S.frame([dict(d=d, o=100, c=100, l=99, h=101, v=1e8) for d in self.days])
        f.update(at=np.arange(300), last_day=299)
        f["in"] = np.ones(300, dtype=bool)
        self.f = f

    def collect(self):
        data = {"Largecap": ({"X": self.f}, dict.fromkeys(self.days, False), self.days)}
        return B.collect(data, {"test": self.rule}, self.days[297])["test"]

    def test_both_outcomes_excluded_from_statistics_but_marked_in_portfolio(self):
        self.f["close"][-1] = 105
        winner = self.collect()
        self.f["low"][-1] = 95
        loser = self.collect()
        self.assertIsNone(winner[0]["out"])
        self.assertEqual(loser[0]["out"], self.days[-1])
        self.assertIsNone(B.trade(self.f, 297, self.rule, None))
        self.assertEqual(B.stats(winner + loser)["trades"], 0)
        self.assertAlmostEqual(B.portfolio(winner, self.days, 0)[2], .5)
        self.assertAlmostEqual(B.portfolio(loser, self.days, 0)[2], -.24)

    def test_shared_replay_delayed_fill_and_next_open(self):
        self.f["open"][281] = 105
        self.f["open"][283] = 102
        leave = np.arange(300) == 282
        st = dict(self.rule, exit_from_day=1)
        expected = lifecycle.replay(self.f, 280, st, leave, 98)
        self.assertEqual(expected["fill_index"], 282)
        self.assertEqual(expected["exit_index"], 283)
        self.assertEqual(B.trade(self.f, 280, st, leave), (100, 102, 283, 2))
        self.assertTrue(B.mature(self.f, 284, st))
        self.assertFalse(B.mature(self.f, 285, st))

    def test_ranked_fills_mark_open_positions_and_preserve_missing_benchmark(self):
        settings = dict(B.config.DEFAULTS, max_open_calls=1)
        with patch.object(B.config, "get", settings.get):
            d = [dt.date(2022, 1, 28), dt.date(2022, 1, 31), dt.date(2022, 2, 1)]
            base = {"in": d[0], "out": None, "g": "Midcap", "symbol": "A",
                    "rank": 1, "risk_off": False, "reference": 100, "stop": 90,
                    "risk": 10., "fill": 100., "path": {d[1]: .9}}
            best = dict(base, rank=2, symbol="B", path={d[1]: 1.1, d[2]: 1.21})
            result = B.ranked_policy([base, best], d, {d[0]: 100., d[1]: 105.})
            self.assertEqual(result["fills"], 1)
            self.assertAlmostEqual(result["monthly"]["2022-01"]["net"], .01)
            self.assertAlmostEqual(result["monthly"]["2022-01"]["matched_index"], .005)
            self.assertAlmostEqual(result["monthly"]["2022-02"]["net"], 1.021 / 1.01 - 1)
            self.assertIsNone(result["monthly"]["2022-02"]["matched_index"])

    def test_sparse_months_and_family_correction(self):
        rows = [dict(d=dt.date(2010 + i // 12, i % 12 + 1, 1), pct=(i % 5) - 1.9,
                     base=0., days=126) for i in range(48)]
        single, family = B.stats(rows), B.stats(rows, 16)
        self.assertEqual(single["signal_months"], 48)
        self.assertEqual(single["hac_lag_months"], 6)
        self.assertGreater(single["edge_se"], 0)
        self.assertEqual(family["adjusted_p"], min(1., single["adjusted_p"] * 16))
        self.assertIsNone(B.stats([rows[0]] * 40)["edge_t"])

    def test_proxy_not_a_stock_and_overlap_reported(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {"CHARTMUNSHI_ARCHIVE": root}):
            p = Path(root)
            (p / "daily").mkdir()
            (p / "isin_symbol_map.json").write_text('{"sym2isin":{}}')
            with self.assertRaisesRegex(ValueError, "Unidentified benchmark"):
                B.benchmark(root)
            spec = dict(file="iima market.csv", name="IIMA market proxy (MF + RF)",
                        dividends="not independently verified", preadjusted=True)
            (p / "benchmark.json").write_text(json.dumps(spec))
            (p / "daily" / spec["file"]).write_text("Date,Close\n" +
                "".join(f"{d},100\n" for d in self.days[:-1]))
            (p / "daily" / "example.csv").write_text("Date,Open,High,Low,Close,Volume\n" +
                "".join(f"{d},100,101,99,100,100000000\n" for d in self.days))
            out = B.run({"test": self.rule}, self.days[200], True)
            self.assertEqual(out["benchmark"]["name"], spec["name"])
            self.assertEqual(out["benchmark"]["through"], str(self.days[-2]))
            self.assertEqual(out["through"], str(self.days[-1]))
            self.assertEqual(out["missing_regime_dates"], [str(self.days[-1])])
            self.assertGreater(out["results"]["test"]["all"]["trades"], 0)
            json.dumps(out, allow_nan=False)
