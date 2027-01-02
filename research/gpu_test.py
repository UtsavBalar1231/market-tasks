"""Tests every idea in signals.py on the long history, in every setting, and throws out the lucky ones.

  python3 research/gpu_test.py DATA_FOLDER [--device cuda|cpu] [--draws 10000] [--delist 0.3]

Each month it ranks the stocks, buys the best 10, 20 or 30 at the next open and holds them for 1, 3, 6 or 12 months. An idea passes when
all of this is true. These limits were set on 2 January 2027, before any long test:
  1. find      2003 to 2014: beats its own group after costs, by more than the best of all these tries would by luck (adjusted p under 0.05)
  2. confirm   2015 to 2026: still ahead, t of 1.5 or more
  3. stress    1996 to 2002: still ahead. Nobody had looked at these years when the rules were written
  4. steady    at least 70% of the same idea's other settings are ahead in the confirm years too

Worst falls are measured at month ends, so the real ones are deeper. Statistical passes are diagnostic only. Promotion is disabled pending calibration and data review.
Writes results.csv and results.md in the data folder.
"""
import csv, os, sys, time

import numpy as np
import torch

from signals import SIGNALS, Data

KEEP, HOLD, OVER = (10, 20, 30), (1, 3, 6, 12), ("none", "trend", "vol")
GROUPS = {"top 250": (0, 250), "top 500": (0, 500), "251 to 750": (250, 750)}  # by rupees traded over the last 6 months
ERAS = {"find": ("2003-01", "2014-12"), "confirm": ("2015-01", "2026-12"), "stress": ("1996-01", "2002-12"), "all": ("1996-01", "2026-12")}
COSTS = (("2001-07", 2.0), ("2005-01", 1.0), ("2010-01", .7), ("9999-99", .5))  # round trip in %, until that month. Estimates; old markets were expensive
SMALL = .3                                                                     # extra for 251 to 750


def months(days):
    """Position of the last session of each month that has a session after it."""
    m = days.astype("datetime64[M]"); i = np.flatnonzero(m[1:] != m[:-1])
    return i, m[i + 1].astype(str)


def entry_prices(d, at, delist):
    """Open of the first session of each month, the last close if it did not trade. A company that vanished after losing half its
    value loses a further share of what was left; one that vanished near its high was probably taken over and keeps its price."""
    opening = d.open[at + 1]
    p = torch.where(torch.isfinite(opening) & (opening > 0), opening, d.close[at])
    T = len(d.raw)
    n = torch.arange(T, device=p.device)[:, None]
    last = torch.where(d.traded, n, 0).max(0).values; pick = lambda x: x.gather(0, last[None])[0]
    broke = (last < T - 60) & (pick(d.close) < .5 * pick(d.roll(d.close, 252, "max")))
    return torch.where((at[:, None] + 1 > last) & broke, p * (1 - delist), p)


def portfolio(P, pick, h, cost):
    """Monthly return after costs of holding the picks of each month for h months, one h-th of the money in each month's picks."""
    M, k = pick.shape; got = pick >= 0; idx = pick.clamp(min=0); parts = torch.full((h, M), float("nan"), device=P.device, dtype=P.dtype); start = P.gather(1, idx)
    got = got & torch.isfinite(start) & (start > 0)
    old = torch.cat([torch.full_like(pick[:h], -2), pick[:-h]]) if M > h else torch.full_like(pick, -2); kept = (pick[:, :, None] == old[:, None, :]).any(2) & got
    fresh = 1 - kept.sum(1) / got.sum(1).clamp(min=1); before = torch.ones(M, device=P.device, dtype=P.dtype)
    for j in range(h):
        n = M - j - 1
        if n <= 0: break
        now = torch.nanmean(torch.where(got[:n], P[j + 1:j + 1 + n].gather(1, idx[:n]) / start[:n], float("nan")), 1); r = now / before[:n] - 1
        if j == 0: r = r - fresh[:n] * cost[:n]
        r[got[:n].sum(1) < k] = float("nan"); parts[j, j:j + n] = r; before = before.clone(); before[:n] = now
    return parts.mean(0)   # NaN until all h parts are running


