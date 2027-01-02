import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import backtest
import calls
import config
import lifecycle as L
import strategies as S


def bars(opens, lows=None, highs=None):
    return dict(open=opens, low=lows or opens, high=highs or opens, close=opens,
                at=list(range(len(opens))), atr14=[4.] * len(opens),
                d=[dt.date(2025, 1, 1) + dt.timedelta(days=i) for i in range(len(opens))])


ST = dict(S.DEFAULT_STOP, exit="", exit_from_day=1, max_days=3, when=["close > 0"])


class Lifecycle(unittest.TestCase):
    def test_unverified_session_and_missing_bar_block_replay(self):
        f = bars([100, 100, 65])
        f["unsafe_sessions"] = {f["d"][-1]}
        self.assertTrue(S.replay_problem(f, f["d"][0]))
        f["unsafe_sessions"].clear()
        self.assertIsNone(S.replay_problem(f, f["d"][0]))
        f["at"][-1] = 3
        self.assertTrue(S.replay_problem(f, f["d"][0]))

    def test_sizing_requires_reviewed_current_version(self):
        old = dict(proof="good")
        current = dict(old, lifecycle=L.VERSION)
        self.assertFalse(S.sizing_reviewed("demo", {"demo": old}))
        self.assertFalse(S.sizing_reviewed("demo", {"demo": current}))
        self.assertTrue(S.sizing_reviewed("demo", {"demo": dict(current, reviewed=True)}))

    def test_prior_signal_is_explained_and_not_sized_again(self):
        dates = [dt.date(2024, 1, 1) + dt.timedelta(days=i) for i in range(300)]
        rows = [dict(d=d, o=100, h=101, l=98, c=100, v=100000000) for d in dates]
        rows[-1]["c"] = 99
        f = S.frame(rows)
        f["momentum_rank"] = [90] * len(dates)
        st = dict(ST, name="Demo", when=["close > 99.5"])
        data = {"Midcap": ({"ABC": f}, {dates[-1]: False}, dates)}
        stream = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as context:
            old = os.getcwd()
            context.callback(os.chdir, old)
            os.chdir(tmp)
            for module, name, result in [
                (S, "load", data), (S, "catalogue", {"demo": st}), (S, "saved", {}),
                (S, "chosen", ["demo"]), (S.mscan, "universe", [dict(symbol="ABC")]),
                (S.mscan, "breadth", {"Midcap": dict(a50=55, a200=55)}),
                (S.mscan, "regime", {"call": "NEUTRAL"}), (S.mscan, "call_blockers", [])]:
                context.enter_context(patch.object(module, name, return_value=result))
            with contextlib.redirect_stdout(stream), patch.object(config, "_C", config.DEFAULTS):
                S.scan()
            self.assertIn("Expired: close > 99.5", stream.getvalue())
            self.assertEqual(json.loads(Path("triggers.json").read_text())["triggers"], [])

    def test_pending_expiration_and_suspension(self):
        f = bars([100, 104, 105, 106, 107, 108, 100])
        self.assertEqual(L.replay(f, 0, ST, None, 90)["reason"], "expired")
        f = bars([100, 103])
        self.assertEqual(L.replay(f, 0, ST, None, 90)["fill"], 103)
        f["at"][1] = 6
        self.assertEqual(L.replay(f, 0, ST, None, 90)["status"], "cancelled")
        self.assertEqual(L.replay(bars([100, 89, 100]), 0, ST, None, 90)["status"], "cancelled")

    def test_stop_precedes_an_intraday_rally(self):
        t = L.replay(bars([100, 100], [100, 89], [100, 121]), 0, ST, None, 90)
        self.assertEqual(t["exit"], 90)
        self.assertEqual(t["realized_r"], -1)
        self.assertEqual([e["kind"] for e in t["events"]], ["call", "fill", "stop"])

    def test_stop_revision_and_gap(self):
        f = bars([100, 100, 105, 97], [100, 95, 96, 90], [100, 105, 120, 100])
        t = L.replay(f, 0, ST, None, 90)
        self.assertEqual((t["exit_index"], t["exit"], t["stop"]), (3, 97, 100))
        self.assertAlmostEqual(t["realized_r"], -.3)
        self.assertEqual(t["events"][-2]["day"], str(f["d"][3]))
        self.assertEqual(t["events"][-2]["phase"], "open")

    def test_rule_and_time_queue_for_next_open(self):
        f = bars([100, 110, 100, 92])
        t = L.replay(f, 0, ST, [False, False, True, False], 90)
        self.assertEqual((t["fill_index"], t["reason"], t["exit"]), (2, "rule", 92))
        t = L.replay(f, 0, dict(ST, max_days=1), None, 90)
        self.assertEqual((t["fill_index"], t["reason"], t["exit"]), (2, "time", 92))
        t = L.replay(bars([100, 101]), 0, dict(ST, max_days=1), None, 90)
        self.assertEqual(t["status"], "open")
        self.assertEqual(t["next_exit"], "time")

    def test_same_simulation_and_one_closed_score_after_repeated_checks(self):
        f = bars([100, 100, 105, 97], [100, 95, 96, 90], [100, 105, 120, 100])
        expected = backtest.simulate(f, 0, ST, None)
        row = ["ABC", "Midcap", "demo", "2025-01-01", "100", "100", "120", "10", "pending", "90"]
        with tempfile.TemporaryDirectory() as tmp, patch.object(config, "PATH", os.path.join(tmp, "config.json")), \
                patch.object(S, "load", return_value={"Midcap": ({"ABC": f}, {}, [])}), \
                patch.object(S, "catalogue", return_value={"demo": ST}), contextlib.redirect_stdout(io.StringIO()):
            old = os.getcwd()
            try:
                os.chdir(tmp)
                Path("history.json").write_text(json.dumps(dict(LEDGER=[row])))
                for _ in range(2):
                    actual, = S.open_calls(["ABC:demo:2025-01-01:100"])
                    for k, v in expected.items():
                        if k != "events":
                            self.assertEqual(actual[k], v)
                self.assertEqual(actual["events"], L.replay(f, 0, ST, None, 90)["events"])
                card = calls.scorecard()["demo"]
                self.assertEqual(card["closed"], 1)
                self.assertAlmostEqual(card["total_r"], -.3)
                self.assertEqual(card["unrealized_r"], 0.)
            finally:
                os.chdir(old)


