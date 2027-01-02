"""Runs the swing strategies and long-term screens over NSE stocks. This looks at prices; checking the business comes later.

  python3 strategies.py scan            fresh swing triggers for every strategy in use, and names close to a trigger
  python3 strategies.py open SYM:STRATEGY:DATE:INITIAL_STOP ...   for calls already made (DATE = the signal day): stop hit? exit rule met? time up?
  python3 strategies.py longterm [N]    long-term shortlist: price rules of each screen in use, check fundamentals on the top 2N by price and show N (default 6)
  python3 strategies.py scorecard       closed and unrealized R by strategy from delivered call replays
  python3 strategies.py list            every strategy and screen with its risk, reward and proof, and whether it is in use
  python3 strategies.py show NAME       its rules, evidence and full test results
  python3 strategies.py add FILE.json   save a strategy or screen of your own (kept in your own folder, as my-<name>)
  python3 strategies.py backtest [--full] [--since 2016-01-01] [NAME ...]   save candidate results for review. --full uses every NSE stock since 2016 and is the fair test (450 MB download, 10 minutes or more)

Each one is a small JSON file; see strategies/README.md. Signals use only data up to the signal day; entry uses a qualifying open within five sessions.
"""
import ast, datetime as dt, json, math, os, re, sys

import numpy as np

import calls, config, lifecycle, mscan, runlog

STATS = os.path.join(mscan.ROOT, "data", "strategy_stats.json")
COST = 0.4  # % per round trip: brokerage, STT, slippage
DEFAULT_STOP = {"stop_atr": 2.5, "max_stop_pct": 10, "exit_from_day": 6, "first_day_only": False, "max_days": 40, "confirm": ""}
FIELDS = {"name", "why", "when", "exit", "evidence", "experimental", *DEFAULT_STOP}
SCREEN = {"max_days": 250, "stop_atr": 1e6, "max_stop_pct": 95, "exit_from_day": 1, "first_day_only": False, "exit": "", "confirm": ""}  # a long-term screen is tested as: buy, hold a year, no stop
SCREEN_FIELDS = {"name", "why", "price", "sort", "numbers", "evidence", "experimental"}
LEVEL = {"low": 1, "medium": 2, "high": 3}
PROOF = ["good", "mixed", "weak", "too few trades", "not tested", "failed"]  # best first
WINDOWED = {"sma": "close", "ema": "close", "avg_volume": "volume", "max_high": "high", "min_low": "low", "max_close": "close", "min_close": "close", "rsi": "close", "atr": "range", "return": "close"}
PLAIN = ("open", "high", "low", "close", "volume", "momentum_rank", "strength_rank", "volatility_rank", "turnover_cr")


class Rules:
    """Reads a rule such as "close > 1.02 * sma50[3]" without ever running it as code. x[3] means x three sessions earlier."""
    CMP = {ast.Gt: np.greater, ast.GtE: np.greater_equal, ast.Lt: np.less, ast.LtE: np.less_equal}
    OPS = {ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply, ast.Div: np.divide}
    FUN = {"abs": np.abs, "min": np.minimum, "max": np.maximum}

    def __init__(self, f):
        self.f = f

    def series(self, n):
        if n not in self.f:
            m = re.fullmatch(r"(sma|ema|avg_volume|max_high|min_low|max_close|min_close|rsi|atr|return)(\d{1,3})", n)
            if not m or not 1 <= int(m[2]) <= 252:
                raise ValueError(f"unknown name '{n}'. Use {', '.join(PLAIN)}, or one of {', '.join(WINDOWED)} with a number of days, such as sma50")
            k, w = m[1], int(m[2]); c, h, l, v = (self.f[x] for x in ("close", "high", "low", "volume"))
            if k == "ema":
                x = np.empty(len(c)); x[0] = c[0]
                for i in range(1, len(c)):
                    x[i] = x[i - 1] + (c[i] - x[i - 1]) * 2 / (w + 1)
            elif k == "rsi":
                d = np.diff(c, prepend=c[0]); up, dn = roll(np.maximum(d, 0), w), roll(np.maximum(-d, 0), w); x = 100 * up / np.maximum(up + dn, 1e-9)
            elif k == "atr":
                pc = shift(c, 1); x = roll(np.nanmax([h - l, abs(h - pc), abs(l - pc)], axis=0), w)
            elif k == "return":
                x = (c / shift(c, w) - 1) * 100
            else:
                x = roll({"sma": c, "avg_volume": v, "max_high": h, "min_low": l, "max_close": c, "min_close": c}[k], w, np.max if "max" in k else np.min if "min" in k else np.mean)
            self.f[n] = x
        return self.f[n]

    def value(self, e):
        if isinstance(e, ast.Constant) and isinstance(e.value, (int, float)):
            return e.value
        if isinstance(e, ast.Name):
            return self.series(e.id)
        if isinstance(e, ast.Subscript) and isinstance(e.value, ast.Name) and isinstance(e.slice, ast.Constant) and isinstance(e.slice.value, int) and 0 < e.slice.value <= 252:
            return shift(self.series(e.value.id), e.slice.value)
        if isinstance(e, ast.BinOp) and type(e.op) in self.OPS:
            return self.OPS[type(e.op)](self.value(e.left), self.value(e.right))
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub):
            return -self.value(e.operand)
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id in self.FUN and len(e.args) == (1 if e.func.id == "abs" else 2) and not e.keywords:
            return self.FUN[e.func.id](*(self.value(x) for x in e.args))
        raise ValueError(f"cannot use '{ast.unparse(e)}' in a rule")

    def test(self, rule):
        e = ast.parse(rule, mode="eval").body
        if not isinstance(e, ast.Compare) or len(e.ops) != 1 or type(e.ops[0]) not in self.CMP:
            raise ValueError(f"'{rule}' is not a comparison with >, >=, < or <=")
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.broadcast_to(self.CMP[type(e.ops[0])](self.value(e.left), self.value(e.comparators[0])), len(self.f["close"]))


