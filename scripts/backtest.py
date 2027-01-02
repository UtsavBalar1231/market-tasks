"""Tests strategies and long-term price screens on history and labels their risk, reward and proof. Called by: strategies.py backtest.

What it does about the usual ways a backtest fools you
- Trades follow the shared pending, fill and exit rules and pay 0.4% costs. Rules see nothing after the signal day.
- Each trade is compared with all stocks of the same size group over exactly the same days, so a rising market earns no credit.
- --full tests on every NSE stock in the price archive. Size groups are rebuilt each day from what was traded then, so yesterday's losers are not missing. Without it, the test uses today's index members, which flatters every result.
- Demergers are corrected, so a spin-off is not counted as a crash.
- Reward and proof use limits set before any result was seen. The risk scale was first a fixed 20% and 35%; that called nearly everything high, the index included, so it is now measured against the index.
- Unverified jumps in raw histories block subsequent entries.
"""
import csv, datetime as dt, json, math, os, random, subprocess, sys

import numpy as np

import config, lifecycle, mscan, strategies as S

GROUPS = {"Largecap": (0, 100), "Midcap": (100, 250), "Smallcap": (250, 500), "Microcap": (500, 750)}  # rank by turnover
SLOTS, WEIGHT = 10, .10      # the pretend portfolio: up to 10 positions of 10% each
RISK = ((.9, "low"), (1.3, "medium"), (1e9, "high"))   # worst fall of that portfolio, as a multiple of the Nifty 500's own worst fall
ARCHIVE = "https://github.com/BennyThadikaran/eod2_data"


def cost(d):
    """% of a round trip. Trading was far dearer before demat and weekly settlement ended; the old figures are estimates."""
    return 2.0 if d.year < 2001 else 1.0 if d.year < 2005 else .7 if d.year < 2010 else S.COST


def archive():
    """A full copy of the price archive, about 450 MB, kept in the user's folder."""
    p = os.environ.get("CHARTMUNSHI_ARCHIVE") or config.home("eod2_data")
    if not os.path.isdir(os.path.join(p, "daily")):
        print("Downloading the price archive once, about 450 MB ...")
        subprocess.run(["git", "clone", "-q", "--depth", "1", ARCHIVE, p], check=True)
    return p


def read_csv(path, start):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["Date"] >= start and r.get("Series") in ("EQ", "BE", "", None):
                o, h, l, c = (mscan.num(r[k]) for k in ("Open", "High", "Low", "Close"))
                if o and h and l and c:
                    rows.append({"d": dt.date.fromisoformat(r["Date"]), "o": o, "h": h, "l": l, "c": c, "v": mscan.num(r["Volume"]) or 0})
    return rows


def benchmark(root):
    """Only ordinary price archives default to Nifty 500. Reject ambiguous legacy exports."""
    if root:
        path = os.path.join(root, "benchmark.json")
        if os.path.exists(path):
            spec = read_json(path)
            if spec["file"] != os.path.basename(spec["file"]) or not spec["file"].endswith(".csv"):
                raise ValueError("Invalid benchmark file")
            return spec
        if os.path.isfile(os.path.join(root, "..", "panel.npz")) or not read_json(os.path.join(root, "isin_symbol_map.json"))["sym2isin"]:
            raise ValueError("Unidentified benchmark. Re-export the research archive with benchmark.json.")
    return {"file": "nifty 500.csv", "name": "Nifty 500 price index", "dividends": "excluded"}