class Portfolio(unittest.TestCase):
    def setUp(self):
        self.pos = dict(symbol="ABC", bucket="Midcap", sector="IT", entry=100, stop=90,
                        size_pct=10, status="pending", called="2025-01-01")
        self.cfg = dict(config.DEFAULTS)
        self.enter = patch.object(config, "_C", self.cfg)
        self.enter.start()
        self.addCleanup(self.enter.stop)

    def test_gap_changes_share_count(self):
        s = L.sized_fill(100, 90, 10, 103, 100000)
        self.assertEqual(s["shares"], 76)
        self.assertLessEqual(s["size_pct"] * 13 / 103, 1)
        self.assertEqual(L.sized_fill(100, 90, 10, 95, 100000)["shares"], 105)

    def test_reservations_and_exposure(self):
        p = self.pos
        self.assertEqual(L.portfolio_errors([p]), [])
        self.assertTrue(L.portfolio_errors([p, dict(p, symbol="abc", status="open")]))
        self.assertTrue(L.portfolio_errors([dict(p, stop=89.9)]))
        self.assertTrue(L.portfolio_errors([dict(p, entry=float("nan"))]))
        self.assertTrue(L.portfolio_errors([dict(p, sector="")]))
        rows = [dict(p, symbol=str(i)) for i in range(4)]
        errors = " ".join(L.portfolio_errors(rows))
        self.assertIn("concentration", errors)
        self.assertIn("three new", errors)
        self.cfg.update(max_open_calls=1, max_open_risk_pct=1.5)
        errors = " ".join(L.portfolio_errors(rows[:2]))
        self.assertIn("Too many", errors)
        self.assertIn("reserved risk", errors)
        large = [dict(p, symbol=str(i), sector=str(i), size_pct=20, stop=100, status="open") for i in range(6)]
        self.assertIn("Total exposure", " ".join(L.portfolio_errors(large)))
