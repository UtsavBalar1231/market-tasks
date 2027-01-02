"""Screens for several strategies over the same 400 stocks. Prices only; the business checks come after.

  python3 strategies.py scan            swing triggers of the last 2 sessions for every strategy you chose, and names close to a trigger
  python3 strategies.py longterm [N]    long-term shortlist: price screen for each style you chose, then Screener's numbers on the best N (default 6) per style
  python3 strategies.py list            every strategy, built-in and your own: its rules, whether it is on, how it tested
  python3 strategies.py add FILE.json   save a strategy of your own (kept in ~/.chartmunshi/strategies, as my-<name>)
  python3 strategies.py backtest [NAME ...]   test strategies on all history since 2016 against random stocks from the same list

A strategy is a small JSON file; see strategies/README.md. Signals use only data up to the signal day; the trade starts at the next day's open. Built-in rules were fixed before testing, not tuned to the results.
"""
import ast, datetime as dt, json, os, random, re, sys

import numpy as np

import config, mscan, runlog

STATS = os.path.join(mscan.ROOT, "data", "strategy_stats.json")
COST = 0.4  # % per round trip: brokerage, STT, slippage
DEFAULT_STOP = {"stop_atr": 2.5, "max_stop_pct": 10, "exit_from_day": 6, "first_day_only": False, "max_days": 40, "confirm": ""}
FIELDS = {"name", "why", "when", "exit", *DEFAULT_STOP}
WINDOWED = {"sma": "close", "ema": "close", "avg_volume": "volume", "max_high": "high", "min_low": "low", "max_close": "close", "min_close": "close", "rsi": "close", "atr": "range", "return": "close"}
PLAIN = ("open", "high", "low", "close", "volume", "momentum_rank", "strength_rank", "turnover_cr")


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
    """What is wrong with a strategy file, as a list."""
    bad = [f"unknown field: {k}" for k in st if k not in FIELDS] + [f"missing: {k}" for k in ("name", "why", "when", "exit") if not st.get(k)]
    if bad:
        return bad
    n = 300; fake = {k: np.linspace(10, 20, n) for k in PLAIN}
    for r in [*st["when"], st["exit"]]:
        try:
            Rules(fake).test(r)
        except (ValueError, SyntaxError) as e:
            bad.append(f"rule '{r}': {e}")
    for k, lo, hi in (("stop_atr", .5, 10), ("max_stop_pct", 1, 25), ("max_days", 1, 250)):
        if not lo <= st.get(k, DEFAULT_STOP[k]) <= hi:
            bad.append(f"{k} must be between {lo} and {hi}")
    return bad


def catalogue():
    """Built-in strategies, then the user's own as my-<file name>. The user's files never replace a built-in one, and updates never touch them."""
    out = {}
    for folder, pre in ((os.path.join(mscan.ROOT, "strategies"), ""), (config.home("strategies"), "my-")):
        for fn in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            if fn.endswith(".json"):
                key = pre + fn[:-5].removeprefix("my-")
                try:
                    st = json.load(open(os.path.join(folder, fn), encoding="utf-8")); bad = problems(st)
                except ValueError as e:
                    bad = [f"not valid JSON: {e}"]
                if bad:
                    print(f"NOTE strategy {key} skipped: {'; '.join(bad)}"); runlog.problem(f"Strategy {key} was skipped: {'; '.join(bad)}", key=f"strategy-{key}-invalid", kind="broken"); continue
                out[key] = {**DEFAULT_STOP, **st, **(config.get("strategy_settings").get(key, {}))}
    return out


def chosen(cat):
    """Built-in ones the user picked, plus all of their own unless switched off with "-my-name" in the swing setting."""
    pick = config.get("swing")
    return [k for k in cat if k in pick or k.startswith("my-") and "-" + k not in pick]


SWING = {}


def roll(x, n, f=np.mean):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = f(np.lib.stride_tricks.sliding_window_view(x, n), axis=1)
    return out


def shift(x, n):
    return np.concatenate([np.full(n, np.nan), x[:-n]]) if len(x) > n else np.full(len(x), np.nan)


def frame(sym):
    rows = [r for r in mscan.series(sym) if r["o"] and r["h"] and r["l"] and r["c"]]
    if len(rows) < 260:
        return None
    f = {n: np.array([float(r[k]) for r in rows]) for n, k in (("open", "o"), ("high", "h"), ("low", "l"), ("close", "c"), ("volume", "v"))}
    c = f["close"]; R = Rules(f)
    for n in ("atr14", "sma5", "sma50", "sma200", "max_high252", "max_close252", "avg_volume20"):
        R.series(n)
    sd = roll(np.nan_to_num(np.diff(np.log(c), prepend=np.log(c[0]))), 126, np.std)
    f.update(d=[r["d"] for r in rows], turnover_cr=roll(c * f["volume"], 20) / 1e7, mom=((c / shift(c, 126) - 1) + (c / shift(c, 252) - 1)) / 2 / np.maximum(sd, 1e-4), r63=c / shift(c, 63) - 1)
    return f


