"""Offline release-gate tests, including attempted contradictions."""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import config
import evidence


class Evidence(unittest.TestCase):
    def setUp(self):
        self.c = json.loads((ROOT / "guides/examples/B.json").read_text(encoding="utf-8"))
        settings = patch.object(config, "get", config.DEFAULTS.get)
        settings.start()
        self.addCleanup(settings.stop)

    def test_render_from_positions(self):
        original = copy.deepcopy(self.c)
        del self.c["machine"]["LEDGER"]
        for m in self.c["moves"]:
            del m["line"]
        del self.c["report"][-1]["levels"]
        evidence.validate(self.c, {})
        self.assertEqual(original["moves"], self.c["moves"])
        self.assertEqual(original["machine"], self.c["machine"])
        self.assertEqual(original["report"], self.c["report"])

    def test_reject_inconsistent_evidence(self):
        for path, value in [
            (("steps", 1, "id"), 1), (("steps", 1, "name"), "Look back"),
            (("machine", "LEDGER"), ""), (("machine", "CANDLES"), "  "),
            (("moves", 1, "line"), "Keep the stop at ₹182."),
            (("report", -1, "levels", "stop"), 420),
            (("positions", 0, "checks", "flags_clear"), None),
            (("positions", 0, "checks", "surveillance_clear"), False),
            (("observations", "filing", "kind"), "news"),
            (("observations", "entry", "published"), "2030-01-01T00:00:00Z"),
            (("tiles", 0, "note"), "42% above 200-day"),
            (("why",), "Up 888% this month."),
            (("sources",), []), (("know",), []),
            (("report",), [{"type": "text", "text": "Buy.", "refs": ["entry"]}])
        ]:
            with self.subTest(path=path):
                c = copy.deepcopy(self.c)
                node = c
                for key in path[:-1]:
                    node = node[key]
                node[path[-1]] = value
                with self.assertRaises(ValueError):
                    evidence.validate(c, {})

    def test_repeated_lesson_needs_new_evidence(self):
        history = {"records": [copy.deepcopy(self.c)]}
        with self.assertRaisesRegex(ValueError, "fresh evidence"):
            evidence.validate(self.c, history)
        self.c["observations"]["Midcaps"]["revision"] = "corrected"
        evidence.validate(self.c, history)

    def test_recompute_comparisons(self):
        obs = self.c["observations"]
        obs["difference"] = dict(obs["entry"], kind="derived", inputs=["entry", "stop"],
                                 op="difference", value=45)
        evidence.validate(self.c, {})
        obs["difference"]["value"] = 43
        with self.assertRaisesRegex(ValueError, "arithmetic"):
            evidence.validate(self.c, {})
        obs["stop"]["period"] = "2025-01-01"
        with self.assertRaisesRegex(ValueError, "incompatible"):
            evidence.validate(self.c, {})

    def test_real_call_needs_current_scan(self):
        self.c.pop("fixture")
        with patch.object(Path, "read_text", return_value='{"session":"2026-12-31"}'):
            with self.assertRaisesRegex(ValueError, "market session"):
                evidence.validate(self.c, {})

    def test_other_routines_cannot_invent_sized_calls(self):
        for task, action in (("A", "GO"), ("D", "BUY"), ("C", "BUY NOW")):
            with self.subTest(task=task), self.assertRaises(ValueError):
                evidence.check_action(dict(symbol="FAKE", action=action, line="Allocate 5%."), task, {})

    def test_new_buy_requires_reviewed_strategy_and_current_trigger(self):
        p = self.c["positions"][0]
        market = dict(session=self.c["date"], blockers=[], regime={"Smallcap": {"call": "RISK-ON"}},
                      eligible_symbols=["EXAMPLECO"])
        trigger = dict(p, signal_date=self.c["date"], industry=p["sector"])
        with patch.object(Path, "read_text", return_value=json.dumps(market)), \
                patch("strategies.sizing_reviewed", return_value=False):
            with self.assertRaisesRegex(ValueError, "pending review"):
                evidence.check_live(p, self.c["date"], {})
        with patch("strategies.sizing_reviewed", return_value=True):
            for size in (4, 0):
                trigger["size_pct"] = size
                files = [json.dumps(market), json.dumps(dict(triggers=[trigger]))]
                with patch.object(Path, "read_text", side_effect=files):
                    if size:
                        evidence.check_live(p, self.c["date"], {})
                    else:
                        with self.assertRaisesRegex(ValueError, "sized trigger"):
                            evidence.check_live(p, self.c["date"], {})
