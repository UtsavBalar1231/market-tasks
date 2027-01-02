"""Offline checks. Nothing here touches the network."""
import importlib, json, os, re, sys, tempfile, unittest, unittest.mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); sys.path.insert(0, os.path.join(ROOT, "scripts"))
WORK = tempfile.mkdtemp(); os.chdir(WORK); os.environ["CHARTMUNSHI_CONFIG"] = os.path.join(WORK, "config.json")
json.dump({"email": "reader@example.com", "delivery": "gmail"}, open("config.json", "w"))
import numpy as np
import config, history, mail, mdata, runlog, strategies


class Strategies(unittest.TestCase):
    def test_every_default_is_valid(self):
        for f in os.listdir(os.path.join(ROOT, "strategies")):
            if f.endswith(".json"):
                self.assertEqual(strategies.problems(json.load(open(os.path.join(ROOT, "strategies", f)))), [], f)

    def test_rules_are_never_run_as_code(self):
        fake = {k: np.linspace(10, 20, 300) for k in strategies.PLAIN}
        for bad in ("__import__('os') > 1", "close.sum() > 1", "close", "close > open > low", "(lambda: 1)() > 0", "close[-1] > 2", "nosuch5 > 1"):
            with self.assertRaises((ValueError, SyntaxError), msg=bad):
                strategies.Rules(fake).test(bad)

    def test_looking_back(self):
        f = {k: np.arange(300.0) for k in strategies.PLAIN}; r = strategies.Rules(f)
        self.assertTrue(r.test("close > close[1]")[5]); self.assertFalse(r.test("close > close[1]")[0]); self.assertFalse(r.test("close > max_high20")[50])

    def test_own_strategy_does_not_replace_a_default(self):
        os.makedirs("strategies", exist_ok=True); st = json.load(open(os.path.join(ROOT, "strategies", "breakout.json"))); st["name"] = "Mine"; json.dump(st, open("strategies/breakout.json", "w"))
        cat = strategies.catalogue(); self.assertEqual(cat["my-breakout"]["name"], "Mine"); self.assertNotEqual(cat["breakout"]["name"], "Mine"); self.assertIn("my-breakout", strategies.chosen(cat))


class Config(unittest.TestCase):
    def test_bad_settings_are_caught(self):
        self.assertTrue(config.check({"buckets": ["Tiny"]})); self.assertTrue(config.check({"risk_pct": {"Midcap": 20}})); self.assertTrue(config.check({"delivery": "gmail"})); self.assertEqual(config.check({}), [])


class Email(unittest.TestCase):
    def setUp(self):
        for f in ("runlog.jsonl", "history.json"):
            if os.path.exists(f): os.remove(f)
        open("history.json", "w").write("{}"); open("trend.png", "wb").write(b"x"); json.dump({"indices": [], "breadth": {}, "regime": {}, "sectors": []}, open("market.json", "w"))
        self.c = json.load(open(os.path.join(ROOT, "guides", "examples", "B.json"))); mail.ERR.clear()

    def errors(self):
        mail.ERR.clear(); mail.check(self.c, mail.problem_rows()); return " ".join(mail.ERR)

    def test_example_passes(self):
        self.assertEqual(self.errors(), "")

    def test_long_text_is_refused(self):
        self.c["why"] = "word " * 40; self.assertIn("why is 40 words", self.errors())

    def test_hidden_problem_is_refused(self):
        self.c["steps"][3] = {"name": "Shortlist", "status": "partial", "note": "x"}; self.assertIn("problems are logged", self.errors())

    def test_no_look_back_is_refused(self):
        os.remove("history.json"); self.assertIn("look back", self.errors())

    def test_gmail_safe_and_escaped(self):
        self.c["moves"][0]["line"] = "<script>alert(1)</script>"; h = mail.email_html(self.c, mail.Images(True), [])
        self.assertIsNone(re.search(r"background\s*:", h)); self.assertNotIn("<script", h); self.assertNotIn("<svg", h)

    def test_next_run_can_read_the_email(self):
        t = mail.email_text(self.c, [{"kind": "broken", "key": "x-late", "what": "a | b", "auto": False}])
        p = history.sections(t); self.assertEqual(len(history.table(p["LEDGER"])), 2); self.assertEqual(history.table(p["RUN LOG"])[0][1], "x-late")


class Themes(unittest.TestCase):
    def test_every_theme_is_readable(self):
        import theme
        for n in theme.THEMES:
            with unittest.mock.patch.object(config, "get", lambda k, n=n: n):
                importlib.reload(theme)
            for bg in (theme.PAGE, theme.CARD): self.assertGreaterEqual(theme.contrast(theme.MUTED, bg), 4.5, n)
            self.assertGreaterEqual(theme.contrast(theme.LINK, theme.CARD), 4.5, n)
            for k, (bg, fg) in theme.TONE.items(): self.assertGreaterEqual(theme.contrast(fg, bg), 4.5, f"{n} {k}"); self.assertGreaterEqual(theme.contrast(theme.INK, bg), 4.5, f"{n} {k}")
            for c in (theme.GOOD, theme.BAD, theme.WARN, theme.INFO): self.assertGreaterEqual(theme.contrast(c, theme.CARD), 3, n)
        self.assertEqual(set(theme.THEMES), config.CHOICES["theme"]); importlib.reload(theme)


class Fit(unittest.TestCase):
    def test_missing_numbers_count_as_misses(self):
        M = dict.fromkeys(("sales3", "sales5", "eps3", "eps5", "cash", "de", "debt_up", "pe", "pe5")); M.update(lender=False, sales_yoy=[None, None], pat_yoy=[None, None], opm=[], roce=[])
        self.assertEqual(mdata.fit(M)["growth"][0], 0)


if __name__ == "__main__":
    unittest.main()
