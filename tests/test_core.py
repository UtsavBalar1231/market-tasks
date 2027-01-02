"""Checks that need no network. Run: python3 -m unittest discover tests"""
import contextlib, csv, datetime as dt, importlib, io, json, os, re, sys, tempfile, unittest, unittest.mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); sys.path.insert(0, os.path.join(ROOT, "scripts"))
WORK = tempfile.mkdtemp(); os.chdir(WORK); os.environ["CHARTMUNSHI_CONFIG"] = os.path.join(WORK, "config.json")
with open("config.json", "w") as fh: json.dump({"email": "reader@example.com", "delivery": "gmail"}, fh)
import numpy as np
import backtest, config, delivery, history, lifecycle, mail, mdata, mscan, runlog, strategies


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as fh: return fh.read()


def settings(**c):
    """Use these settings until the next call."""
    with open("config.json", "w") as fh: json.dump({"email": "reader@example.com", "delivery": "gmail", **c}, fh)
    config._C = None
    with contextlib.redirect_stdout(io.StringIO()): config.get("email")


def rows(closes, start=dt.date(2024, 1, 1)):
    return [{"d": start + dt.timedelta(days=i), "o": c, "h": c * 1.01, "l": c * .99, "c": c, "v": 1e6} for i, c in enumerate(closes)]


class Files(unittest.TestCase):
    def test_every_strategy_and_screen_is_valid_and_tested(self):
        settings()
        for kind in ("strategies", "screens"):
            names = {f[:-5] for f in os.listdir(os.path.join(ROOT, kind)) if f.endswith(".json")}; cat = strategies.catalogue(kind)
            self.assertEqual(names, {k for k in cat if not k.startswith("my-")})
            got = strategies.saved(cat)
            for k in names: self.assertTrue(cat[k].get("evidence"), k); self.assertIn("proof", got.get(k, {}), f"{k}: rules changed since the last official test")

    def test_manifests_agree(self):
        m = [json.loads(read(*p)) for p in ((".claude-plugin", "plugin.json"), ("plugin.json",), (".codex-plugin", "plugin.json"))]
        self.assertEqual(len({(x["name"], x["version"], x["description"]) for x in m}), 1); self.assertIn(m[0]["version"], read("CHANGELOG.md"))
        a, b = json.loads(read(".mcp.json"))["mcpServers"], json.loads(read("mcp.json"))["mcpServers"]
        self.assertEqual({k: v["url"] for k, v in a.items()}, {k: v["url"] for k, v in b.items()})

    def test_skills_follow_the_format(self):
        for n in os.listdir(os.path.join(ROOT, "skills")):
            t = read("skills", n, "SKILL.md"); head = t.split("---")[1]; keys = dict(re.findall(r"^([\w-]+): (.*)$", head, re.M))
            self.assertEqual(keys["name"], n); self.assertLessEqual(len(keys["description"]), 1024); self.assertNotIn(": ", keys["description"]); self.assertLess(t.count("\n"), 500)
            self.assertLessEqual(set(keys), {"name", "description", "license", "compatibility", "metadata", "allowed-tools"})  # claude.ai refuses anything else
            for g in re.findall(r"`(guides/[\w.]+)`", t): self.assertTrue(os.path.exists(os.path.join(ROOT, g)), g)

    def test_step_counts_match(self):
        for k, n in {"A": "premarket", "B": "evening-scan", "C": "market-news", "D": "weekly-review"}.items():
            self.assertEqual([int(x) for x in re.findall(r"^## Step (\d+)", read("skills", n, "SKILL.md"), re.M)], list(range(1, mail.STEPS[k] + 1)), n)

    def test_commands_in_the_guides_exist(self):
        text = "".join(read("skills", n, "SKILL.md") for n in os.listdir(os.path.join(ROOT, "skills"))) + read("guides", "data.md") + read("guides", "email.md")
        for tool, cmd in set(re.findall(r"`(?:python3 )?(?:CM/scripts/)?(\w+)\.py ([a-z]+)", text)): self.assertRegex(read("scripts", tool + ".py"), rf"{tool}\.py {cmd}|\| {cmd}|{cmd}", f"{tool} {cmd}")