def mean_se(x, lag=3):
    """Newey-West mean and standard error per series, preserving calendar gaps."""
    ok = torch.isfinite(x)
    n = ok.sum(0)
    m = torch.where(ok, x, 0.).sum(0) / n.clamp(min=1)
    e = torch.where(ok, x - m, 0.)
    v = (e * e).sum(0)
    for j in range(1, lag + 1):
        v += 2 * (1 - j / (lag + 1)) * (e[j:] * e[:-j]).sum(0)
    se = v.sqrt() / n.clamp(min=1)
    # Apply the existing two-year minimum to each portfolio, not just its era.
    varying = x.masked_fill(~ok, -torch.inf).amax(0) > x.masked_fill(~ok, torch.inf).amin(0)
    valid = (n >= 24) & varying & torch.isfinite(se) & (se > 0) & torch.isfinite(m)
    return m.masked_fill(~valid, torch.nan), se.masked_fill(~valid, torch.nan)


def t_stat(x, lag=3):
    m, se = mean_se(x, lag)
    return m, m / se


def luck(x, draws, block=6, seed=7):
    """Adjusted p for each column: how often the best of all columns does this well when none has any skill. White's reality check in its
    studentised form, resampling blocks of about 6 months. This is the part that wants a GPU."""
    T, J = x.shape
    g = torch.Generator(device=x.device).manual_seed(seed)
    m, se = mean_se(x)
    valid = torch.isfinite(m / se)
    p = torch.ones(J, dtype=torch.float64, device=x.device)
    if not valid.any():
        return p
    x, m, se = x[:, valid], m[valid], se[valid]
    t = m / se
    observed = torch.isfinite(x)
    counts = observed.sum(0)
    e = torch.where(observed, x - m, 0.)
    best = []
    for a in range(0, draws, 1000):
        B = min(1000, draws - a); new = torch.rand(B, T, generator=g, device=x.device) < 1 / block; new[:, 0] = True; first = torch.randint(T, (B, T), generator=g, device=x.device)
        n = torch.arange(T, device=x.device).expand(B, T); began = torch.where(new, n, 0).cummax(1).values; i = (first.gather(1, began) + n - began) % T
        w = torch.zeros(B, T, device=x.device, dtype=x.dtype).scatter_add_(1, i, torch.ones(B, T, device=x.device, dtype=x.dtype)); best.append((w @ e / counts / se).max(1).values)
    maxima = torch.cat(best).sort().values
    if not torch.isfinite(maxima).all():
        raise ValueError("Non-finite bootstrap maximum")
    p[valid] = 1 - torch.searchsorted(maxima, t.contiguous()).double() / len(maxima)
    return p


def yearly(r):
    r = r[~np.isnan(r)]
    if len(r) < 24: return np.nan, np.nan
    v = np.cumprod(1 + r); return (v[-1] ** (12 / len(r)) - 1) * 100, (1 - v / np.maximum.accumulate(np.r_[1, v])[1:]).max() * 100


def factors(root, labels):
    """Align published percentage returns to monthly holding periods."""
    path = os.path.join(root, "factors", "iima_monthly.csv")
    rows = {}
    if os.path.exists(path):
        with open(path) as fh:
            rows = {r["Date"]: r for r in csv.DictReader(fh)}

    def series(field):
        values = np.full(len(labels), np.nan)
        for n, month in enumerate(labels):
            try:
                value = float(rows[month][field]) / 100
            except (KeyError, TypeError, ValueError):
                continue
            if np.isfinite(value):
                values[n] = value
        return values

    cash = series("RF")
    return cash, series("MF") + cash, series("WML")


def comparison(labels, momentum, wml):
    mask = np.isfinite(momentum) & np.isfinite(wml)
    dates = labels[mask]
    if not len(dates):
        return "WML comparison unavailable (no overlapping months)"
    a, b = momentum[mask], wml[mask]
    coverage = f"{len(dates)} months, {dates[0]} to {dates[-1]}"
    if len(dates) < 24 or np.ptp(a) == 0 or np.ptp(b) == 0:
        return f"WML comparison unavailable ({coverage}, sparse or constant series)"
    r = np.corrcoef(a, b)[0, 1]
    return f"IIMA WML vs mom_12_1 excess (top 500, 20 stocks, one month, no overlay), {coverage}, correlation {r:.3f}"


def volatility_weight(r):
    # Use completed months only. Retain the original seven-month warmup.
    sd = torch.full_like(r, torch.nan)
    if len(r) > 7:
        sd[7:] = r[1:-1].unfold(0, 6, 1).std(dim=1)
    return torch.nan_to_num(.05 / sd, nan=1.).clamp(max=1)