def full_market(since):
    """{group: (frames, weak days, all days)} with f["in"] marking the days a stock belonged to the group."""
    root = archive(); spec = benchmark(root); start = str(since - dt.timedelta(days=500)); fr = {}
    funds = {s for s, isin in read_json(os.path.join(root, "isin_symbol_map.json"))["sym2isin"].items() if isin.startswith("INF")}
    for fn in sorted(os.listdir(os.path.join(root, "daily"))):
        sym = fn[:-4].upper()
        if fn == spec["file"] or sym.startswith("NIFTY") or sym in funds or sym == "INDIA VIX" or any(x in sym for x in ("BEES", "ETF", "NIFTY", "LIQUID", "SENSEX")):
            continue
        rows = read_csv(os.path.join(root, "daily", fn), start)
        if len(rows) >= 260:
            if not spec.get("preadjusted"):
                mscan.fix_jumps(sym, rows)
            f = S.frame(rows)
            if f:
                f["usable"] = ~np.maximum.accumulate([bool(row.get("quarantine")) for row in rows])
            if f:
                fr[sym] = f
    if not fr:
        raise ValueError("No usable stock histories in archive")
    days = sorted({d for f in fr.values() for d in f["d"]}); at = {d: i for i, d in enumerate(days)}
    turn = np.full((len(fr), len(days)), np.nan)
    for r, f in enumerate(fr.values()):
        f["at"] = np.array([at[d] for d in f["d"]]); t = f["close"] * f["volume"] / 1e7
        turn[r, f["at"]] = np.where(f["usable"], S.roll(t, 126, np.median), np.nan)
    # Use the running peak instead of future terminal turnover.
    whole = S.roll(np.nansum(turn, axis=0), 21)
    size = np.nan_to_num(whole / np.maximum(1., np.fmax.accumulate(whole))).clip(0, 1)
    rank = np.argsort(np.argsort(-np.nan_to_num(turn, nan=-1), axis=0), axis=0).astype(float); rank[np.isnan(turn)] = 1e9
    ix = {d: c for d, c in index(spec["file"][:-4], root)}; c = np.array([ix.get(d, np.nan) for d in days]); s = S.roll(c[~np.isnan(c)], 200); below = np.full(len(days), np.nan); below[~np.isnan(c)] = np.where(np.isnan(s), np.nan, c[~np.isnan(c)] < s)
    weak = {d: bool(below[i]) for i, d in enumerate(days) if not np.isnan(below[i])}
    out = {}
    for g, (a, b) in GROUPS.items():
        mine = {}
        for r, (sym, f) in enumerate(fr.items()):
            ok = ((rank[r] >= a) & (rank[r] < b))[f["at"]]
            if ok.any():
                mine[sym] = {**f, "in": ok}
                if since.year < 2016:
                    mine[sym]["least"] = np.maximum(mscan.MIN_ADTV[g] * size[f["at"]], .05)
        out[g] = mine, weak, days
    return out


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def index(name, root=None):
    if root:
        return [(r["d"], r["c"]) for r in read_index(os.path.join(root, "daily", name + ".csv"))]
    return [(r["d"], r["c"]) for r in mscan.series(name)]


def read_index(path):
    with open(path, encoding="utf-8") as fh:
        return [{"d": dt.date.fromisoformat(r["Date"]), "c": float(r["Close"])} for r in csv.DictReader(fh) if r["Close"]]


def simulate(f, i, st, leave):
    """Use exactly the same stop, fill and exit rules as the open-call check."""
    risk = S.plan(f, i, st)
    if not np.isfinite(risk) or risk <= 0:
        return None
    stop = round(float(f["close"][i] - risk), 2)
    return lifecycle.replay(f, i, st, leave, stop, trace=False)


def mature(f, i, st):
    # Use market sessions known at the end of the sample. A quick stop must
    # not buy its way into a cohort that an otherwise open trade cannot enter.
    return f["at"][i] + lifecycle.WAIT + st["max_days"] <= f["last_day"]


def trade(f, i, st, leave):
    """A closed, mature trade for callers that only need completed observations."""
    if not mature(f, i, st):
        return None
    t = simulate(f, i, st, leave)
    if t and t["status"] == "closed":
        return t["fill"], t["exit"], t["exit_index"], t["initial_risk"] / t["fill"] * 100
    return None


