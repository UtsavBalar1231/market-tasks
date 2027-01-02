"""Offline cases for fiscal alignment, revisions and screen inputs."""
import contextlib
import datetime as dt
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mdata as md
import strategies


class CompanyAccounts(unittest.TestCase):
    def test_calendar_alignment_never_shifts_over_missing_periods(self):
        self.assertEqual(md.aligned(["Mar 2021", "Mar 2023", "TTM"], [1, 3, 4], "Mar 2023", 3),
                         [1, None, 3])
        self.assertEqual(md.aligned(["Mar 2022", "Sep 2022"], [1, 2], "Sep 2022", 3, 3),
                         [1, None, 2])
        self.assertEqual(md.aligned(["Mar 2023", "Mar 2023"], [1, 2], "Mar 2023", 1), [None])
        self.assertEqual(md.aligned(["Mar 2023", "Mar 2024"], [1], "Mar 2024", 2), [None, None])
        self.assertIsNone(md.conversion([1, None, 1], [1, 1, 1]))
        self.assertIsNone(md.conversion([1, 1, 1], [1, None, 1]))
        self.assertEqual(md.conversion([1, 0, 1], [1, 1, 2]), .5)

    def test_stale_or_missing_pe_cannot_be_carried_forward(self):
        now = dt.date(2024, 1, 30)
        ds = [(now - dt.timedelta(days=i), 20) for i in range(1, 22)]
        for v in (None, -1, 0):
            self.assertEqual(md.valuation(ds + [(now, v)], now), (None, {}))
        self.assertEqual(md.valuation(ds[10:], now), (None, {}))
        self.assertEqual(md.valuation(ds + [(now, 15)], now)[0], 15)
        self.assertIsNone(md.num("NaN"))

    def test_latest_quarter_is_not_an_average(self):
        row = dict(sales3=20, sales5=15, eps3=20, eps5=15, clean_eps=True, roce=[20]*4 + [None],
                   sales_yoy=[30, 0], pat_yoy=[10, None], opm=[1, 2, 3, 4, 5, None],
                   cash=1, de=.2, debt_up=.1, pe=15, pe5=20, lender=False)
        values = md.numbers(row)
        self.assertEqual(values["sales_yoy"], 0)
        self.assertEqual(values["peg"], 1)
        self.assertFalse(md.number_test("sales_yoy >= 12", values))
        for k in ("roce", "roce5", "roce5_low", "profit_yoy", "profit_yoy_low", "margin_change"):
            self.assertIsNone(values[k], k)
        for change in (dict(clean_eps=False), dict(eps5=9), dict(eps5=None), dict(pe=None)):
            self.assertIsNone(md.numbers({**row, **change})["peg"])
        bank = md.numbers(dict(row, lender=True, filing={"gnpa": 2}))
        self.assertTrue(md.number_test("gnpa <= 2", bank))
        for k in ("cash", "debt_equity", "debt_change", "peg", "credit_cost"):
            self.assertIsNone(bank[k])

    def test_revision_as_of_only(self):
        end = dt.datetime(2024, 6, 1, tzinfo=md.IST)
        row = dict(symbol="X", quarter="Mar 2024", year="Mar 2024", basis="consolidated",
                   url="https://example.org/document", revision="1", snapshot="first",
                   filed_at="2024-05-01T12:00:00+05:30", gnpa=1.2)
        revised = dict(row, filed_at="2024-06-03T12:00:00+05:30", snapshot="second", revision="2")
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "filings.json"
            file.write_text(json.dumps([revised, row]))
            with patch.object(md.config, "home", return_value=file):
                args = ("X", "consolidated", "Mar 2024", "Mar 2024")
                self.assertEqual(md.filing_review(*args, "first", end)["gnpa"], 1.2)
                self.assertIsNone(md.filing_review(*args, "second", end)["revision"])
                later = end + dt.timedelta(days=10)
                self.assertIsNone(md.filing_review(*args, "first", later)["revision"])
                self.assertEqual(md.filing_review(*args, "second", later)["revision"], "2")
                self.assertIsNone(md.filing_review(*args, "second", end.replace(month=11))["revision"])
                file.write_text(json.dumps([row, dict(row, revision="other")]))
                self.assertIsNone(md.filing_review(*args, "first", end)["revision"])
                file.write_text(json.dumps([row, dict(row, filed_at="unknown")]))
                self.assertIsNone(md.filing_review(*args, "first", end)["revision"])

    def test_fund_joins_cash_and_debt_to_the_same_year(self):
        page = '<span class="name">Market Cap</span><span class="nowrap value"><span class="number">500</span></span></li>'
        years = [f"Mar {year}" for year in range(2019, 2025)]
        tables = {
            "quarters": (["Mar 2023", "Jun 2023", "Sep 2023", "Dec 2023", "Mar 2024"],
                         {"Sales": ["100"]*5, "Net Profit": ["10"]*5}),
            "profit-loss": (years + ["TTM"], {"Net Profit": ["5"]*6 + ["999"], "EPS in Rs": ["1","2","3","4","5","6","7"]}),
            "cash-flow": (years, {"Cash from Operating Activity": ["5"]*6}),
            "balance-sheet": (years + ["Sep 2024"], {"Equity Capital": ["10"]*7, "Reserves": ["0"]*7,
                                                     "Borrowings": ["5"]*6 + ["500"]}),
        }
        with (patch.object(md, "table", side_effect=lambda p, sec: tables.get(sec, ([], {}))),
              patch.object(md, "get", return_value=page), patch.object(md.runlog, "problem"),
              patch.object(strategies, "chosen", return_value=[]), patch.dict(md.METRICS, {}),
              contextlib.redirect_stdout(io.StringIO())):
            md.fund(["MOCK"])
            got = md.numbers(md.METRICS["MOCK"])
            self.assertEqual(got["cash"], 1)
            self.assertEqual(got["debt_equity"], .5)
            self.assertEqual(got["sales_yoy"], 0)
            self.assertEqual(md.METRICS["MOCK"]["filing"]["basis"], "consolidated")

    def test_longterm_checks_only_top_two_n_after_data_gate(self):
        symbols = ["A", "B", "C", "STALE"]
        stocks = {s: {"close": [i] * 300, "turnover_cr": [1e6], "d": [dt.date(2024, 1, 2)]} for i, s in enumerate(symbols)}
        cat = {"mock": {"sort": "close", "name": "mock"}}
        checks = lambda s, b: ["stale"] if s == "STALE" else []
        row = dict(lender=False, filing={"url": None})
        output = io.StringIO()
        with (patch.object(strategies.mscan, "universe", return_value=[]),
              patch.object(strategies.mscan, "call_blockers", side_effect=checks),
              patch.object(strategies, "load", return_value={"Midcap": (stocks, {}, [])}),
              patch.object(strategies, "catalogue", return_value=cat),
              patch.object(strategies, "saved", return_value={}),
              patch.object(strategies, "labels", return_value=""),
              patch.object(strategies, "chosen", return_value=["mock"]),
              patch.object(strategies, "fires", return_value=[True]),
              patch.dict(md.METRICS, {}, clear=True),
              patch.object(md, "fund", side_effect=lambda a: md.METRICS.update({a[0]: row})) as fund,
              patch.object(md, "score", return_value=(1, 1, [])),
              patch.object(md, "numbers", return_value={}),
              patch.object(strategies, "open", return_value=contextlib.nullcontext(output), create=True),
              contextlib.redirect_stdout(io.StringIO())):
            strategies.longterm(1)
            results = json.loads(output.getvalue())
            self.assertEqual([r["symbol"] for r in results], ["C", "B"])
            self.assertEqual(fund.call_count, 2)
            self.assertTrue(all(r["price_session"] == "2024-01-02" and r["price_blockers"] == [] for r in results))
            self.assertTrue(all(r["review_gaps"] and r["as_of"] == str(md.NOW.date()) for r in results))