def signals(f):
    """{strategy: on which days all its rules were true}, and the exit days."""
    R, out = Rules(f), {}
    for k, st in SWING.items():
        x = np.logical_and.reduce([R.test(r) for r in st["when"]])
        if st["first_day_only"]:
            x = x & ~np.concatenate([[False], x[:-1]])
        out[k] = x; f["exit:" + k] = R.test(st["exit"])
    return out


def plan(f, i, k):
    """Distance from entry to stop for a signal on day i."""
    return min(SWING[k]["stop_atr"] * f["atr14"][i], SWING[k]["max_stop_pct"] / 100 * f["close"][i])


def trade(f, i, k):
    """(% after costs, R, days) of buying at the next open. Leaves at the stop, on the strategy's exit rule, or when its time is up."""
    st, n = SWING[k], len(f["close"]); end = i + st["max_days"]
    if end >= n:
        return None
    buy = f["open"][i + 1]; risk = plan(f, i, k); stop = buy - risk
    if not (risk > 0 and buy > 0) or buy > f["close"][i] * 1.03:
        return None
    for j in range(i + 1, end + 1):
        if f["low"][j] <= stop:
            px = min(stop, f["open"][j]); break
        if j >= i + st["exit_from_day"] and f["exit:" + k][j]:
            px = f["close"][j]; break
    else:
        px = f["close"][end]; j = end
    pct = (px / buy - 1) * 100 - COST
    return pct, pct / (risk / buy * 100), j - i


def ranks(frames, key):
    """Percentile of key inside the bucket for every stock and day."""
    days = sorted({d for f in frames.values() for d in f["d"]}); at = {d: i for i, d in enumerate(days)}
    m = np.full((len(frames), len(days)), np.nan)
    for r, f in enumerate(frames.values()):
        m[r, [at[d] for d in f["d"]]] = f[key]
    ok = ~np.isnan(m); order = np.argsort(np.argsort(np.where(ok, m, np.inf), axis=0), axis=0)
    pct = np.where(ok, order / np.maximum(ok.sum(0) - 1, 1), np.nan)
    return {s: pct[r, [at[d] for d in f["d"]]] for r, (s, f) in enumerate(frames.items())}


def load(only=None):
    cat = catalogue(); SWING.clear(); SWING.update({k: cat[k] for k in (only or chosen(cat)) if k in cat})
    uni = mscan.universe(); mscan.load_all(uni); out = {}
    for b in mscan.BUCKET_INDEX:
        fr = {u["symbol"]: frame(u["symbol"]) for u in uni if u["bucket"] == b}
        fr = {s: f for s, f in fr.items() if f}
        mom, rs = ranks(fr, "mom"), ranks(fr, "r63")
        ix = mscan.series(mscan.BUCKET_INDEX[b]); c = np.array([r["c"] for r in ix]); s2 = roll(c, 200)
        weak = {r["d"]: bool(c[i] < s2[i]) for i, r in enumerate(ix) if not np.isnan(s2[i])}
        for s, f in fr.items():
            f["momentum_rank"], f["strength_rank"] = mom[s] * 100, rs[s] * 100
        out[b] = fr, {s: signals(f) for s, f in fr.items()}, weak, mom
    return out


def stats(t):
    if len(t) < 30:
        return {"trades": len(t)}
    f = float
    p = np.array([x[0] for x in t]); r = np.array([x[1] for x in t]); b = np.array([x[3] for x in t])
    return {"trades": len(t), "win": round(f((p > 0).mean()) * 100), "avg": round(f(p.mean()), 2), "avg_r": round(f(r.mean()), 2), "median": round(float(np.median(p)), 2), "random": round(f(b.mean()), 2), "edge": round(f((p - b).mean()), 2),
            "edge_t": round(f((p - b).mean() / ((p - b).std() / len(t) ** .5)), 1), "payoff": round(f(p[p > 0].mean() / -p[p <= 0].mean()), 2), "worst": round(f(p.min()), 1), "days": round(float(np.mean([x[2] for x in t])))}