def collect(data, cat, since):
    """Every trade of every strategy."""
    res = {k: [] for k in cat}
    for g, (fr, weak, days) in data.items():
        S.add_ranks(fr)
        O, C = (np.full((len(fr), len(days)), np.nan, np.float32) for _ in "oc"); ok = np.zeros((len(fr), len(days)), bool)
        above = np.zeros(len(days))
        eligible = np.zeros(len(days))
        for r, f in enumerate(fr.values()):
            average = S.roll(f["close"], 200)
            eligible[f["at"]] += f["in"] & np.isfinite(average)
            above[f["at"]] += f["in"] & (f["close"] > average)
            f["last_day"] = len(days) - 1; O[r, f["at"]] = f["open"]; C[r, f["at"]] = f["close"]; ok[r, f["at"]] = f["in"] & (f["turnover_cr"] >= f.get("least", mscan.MIN_ADTV[g]))
            bad = np.flatnonzero(np.isnan(C[r])); pos = np.maximum.accumulate(np.where(np.isnan(C[r]), 0, np.arange(len(days)))); C[r, bad] = C[r, pos[bad]]   # a halted stock keeps its last price
        for sym, f in fr.items():
            R = S.Rules(f); live = f["in"] & (f["turnover_cr"] >= f.get("least", mscan.MIN_ADTV[g]))
            for k, st in cat.items():
                x = S.fires(R, st); leave = R.test(st["exit"]) if st.get("exit") else None; last = -1
                for i in np.flatnonzero(x & live):
                    d = f["d"][i]
                    if i <= last or d < since or d not in weak:
                        continue
                    t = simulate(f, i, st, leave)
                    if not t or t["status"] not in ("open", "closed"):
                        continue
                    closed = t["status"] == "closed"
                    start = t["fill_index"]
                    j = t["exit_index"] if closed else len(f["d"]) - 1
                    buy = t["fill"]
                    sell = t["exit"] if closed else f["close"][j]
                    last = j
                    e, z = f["at"][start], f["at"][j]
                    pool = ok[:, f["at"][i]]
                    end_prices = O if t.get("exit_at_open") else C
                    with np.errstate(all="ignore"):
                        q = end_prices[pool, z] / O[pool, e]
                    q = q[np.isfinite(q)]
                    base = (float(q.mean()) - 1) * 100 - cost(d) if len(q) else np.nan
                    path = dict(zip(f["d"][start:j], f["close"][start:j] / buy))
                    path[f["d"][j]] = sell / buy
                    res[k].append({
                        "symbol": sym, "d": d, "g": g, "weak": weak[d],
                        "rank": float(np.nan_to_num(f["momentum_rank"][i])),
                        "reference": t["reference"], "stop": t["initial_stop"], "fill": buy,
                        "risk_off": weak[d] or above[f["at"][i]] < .4 * eligible[f["at"][i]],
                        "pct": (sell / buy - 1) * 100 - cost(d),
                        "risk": t["initial_risk"] / buy * 100, "days": int(z - e + 1),
                        "base": base, "in": days[e], "out": days[z] if closed else None,
                        "path": path, "mature": bool(mature(f, i, st)),
                    })
        fr.clear()
    return res


def portfolio(trades, days, seed):
    """Yearly return, worst fall and yearly results of holding up to 10 of these trades at once, picked at random when there are more."""
    rnd = random.Random(seed); by = {}
    for t in trades: by.setdefault(t["in"], []).append(t)
    cash, held, eq = 1.0, [], []; worth = 1.0
    for d in days:
        new = by.get(d, []); rnd.shuffle(new)
        for t in new:
            if len(held) >= SLOTS or cash <= 0:
                break
            if t.get("symbol") and any(h[0]["symbol"] == t["symbol"] for h in held):
                continue
            put = min(WEIGHT * worth, cash); cash -= put; held.append([t, put, 1.0])
        keep = []
        for h in held:
            h[2] = h[0]["path"].get(d, h[2])
            if h[0]["out"] is not None and d >= h[0]["out"]: cash += h[1] * (h[2] - cost(h[0]["d"]) / 100)
            else: keep.append(h)
        held = keep; worth = cash + sum(h[1] * h[2] for h in held); eq.append(worth)
    eq = np.array(eq); yrs = (days[-1] - days[0]).days / 365.25; ends = {}
    for d, x in zip(days, eq): ends[d.year] = x
    ys, prev = [], 1.0
    for y in sorted(ends): ys.append(ends[y] / prev - 1); prev = ends[y]
    return (eq[-1] ** (1 / yrs) - 1) * 100, (1 - eq / np.maximum.accumulate(np.r_[1., eq])[1:]).max() * 100, min(ys) * 100


