"""Turns the downloaded files into clean price tables: one row per day, one column per company, delisted ones included.

  python3 research/build.py DATA_FOLDER            writes panel.npz, adjustments.csv and a summary
  python3 research/build.py DATA_FOLDER --export   also writes daily CSV files that "strategies.py backtest --full" can read

Splits and bonuses come from NSE's list. That list is nearly empty before 2005, so there an overnight jump that matches a simple ratio
(1/2, 1/5, 1/10 ...) and lasts is taken as a split or bonus, if the stock trades nearly every day. Every correction lands in adjustments.csv with its reason. Read that file before you
trust a result, above all the rows marked "unexplained".
"""
import collections, csv, datetime as dt, io, json, os, re, sys, tempfile

import numpy as np

SERIES = {"EQ", "BE", "BZ"}
RATIOS = (2 / 3, 3 / 5, 1 / 2, 2 / 5, 1 / 3, 1 / 4, 1 / 5, 1 / 10, 1 / 20, 1 / 100)   # the common splits and bonuses big enough to see
FIELDS = ("open", "high", "low", "close", "value", "volume")


def day(x):
    for f in ("%d-%b-%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try: return dt.datetime.strptime(x.strip().title(), f).date()
        except ValueError: pass


def num(x):
    try: return float(x)
    except (TypeError, ValueError): return 0.0


def read(path):
    with open(path, encoding="utf-8", errors="replace") as fh: return fh.read()


def changes(root):
    """{old symbol: [(date, new symbol)]}"""
    out = collections.defaultdict(list)
    for r in csv.reader(io.StringIO(read(os.path.join(root, "lists", "symbolchange.csv")))):
        if len(r) >= 4 and (d := day(r[-1])): out[r[-3].strip().upper()].append((d, r[-2].strip().upper()))
    return {k: sorted(v) for k, v in out.items()}


def final(sym, d, moves):
    """Today's name of what traded as sym on day d."""
    for _ in range(12):
        nxt = next(((e, n) for e, n in moves.get(sym, []) if e > d), None)
        if not nxt or nxt[1] == sym: break
        d, sym = nxt
    return sym


def prices(path):
    """(symbol, open, high, low, close, rupee value, shares) for every company in one daily file, old or new format."""
    best = {}
    for r in csv.DictReader(io.StringIO(read(path))):
        new = "TckrSymb" in r; g = lambda a, b: (r.get(a if new else b) or "").strip()
        if g("SctySrs", "SERIES") in SERIES:
            row = [num(g(*k)) for k in (("OpnPric", "OPEN"), ("HghPric", "HIGH"), ("LwPric", "LOW"), ("ClsPric", "CLOSE"), ("TtlTrfVal", "TOTTRDVAL"), ("TtlTradgVol", "TOTTRDQTY"))]; s = g("TckrSymb", "SYMBOL").upper(); fund = g("ISIN", "ISIN").startswith("INF")
            if row[3] > 0 and not fund and (s not in best or row[4] > best[s][4]): best[s] = row
    return best


def delivery(path):
    out = {}
    for x in read(path).splitlines():
        r = x.split(",")
        if len(r) >= 7 and r[0].strip() == "20" and r[3].strip() in SERIES:
            try:
                qty = float(r[5])
            except ValueError:
                continue
            if np.isfinite(qty) and qty >= 0:
                out[r[2].strip().upper()] = qty
    return out


def actions(root):
    """{symbol: [(ex-date, factor, kind, text)]}. Price before the ex-date times the factor = comparable price."""
    out = collections.defaultdict(list)
    for a in json.loads(read(os.path.join(root, "lists", "actions.json"))):
        t, s, d = (a.get("subject") or "").lower(), (a.get("symbol") or "").upper(), day(a.get("exDate") or "")
        if not d or (a.get("series") or "EQ").strip() not in SERIES: continue
        f = 1.0
        if "bonus" in t and not re.search(r"debenture|ncd|preference", t):
            for x, y in re.findall(r"(\d+)\s*:\s*(\d+)", t)[:1]: f *= int(y) / (int(x) + int(y))
        if re.search(r"split|sub-?div|consolidat", t):
            p = re.findall(r"(?:rs\.?|re\.?|inr)\s*(\d+(?:\.\d+)?)", t)
            if len(p) >= 2 and float(p[-2]) > 0: f *= float(p[-1]) / float(p[-2])
        if f != 1:
            if not any(x[0] == d and x[1] and abs(x[1] - f) < 1e-6 for x in out[s]): out[s].append((d, f, "listed", a["subject"].strip()))   # NSE lists some of them several times
        elif re.search(r"demerger|de-merger|spin|scheme of arr|rights", t): out[s].append((d, None, "gap", a["subject"].strip()))
        elif "div" in t and (p := re.findall(r"(?:rs\.?|re\.?)\s*(\d+(?:\.\d+)?)", t)): out[s].append((d, sum(map(float, p)), "dividend", a["subject"].strip()))
    return out


def adjust(name, days, P, acts, log):
    """Multiplies older prices of one company so that they compare with today's. P is days x 6 with NaN where it did not trade. Returns the factor per day."""
    ok = np.flatnonzero(~np.isnan(P[:, 3])); f = np.ones(len(days)); by = collections.defaultdict(list)
    for d, x, kind, text in acts: by[d].append((x, kind, text))
    for a, b in zip(ok, ok[1:]):
        prev, op = P[a, 3], P[b, 0] or P[b, 3]; gap, near = op / prev, (days[b] - days[a]).days <= 10
        todo = [x for n in range((days[b] - days[a]).days) for x in by.get(days[b] - dt.timedelta(days=n), [])]
        m, why = 1.0, ""
        for x, kind, text in todo:
            if kind == "dividend" and 0 < x < .2 * prev: m *= 1 - x / prev
            elif kind == "listed":
                if abs(np.log(gap / x)) < .25: m *= x; why = f"listed: {text}"
                else: log.append((name, days[b], round(gap, 4), round(x, 4), f"listed but the price did not move that way: {text}"))
            elif kind == "gap" and gap < .97: m *= gap; why = f"demerger or rights: {text}"
        if not why and near and (gap < .7 or gap > 1.6):
            n = np.searchsorted(ok, b); old, new = P[ok[max(0, n - 10):n], 3], P[ok[n:n + 10], 3]; stays = np.median(new) / np.median(old); busy = n >= 15 and ok[n - 1] - ok[n - 15] <= 20
            snap = min(RATIOS, key=lambda r: abs(np.log(gap / r))); inv = min(RATIOS, key=lambda r: abs(np.log(gap * r))); close_to = lambda x, r, by: abs(np.log(x / r)) < by
            if not busy: why = "big move in a thinly traded stock, left alone"
            elif close_to(gap, snap, .06) and close_to(stays, snap, .2): m *= snap; why = f"inferred: looks like 1/{1 / snap:.3g}"
            elif close_to(gap, 1 / inv, .06) and close_to(stays, 1 / inv, .2): m /= inv; why = f"inferred: looks like a consolidation, x{1 / inv:.3g}"
            elif close_to(stays, gap, .2): why = "unexplained jump, left alone"
            else: why = "big move that did not last, left alone"
        if why: log.append((name, days[b], round(gap, 4), round(m, 4), why))
        if m != 1: f[:b] *= m
    return f


def panel(root, files, moves):
    """Spool sparse daily rows so peak RAM needs only one sorted dense panel."""
    days, names = [], {}
    with tempfile.TemporaryFile(dir=root) as tmp, open(os.path.join(root, "coverage.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["session", "companies", "delivery_file", "valid_delivery", "included"])
        for n, p in enumerate(files):
            d = dt.date.fromisoformat(os.path.basename(p)[:-4])
            got = prices(p)
            q = os.path.join(root, "delivery", str(d.year), os.path.basename(p))
            dl = delivery(q) if os.path.exists(q) else {}
            valid = sum(0 <= dl.get(s, np.nan) <= r[5] and r[5] > 0 for s, r in got.items())
            w.writerow([d, len(got), os.path.exists(q), valid, len(got) >= 20])
            if len(got) < 20:
                continue
            day_rows = {}
            for s, r in got.items():
                i = names.setdefault(final(s, d, moves), len(names))
                if i not in day_rows or r[4] > day_rows[i][4]:
                    day_rows[i] = [*r, dl.get(s, np.nan)]
            days.append(d)
            np.save(tmp, np.array(list(day_rows), np.int32))
            np.save(tmp, np.array(list(day_rows.values()), np.float32))
            if n % 500 == 0:
                print(f"  read up to {d}, {len(names)} companies so far", flush=True)
        if not days:
            raise ValueError("No price sessions with at least 20 companies")
        order = np.argsort(list(names))
        remap = np.argsort(order)
        M = np.full((7, len(days), len(names)), np.nan, np.float32)
        tmp.seek(0)
        for t in range(len(days)):
            idx = remap[np.load(tmp, allow_pickle=False)]
            M[:, t, idx] = np.load(tmp, allow_pickle=False).T
    return days, np.array(list(names))[order], M


def main(root, export=False):
    files = sorted(os.path.join(p, f) for p, _, fs in os.walk(os.path.join(root, "prices")) for f in fs if f.endswith(".csv"))
    moves = changes(root)
    days, names, M = panel(root, files, moves)
    T, N = len(days), len(names)
    acts, log = collections.defaultdict(list), []
    for s, x in actions(root).items():
        for a in x: acts[final(s, a[0], moves)].append(a)
    for i, s in enumerate(names):
        f = adjust(s, days, M[:4, :, i].T.astype(float), acts.get(s, []), log); M[:4, :, i] *= f
    np.savez(os.path.join(root, "panel.npz"), days=np.array(days, "datetime64[D]"), names=names, **{k: M[n] for n, k in enumerate((*FIELDS, "delivered"))})
    with open(os.path.join(root, "adjustments.csv"), "w", newline="", encoding="utf-8") as fh: w = csv.writer(fh); w.writerow(["company", "date", "open_vs_last_close", "factor", "why"]); w.writerows(log)
    last = [days[np.flatnonzero(~np.isnan(M[3, :, i]))[-1]] for i in range(N)]; why = collections.Counter(x[4].split(":")[0] for x in log)
    print(f"{T} sessions, {days[0]} to {days[-1]}; {N} companies, {sum(x < days[-1] - dt.timedelta(days=60) for x in last)} of them no longer trading\nCorrections: " + ", ".join(f"{k} {v}" for k, v in why.most_common()))
    if export: to_csv(root, days, names, M)


def to_csv(root, days, names, M):
    """The layout ChartMunshi's own backtest reads, with IIM Ahmedabad's market return as the index because NSE's index files start in 2012."""
    out = os.path.join(root, "archive")
    target = os.path.join(out, "daily")
    if os.path.isdir(target) and os.listdir(target):
        raise ValueError("Use a fresh archive directory to avoid mixing exports")
    os.makedirs(target, exist_ok=True)
    for i, s in enumerate(names):
        with open(os.path.join(out, "daily", re.sub(r"[^\w&-]", "_", s.lower()) + ".csv"), "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(["Date", "Open", "High", "Low", "Close", "Volume", "Series"])
            for t in np.flatnonzero(~np.isnan(M[3, :, i])):   # volume = rupee value / adjusted close, so that turnover stays right
                w.writerow([days[t], *(f"{x:.4f}" for x in M[:4, t, i]), round(float(M[4, t, i] / M[3, t, i])), "EQ"])
    v, rows = 1000.0, [["Date", "Close"]]
    for r in csv.DictReader(io.StringIO(read(os.path.join(root, "factors", "iima_daily.csv")))):
        try:
            ret = float(r["MF"]) + float(r["RF"])
        except (ValueError, TypeError):
            continue
        if np.isfinite(ret):
            v *= 1 + ret / 100
            rows.append([r["Date"], f"{v:.2f}"])
    if len(rows) == 1:
        raise ValueError("No finite IIMA daily market returns")
    meta = dict(file="iima market.csv", name="IIMA market proxy (MF + RF)",
                start=rows[1][0], end=rows[-1][0], observations=len(rows) - 1,
                dividends="not independently verified", preadjusted=True)
    with open(os.path.join(target, meta["file"]), "w", newline="") as fh:
        csv.writer(fh).writerows(rows)
    with open(os.path.join(out, "benchmark.json"), "w") as fh:
        json.dump(meta, fh, indent=2)
    with open(os.path.join(out, "isin_symbol_map.json"), "w") as fh: json.dump({"sym2isin": {}}, fh)
    print(f"Exported to {out}. Now: CHARTMUNSHI_ARCHIVE={out} python3 scripts/strategies.py backtest --full --since 1996-01-01")


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x != "--export"]
    if len(a) != 1: sys.exit(__doc__)
    main(a[0], "--export" in sys.argv)