def saved():
    """Test results: ours for the built-in strategies, the user's for their own and for any built-in they changed and retested."""
    out = {}
    for p in (STATS, config.home("strategy_stats.json")):
        if os.path.exists(p):
            out.update(json.load(open(p))["strategies"])
    return out


def backtest(names, since=dt.date(2016, 1, 1)):
    cat = catalogue(); names = names or list(cat); unknown = [n for n in names if n not in cat]
    if unknown:
        sys.exit(f"No strategy called {', '.join(unknown)}. There are: {', '.join(cat)}")
    random.seed(7); data = load(names); res = {k: [] for k in SWING}
    for b, (fr, sg, weak, _) in data.items():
        where = {s: {d: i for i, d in enumerate(f["d"])} for s, f in fr.items()}; pool = list(fr)
        for s, f in fr.items():
            for k in SWING:
                last = -1
                for i in np.flatnonzero(sg[s][k]):
                    d = f["d"][i]
                    if i <= last or d < since or d not in weak or f["turnover_cr"][i] < mscan.MIN_ADTV[b]:
                        continue
                    t = trade(f, i, k)
                    if not t:
                        continue
                    last = i + t[2]
                    base = []  # random stocks from the same list, same day, same exits
                    for q in random.sample(pool, min(25, len(pool))):
                        j = where[q].get(d)
                        if j is not None and j > 210 and fr[q]["turnover_cr"][j] >= mscan.MIN_ADTV[b]:
                            z = trade(fr[q], j, k)
                            base += [z[0]] if z else []
                        if len(base) == 5: break
                    if base:
                        res[k].append((*t, float(np.mean(base)), d, b, weak[d]))
    out = {"tested": str(dt.date.today()), "from": str(since), "cost_pct": COST, "strategies": {}}
    for k, t in res.items():
        out["strategies"][k] = {"name": SWING[k]["name"], "rules": [*SWING[k]["when"], "exit: " + SWING[k]["exit"]], "all": stats(t), "to_2021": stats([x for x in t if x[4].year <= 2021]), "since_2022": stats([x for x in t if x[4].year >= 2022]),
                                "weak": stats([x for x in t if x[6]]), "strong": stats([x for x in t if not x[6]]), **{b: stats([x for x in t if x[5] == b]) for b in data}}
    own = "--official" not in sys.argv
    path = config.home("strategy_stats.json") if own else STATS
    if own:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        old = json.load(open(path))["strategies"] if os.path.exists(path) else {}
        out["strategies"] = {**old, **out["strategies"]}
    json.dump(out, open(path, "w"), indent=1, ensure_ascii=False)
    for k, r in ((k, out["strategies"][k]) for k in names):
        print(f"\n{k}: {r['name']}")
        for g in ("all", "to_2021", "since_2022", "strong", "weak", *data):
            x = r[g]
            print(f"  {g:10} {x['trades']} trades" + (f", won {x['win']}%, average {x['avg']:+.2f}% against {x['random']:+.2f}% for random (edge {x['edge']:+.2f}, t {x['edge_t']}), win/loss size {x['payoff']}, worst {x['worst']}%, {x['days']} days" if "win" in x else ", too few to judge"))


def verdict(k, bucket, weak, st, below):
    """May this strategy be traded in this bucket now, and at what size? Decided by the test results and the user's settings."""
    if not st:
        return 0, f"watch only: not tested yet, run strategies.py backtest {k}"
    g, b = st["weak" if below else "strong"], st.get(bucket, {})
    if g.get("trades", 0) < 100 or g["avg"] <= 0 or g["edge"] <= 0:
        return 0, "watch only: it did not make money in this kind of market"
    if weak and config.get("weak_market") == "cash":
        return 0, "watch only: you chose cash in a weak market"
    size, why = 1.0, []
    if weak and config.get("weak_market") == "small":
        size /= 2; why.append("weak market")
    if st["all"]["edge_t"] < 2 or b.get("edge", 0) < .5:
        size /= 2; why.append("its edge is unproven" if st["all"]["edge_t"] < 2 else f"its edge in {bucket.lower()}s is small")
    return size, ("full size" if size == 1 else f"{size:g}× normal risk: " + " and ".join(why))


