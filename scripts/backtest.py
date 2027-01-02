"""Tests strategies and long-term price screens on history and labels their risk, reward and proof. Called by: strategies.py backtest.

What it does about the usual ways a backtest fools you
- Trades start at the next open and pay 0.4% costs. Rules see nothing after the signal day.
- Each trade is compared with all stocks of the same size group over exactly the same days, so a rising market earns no credit.
- --full tests on every NSE stock in the price archive. Size groups are rebuilt each day from what was traded then, so yesterday's losers are not missing. Without it, the test uses today's index members, which flatters every result.
- Demergers are corrected, so a spin-off is not counted as a crash.
- Reward and proof use limits set before any result was seen. The risk scale was first a fixed 20% and 35%; that called nearly everything high, the index included, so it is now measured against the index.
- Missed splits are corrected too: an overnight jump beyond NSE's price bands is treated as one.
"""
import csv, datetime as dt, json, os, random, subprocess, sys

import numpy as np

import config, mscan, strategies as S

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


def full_market(since):
    """{group: (frames, weak days, all days)} with f["in"] marking the days a stock belonged to the group."""
    root = archive(); start = str(since - dt.timedelta(days=500)); fr = {}
    funds = {s for s, isin in read_json(os.path.join(root, "isin_symbol_map.json"))["sym2isin"].items() if isin.startswith("INF")}
    for fn in sorted(os.listdir(os.path.join(root, "daily"))):
        sym = fn[:-4].upper()
        if sym.startswith("NIFTY") or sym in funds or sym == "INDIA VIX" or any(x in sym for x in ("BEES", "ETF", "NIFTY", "LIQUID", "SENSEX")):
            continue
        rows = read_csv(os.path.join(root, "daily", fn), start)
        if len(rows) >= 260:
            mscan.fix_jumps(sym, rows); f = S.frame(rows)
            if f and np.nanmax(f["turnover_cr"]) >= 2:
                fr[sym] = f
    days = sorted({d for f in fr.values() for d in f["d"]}); at = {d: i for i, d in enumerate(days)}
    turn = np.full((len(fr), len(days)), np.nan)
    for r, f in enumerate(fr.values()):
        f["at"] = np.array([at[d] for d in f["d"]]); t = f["close"] * f["volume"] / 1e7
        turn[r, f["at"]] = S.roll(t, 126, np.median)
    whole = S.roll(np.nansum(turn, axis=0), 21); size = np.nan_to_num(whole / whole[-1]).clip(0, 1)
    rank = np.argsort(np.argsort(-np.nan_to_num(turn, nan=-1), axis=0), axis=0).astype(float); rank[np.isnan(turn)] = 1e9
    ix = {d: c for d, c in index("nifty 500", root)}; c = np.array([ix.get(d, np.nan) for d in days]); s = S.roll(c[~np.isnan(c)], 200); below = np.full(len(days), np.nan); below[~np.isnan(c)] = np.where(np.isnan(s), np.nan, c[~np.isnan(c)] < s)
    weak = {d: bool(below[i]) for i, d in enumerate(days) if not np.isnan(below[i])}
    out = {}
    for g, (a, b) in GROUPS.items():
        mine = {}
        for r, (sym, f) in enumerate(fr.items()):
            ok = ((rank[r] >= a) & (rank[r] < b))[f["at"]]
            if ok.any():
                mine[sym] = {**f, "in": ok}
                if since.year < 2016:   # Rs 50 crore a day was unheard of in 1996, so the limit shrinks with the whole market's turnover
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


def trade(f, i, st, leave):
    """(buy, sell, last day, stop distance %) for a signal on day i, or None."""
    n = len(f["close"]); end = i + st["max_days"]
    if i + 1 >= n:
        return None
    buy = f["open"][i + 1]; risk = S.plan(f, i, st)
    if not (risk > 0 and buy > 0) or buy > f["close"][i] * 1.03:
        return None
    cut = end >= n; end = min(end, n - 1); stop = buy - risk
    hit = np.flatnonzero(f["low"][i + 1:end + 1] <= stop); out = np.flatnonzero(leave[i + st["exit_from_day"]:end + 1]) if leave is not None else []
    a = i + 1 + hit[0] if len(hit) else n; b = i + st["exit_from_day"] + out[0] if len(out) else n
    if cut and a == n and b == n:
        # history ends before the trade does: use it only if the stock stopped trading, which is a real loss or exit, not missing future
        if f["at"][-1] >= f["last_day"] - 5:
            return None
        return buy, f["close"][-1], n - 1, risk / buy * 100
    if a <= b and a < n:
        return buy, min(stop, f["open"][a]), a, risk / buy * 100
    j = min(b, end)
    return buy, f["close"][j], j, risk / buy * 100


def collect(data, cat, since):
    """Every trade of every strategy."""
    res = {k: [] for k in cat}
    for g, (fr, weak, days) in data.items():
        S.add_ranks(fr)
        O, C = (np.full((len(fr), len(days)), np.nan, np.float32) for _ in "oc"); ok = np.zeros((len(fr), len(days)), bool)
        for r, f in enumerate(fr.values()):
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
                    t = trade(f, i, st, leave)
                    if not t:
                        continue
                    buy, sell, j, risk = t; last = j; e, z = f["at"][i + 1], f["at"][j]; pool = ok[:, f["at"][i]]
                    with np.errstate(all="ignore"):
                        q = C[pool, z] / O[pool, e]
                    res[k].append({"d": d, "g": g, "weak": weak[d], "pct": (sell / buy - 1) * 100 - cost(d), "risk": risk, "days": j - i, "base": (float(np.nanmean(q)) - 1) * 100 - cost(d), "in": days[e], "out": days[z],
                                   "path": dict(zip(f["d"][i + 1:j + 1], [*(f["close"][i + 1:j] / buy), sell / buy]))})
        fr.clear()
    return res