def main(root, device, draws, delist, out=None):
    out = out or root
    t0 = time.time()
    if not 0 <= delist <= 1 or draws < 1:
        raise ValueError("Require a delisting fraction in [0, 1] and positive draws")
    with np.load(os.path.join(root, "panel.npz"), allow_pickle=False) as z:
        i, label = months(z["days"])
        if sum(ERAS["find"][0] <= m <= ERAS["find"][1] for m in label) < 24:
            sys.exit("Need at least 24 discovery months in 2003 to 2014")
        d = Data(z, device)
    at = torch.as_tensor(i, device=device)
    P = entry_prices(d, at, delist)
    opening = d.open[at + 1]
    fillable = torch.isfinite(opening) & (opening > 0) & torch.isfinite(P) & (P > 0)
    M = len(i)
    mv = d.median_value()[at]; mv = torch.where(d.traded[at] & (d.sum(d.traded.to(mv.dtype), 126)[at] >= 100), mv, float("nan")); place = torch.nan_to_num(mv, nan=-1).argsort(dim=1, descending=True, stable=True).argsort(1); place = torch.where(torch.isnan(mv), 10 ** 6, place)
    cost = torch.tensor([next(c for end, c in COSTS if m < end) / 100 for m in label], device=device, dtype=P.dtype); R = P[1:] / P[:-1] - 1; R = torch.cat([R, torch.full_like(R[:1], float("nan"))])
    rates, bench, wml = factors(root, label)
    fallback = label[~np.isfinite(rates)]
    cash = torch.as_tensor(np.where(np.isfinite(rates), rates, .005), device=device, dtype=P.dtype)
    mk = torch.cumprod(1 + d.market, 0); up = (mk > d.mean(mk[:, None], 200)[:, 0])[at].to(P.dtype); vals, excess, info = [], [], []
    groups = {}
    for gname, (a, b) in GROUPS.items():
        inside = (place >= a) & (place < b)
        enough = inside.sum(1) >= 100
        group = torch.nanmean(torch.where(inside, R, float("nan")), 1)
        group[~enough] = float("nan")
        groups[gname] = inside, enough, group, cost + (SMALL / 100 if a else 0)
    for name, (fn, _, _) in SIGNALS.items():
        score = fn(d)[at]
        for gname, (inside, enough, group, c) in groups.items():
            s = torch.where(inside & torch.isfinite(score), score, float("-inf"))
            order = s.argsort(dim=1, descending=True, stable=True)[:, :max(KEEP)]
            v = s.gather(1, order)
            # Rank before checking fills. A missing open cannot promote a lower-ranked stock.
            unavailable = torch.isinf(v) | ~enough[:, None] | ~fillable.gather(1, order)
            order = torch.where(unavailable, -1, order)
            for k in KEEP:
                for h in HOLD:
                    r = portfolio(P, order[:, :k], h, c)
                    for o in OVER:
                        if o == "trend": w = up
                        elif o == "vol": w = volatility_weight(r)
                        x = r if o == "none" else w * r + (1 - w) * cash - (w - torch.cat([w[:1], w[:-1]])).abs() * c / 2
                        vals.append(x); excess.append(x - group); info.append((name, gname, k, h, o))
        print(f"  {name}: {len(info)} portfolios so far, {time.time() - t0:.0f} s", flush=True)
    V, X = torch.stack(vals, 1), torch.stack(excess, 1); era = {e: torch.as_tensor([(a <= m <= b) for m in label], device=device) for e, (a, b) in ERAS.items()}; S = {e: [q.cpu().numpy() for q in t_stat(X[w])] for e, w in era.items() if w.sum() >= 24}
    if "find" not in S: sys.exit("There is no data for 2003 to 2014, so nothing can be judged")
    p = luck(X[era["find"]], draws).cpu().numpy(); V, rows = V.cpu().numpy(), []; fam = {}
    candidate = ("mom_12_1", "top 500", 20, 1, "none")
    check = comparison(label, X[:, info.index(candidate)].cpu().numpy(), wml) if candidate in info else "WML comparison unavailable"
    counts = {e: torch.isfinite(X[w]).sum(0).cpu().numpy() for e, w in era.items()}
    era = {e: w.cpu().numpy() for e, w in era.items()}
    for n, x in enumerate(info): fam.setdefault(x[:2], []).append(S["confirm"][0][n] > 0 if "confirm" in S else False)
    for n, x in enumerate(info):
        steady = float(np.mean(fam[x[:2]])); ok = [p[n] < .05, "confirm" in S and S["confirm"][0][n] > 0 and S["confirm"][1][n] >= 1.5, "stress" in S and S["stress"][0][n] > 0, steady >= .7]; row = dict(zip(("idea", "group", "stocks", "months_held", "overlay"), x), passed=False, statistical_pass=all(ok), promotion_eligible=False, luck_p=round(float(p[n]), 4), steady=round(steady, 2))
        for e, w in era.items():
            row[f"{e}_observed"] = int(counts[e][n])
            if e in S: c, fall = yearly(V[w, n]); row.update({f"{e}_year": round(c, 1), f"{e}_fall": round(fall, 1), f"{e}_ahead": round(float(S[e][0][n]) * 1200, 1), f"{e}_t": round(float(S[e][1][n]), 1)})
        rows.append(row)
    rows.sort(key=lambda r: (not r["statistical_pass"], r["luck_p"], -r.get("confirm_t", 0)))
    with open(os.path.join(out, "results.csv"), "w", newline="", encoding="utf-8") as fh: w = csv.DictWriter(fh, rows[0]); w.writeheader(); w.writerows(rows)
    report(out, rows, bench, era, draws, label, fallback, check, delist); print(f"{len(rows)} portfolios, {sum(r['statistical_pass'] for r in rows)} statistical passes, promotion disabled, {time.time() - t0:.0f} s on {device}. See results.md")
    return rows