def scan():
    data, tested = load(), saved(); want = list(SWING)
    hits, close_ = [], []
    for b, (fr, sg, weak, mom) in data.items():
        last = max(f["d"][-1] for f in fr.values()); below = weak.get(last, False); br = mscan.breadth(mscan.universe())[b]
        w = mscan.regime(mscan.BUCKET_INDEX[b], br["a50"], br["a200"])["call"] == "RISK-OFF"
        print(f"{b}: index {'BELOW' if below else 'above'} its 200-day average on {last}; market is {'weak (RISK-OFF)' if w else 'not weak'}")
        for s, f in fr.items():
            if f["d"][-1] != last or f["turnover_cr"][-1] < mscan.MIN_ADTV[b] or f["close"][-1] < 50:
                continue
            c = f["close"]; got = [(k, n) for k in want for n in (1, 2) if sg[s][k][-n]]
            for k, n in got:
                i = len(c) - n; risk = plan(f, i, k); size, note = verdict(k, b, w, tested.get(k), below)
                entry = c[i]
                if c[-1] > entry * 1.03 or c[-1] < entry - risk:
                    continue
                stop_pct = risk / entry * 100; r = config.get("risk_pct")[b] * size
                hits.append({"symbol": s, "bucket": b, "strategy": k, "name": SWING[k]["name"], "signal_date": str(f["d"][i]), "close": round(c[-1], 2), "entry": round(entry, 2), "no_chase_above": round(entry * 1.03, 2), "stop": round(entry - risk, 2),
                             "stop_pct": round(stop_pct, 1), "t1_2r": round(entry + 2 * risk, 2), "t2_3r": round(entry + 3 * risk, 2), "size_pct": round(min(r / stop_pct * 100, config.get("max_position_pct")[b] * (size or 1)), 1), "size_note": note,
                             "exit_rule": SWING[k]["exit"], "max_days": SWING[k]["max_days"], "confirm": SWING[k]["confirm"], "momentum_rank": round(float(mom[s][-1]) * 100), "turnover_cr": round(f["turnover_cr"][-1], 1), "from_high_pct": round((c[-1] / f["max_high252"][-2] - 1) * 100, 1)})
            hc, gap = f["max_close252"][-1], (f["max_close252"][-1] / c[-1] - 1) * 100
            if not got and 0 < gap <= 4 and c[-1] > f["sma50"][-1] > f["sma200"][-1] and mom[s][-1] >= .6:
                close_.append({"symbol": s, "bucket": b, "price": round(c[-1], 2), "trigger": round(hc, 2), "gap_pct": round(gap, 1), "volume_needed_lakh": round(1.5 * f["avg_volume20"][-1] / 1e5, 1), "momentum_rank": round(float(mom[s][-1]) * 100)})
    one = {}  # a stock that fired on several strategies is one idea: keep the best size, list them all
    for h in sorted(hits, key=lambda h: (h["size_note"].startswith("watch"), -h["size_pct"])):
        one.setdefault(h["symbol"], {**h, "all_strategies": []})["all_strategies"].append(h["strategy"])
    hits = sorted(one.values(), key=lambda h: (h["size_note"].startswith("watch"), -len(h["all_strategies"]), -h["momentum_rank"])); close_.sort(key=lambda h: h["gap_pct"])
    avoid = config.get("avoid_sectors")
    json.dump({"triggers": hits, "close": close_}, open("triggers.json", "w"), indent=1)
    print("\nHow each strategy did in our test (next-day entry, 0.4% costs). 'random' = random stocks from the same list, same days, same exits")
    for k in want:
        t = (tested.get(k) or {}).get("all", {})
        if "win" not in t:
            print(f"  {k}: {SWING[k]['name']}. Not tested yet: run strategies.py backtest {k}"); continue
        print(f"  {k}: {SWING[k]['name']}. {t['trades']} trades, won {t['win']}%, average {t['avg']:+.1f}% a trade against {t['random']:+.1f}% for random; average win {t['payoff']}× the average loss")
    print(f"\nTRIGGERS, last 2 sessions: {len(hits)} stocks (triggers.json). Passing here is only step one: flags and the business check come next")
    for h in hits:
        size = "watch only" if h["size_note"].startswith("watch") else f"{h['size_pct']}% of capital"
        print(f"  {h['symbol']} ({h['bucket']}) | {', '.join(dict.fromkeys(h['all_strategies']))} | signal {h['signal_date']}, close {h['close']} | buy near {h['entry']}, not above {h['no_chase_above']} | stop {h['stop']} (-{h['stop_pct']}%) | 2R {h['t1_2r']} | {size} ({h['size_note']}) | leave when {h['exit_rule']} or after {h['max_days']} sessions | momentum rank {h['momentum_rank']}"
              + (f" | {h['confirm']}" if h["confirm"] else ""))
    if avoid:
        print(f"You asked to avoid: {', '.join(avoid)}. Check each name's industry")
    print(f"\nCLOSE TO A BREAKOUT (needs a close above the trigger on the volume shown): {len(close_)}")
    for h in close_[:15]:
        print(f"  {h['symbol']} ({h['bucket']}) | {h['price']}, trigger {h['trigger']} ({h['gap_pct']}% away), {h['volume_needed_lakh']} lakh shares | momentum rank {h['momentum_rank']}")