class Rules(unittest.TestCase):
    def test_rules_are_never_run_as_code(self):
        fake = {k: np.linspace(10, 20, 300) for k in strategies.PLAIN}
        for bad in ("__import__('os') > 1", "close.sum() > 1", "close", "close > open > low", "(lambda: 1)() > 0", "close[-1] > 2", "nosuch5 > 1", "sma999 > 1", "close ** 9 > 1"):
            with self.assertRaises((ValueError, SyntaxError), msg=bad): strategies.Rules(fake).test(bad)
        for bad in ("roce", "nosuch > 1", "roce >= x", "__import__('os') > 1", "roce > 1 and pe < 2"):
            with self.assertRaises(ValueError, msg=bad): mdata.number_test(bad, dict.fromkeys(mdata.NUMBERS, 1.0))

    def test_looking_back(self):
        f = {k: np.arange(300.0) for k in strategies.PLAIN}; r = strategies.Rules(f)
        self.assertTrue(r.test("close > close[1]")[5]); self.assertFalse(r.test("close > close[1]")[0]); self.assertFalse(r.test("close > max_high20")[50])

    def test_bad_files_are_explained(self):
        good = json.loads(read("strategies", "breakout.json"))
        for change in ({"max_days": "ten"}, {"stop_atr": 99}, {"when": ["close >"]}, {"colour": "red"}): self.assertTrue(strategies.problems({**good, **change}), change)
        self.assertTrue(strategies.problems({**json.loads(read("screens", "growth.json")), "numbers": [{"label": "x"}]}))

    def test_unknown_numbers_count_as_misses(self):
        M = dict.fromkeys(("sales3", "sales5", "eps3", "eps5", "cash", "de", "debt_up", "pe", "pe5")); M.update(lender=False, sales_yoy=[None, None], pat_yoy=[None, None], opm=[], roce=[])
        st = json.loads(read("screens", "growth.json")); self.assertEqual(mdata.score(st, M)[:2], (0, 7)); self.assertEqual(mdata.score(st, {**M, "lender": True})[1], 4)


class Choosing(unittest.TestCase):
    def test_profiles(self):
        on = {}
        for p in config.PROFILES:
            settings(profile=p); cat = strategies.catalogue(); got = strategies.saved(cat); on[p] = strategies.chosen(cat, got)
            for k in on[p]:
                if not k.startswith("my-"): self.assertLessEqual(strategies.LEVEL[got[k]["risk"]], strategies.LEVEL[config.get("max_risk")]); self.assertNotEqual(got[k]["proof"], "failed")
        self.assertTrue(on["careful"]); self.assertLess(len(on["careful"]), len(on["bold"]))

    def test_own_choice_beats_the_profile(self):
        settings(profile="careful", swing=["auto", "-quiet", "rocket"], risk_pct={"Midcap": 2}); cat = strategies.catalogue(); on = strategies.chosen(cat, strategies.saved(cat))
        self.assertIn("rocket", on); self.assertNotIn("quiet", on); self.assertEqual(config.get("risk_pct")["Midcap"], 2); self.assertEqual(config.get("risk_pct")["Largecap"], .5)

    def test_own_strategy_does_not_replace_a_default(self):
        settings(); os.makedirs("strategies", exist_ok=True)
        with open("strategies/breakout.json", "w") as fh: json.dump({**json.loads(read("strategies", "breakout.json")), "name": "Mine"}, fh)
        cat = strategies.catalogue(); self.assertEqual(cat["my-breakout"]["name"], "Mine"); self.assertNotEqual(cat["breakout"]["name"], "Mine"); self.assertIn("my-breakout", strategies.chosen(cat, {})); os.remove("strategies/breakout.json")

    def test_changed_rules_need_a_new_test(self):
        settings(strategy_settings={"leader": {"max_days": 10}}); cat = strategies.catalogue(); self.assertNotIn("leader", strategies.saved(cat)); self.assertEqual(strategies.verdict("leader", "Midcap", False, None, False)[0], 0)

    def test_failed_and_unproven_get_no_size(self):
        settings(); got = strategies.saved(strategies.catalogue())
        self.assertEqual(strategies.verdict("gap", "Midcap", False, got["gap"], False)[0], 0); self.assertEqual(strategies.verdict("breakout", "Midcap", False, got["breakout"], False)[0], 0)
        self.assertEqual(strategies.verdict("leader", "Midcap", False, got["leader"], False)[0], 1); self.assertEqual(strategies.verdict("leader", "Midcap", True, got["leader"], False)[0], .5)