def problems(st):
    """What is wrong with a strategy or screen, as a list."""
    import mdata
    screen = "price" in st; need = ("name", "why", "price", "sort") if screen else ("name", "why", "when", "exit")
    bad = [f"unknown field: {k}" for k in st if k not in (SCREEN_FIELDS if screen else FIELDS)] + [f"missing: {k}" for k in need if not st.get(k)]
    if bad:
        return bad
    fake = {k: np.linspace(10, 20, 300) for k in PLAIN}
    for r in st["price"] if screen else [*st["when"], st["exit"]]:
        try:
            Rules(fake).test(r)
        except (ValueError, SyntaxError) as e:
            bad.append(f"rule '{r}': {e}")
    if screen:
        try:
            Rules(fake).value(ast.parse(st["sort"], mode="eval").body)
        except (ValueError, SyntaxError) as e:
            bad.append(f"sort '{st['sort']}': {e}")
        for x in st.get("numbers", []):
            try:
                mdata.number_test(x["rule"], dict.fromkeys(mdata.NUMBERS, 1.0))
            except (ValueError, SyntaxError, KeyError, TypeError) as e:
                bad.append(f"number test {x}: {e}")
        return bad
    for k, lo, hi in (("stop_atr", .5, 10), ("max_stop_pct", 1, 30), ("max_days", 1, 250), ("exit_from_day", 1, 250)):
        v = st.get(k, DEFAULT_STOP[k])
        if not isinstance(v, (int, float)) or not lo <= v <= hi:
            bad.append(f"{k} must be a number between {lo} and {hi}")
    return bad


def catalogue(kind="strategies"):
    """Built-in ones, then the user's own as my-<file name>. The user's files never replace a built-in one, and updates never touch them. kind: strategies or screens."""
    out, screen = {}, kind == "screens"
    for folder, pre in ((os.path.join(mscan.ROOT, kind), ""), (config.home(kind), "my-")):
        for fn in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            if fn.endswith(".json"):
                key = pre + fn[:-5].removeprefix("my-")
                try:
                    with open(os.path.join(folder, fn), encoding="utf-8") as fh:
                        st = json.load(fh)
                    st = {**st, **config.get("screen_settings" if screen else "strategy_settings").get(key, {})}; bad = problems(st) if isinstance(st, dict) and ("price" in st) == screen else ["it belongs in the other folder" if isinstance(st, dict) else "not a JSON object"]
                except ValueError as e:
                    bad = [f"not valid JSON: {e}"]
                if bad:
                    print(f"NOTE {key} skipped: {'; '.join(bad)}"); runlog.problem(f"{key} was skipped: {'; '.join(bad)}", key=f"strategy-{key}-invalid", kind="broken"); continue
                out[key] = {**SCREEN, "when": st["price"], **st} if screen else {**DEFAULT_STOP, **st}
    return out


