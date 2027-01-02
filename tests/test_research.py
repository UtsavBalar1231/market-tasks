"""Checks the long-history tools on made-up data. Run: python3 -m unittest discover tests"""
import contextlib, datetime as dt, io, json, os, sys, tempfile, unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); sys.path[:0] = [os.path.join(ROOT, "research"), os.path.join(ROOT, "scripts")]
import numpy as np
import build, download
try: import torch
except ImportError: torch = None


class Files(unittest.TestCase):
    def test_inventory_counts_files_on_windows_too(self):
        import check_inputs
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "prices").mkdir()
            (root / "prices/2024-07-08.csv").touch()
            day = dt.date(2024, 7, 8)
            self.assertEqual(check_inputs.inventory(root, day, day)["missing_delivery"], [day])

    def test_addresses(self):
        self.assertTrue(download.url("prices", dt.date(1994, 11, 3)).endswith("/EQUITIES/1994/NOV/cm03NOV1994bhav.csv.zip")); self.assertTrue(download.url("prices", dt.date(2024, 7, 8)).endswith("BhavCopy_NSE_CM_0_0_0_20240708_F_0000.csv.zip"))

    def test_both_formats(self):
        old = "SYMBOL,SERIES,OPEN,HIGH,LOW,CLOSE,LAST,PREVCLOSE,TOTTRDQTY,TOTTRDVAL,TIMESTAMP,\nABC,EQ,10,12,9,11,11,10,100,1100,3-JAN-1995,\nABC,N1,99,99,99,99,99,99,1,99,3-JAN-1995,\n"
        new = "TradDt,ISIN,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol,TtlTrfVal\n2024-10-01,INE1,ABC,EQ,10,12,9,11,100,1100\n2024-10-01,INF1,AFUND,EQ,10,12,9,11,100,1100\n"
        for t in (old, new):
            with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as fh: fh.write(t)
            self.assertEqual(build.prices(fh.name), {"ABC": [10, 12, 9, 11, 1100, 100]}); os.remove(fh.name)


class Names(unittest.TestCase):
    def test_follows_renames_but_not_a_reused_symbol(self):
        m = {"OLD": [(dt.date(2000, 1, 1), "MID")], "MID": [(dt.date(2010, 1, 1), "NEW")]}
        self.assertEqual(build.final("OLD", dt.date(1999, 1, 1), m), "NEW"); self.assertEqual(build.final("OLD", dt.date(2005, 1, 1), m), "OLD"); self.assertEqual(build.final("MID", dt.date(2011, 1, 1), m), "MID")


class Corrections(unittest.TestCase):
    def go(self, before, after, acts=()):
        days = [dt.date(2003, 1, 1) + dt.timedelta(days=i) for i in range(40)]; P = np.array([[before] * 4] * 20 + [[after] * 4] * 20, float); log = []; f = build.adjust("X", days, P, [(days[20], *a) for a in acts], log)
        return f[0], f[-1], log[0][4] if log else ""

    def test_listed_split(self): self.assertEqual(self.go(100, 21, [(.2, "listed", "split")])[:2], (.2, 1))
    def test_listed_but_did_not_happen(self): a = self.go(100, 99, [(.5, "listed", "bonus")]); self.assertEqual(a[0], 1); self.assertIn("did not move", a[2])
    def test_old_bonus_is_inferred(self): a = self.go(100, 51); self.assertEqual(a[0], .5); self.assertIn("inferred", a[2])
    def test_bounce_is_not_a_bonus(self):
        days = [dt.date(1999, 1, 1) + dt.timedelta(days=i) for i in range(40)]; P = np.full((40, 4), 100.); P[20] = 50; log = []; self.assertEqual(build.adjust("X", days, P, [], log)[0], 1); self.assertIn("did not last", log[0][4])

    def test_thin_stock_is_left_alone(self):
        days = [dt.date(1999, 1, 1) + dt.timedelta(days=i) for i in range(200)]; P = np.full((200, 4), np.nan); P[::5] = 100; P[100:][::5] = 50; log = []; self.assertEqual(build.adjust("X", days, P, [], log)[0], 1); self.assertIn("thinly", log[0][4])

    def test_ordinary_fall_is_left_alone(self): self.assertEqual(self.go(100, 82)[0], 1)
    def test_dividend(self): self.assertAlmostEqual(self.go(100, 98, [(2, "dividend", "Rs 2")])[0], .98)

    def test_reads_nse_wording(self):
        d = tempfile.mkdtemp(); os.makedirs(d + "/lists"); x = lambda s: {"symbol": "X", "series": "EQ", "exDate": "01-Jan-2010", "subject": s}
        with open(d + "/lists/actions.json", "w") as fh: json.dump([x("Bonus 3:1"), x("AGM/Bonus 3:1"), x("Face Value Split From Rs 10/- To Rs 2/-"), x("Interim Dividend - Rs 4.50 Per Share"), x("Demerger")], fh)
        got = build.actions(d)["X"]; self.assertEqual([(g[1], g[2]) for g in got], [(.25, "listed"), (.2, "listed"), (4.5, "dividend"), (None, "gap")])