class OpenCalls(unittest.TestCase):
    def test_stop_rule_and_hold(self):
        settings(); up = list(np.linspace(50, 100, 300)); out = io.StringIO()
        def f(c): x = strategies.frame(rows(c)); return x
        data = {"Midcap": ({"UP": f(up), "STOPPED": f(up[:-5] + [80.0] * 5)}, {}, [])}; day = f(up)["d"][280]
        with unittest.mock.patch.object(strategies, "load", lambda: data), contextlib.redirect_stdout(out): strategies.open_calls([f"UP:leader:{day}:90", f"STOPPED:leader:{day}:90", f"GONE:leader:{day}:90"])
        a, b, c = out.getvalue().splitlines(); self.assertIn("HOLD", a); self.assertIn("EXIT: traded at or below the stop", b); self.assertIn("extra_stocks", c)


class Settings(unittest.TestCase):
    def test_bad_settings_are_caught(self):
        for bad in ({"buckets": ["Tiny"]}, {"risk_pct": {"Midcap": 20}}, {"risk_pct": {"Huge": 1}}, {"delivery": "gmail"}, {"capital": "lots"}, {"swing": "breakout"}, {"experimental": "yes"}, {"colour": 1}): self.assertTrue(config.check(bad), bad)
        self.assertEqual(config.check({}), {}); self.assertEqual(config.check({"swing": ["auto"], "capital": 100000}), {})

    def test_a_bad_setting_does_not_stop_the_run(self):
        settings(theme="pink", max_open_calls=5); self.assertEqual(config.get("theme"), "catppuccin"); self.assertEqual(config.get("max_open_calls"), 5)

    def test_broken_file_falls_back(self):
        with open("config.json", "w") as fh: fh.write("{oops")
        config._C = None
        with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(config.get("profile"), "balanced")
        settings()


class Prices(unittest.TestCase):
    def test_only_listed_demerger_is_rebased(self):
        r = rows([100.0] * 10 + [60.0] * 10)
        with unittest.mock.patch.object(mscan, "demergers", lambda: {"X": [r[10]["d"]]}): self.assertEqual(mscan.fix_jumps("X", r), [])
        self.assertAlmostEqual(r[0]["c"], 60)
        r = rows([100.0] * 10 + [50.0] * 10)
        with unittest.mock.patch.object(mscan, "demergers", dict): self.assertEqual(len(mscan.fix_jumps("X", r)), 1)
        self.assertAlmostEqual(r[0]["c"], 100)

    def test_an_ordinary_fall_is_left_alone(self):
        r = rows([100.0] * 10 + [82.0] * 10)
        with unittest.mock.patch.object(mscan, "demergers", dict): mscan.fix_jumps("X", r)
        self.assertEqual(r[0]["c"], 100)

    def test_missing_history_does_not_count_towards_breadth(self):
        bucket = next(iter(mscan.BUCKET_INDEX))
        with unittest.mock.patch.object(mscan, "series", return_value=[]):
            b = mscan.breadth([{"symbol": "X", "bucket": bucket}])[bucket]
        self.assertIsNone(b["a200"])
        self.assertEqual(b["coverage"]["reasons"], {"missing": 1})

    def test_missing_periods_stay_missing(self):
        self.assertEqual(mdata.aligned(["Mar 2021", "Mar 2023"], [1, 3], "Mar 2023", 3), [1, None, 3])
        self.assertIsNone(mdata.conversion([1, None, 1], [1, 1, 1]))
        today = dt.date(2024, 1, 30)
        self.assertIsNone(mdata.valuation([(today - dt.timedelta(days=1), 20), (today, None)], today)[0])