def chosen(cat, tested, kind="swing"):
    """The ones in use. "auto" takes every built-in that fits the user's max_risk, min_reward and experimental settings; a list takes exactly those.
    The user's own are always in, unless switched off with "-my-name" in the list."""
    pick = config.get(kind); auto = pick == "auto" or "auto" in pick; lab = lambda k: tested.get(k) or {}
    fits = lambda k: (LEVEL.get(lab(k).get("risk"), 9) <= LEVEL[config.get("max_risk")] and LEVEL.get(lab(k).get("reward"), 0) >= LEVEL[config.get("min_reward")]
                      and (lab(k).get("proof") in ("good", "mixed") and not cat[k].get("experimental") or config.get("experimental") and lab(k).get("proof") in ("good", "mixed", "weak")))
    return [k for k in cat if "-" + k not in pick and (k in pick or k.startswith("my-") or auto and fits(k))]


def labels(k, r):
    """One line on how risky, how rewarding and how well proven it is."""
    if not r:
        return "not tested yet"
    p = r.get("portfolio")
    return f"risk {r.get('risk', '?')}, reward {r.get('reward', '?')}, historical label {r['proof']}" + (f" (10-stock test portfolio: {p['cagr']:+.0f}% a year, worst fall {p['fall']:.0f}%, held {r['all']['days']} sessions on average)" if p else "")


def roll(x, n, f=np.mean):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = f(np.lib.stride_tricks.sliding_window_view(x, n), axis=1)
    return out


def shift(x, n):
    return np.concatenate([np.full(n, np.nan), x[:-n]]) if len(x) > n else np.full(len(x), np.nan)


def frame(rows):
    rows = [r for r in rows if r["o"] and r["h"] and r["l"] and r["c"]]
    if len(rows) < 260:
        return None
    f = {n: np.array([float(r[k]) for r in rows]) for n, k in (("open", "o"), ("high", "h"), ("low", "l"), ("close", "c"), ("volume", "v"))}
    c = f["close"]; R = Rules(f); R.series("atr14")
    sd = roll(np.diff(np.log(c), prepend=np.log(c[0])), 126, np.std)
    f["unsafe_sessions"] = {r["d"] for r in rows if r.get("quarantine") or r.get("src") in ("live", "extra")
                            or any(not math.isfinite(float(r[k])) or float(r[k]) <= 0 for k in ("o", "h", "l", "c"))}
    f.update(d=[r["d"] for r in rows], turnover_cr=roll(c * f["volume"], 20) / 1e7, mom=((c / shift(c, 126) - 1) + (c / shift(c, 252) - 1)) / 2 / np.maximum(sd, 1e-4), r63=c / shift(c, 63) - 1, sd=sd)
    return f


def add_ranks(fr):
    """momentum_rank, strength_rank and volatility_rank: 0 to 100 inside the size group, on the days the stock belongs to it."""
    n = max((f["at"][-1] for f in fr.values()), default=-1) + 1
    for key, name in (("mom", "momentum_rank"), ("r63", "strength_rank"), ("sd", "volatility_rank")):
        m = np.full((len(fr), n), np.nan)
        for r, f in enumerate(fr.values()):
            m[r, f["at"]] = np.where(f["in"], f[key], np.nan)
        ok = ~np.isnan(m); order = np.argsort(np.argsort(np.where(ok, m, np.inf), axis=0), axis=0)
        pct = np.where(ok, order / np.maximum(ok.sum(0) - 1, 1), np.nan) * 100
        for r, f in enumerate(fr.values()):
            f[name] = pct[r, f["at"]]


def fires(R, st):
    """On which days all its rules were true."""
    x = np.logical_and.reduce([R.test(r) for r in st["when"]])
    return x & ~np.concatenate([[False], x[:-1]]) if st["first_day_only"] else x


def plan(f, i, st):
    """Distance from entry to stop for a signal on day i."""
    return min(st["stop_atr"] * f["atr14"][i], st["max_stop_pct"] / 100 * f["close"][i])