@unittest.skipUnless(torch, "needs PyTorch")
class Engine(unittest.TestCase):
    def test_buy_and_hold_by_hand(self):
        import gpu_test as G
        P = torch.tensor([[1., 1.], [2., 1.], [2., 3.], [4., 3.]]); pick = torch.tensor([[0, 1]] * 4)
        self.assertTrue(torch.allclose(G.portfolio(P, pick, 1, torch.zeros(4))[:3], torch.tensor([.5, 1., .5])))
        two = G.portfolio(P, pick, 2, torch.zeros(4)); self.assertTrue(torch.isnan(two[0])); self.assertAlmostEqual(float(two[1]), (5 / 3 - 1 + 1) / 2, places=5)
        self.assertAlmostEqual(float(G.portfolio(P, pick, 1, torch.full((4,), .01))[0]), .49, places=5); self.assertAlmostEqual(float(G.portfolio(P, pick, 1, torch.full((4,), .01))[1]), 1., places=5)  # same stocks again, nothing to pay

    def test_signals_do_not_look_ahead(self):
        from signals import SIGNALS, Data
        r = np.random.default_rng(1); T, N = 1500, 12; c = np.exp(np.cumsum(r.normal(0, .02, (T, N)), 0)) * 100; mk = lambda c: {"close": c, "open": c * .99, "high": c * 1.01, "low": c * .98, "value": c * 1e6, "volume": np.full_like(c, 1e6), "delivered": np.full_like(c, 5e5)}
        d2 = c.copy(); d2[1400:] *= 3; a, b = Data(mk(c), "cpu", torch.float64), Data(mk(d2), "cpu", torch.float64)
        for k, (f, _, _) in SIGNALS.items(): x, y = f(a)[1399], f(b)[1399]; self.assertTrue(torch.allclose(x, y, equal_nan=True, rtol=1e-6), k); self.assertTrue(torch.isfinite(x).any(), k)

    def test_missing_columns_cannot_change_the_family_maximum(self):
        import gpu_test as G
        x = torch.randn(144, 49, generator=torch.Generator().manual_seed(42), dtype=torch.float64)
        x[:, 0] = torch.tensor([-1., 1.] * 72)  # exactly zero mean, positive variance
        x[:30, 1] = torch.nan
        baseline = G.luck(x, 500)
        self.assertTrue((baseline > 0).any())
        for width in (50, 2808):
            extra = torch.full((144, width - 49), torch.nan, dtype=x.dtype)
            if width > 50:
                extra[:, 1] = 0.1
                extra[:23, 2] = x[:23, 0]
            p = G.luck(torch.cat([x, extra], 1), 500)
            torch.testing.assert_close(p[:49], baseline)
            self.assertTrue((p[49:] == 1).all())
            self.assertTrue((G.luck(extra, 10) == 1).all())

    def test_delivery_requires_observations(self):
        from signals import Data, delivery_up
        d = object.__new__(Data)
        d.volume = torch.full((252, 4), 100.)
        d.delivered = torch.full_like(d.volume, 50.)
        d.delivered[:, 0] = torch.nan
        d.delivered[:51, 1] = torch.nan
        d.delivered[-5:, 2] = torch.nan
        d.delivered[:46, 3] = d.delivered[-4:, 3] = torch.nan
        score = delivery_up(d)[-1]
        self.assertTrue(torch.isnan(score[:3]).all())
        self.assertEqual(score[3], 1.)  # exactly 202 annual and 17 monthly observations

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

    def test_luck_check_keeps_skill_and_rejects_noise(self):
        import gpu_test as G
        g = torch.Generator().manual_seed(3); x = torch.randn(144, 400, generator=g) * .04; x[:, 0] += .016; p = G.luck(x, 2000); self.assertLess(float(p[0]), .05); self.assertGreater(float(p[1:].min()), .05)


if __name__ == "__main__":
    unittest.main()