class Backtest(unittest.TestCase):
    ST = {**strategies.DEFAULT_STOP, "name": "t", "when": ["close > 0"], "exit": "close < 0", "max_days": 10, "stop_atr": 1, "max_stop_pct": 5}

    def frame(self, closes):
        f = strategies.frame(rows(closes)); f["at"] = np.arange(len(closes)); f["last_day"] = len(closes) - 1
        return f

    def test_enters_next_open_and_stops_out(self):
        c = [100.0] * 300; c[281:] = [90.0] * 19; f = self.frame(c); buy, sell, j, risk = backtest.trade(f, 279, self.ST, None)
        self.assertEqual((buy, j), (100.0, 281)); self.assertEqual(sell, 90.0)  # opened below the stop, so it fills at the open

    def test_unfinished_trades_are_left_out(self):
        self.assertIsNone(backtest.trade(self.frame([100.0] * 300), 295, self.ST, None))

    def test_stop_moves_only_after_the_rally(self):
        f = self.frame([100.] * 297 + [100., 105., 97.])
        f["low"][-2], f["high"][-2] = 96, 120
        t = lifecycle.replay(f, 296, self.ST, None, 90)
        self.assertEqual((t["exit_index"], t["exit"], t["stop"]), (299, 97, 100))
        self.assertAlmostEqual(t["realized_r"], -.3)

    def test_rule_exit_waits_for_the_next_open(self):
        f = self.frame([100.] * 300)
        f["open"][281], f["open"][283] = 105, 102
        t = backtest.trade(f, 280, dict(self.ST, exit_from_day=1), np.arange(300) == 282)
        self.assertEqual(t, (100, 102, 283, 2))

    def test_late_entries_count_in_value_but_not_win_rate(self):
        f = self.frame([100.] * 300)
        f["in"], f["turnover_cr"] = np.ones(300, bool), np.full(300, 1000.)
        days = f["d"]
        def trades():
            data = {"Largecap": ({"X": f}, dict.fromkeys(days, False), days)}
            return backtest.collect(data, {"test": self.ST}, days[297])["test"]
        f["close"][-1] = 105
        winner = trades()
        f["low"][-1] = 95
        loser = trades()
        self.assertEqual(backtest.stats(winner + loser)["trades"], 0)
        self.assertAlmostEqual(backtest.portfolio(winner, days, 0)[2], .5)
        self.assertAlmostEqual(backtest.portfolio(loser, days, 0)[2], -.24)

    def test_portfolio_adds_up(self):
        d = [dt.date(2024, 1, 1) + dt.timedelta(days=i) for i in range(366)]
        t = [{"d": d[0], "in": d[1], "out": d[100], "path": {d[i]: 1 + i / 100 for i in range(1, 101)}}]; cagr, fall, year = backtest.portfolio(t, d, 1)
        self.assertAlmostEqual(cagr, 10 - .04, delta=.25); self.assertLess(fall, .2)

    def test_proof(self):
        s = {"trades": 500, "avg": 1, "edge": .5, "edge_t": 2.5}; r = {"all": s, "to_2021": {"edge": .1}, "since_2022": {"edge": .1}}
        self.assertEqual(backtest.proof(r), "good"); self.assertEqual(backtest.proof({**r, "to_2021": {"edge": -1}}), "mixed"); self.assertEqual(backtest.proof({**r, "all": {**s, "edge": -1}}), "failed"); self.assertEqual(backtest.proof({**r, "all": {"trades": 20}}), "too few trades")


