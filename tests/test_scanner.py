"""Offline controls. Set CHARTMUNSHI_REPLAY to the private July-August 2024 NSE CSV folder for real session coverage."""
import contextlib
import csv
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
import mscan as scan

HOLIDAYS = {dt.date(2024, 7, 17), dt.date(2024, 8, 15)}
START = dt.date(2024, 7, 8)
END = dt.date(2024, 8, 23)
DATES = scan.sessions_after(START - dt.timedelta(days=1), END, HOLIDAYS)
BUCKET = "Midcap"
actual_universe = scan.universe
actual_series = scan.series


def bar(day, price=100., src="file"):
    return dict(d=day, o=price, h=price, l=price, c=price, v=1000, dlv=500, pe=None, src=src, series="EQ")


def after_close(day):
    return dt.datetime.combine(day, dt.time(17), scan.IST)


class Scanner(unittest.TestCase):
    def setUp(self):
        self.histories = {}
        self.uni = [dict(symbol="TEST", bucket=BUCKET)]
        self.stack = contextlib.ExitStack()
        old = os.getcwd()
        os.chdir(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.callback(os.chdir, old)
        self.addCleanup(self.stack.close)
        for name, value in (
            ("ASOF", after_close(END)), ("BUCKET_INDEX", {BUCKET: "nifty midcap 150"}),
            ("meta", lambda: ({}, HOLIDAYS)), ("series", lambda name: self.histories.get(name, [])),
            ("universe", lambda: self.uni), ("demergers", dict), ("NOTES", []),
        ):
            self.stack.enter_context(patch.object(scan, name, value))

    def test_missing_histories_do_not_pass_or_crash(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.object(scan, "load_all"), patch.object(scan, "pulse"), \
                patch.object(scan.runlog, "problem"), patch.object(scan, "write_market") as write:
            scan.cmd_day()
            scan.cmd_scan()
        self.assertIn("HISTORY_LAST unavailable", out.getvalue())
        self.assertEqual(write.call_args.args[-1]["reasons"], {"missing": 1})
        self.assertIsNone(scan.breadth(self.uni)[BUCKET]["a200"])
        self.assertEqual(scan.regime("nifty 50", None, None)["call"], "UNKNOWN")
        self.assertTrue(scan.call_blockers("TEST", BUCKET))

    def test_real_bucket_and_unclassified_extras(self):
        # Get the real universe function, isolated from the fake price feeds.
        with patch.object(scan, "all_listed", return_value=self.uni + [dict(symbol="BIG", bucket="Largecap")]), \
                patch.object(scan.config, "get", return_value=["BIG", "test", "big", "other"]):
            selected = actual_universe.__wrapped__()
        self.assertEqual([(u["symbol"], u["bucket"]) for u in selected],
                         [("TEST", BUCKET), ("BIG", "Largecap"), ("OTHER", "Unclassified")])
        with patch.object(scan, "SIZES", {BUCKET: 1, "Largecap": 1}):
            self.assertTrue(scan.valid_lists(selected[:2]))
            self.assertFalse(scan.valid_lists([selected[0], dict(selected[1], symbol="TEST")]))
            self.assertFalse(scan.valid_lists([selected[0], dict(selected[1], bucket=BUCKET)]))

    def test_preclose_cutoff_applies_to_mirror_and_extra_files(self):
        mirror = "Date,Open,High,Low,Close,Volume,Series\ninvalid,1,1,1,1,2,EQ\n"
        mirror += "2024-08-22,10,10,10,10,100,EQ\n2024-08-23,20,20,20,20,100,EQ\n"
        with patch.object(scan, "ASOF", scan.ASOF.replace(hour=14)), patch.object(scan, "_SER", {}), \
                patch.object(scan, "EXTRA", {"test": {END: bar(END)}}), patch.object(scan, "eod2", return_value=mirror):
            rows = actual_series("TEST")
        self.assertEqual([r["d"] for r in rows], [dt.date(2024, 8, 22)])

    def test_gap_and_action_evidence(self):
        for duration in (1, 100):
            rows = [bar(START), bar(START + dt.timedelta(days=duration), 65)]
            self.assertTrue(scan.fix_jumps("TEST", rows))
            self.assertIn("quarantine", rows[-1])
            self.assertEqual(rows[0]["c"], 100)
        reused = [dict(bar(START), isin="OLD"), dict(bar(END), isin="NEW")]
        self.assertTrue(scan.fix_jumps("TEST", reused))
        self.assertIn("ISIN changed", reused[-1]["quarantine"])
        for purpose, factor in (("split", .5), ("rights", .8)):
            rows = [bar(START), bar(END, 100 * factor)]
            for _ in range(2):
                scan.adjust(rows, END, factor, "TEST:NSE " + purpose)
            self.assertEqual(rows[0]["raw"]["c"], 100.)
            self.assertEqual(rows[0]["raw"]["v"], 1000)
            self.assertAlmostEqual(rows[0]["c"] * rows[0]["v"], 100000)
            self.assertEqual(len(rows[0]["adjustments"]), 1)
            self.assertIn(purpose, rows[0]["adjustments"][0]["id"])
            self.assertFalse(scan.fix_jumps("TEST", rows))

    def test_cache_retries_and_close_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "cache")
            path.write_text("", encoding="utf-8")
            now = scan.ASOF.timestamp()
            with patch.object(scan.time, "time", return_value=now):
                os.utime(path, (now, now))
                self.assertEqual(scan.cached(path), "")
                os.utime(path, (now - 61, now - 61))
                self.assertIsNone(scan.cached(path))
                path.write_text("ok", encoding="utf-8")
                before = scan.ASOF.replace(hour=15, minute=39).timestamp()
                os.utime(path, (before, before))
                with patch.object(scan, "ASOF", scan.ASOF.replace(hour=15, minute=41)):
                    self.assertIsNone(scan.cached(path))

    def test_consecutive_sessions_and_late_corrections(self):
        self.assertGreaterEqual(len(DATES), 30)
        seed_days = scan.sessions_after(START - dt.timedelta(days=330), START - dt.timedelta(days=1), HOLIDAYS)
        market = [bar(d) for d in seed_days]
        stock = [bar(d) for d in seed_days]
        self.histories.update({"nifty 50": market, "nifty midcap 150": market, "TEST": stock})
        for d in HOLIDAYS:
            with patch.object(scan, "ASOF", after_close(d)):
                self.assertEqual(scan.last_session(HOLIDAYS), d - dt.timedelta(days=1))
        for i, d in enumerate(DATES):
            with self.subTest(session=d), patch.object(scan, "ASOF", after_close(d)):
                market.append(bar(d))
                if i == 2:
                    self.assertEqual(scan.coverage(self.uni)["reasons"], {"stale": 1})
                    self.assertTrue(scan.call_blockers("TEST", BUCKET))
                if i == 9:
                    stock.append(bar(d, 50))
                    scan.adjust(stock, d, .5, "TEST:NSE split")
                else:
                    stock.append(bar(d, 100 if i < 9 else 50))
                if i == 15:
                    stock[-1].update(src="live", c=45)
                    self.assertEqual(scan.coverage(self.uni)["provisional"], 1)
                    self.assertTrue(scan.call_blockers("TEST", BUCKET))
                    stock[-1] = bar(d, 50)
                self.assertFalse(scan.fix_jumps("TEST", stock))
                self.assertEqual(scan.call_blockers("TEST", BUCKET), [])
                self.assertEqual(scan.breadth(self.uni)[BUCKET]["stocks"], 1)
                self.assertEqual(scan.stock_metrics("TEST", BUCKET, {})["chg_pct"], 0)
        with contextlib.redirect_stdout(io.StringIO()):
            scan.write_market(["nifty 50"], scan.breadth(self.uni), [])
            result = json.loads(Path("market.json").read_text(encoding="utf-8"))
            self.assertEqual(result["eligible_symbols"], ["TEST"])
            self.assertEqual(result["actions"]["TEST"][0]["date"], str(DATES[9]))
            stock[-1]["series"] = "BE"
            scan.write_market(["nifty 50"], scan.breadth(self.uni), [])
            self.assertEqual(json.loads(Path("market.json").read_text(encoding="utf-8"))["eligible_symbols"], [])
        with patch.object(scan, "meta", return_value=({}, set())):
            self.assertIn("missing holiday calendar", scan.call_blockers("TEST", BUCKET))

    def test_previous_stop_level_does_not_apply_retroactively(self):
        self.histories["TEST"] = [bar(d, 85 if i == 30 else 100) for i, d in enumerate(DATES)]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            scan.cmd_check(["TEST:2:100:90"])
        self.assertIn(",ok,", out.getvalue())
        self.assertNotIn("STOP HIT EARLIER", out.getvalue())

    def private_nse_sessions(self):
        directory = os.environ["CHARTMUNSHI_REPLAY"]
        # The short real sample alone cannot support 200-session averages.
        self.uni[0]["symbol"] = "INFY"
        rows = self.histories["INFY"] = []
        for d in DATES:
            with self.subTest(session=d), patch.object(scan, "ASOF", after_close(d)):
                with (Path(directory) / f"{d}.csv").open(encoding="utf-8-sig") as fh:
                    record, = [r for r in csv.DictReader(fh) if r["TckrSymb"] == "INFY" and r["SctySrs"] == "EQ"]
                self.assertEqual(record["TradDt"], str(d))
                row = bar(d, float(record["ClsPric"]))
                row.update(o=float(record["OpnPric"]), h=float(record["HghPric"]), l=float(record["LwPric"]),
                           v=float(record["TtlTradgVol"]), dlv=None)
                rows.append(row)
                self.assertFalse(scan.fix_jumps("INFY", rows))
                counts = scan.coverage(self.uni)
                self.assertEqual((counts["fetched"], counts["current"], counts["reasons"]), (1, 1, {"short": 1}))
                self.assertIsNone(scan.breadth(self.uni)[BUCKET]["a200"])
                self.assertTrue(scan.call_blockers("INFY", BUCKET))


if os.environ.get("CHARTMUNSHI_REPLAY"):
    Scanner.test_private_nse_sessions = Scanner.private_nse_sessions