def load():
    """{size group: (frames, days below the index's 200-day average, all days)} for today's index members."""
    uni = mscan.universe(); mscan.load_all(uni); out = {}
    for g in mscan.BUCKET_INDEX:
        fr = {u["symbol"]: frame(mscan.series(u["symbol"])) for u in uni if u["bucket"] == g}; fr = {s: f for s, f in fr.items() if f}
        days = sorted({d for f in fr.values() for d in f["d"]}); at = {d: i for i, d in enumerate(days)}
        for f in fr.values():
            f["at"] = np.array([at[d] for d in f["d"]]); f["in"] = np.ones(len(f["d"]), bool)
            f["last_day"] = len(days) - 1
            f["session_cutoff"] = mscan.last_session(mscan.meta()[1])
        add_ranks(fr); ix = mscan.series(mscan.BUCKET_INDEX[g]); c = np.array([r["c"] for r in ix]); s = roll(c, 200)
        out[g] = fr, {ix[i]["d"]: bool(c[i] < s[i]) for i in range(len(ix)) if not np.isnan(s[i])}, days
    return out


def fingerprint(st):
    """Everything that changes a strategy's trades. A saved test only counts while this is the same."""
    return [*st["when"], f"exit {st['exit'] or 'after the holding time'} from day {st['exit_from_day']}", f"stop {st['stop_atr']:g} ATR, max {st['max_stop_pct']:g}%", f"hold {st['max_days']}", f"first day only {bool(st['first_day_only'])}"]


def saved(cat):
    """Test results that still match the rules: ours, then the user's own."""
    out = {}
    for p in (STATS, config.home("strategy_stats.json")):
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                out.update({k: r for k, r in json.load(fh).get("results", {}).items() if k in cat and r["rules"] == fingerprint(cat[k])})
    return out