def ranked_policy(trades, days, benchmark_prices):
    """Per-rule execution diagnostic at actual fills using only signal-time ranks.

    The archive lacks dated sectors, flags and pending orders that expired without
    a fill. This is a sizing sensitivity, never a record of live performance.
    """
    keys = ("buckets", "risk_pct", "max_position_pct", "max_open_calls",
            "max_open_risk_pct", "weak_market", "min_price")
    settings = {k: config.get(k) for k in keys}
    by = {}
    for t in trades:
        if t["g"] in settings["buckets"] and t["reference"] >= settings["min_price"]:
            by.setdefault(t["in"], []).append(t)
    held, monthly = {}, {}
    cash = worth = initial = 1.
    exposure = 0.
    prior = None
    count = 0
    for d in days:
        m = d.strftime("%Y-%m")
        if m not in monthly:
            initial = worth
        row = monthly.setdefault(m, {"net": 0., "matched_index": 0.})
        if prior is not None and exposure > 0 and row["matched_index"] is not None:
            if d not in benchmark_prices or prior not in benchmark_prices:
                row["matched_index"] = None
            else:
                daily = exposure * (benchmark_prices[d] / benchmark_prices[prior] - 1)
                row["matched_index"] = (1 + row["matched_index"]) * (1 + daily) - 1
        slots = {}
        for t in sorted(by.get(d, ()), key=lambda x: (-x["rank"], x["symbol"])):
            group = t["g"]
            if len(held) >= settings["max_open_calls"] or cash <= 0:
                break
            if t["symbol"] in held or slots.get(group, 0) >= 3:
                continue
            scale = {"cash": 0., "small": .5, "normal": 1.}[settings["weak_market"]] if t["risk_off"] else 1.
            if not scale:
                continue
            fraction = (t["reference"] - t["stop"]) / t["reference"]
            reserved = scale * min(settings["max_position_pct"][group], settings["risk_pct"][group] / fraction)
            size = lifecycle.sized_fill(t["reference"], t["stop"], reserved, t["fill"], None)["size_pct"]
            risk_left = worth * settings["max_open_risk_pct"] - sum(h[1] * h[0]["risk"] for h in held.values())
            amount = min(cash, worth * size / 100, risk_left / t["risk"])
            if amount <= 0:
                continue
            cash -= amount
            held[t["symbol"]] = [t, amount, 1.]
            slots[group] = slots.get(group, 0) + 1
            count += 1
        for symbol, h in list(held.items()):
            t = h[0]
            h[2] = t["path"].get(d, h[2])
            if d == t["out"]:
                cash += h[1] * (h[2] - cost(t["d"]) / 100)
                del held[symbol]
        worth = cash + sum(h[1] * h[2] for h in held.values())
        exposure = 1 - cash / worth
        row["net"] = worth / initial - 1
        prior = d
    return {"settings": settings, "fills": count, "monthly": monthly,
            "basis": "Fractional fills, ranked by signal momentum, with cash earning zero. "
                     "Index scaled by prior close exposure. Omits manual checks, sector and pending reservations."}


def stats(t, variants=1):
    """Trade-weighted edge, with Newey-West inference on monthly cluster scores."""
    t = [x for x in t if x.get("mature", True) and x.get("out", True) is not None
         and np.isfinite(x["base"]) and np.isfinite(x["pct"])]
    if len(t) < 30:
        return {"trades": len(t)}
    p = np.array([x["pct"] for x in t])
    edge = p - np.array([x["base"] for x in t])
    win, loss = p[p > 0], p[p <= 0]
    months = np.array([x["d"].year * 12 + x["d"].month for x in t])
    # Sum centered observations in each signal month, retaining empty months.
    score = np.bincount(months - months.min(), weights=edge - edge.mean())
    lag = min(len(score) - 1, max(3, math.ceil(max(x["days"] for x in t) / 21)))
    var = score @ score
    for j in range(1, lag + 1):
        var += 2 * (1 - j / (lag + 1)) * (score[:-j] @ score[j:])
    se = math.sqrt(max(0, var)) / len(t)
    observed = len(np.unique(months))
    usable = observed >= 24 and se > 1e-12
    z = float(edge.mean()) / se if usable else 0.
    return {
        "trades": len(t), "signal_months": observed, "hac_lag_months": lag,
        "win": round(float((p > 0).mean()) * 100), "avg": round(float(p.mean()), 2),
        "median": round(float(np.median(p)), 2),
        "market": round(float(np.mean([x["base"] for x in t])), 2),
        "edge": round(float(edge.mean()), 2), "edge_t": round(z, 1) if usable else None,
        "edge_se": round(se, 4) if usable else None,
        "variants": variants, "adjusted_p": min(1., variants * math.erfc(abs(z) / math.sqrt(2))),
        "payoff": round(float(win.mean() / -loss.mean()), 2) if len(win) and len(loss) and loss.mean() < 0 else None,
        "worst": round(float(p.min()), 1), "days": round(float(np.mean([x["days"] for x in t])))}