def report(root, rows, bench, era, draws, label, fallback, check, delist):
    o = [f"# Long test, {label[0]} to {label[-1]}", "", f"{len(rows)} portfolios from {len(SIGNALS)} ideas, {draws:,} random draws. Returns are a year, after costs. \"Ahead\" is against the average stock of the same group, which pays no costs.", ""]
    o += ["**Promotion disabled.** The discovery test flagged 22 of 200 simulated null families at the 5% cutoff. Review calibration, adjustments, coverage and delisting sensitivity.",
          f"Delisting loss assumed {delist:.0%}.",
          "IIMA market proxy (MF + RF). Dividend treatment not independently verified.",
          "Default cash rate of 0.5% per month used for " + (", ".join(fallback) or "no months") + ".",
          check + ". The long-short factor and the long-only excess return differ in construction and timing.", ""]
    for e, w in era.items():
        dates = label[w & np.isfinite(bench)]
        y = yearly(bench[w])
        coverage = f"{len(dates)}/{w.sum()} months"
        if len(dates):
            coverage += f", {dates[0]} to {dates[-1]}"
        result = f"{y[0]:.1f}% a year, worst fall {y[1]:.0f}%" if np.isfinite(y[0]) else "insufficient data"
        o.append(f"- IIMA proxy, {e} ({coverage}), {result}")
    num = lambda r, k, s="": f"{r[k]:+.1f}{s}" if k in r and r[k] == r[k] else "n/a"; best = {}
    for r in rows: best.setdefault(r["idea"], r)
    o += ["", "## Best setting of each idea", "", "| Idea | Statistical pass only | Setting | p after luck | 2003-14 ahead (t) | 2015-26 ahead (t) | 1996-2002 ahead (t) | A year, all | Worst fall |", "|---|---|---|---|---|---|---|---|---|"]
    for k, r in best.items(): o.append(f"| {k}: {SIGNALS[k][1]} | {'yes' if r['statistical_pass'] else 'no'} | {r['group']}, {r['stocks']} stocks, {r['months_held']} months, {r['overlay']} | {r['luck_p']:.3f} | " + " | ".join(f"{num(r, e + '_ahead')} ({num(r, e + '_t')})" for e in ("find", "confirm", "stress")) + f" | {num(r, 'all_year', '%')} | -{r.get('all_fall', float('nan')):.0f}% |")
    o += ["", "The setting shown is the one that did best in the years used for finding, so its 2003-14 numbers flatter it. Judge it by the other two columns.", ""]
    with open(os.path.join(root, "results.md"), "w", encoding="utf-8") as fh: fh.write("\n".join(o))


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0].startswith("-"): sys.exit(__doc__)
    opt = dict(zip(a[1::2], a[2::2])); dev = opt.get("--device") or ("cuda" if torch.cuda.is_available() else "cpu")
    if dev == "cuda" and torch.cuda.get_device_capability(0) == (12, 0) and "sm_120" not in torch.cuda.get_arch_list(): sys.exit("This PyTorch was built without support for RTX 50 cards. Install a build for CUDA 12.8 or newer")
    with torch.no_grad(): main(a[0], dev, int(opt.get("--draws", 10000)), float(opt.get("--delist", .3)))