def backtest(names, since=dt.date(2016, 1, 1)):
    import backtest as B
    if "--official" in sys.argv:
        sys.exit("Published labels require review. Omit --official to save a candidate test.")
    full = "--full" in sys.argv; cat = {**catalogue(), **catalogue("screens")}; unknown = [n for n in names if n not in cat]
    if unknown:
        sys.exit(f"Nothing called {', '.join(unknown)}. There are: {', '.join(cat)}")
    out = B.run({k: cat[k] for k in names or cat}, since, full)
    path = config.home("long_test.json" if since.year < 2016 else "candidate_strategy_stats.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    show = out["results"]
    for r in show.values():
        r["stocks"] = "full market" if full else "today's members"
    with open(path, "w", encoding="utf-8") as fh: json.dump(out, fh, indent=1, ensure_ascii=False)
    b = out["benchmark"]; print(f"Tested on {out['stocks']}, {out['from']} to {out['through']}. {b['name']} ({b['from']} to {b['through']}, dividends: {b['dividends']}): {b['cagr']:+.1f}% a year, worst fall {b['fall']}%")
    missing = out.get("missing_regime_dates", [])
    if missing:
        print(f"Skipped {len(missing)} regime dates from {min(missing)} through {max(missing)}")
    print(f"Candidate results saved in {path}. Published labels unchanged.")
    for k, r in show.items(): results(k, r)


def results(k, r):
    print(f"\n{k}: {r['name']}. {labels(k, r)}")
    if "open" in r:
        print(f"  Open: {r['open']}, immature: {r['immature']}. Both excluded from closed-trade evidence.")
    if "ranked_policy" in r:
        print(f"  Ranked simulation: {r['ranked_policy']['fills']} fills. {r['ranked_policy']['basis']}")
    p = r.get("portfolio")
    if p: print(f"  200 random versions of that portfolio: {p['cagr_low']:+.1f}% to {p['cagr_high']:+.1f}% a year, worst fall up to {p['fall_worst']}%, typical worst year {p['worst_year']:+.1f}%")
    for g in ("all", "to_2021", "since_2022", "strong", "weak", *mscan.ALL_BUCKETS):
        x = r.get(g)
        if x: print(f"  {g:10} {x['trades']} trades" + (f", won {x['win']}%, average {x['avg']:+.2f}% against {x['market']:+.2f}% for its group on the same days (edge {x['edge']:+.2f}, SE {x.get('edge_se', 'n/a')}, t {x['edge_t']}, adjusted p {x.get('adjusted_p', 'n/a')}), average win {x['payoff']}x average loss, worst {x['worst']}%, held {x['days']} days" if "win" in x else ", too few to judge"))


def sizing_reviewed(k, tested=None):
    """Historical labels remain visible, but cannot size a changed simulation."""
    if tested is None:
        tested = saved(catalogue())
    r = tested.get(k) or {}
    return (r.get("lifecycle") == lifecycle.VERSION and r.get("reviewed") is True
            and r.get("proof") in ("good", "mixed", "weak"))


def verdict(k, bucket, weak, r, below):
    """May this strategy be traded in this size group now, and at what share of normal size? Decided by the test results and the user's settings."""
    if not r:
        return 0, f"not tested with these rules yet, run strategies.py backtest {k}"
    g, b = r["weak" if below else "strong"], r.get(bucket, {})
    if r["proof"] in ("failed", "too few trades") or r["proof"] == "weak" and not config.get("experimental"):
        return 0, f"{'it lost money or added nothing' if r['proof'] == 'failed' else 'its edge is not proven'} in our test"
    if g.get("trades", 0) < 50 or g["avg"] <= 0 or g["edge"] <= 0:
        return 0, "it did not work in this kind of market"
    if weak and config.get("weak_market") == "cash":
        return 0, "you chose cash in a weak market"
    size, why = 1.0, []
    for cut, no in ((weak and config.get("weak_market") == "small", "weak market"), (r["proof"] != "good", "its edge is not fully proven"), (b.get("edge", 0) <= 0, f"no edge in {bucket.lower()}s in our test")):
        if cut: size /= 2; why.append(no)
    return size, ("full size" if size == 1 else f"{size:g}x normal risk: " + " and ".join(why))


def scan():
    cat = catalogue(); tested = saved(cat); want = chosen(cat, tested); data, hits, close_ = load(), [], []
    industry = {u["symbol"]: u.get("industry", "") for u in mscan.universe()}; avoid = [a.lower() for a in config.get("avoid_sectors")]; skipped = []
    capital, risk_pct, cap = config.get("capital"), config.get("risk_pct"), config.get("max_position_pct"); breadth = mscan.breadth(mscan.universe())
    if not want:
        print("No strategy fits your settings (max_risk, min_reward, experimental). Loosen one, or list strategies by name in swing")
    for b, (fr, weak, days) in data.items():
        if not fr:
            runlog.problem(f"No price data for any {b} stock", key="no-prices", kind="broken"); print(f"{b}: no price data"); continue
        last = days[-1]; below = weak.get(last); br = breadth.get(b)
        if below is None or not br:
            print(f"{b}: no fresh index or breadth, no new entries")
            continue
        regime = mscan.regime(mscan.BUCKET_INDEX[b], br["a50"], br["a200"])["call"]
        if regime == "UNKNOWN":
            print(f"{b}: market regime unavailable, no new entries")
            continue
        w = regime == "RISK-OFF"
        print(f"{b}: index {'BELOW' if below else 'above'} its 200-day average on {last}; market is {'weak (RISK-OFF)' if w else 'not weak'}")
        for s, f in fr.items():
            if f["d"][-1] != last or f["turnover_cr"][-1] < mscan.MIN_ADTV[b] or f["close"][-1] < config.get("min_price"):
                continue
            c, R = f["close"], Rules(f); on = {k: fires(R, cat[k]) for k in want}; got = [(k, n) for k in want for n in (1, 2) if on[k][-n]]
            if got and any(a in industry.get(s, "").lower() for a in avoid):
                skipped.append(f"{s} ({industry[s]})"); continue
            for k, n in got:
                if n == 2:
                    if not on[k][-1]:
                        failed = [rule for rule in cat[k]["when"] if not R.test(rule)[-1]]
                        print(f"{s} ({k}): prior signal only, no new entry. Expired: {', '.join(failed) or 'first day only'}")
                    continue
                i = len(c) - n; st = cat[k]; risk = plan(f, i, st); size, note = verdict(k, b, w, tested.get(k), below); entry = c[i]
                blockers = mscan.call_blockers(s, b)
                if any(day >= f["d"][-252] for day in f.get("unsafe_sessions", ())):
                    blockers.append("unverified signal history")
                if not sizing_reviewed(k, tested):
                    blockers.append("lifecycle results pending review")
                if blockers:
                    size, note = 0, ", ".join(blockers)
                entry = round(float(entry), 2)
                stop = round(float(c[i] - risk), 2)
                if not 0 < stop < entry:
                    continue
                risk = entry - stop
                stop_pct = risk / entry * 100
                pct = math.floor(min(risk_pct[b] * size / stop_pct * 100, cap[b] * size) * 100) / 100
                if capital and capital * pct / 100 < entry:
                    pct, note = 0, "too dear for one share"
                r = tested.get(k) or {}
                hits.append({"symbol": s, "bucket": b, "industry": industry.get(s, ""), "strategy": k, "name": st["name"], "risk": r.get("risk", "?"), "reward": r.get("reward", "?"), "proof": r.get("proof", "not tested"), "signal_date": str(f["d"][i]), "close": round(c[-1], 2), "entry": round(entry, 2),
                             "no_chase_above": round(entry * 1.03, 2), "stop": round(entry - risk, 2), "stop_pct": round(stop_pct, 1), "t1_2r": round(entry + 2 * risk, 2), "t2_3r": round(entry + 3 * risk, 2), "size_pct": pct, "shares": int(capital * pct / 100 / entry) if capital else None, "size_note": note,
                             "exit_rule": st["exit"], "max_days": st["max_days"], "confirm": st["confirm"], "momentum_rank": round(float(np.nan_to_num(f["momentum_rank"][-1]))), "turnover_cr": round(f["turnover_cr"][-1], 1), "from_high_pct": round((c[-1] / f["high"][-253:-1].max() - 1) * 100, 1)})
            hc = c[-252:].max(); gap = (hc / c[-1] - 1) * 100
            if not got and 0 < gap <= 4 and c[-1] > R.series("sma50")[-1] > R.series("sma200")[-1] and f["momentum_rank"][-1] >= 60 and not mscan.call_blockers(s, b):
                close_.append({"symbol": s, "bucket": b, "price": round(c[-1], 2), "trigger": round(hc, 2), "gap_pct": round(gap, 1), "volume_needed_lakh": round(1.5 * f["volume"][-20:].mean() / 1e5, 1), "momentum_rank": round(float(f["momentum_rank"][-1]))})
    rank = lambda h: (h["size_pct"] == 0, PROOF.index(h["proof"]), -LEVEL.get(h["reward"], 0), -h["size_pct"])
    one = {}  # a stock that fired on several strategies is one idea: keep the best proven one, list them all
    for h in sorted(hits, key=rank):
        one.setdefault(h["symbol"], {**h, "all_strategies": []})["all_strategies"].append(h["strategy"])
    hits = sorted(one.values(), key=lambda h: (*rank(h)[:3], -h["momentum_rank"])); close_.sort(key=lambda h: h["gap_pct"])
    with open("triggers.json", "w", encoding="utf-8") as fh: json.dump({"triggers": hits, "close": close_}, fh, indent=1)
    print("\nStrategies in use, and how each tested")
    for k in want: print(f"  {k}: {cat[k]['name']}. {labels(k, tested.get(k))}")
    print(f"\nFRESH TRIGGERS, latest session: {len(hits)} stocks (triggers.json). Passing here is only step one: flags and the business check come next")
    for h in hits:
        size = "watch only" if not h["size_pct"] else f"{h['size_pct']}% of capital" + (f", {h['shares']} share{'s' * (h['shares'] != 1)}" if capital and h["shares"] else ", too dear for one share at this size" if capital else "")
        print(f"  {h['symbol']} ({h['bucket']}, {h['industry'] or 'industry n/a'}) | {', '.join(dict.fromkeys(h['all_strategies']))} | risk {h['risk']}, reward {h['reward']} | signal {h['signal_date']}, close {h['close']} | buy near {h['entry']}, not above {h['no_chase_above']} | stop {h['stop']} (-{h['stop_pct']}%) | 2R {h['t1_2r']} | {size} ({h['size_note']}) | leave when {h['exit_rule']} or after {h['max_days']} sessions | momentum rank {h['momentum_rank']}"
              + (f" | {h['confirm']}" if h["confirm"] else ""))
    if skipped: print(f"Left out because of avoid_sectors: {', '.join(skipped)}")
    print(f"\nCLOSE TO A BREAKOUT (needs a close above the trigger on the volume shown): {len(close_)}")
    for h in close_[:15]:
        print(f"  {h['symbol']} ({h['bucket']}) | {h['price']}, trigger {h['trigger']} ({h['gap_pct']}% away), {h['volume_needed_lakh']} lakh shares | momentum rank {h['momentum_rank']}")


def replay_problem(f, day):
    """Do not turn a feed gap or disputed price into an exit or fill."""
    start = f["d"].index(day)
    if any(d >= day for d in f.get("unsafe_sessions", ())):
        return "unverified call history"
    dates = f["d"][start:]
    if dates != sorted(set(dates)):
        return "duplicate or unordered session"
    if "at" in f and any(int(b) != int(a) + 1 for a, b in zip(f["at"][start:], f["at"][start + 1:])):
        return "missing session"
    if "session_cutoff" in f:
        hol = mscan.meta()[1]
        if not any(h.year == f["session_cutoff"].year for h in hol):
            return "holiday calendar missing"
        if dates[-1] != f["session_cutoff"] or not set(mscan.sessions_after(day, f["session_cutoff"], hol)).issubset(dates):
            return "stale or missing sessions"
    return None


def open_calls(items):
    cat, data = catalogue(), load()
    ledger, originals = calls.ledger()
    out = []
    for item in dict.fromkeys(items):
        try:
            sym, k, day, stop = item.split(":"); sym = sym.upper(); day = dt.date.fromisoformat(day); stop = float(stop)
        except ValueError:
            sys.exit(f"Cannot read {item}. Write it as SYM:STRATEGY:YYYY-MM-DD:INITIAL_STOP")
        f = next((fr[sym] for fr, _, _ in data.values() if sym in fr), None); st = cat.get(k)
        if not f or not st:
            print(f"{sym}: {'not in the stocks you scan, so add it to extra_stocks or check it by hand' if not f else 'no strategy called ' + k}"); runlog.problem(f"Open call {item} could not be checked", key="open-call-unchecked"); continue
        if day not in f["d"]:
            print(f"{sym}: call session missing, check by hand")
            runlog.problem(f"Missing call session for {item}", key="open-call-unchecked")
            continue
        problem = replay_problem(f, day)
        if problem:
            print(f"{sym}: {problem}, check by hand")
            runlog.problem(f"{item}: {problem}", key="open-call-unchecked")
            continue
        row = ledger.get((sym, k, str(day)))
        if row and len(row) > 9:
            try:
                stop = float(row[9])
            except ValueError:
                runlog.problem(f"Invalid original stop for {item}", key="open-call-unchecked")
                continue
        if not math.isfinite(stop) or stop <= 0:
            runlog.problem(f"Invalid original stop for {item}", key="open-call-unchecked")
            continue
        leave = Rules(f).test(st["exit"]) if st["exit"] else None
        call = lifecycle.replay(f, f["d"].index(day), st, leave, stop)
        call.update(symbol=sym, strategy=k, called=str(day), asof=str(f["d"][-1]), rules=fingerprint(st))
        if row:
            try:
                calls.record(call, row, originals.get((sym, k, str(day))))
            except ValueError as exc:
                print(f"{sym}: {exc}")
                runlog.problem(f"{item}: {exc}", key="open-call-unchecked")
                continue
        out.append(call)
        why = {"open": "HOLD", "pending": "PENDING", "closed": "EXIT: " + str(call["reason"]),
               "cancelled": "CANCEL: " + str(call["reason"])}[call["status"]]
        if call["reason"] == "stop":
            why = "EXIT: traded at or below the stop"
        if call.get("next_exit"):
            why = "EXIT queued for next open"
        print(f"{sym} ({k}): {why} | simulated fill {call['fill']}, stop {call['stop']}, exit {call['exit']} | close {f['close'][-1]:.2f} on {f['d'][-1]}")
    with open("open_calls.json", "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, allow_nan=False)
    return out


def longterm(n=6):
    import contextlib, io, mdata
    cat = catalogue("screens"); tested = saved(cat); want = chosen(cat, tested, "long_term"); data, out = load(), []
    avoid = [a.lower() for a in config.get("avoid_sectors")]; no = {u["symbol"] for u in mscan.universe() if any(a in u.get("industry", "").lower() for a in avoid)}
    if not want:
        print("No long-term screen fits your settings (max_risk, min_reward, experimental). Loosen one, or list screens by name in long_term")
    print(f"Price-only backtests. Fundamentals checked for at most {2 * n} price-ranked stocks per screen, showing up to {n}.")
    for k in want:
        st, xs = cat[k], []
        for b, (fr, _, _) in data.items():
            for s, f in fr.items():
                if s not in no and f["turnover_cr"][-1] >= mscan.MIN_ADTV[b] and len(f["close"]) >= 300:
                    R = Rules(f)
                    if not fires(R, st)[-1]:
                        continue
                    if blockers := mscan.call_blockers(s, b):
                        print(f"  {s}: excluded from {k} due to {', '.join(blockers)}")
                        continue
                    rank = R.value(ast.parse(st["sort"], mode="eval").body)[-1]
                    if np.isfinite(rank):
                        xs.append((float(rank), s, b, f["d"][-1], blockers))
        xs.sort(reverse=True)
        print(f"\n{k.upper()}: {st['name']}. {labels(k, tested.get(k))}\n  {len(xs)} pass on price; checking the numbers of {min(n * 2, len(xs))}")
        for _, s, b, session, blockers in xs[:n * 2]:
            if s not in mdata.METRICS:
                with contextlib.redirect_stdout(io.StringIO()):
                    mdata.fund([s])
            if s in mdata.METRICS:
                metrics = mdata.METRICS[s]
                ok, t, miss = mdata.score(st, metrics)
                out.append({"style": k, "symbol": s, "bucket": b, "passed": ok, "tests": t, "misses": miss,
                            "as_of": mdata.NOW.date().isoformat(), "price_session": str(session), "price_blockers": blockers,
                            "filing": metrics["filing"], "lender": metrics["lender"],
                            "review_gaps": mdata.review_gaps(metrics), "numbers": mdata.numbers(metrics)})
            else:
                print(f"  {s}: fundamentals unavailable, excluded")
        for r in sorted((r for r in out if r["style"] == k), key=lambda r: -r["passed"] / max(r["tests"], 1))[:n]:
            print(f"  {r['symbol']} ({r['bucket']}) passes {r['passed']} of {r['tests']}" + (f"; misses {', '.join(r['misses'])}" if r["misses"] else ""))
            if r["review_gaps"]:
                print("    Research only. Review needed: " + ", ".join(r["review_gaps"]))
    with open("longterm.json", "w", encoding="utf-8") as fh: json.dump(out, fh, indent=1)
    print("\nA pass here is a reason to read the company, not to buy it. Saved in longterm.json")


def listing():
    print(f"Your settings: max_risk {config.get('max_risk')}, min_reward {config.get('min_reward')}, experimental {config.get('experimental')}")
    for kind, setting, head in (("strategies", "swing", "SWING STRATEGIES"), ("screens", "long_term", "LONG-TERM SCREENS (only the price rules can be tested, not the company numbers)")):
        cat = catalogue(kind); t = saved(cat); on = chosen(cat, t, setting); print(f"\n{head}")
        for k, st in cat.items(): print(f"  {'ON ' if k in on else 'off'} {k}: {st['name']}{' [experimental]' if st.get('experimental') else ''}. {st['why']}\n        {labels(k, t.get(k))}")


def show(name):
    cat = {**catalogue(), **catalogue("screens")}; st = cat.get(name) or sys.exit(f"Nothing called {name}. There are: {', '.join(cat)}")
    print(f"{name}: {st['name']}\n{st['why']}\nEvidence: {st.get('evidence', 'none given')}\nRules:\n  " + "\n  ".join(fingerprint(st)) + "".join(f"\n  number test: {x['label']} ({x['rule']})" for x in st.get("numbers", [])))
    r = saved(cat).get(name); results(name, r) if r else print("Not tested with these rules yet")


def add(path):
    st = json.load(open(path, encoding="utf-8")); bad = problems(st)
    if bad:
        sys.exit("Not added:\n- " + "\n- ".join(bad))
    name = re.sub(r"[^a-z0-9]+", "-", os.path.basename(path)[:-5].lower()).strip("-").removeprefix("my-"); dst = config.home("screens" if "price" in st else "strategies", name + ".json")
    os.makedirs(os.path.dirname(dst), exist_ok=True); json.dump(st, open(dst, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"Saved as my-{name} in {dst}. Now run: strategies.py backtest my-{name}")


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x not in ("--official", "--full")]; since = dt.date(2016, 1, 1)
    if "--since" in a:
        i = a.index("--since")
        try: since = dt.date.fromisoformat(a[i + 1]); del a[i:i + 2]
        except (IndexError, ValueError): sys.exit("--since needs a date such as 1996-01-01")
    runlog.track("strategies", a)
    if a[:1] == ["backtest"]:
        backtest(a[1:], since)
    elif a == ["scan"]:
        scan()
    elif a[:1] == ["open"] and len(a) > 1:
        open_calls(a[1:])
    elif a == ["scorecard"]:
        print(json.dumps(calls.scorecard(), indent=1))
    elif a == ["list"]:
        listing()
    elif a[:1] == ["show"] and len(a) == 2:
        show(a[1])
    elif a[:1] == ["add"] and len(a) == 2:
        add(a[1])
    elif a[:1] == ["longterm"] and (len(a) == 1 or a[1].isdigit()):
        longterm(int(a[1]) if len(a) > 1 else 6)
    else:
        sys.exit(__doc__)