def portfolio(trades, days, seed):
    """Yearly return, worst fall and yearly results of holding up to 10 of these trades at once, picked at random when there are more."""
    rnd = random.Random(seed); by = {}
    for t in trades: by.setdefault(t["in"], []).append(t)
    cash, held, eq = 1.0, [], []; worth = 1.0
    for d in days:
        new = by.get(d, []); rnd.shuffle(new)
        for t in new[:SLOTS - len(held)]:
            put = min(WEIGHT * worth, cash); cash -= put; held.append([t, put, 1.0])
        keep = []
        for h in held:
            h[2] = h[0]["path"].get(d, h[2])
            if d >= h[0]["out"]: cash += h[1] * (h[2] - cost(h[0]["d"]) / 100)
            else: keep.append(h)
        held = keep; worth = cash + sum(h[1] * h[2] for h in held); eq.append(worth)
    eq = np.array(eq); yrs = (days[-1] - days[0]).days / 365.25; ends = {}
    for d, x in zip(days, eq): ends[d.year] = x
    ys, prev = [], 1.0
    for y in sorted(ends): ys.append(ends[y] / prev - 1); prev = ends[y]
    return (eq[-1] ** (1 / yrs) - 1) * 100, (1 - eq / np.maximum.accumulate(eq)).max() * 100, min(ys) * 100


def stats(t):
    if len(t) < 30:
        return {"trades": len(t)}
    p = np.array([x["pct"] for x in t]); e = p - np.array([x["base"] for x in t]); q = {}
    for x, v in zip(t, e): q.setdefault((x["d"].year, (x["d"].month - 1) // 3), []).append(v)
    m = np.array([np.mean(v) for v in q.values() if len(v) >= 3]); win, loss = p[p > 0], p[p <= 0]
    return {"trades": len(t), "win": round(float((p > 0).mean()) * 100), "avg": round(float(p.mean()), 2), "median": round(float(np.median(p)), 2), "market": round(float(np.mean([x["base"] for x in t])), 2), "edge": round(float(e.mean()), 2),
            "edge_t": round(float(m.mean() / (m.std(ddof=1) / len(m) ** .5)), 1) if len(m) > 7 else 0.0,  # one vote per quarter: trades in the same weeks are not independent
            "payoff": round(float(win.mean() / -loss.mean()), 2) if len(win) and len(loss) else None, "worst": round(float(p.min()), 1), "days": round(float(np.mean([x["days"] for x in t])))}


def proof(r):
    a = r["all"]
    if a.get("trades", 0) < 100: return "too few trades"
    if a["avg"] <= 0 or a["edge"] <= 0: return "failed"
    return "good" if a["edge_t"] >= 2 and min(r[h].get("edge", 0) for h in ("to_2021", "since_2022")) > 0 else "mixed" if a["edge_t"] >= 1 else "weak"


def run(cat, since, full):
    data = full_market(since) if full else S.load()
    days = [d for d in next(iter(data.values()))[2] if d >= since]; groups = list(data); res = collect(data, cat, since)
    ix = [x for x in index("nifty 500", archive() if full else None) if x[0] >= since]; c = np.array([x[1] for x in ix]); yrs = (ix[-1][0] - ix[0][0]).days / 365.25
    bench = {"cagr": round(float((c[-1] / c[0]) ** (1 / yrs) - 1) * 100, 1), "fall": round(float((1 - c / np.maximum.accumulate(c)).max()) * 100, 1)}
    out = {}
    for k, t in res.items():
        r = {"name": cat[k]["name"], "rules": S.fingerprint(cat[k]), "all": stats(t), "to_2021": stats([x for x in t if x["d"].year <= 2021]), "since_2022": stats([x for x in t if x["d"].year >= 2022]), "weak": stats([x for x in t if x["weak"]]), "strong": stats([x for x in t if not x["weak"]]),
             **{g: stats([x for x in t if x["g"] == g]) for g in groups}}
        if len(t) >= 100:
            sims = [portfolio(t, days, n) for n in range(200)]; cagr, fall, year = (np.array(x) for x in zip(*sims)); m = float(np.median(cagr))
            f = float(np.median(fall)); r["portfolio"] = {"cagr": round(m, 1), "cagr_low": round(float(cagr.min()), 1), "cagr_high": round(float(cagr.max()), 1), "fall": round(f, 1), "fall_worst": round(float(fall.max()), 1), "worst_year": round(float(np.median(year)), 1)}
            r["risk"] = next(n for lim, n in RISK if f <= lim * bench["fall"]); r["reward"] = "low" if m < bench["cagr"] else "medium" if m < bench["cagr"] + 5 else "high"
        r["proof"] = proof(r); out[k] = r
    return {"tested": str(dt.date.today()), "from": str(since), "cost_pct": S.COST, "stocks": "every NSE stock, grouped by turnover at the time" if full else "today's index members (flattering)", "benchmark": {"name": "Nifty 500", **bench}, "results": out}
