"""Regression tests for the long history protocol, with no external data."""
import datetime as dt
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research"))
import build
try:
    import torch
except ImportError:
    torch = None


class Panel(unittest.TestCase):
    def test_unexplained_crash_is_not_adjusted_away(self):
        days = [dt.date(2010, 1, 1) + dt.timedelta(days=i) for i in range(40)]
        prices = np.array([[100.] * 4] * 20 + [[56.] * 4] * 20)
        log = []
        factors = build.adjust("SYM", days, prices, [], log)
        np.testing.assert_array_equal(factors, np.ones(40))
        self.assertIn("unexplained", log[0][-1])

    def test_panel_sorted_and_missing_quantity_is_not_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = [root / "2004-01-01.csv", root / "2004-01-02.csv"]
            delivery = root / "delivery" / "2004"
            delivery.mkdir(parents=True)
            (delivery / files[0].name).write_text("20,1,A,EQ,100,,0\n20,2,B,EQ,100,0,0\n")
            stocks = {chr(65+i): [i+1] * 4 + [500, 100] for i in reversed(range(20))}
            later = dict(stocks)
            del later["A"]
            later["Z"] = [26] * 4 + [500, 100]
            with patch.object(build, "prices", side_effect=[stocks, later]):
                days, names, panel = build.panel(tmp, files, {})
            self.assertEqual(len(days), 2)
            self.assertEqual(names.tolist(), sorted(set(stocks) | set(later)))
            self.assertTrue(np.isnan(panel[6, 0, 0]))
            self.assertEqual(panel[6, 0, 1], 0)
            self.assertTrue(np.isnan(panel[3, 1, 0]))
            self.assertEqual(panel[3, 1, -1], 26)
            factors = root / "factors"
            factors.mkdir()
            (factors / "iima_daily.csv").write_text("Date,MF,RF\n2004-01-01,NA,NA\n2004-01-02,1,0.1\n")
            build.to_csv(tmp, days, names, panel)
            meta = json.loads((root / "archive" / "benchmark.json").read_text())
            self.assertEqual(meta["start"], "2004-01-02")
            self.assertTrue(meta["preadjusted"])
            self.assertIn("1011.00", (root / "archive" / "daily" / meta["file"]).read_text())
            self.assertFalse((root / "archive" / "daily" / "nifty 500.csv").exists())


@unittest.skipUnless(torch, "needs PyTorch")
class Comparison(unittest.TestCase):
    def test_both_delivery_windows(self):
        from signals import Data, delivery_up
        d = object.__new__(Data)
        d.volume = torch.full((252, 3), 100.)
        d.delivered = torch.full_like(d.volume, 50.)
        d.delivered[:46] = torch.nan
        d.delivered[-4:] = torch.nan
        d.delivered[-5, 1] = torch.nan
        d.delivered[46, 2] = torch.nan
        result = delivery_up(d)[-1]
        self.assertEqual(result[0].item(), 1)
        self.assertTrue(torch.isnan(result[1:]).all())

    def test_cash_and_market_have_independent_coverage(self):
        import gpu_test as g
        with tempfile.TemporaryDirectory() as tmp:
            factors = Path(tmp) / "factors"
            factors.mkdir()
            (factors / "iima_monthly.csv").write_text(
                "Date,MF,RF,WML\n2004-01,NA,0.1,2\n2004-03,1,0.1,NA\n")
            labels = np.array(["2004-01", "2004-02", "2004-03"])
            cash, bench, wml = g.factors(tmp, labels)
            np.testing.assert_allclose(cash, [.001, np.nan, .001])
            np.testing.assert_allclose(bench, [np.nan, np.nan, .011])
            np.testing.assert_allclose(wml, [.02, np.nan, np.nan])
            x = np.arange(25, dtype=float)
            y = -x.copy()
            y[0] = np.nan
            self.assertIn("24 months, 1 to 24, correlation -1.000", g.comparison(x.astype(int), x, y))

    def test_volatility_uses_only_completed_months(self):
        import gpu_test as g
        x = torch.arange(15, dtype=torch.float64)
        expected = torch.ones_like(x)
        for n in range(7, len(x)):
            expected[n] = .05 / x[n - 6:n].std()
        torch.testing.assert_close(g.volatility_weight(x), expected)

    def test_chunked_rolling_sum_across_boundary(self):
        from signals import Data
        d = object.__new__(Data)
        x = torch.arange(7 * 513, dtype=torch.float32).reshape(7, 513)
        x[3, 512] = torch.nan
        result = d.sum(x, 3)
        self.assertTrue(torch.isnan(result[:2]).all())
        torch.testing.assert_close(result[2:], x.unfold(0, 3, 1).nansum(2))

    def test_equal_scores_use_panel_order(self):
        from signals import rank
        tied = torch.ones(2, 800)
        expected = torch.arange(800).expand(2, 800) / 799
        torch.testing.assert_close(rank(tied), expected)
        if torch.cuda.is_available():
            torch.testing.assert_close(rank(tied.cuda()).cpu(), expected)

    def test_promotion_block_survives_statistical_pass(self):
        import gpu_test as g
        with tempfile.TemporaryDirectory() as tmp:
            days = np.arange("1995-12", "2027-01", dtype="datetime64[M]")
            prices = np.ones((len(days), 100), dtype=np.float32)
            np.savez(Path(tmp) / "panel.npz", days=days, **{
                key: prices for key in ("open", "close", "high", "low", "volume", "delivered", "value")})
            with patch.multiple(g, KEEP=(20,), HOLD=(1,), OVER=("none",),
                                GROUPS={"top 500": (0, 500)},
                                SIGNALS={"mom_12_1": g.SIGNALS["mom_12_1"]},
                                t_stat=lambda x: (torch.tensor([.01]), torch.tensor([3.])),
                                luck=lambda x, draws: torch.tensor([.01])):
                result, = g.main(tmp, "cpu", 10, .3)
            self.assertTrue(result["statistical_pass"])
            self.assertFalse(result["passed"])
            self.assertFalse(result["promotion_eligible"])
            self.assertIn("Promotion disabled", (Path(tmp) / "results.md").read_text())

    def test_terminal_zero_marks_losses_but_cannot_fill_a_new_trade(self):
        import gpu_test as g
        from signals import Data
        values = torch.full((350, 2), 100.)
        values[270, 0] = 30
        values[271:, 0] = torch.nan
        d = Data({k: values.clone() for k in ("open", "close", "high", "low", "volume", "delivered", "value")}, "cpu")
        d.open[271, 1] = 0
        marks = g.entry_prices(d, torch.tensor([249, 270, 290]), 1.)
        self.assertEqual(marks[1, 0], 0.)
        self.assertEqual(marks[1, 1], 100.)
        r = g.portfolio(marks, torch.tensor([[0, 1]] * 3), 1, torch.zeros(3))
        self.assertAlmostEqual(float(r[0]), -.5)
        self.assertTrue(torch.isnan(r[1]))