class Email(unittest.TestCase):
    def setUp(self):
        settings()
        for f in ("runlog.jsonl", "history.json"):
            if os.path.exists(f): os.remove(f)
        for f, x in (("history.json", "{}"), ("market.json", '{"indices": [], "breadth": {}, "regime": {}, "sectors": []}'), ("trend.png", "x"), ("stock_EXAMPLECO.png", "x")):
            with open(f, "w") as fh: fh.write(x)
        self.c = json.loads(read("guides", "examples", "B.json")); mail.ERR.clear()

    def errors(self):
        mail.ERR.clear(); mail.check(self.c, mail.problem_rows()); return " ".join(mail.ERR)

    def test_example_passes(self):
        self.assertEqual(self.errors(), ""); mail.report_html(self.c, []); self.assertEqual(mail.ERR, [])

    def test_report_must_agree_with_the_ledger(self):
        self.c["moves"][1]["line"] = "Keep the stop at ₹182."
        self.assertIn("contradicts", self.errors())

    def test_unsupported_number_is_refused(self):
        self.c["tiles"][0]["note"] = "42% above 200-day"
        self.assertIn("unsupported number", self.errors())

    def test_failed_mail_never_opens_a_position(self):
        with tempfile.TemporaryDirectory() as tmp, unittest.mock.patch.object(config, "PATH", os.path.join(tmp, "config.json")):
            os.makedirs("out", exist_ok=True)
            for name in ("out/email.txt", "out/report.html"):
                with open(name, "w") as fh: fh.write("sample")
            run = delivery.generate(dict(date=str(dt.date.today()), subject="Evening scan", task="B"), ["out/email.txt"])
            delivery.transition(run, "approve")
            delivery.transition(run, "send-ready")
            delivery.transition(run, "failed", "timeout")
            self.assertEqual(history.emails(), [])
            delivery.transition(run, "retry", "--verified-unsent")
            delivery.transition(run, "send-ready")
            for _ in range(2): delivery.transition(run, "delivered", "receipt")
            self.assertEqual(len(history.emails()), 1)
            with self.assertRaises(ValueError): delivery.transition(run, "send-ready")

    def test_long_text_is_refused(self):
        self.c["why"] = "word " * 40; self.assertIn("why is 40 words", self.errors())

    def test_hidden_problem_is_refused(self):
        self.c["steps"][3] = {"name": "Shortlist", "status": "partial", "note": "x"}; self.assertIn("problems are logged", self.errors())

    def test_no_look_back_is_refused(self):
        os.remove("history.json"); self.assertIn("look back", self.errors())

    def test_unsafe_links_are_refused(self):
        self.c["know"][0]["url"] = "javascript:alert(1)"; self.assertIn("link", self.errors())

    def test_gmail_safe_and_escaped(self):
        self.assertEqual(self.errors(), "")
        self.c["moves"][0]["line"] = "<script>alert(1)</script>"; h = mail.email_html(self.c, mail.Images(True), [])
        self.assertIsNone(re.search(r"background\s*:", h)); self.assertNotIn("<script", h); self.assertNotIn("<svg", h)

    def test_next_run_can_read_the_email(self):
        self.assertEqual(self.errors(), "")
        t = mail.email_text(self.c, [{"kind": "broken", "key": "x-late", "what": "a | b", "auto": False}])
        p = history.sections(t); self.assertEqual(len(history.table(p["LEDGER"])), 2); self.assertEqual(history.table(p["RUN LOG"])[0][1], "x-late")


class Themes(unittest.TestCase):
    def test_every_theme_is_readable(self):
        import theme
        for n in theme.THEMES:
            with unittest.mock.patch.object(config, "get", lambda k, n=n: n): importlib.reload(theme)
            for bg in (theme.PAGE, theme.CARD): self.assertGreaterEqual(theme.contrast(theme.MUTED, bg), 4.5, n)
            self.assertGreaterEqual(theme.contrast(theme.LINK, theme.CARD), 4.5, n)
            for k, (bg, fg) in theme.TONE.items(): self.assertGreaterEqual(theme.contrast(fg, bg), 4.5, f"{n} {k}"); self.assertGreaterEqual(theme.contrast(theme.INK, bg), 4.5, f"{n} {k}")
            for c in (theme.GOOD, theme.BAD, theme.WARN, theme.INFO): self.assertGreaterEqual(theme.contrast(c, theme.CARD), 3, n)
        self.assertEqual(set(theme.THEMES), config.CHOICES["theme"]); importlib.reload(theme)


if __name__ == "__main__":
    unittest.main()