def proof(r):
    a = r["all"]
    if a.get("trades", 0) < 100: return "too few trades"
    if a["avg"] <= 0 or a["edge"] <= 0: return "failed"
    if "adjusted_p" in a:
        # These new estimates must be reviewed before replacing the historical labels.
        return "unreviewed"
    return "good" if a["edge_t"] >= 2 and min(r[h].get("edge", 0) for h in ("to_2021", "since_2022")) > 0 else "mixed" if a["edge_t"] >= 1 else "weak"


def run(cat, since, full):
    data = full_market(since) if full else S.load()
    days = sorted({d for _, _, dates in data.values() for d in dates if d >= since})
    if len(days) < 2:
        raise ValueError("Need at least two market sessions in the requested period")
    missing_regime_dates = sorted({str(d) for _, weak, dates in data.values()
                                   for d in dates if d >= since and d not in weak})
    root = archive() if full else None
    spec = benchmark(root)
    ix = sorted(x for x in index(spec["file"][:-4], root) if days[0] <= x[0] <= days[-1] and x[1] > 0)
    if len(ix) < 2 or ix[-1][0] == ix[0][0]:
        raise ValueError("Insufficient benchmark overlap")
    c = np.array([x[1] for x in ix])
    yrs = (ix[-1][0] - ix[0][0]).days / 365.25
    bench = {"name": spec["name"], "dividends": spec["dividends"],
             "from": str(ix[0][0]), "through": str(ix[-1][0]), "sessions": len(ix),
             "cagr": round(float((c[-1] / c[0]) ** (1 / yrs) - 1) * 100, 1),
             "fall": round(float((1 - c / np.maximum.accumulate(c)).max()) * 100, 1)}
    res = collect(data, cat, since)
    out = {}
    for k, t in res.items():
        def subset(test):
            return stats([x for x in t if test(x)], len(cat))
        r = {"name": cat[k]["name"], "rules": S.fingerprint(cat[k]), "lifecycle": lifecycle.VERSION,
             "all": stats(t, len(cat)), "to_2021": subset(lambda x: x["d"].year <= 2021),
             "since_2022": subset(lambda x: x["d"].year >= 2022),
             "weak": subset(lambda x: x["weak"]), "strong": subset(lambda x: not x["weak"]),
             "open": sum(x["out"] is None for x in t),
             "immature": sum(not x["mature"] for x in t),
             **{g: subset(lambda x: x["g"] == g) for g in data}}
        if r["all"]["trades"] >= 100:
            r["ranked_policy"] = ranked_policy(t, days, dict(ix))
            sims = [portfolio(t, days, n) for n in range(200)]; cagr, fall, year = (np.array(x) for x in zip(*sims)); m = float(np.median(cagr))
            f = float(np.median(fall)); r["portfolio"] = {"cagr": round(m, 1), "cagr_low": round(float(cagr.min()), 1), "cagr_high": round(float(cagr.max()), 1), "fall": round(f, 1), "fall_worst": round(float(fall.max()), 1), "worst_year": round(float(np.median(year)), 1)}
            if ix[0][0] == days[0] and ix[-1][0] == days[-1]:
                r["risk"] = next((n for lim, n in RISK if f <= lim * bench["fall"]), "high")
                r["reward"] = "low" if m < bench["cagr"] else "medium" if m < bench["cagr"] + 5 else "high"
        r["proof"] = proof(r); out[k] = r
    return {"tested": str(dt.date.today()), "from": str(days[0]), "through": str(days[-1]),
            "forward_sample": None, "missing_regime_dates": missing_regime_dates, "cost_pct": S.COST,
            "stocks": "archive stocks grouped by turnover at the time" if full else "today's index members (flattering)",
            "benchmark": bench, "results": out}