LONG = {"growth": "price above its 200-day average and stronger than most of its group", "compounder": "calm price, above or near its 200-day average", "turnaround": "fell 30% or more, now back above a 200-day average that has stopped falling",
        "cheap": "25% or more below its high and no longer making new lows"}


def longterm(n=6):
    import contextlib, io, mdata
    data, pool = load(), {k: [] for k in LONG if k in config.get("long_term")}
    for b, (fr, _, _, mom) in data.items():
        for s, f in fr.items():
            c, h, s50, s200, turn = f["close"], f["high"], f["sma50"], f["sma200"], f["turnover_cr"]
            if turn[-1] < mscan.MIN_ADTV[b] or np.isnan(s200[-1]) or len(c) < 300:
                continue
            off = c[-1] / h[-252:].max() - 1; fell = 1 - l / h[-300:].max() if (l := f["low"][-252:].min()) else 0; vol = np.std(np.diff(np.log(c[-252:])))
            if c[-1] > s200[-1] and mom[s][-1] >= .6: pool.get("growth", []).append((float(mom[s][-1]), s, b))
            if c[-1] > .95 * s200[-1]: pool.get("compounder", []).append((-float(vol), s, b))
            if fell >= .3 and c[-1] > s200[-1] and s200[-1] >= s200[-20] and (c[-120:] < s200[-120:]).mean() > .3: pool.get("turnaround", []).append((float(c[-1] / c[-64]), s, b))
            if off <= -.25 and c[-1] > s50[-1] and l < c[-1] * .93: pool.get("cheap", []).append((-float(off), s, b))
    out = []
    for k, xs in pool.items():
        xs.sort(reverse=True)
        print(f"\n{k.upper()}: {LONG[k]}. {len(xs)} pass on price; checking the numbers of {min(n * 2, len(xs))}")
        for _, s, b in xs[:n * 2]:
            if s not in mdata.METRICS:
                with contextlib.redirect_stdout(io.StringIO()):
                    mdata.fund([s])
            M = mdata.METRICS.get(s)
            if M:
                ok, t, miss = mdata.fit(M)[k]; out.append({"style": k, "symbol": s, "bucket": b, "passed": ok, "tests": t, "misses": miss})
        for r in sorted((r for r in out if r["style"] == k), key=lambda r: -r["passed"] / r["tests"])[:n]:
            print(f"  {r['symbol']} ({r['bucket']}) passes {r['passed']} of {r['tests']}" + (f"; misses {', '.join(r['misses'])}" if r["misses"] else ""))
    json.dump(out, open("longterm.json", "w"), indent=1)
    print("\nA pass here is a reason to read the company, not to buy it. Saved in longterm.json")


def listing():
    t = saved()
    for k, st in catalogue().items():
        r = (t.get(k) or {}).get("all", {})
        print(f"{'ON ' if k in chosen(catalogue()) else 'off'} {k}: {st['name']}. {st['why']}\n      buy when {' AND '.join(st['when'])}\n      stop {st['stop_atr']} ATR (at most {st['max_stop_pct']}%), leave when {st['exit']} or after {st['max_days']} sessions"
              + (f"\n      tested: {r['trades']} trades, won {r['win']}%, edge over random {r['edge']:+.2f}% a trade (t {r['edge_t']})" if "win" in r else "\n      not tested yet"))


def add(path):
    st = json.load(open(path, encoding="utf-8")); bad = problems(st)
    if bad:
        sys.exit("Not added:\n- " + "\n- ".join(bad))
    name = re.sub(r"[^a-z0-9]+", "-", os.path.basename(path)[:-5].lower()).strip("-").removeprefix("my-"); dst = config.home("strategies", name + ".json")
    os.makedirs(os.path.dirname(dst), exist_ok=True); json.dump(st, open(dst, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"Saved as my-{name} in {dst}. Now run: strategies.py backtest my-{name}")


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x != "--official"]
    runlog.track("strategies", a)
    if a[:1] == ["backtest"]:
        backtest(a[1:])
    elif a == ["scan"]:
        scan()
    elif a == ["list"]:
        listing()
    elif a[:1] == ["add"] and len(a) == 2:
        add(a[1])
    elif a[:1] == ["longterm"]:
        longterm(int(a[1]) if len(a) > 1 else 6)
    else:
        sys.exit(__doc__)
