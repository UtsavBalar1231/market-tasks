"""Charts for the market emails: PNGs sized for a phone, in the user's theme.

  python3 charts.py trend                      Nifty, Midcap 150, Smallcap 250 against their 50 and 200 DMA      -> trend.png
  python3 charts.py sectors                    strongest and weakest sectors against Nifty (needs market.json)    -> sectors.png
  python3 charts.py flows                      FII and DII cash, last 10 sessions                                 -> flows.png
  python3 charts.py oi [SYM]                   call and put open interest by strike, nearest expiry (default NIFTY) -> oi_SYM.png
  python3 charts.py map                        yearly return against worst fall for every strategy, from the tests       -> map.png
  python3 charts.py stock SYM [--entry X --stop X --t1 X --t2 X --zone LOW:HIGH --days 110]
                                               candles, volume, 50/200 DMA and the trade levels                   -> stock_SYM.png
"""
import io, json, subprocess, sys

try:
    import matplotlib
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", "matplotlib"])
    import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

import mdata, mscan, runlog, theme

BG, GRID, INK, MUTED, UP, DOWN, BLUE, GOLD = theme.CARD, theme.LINE, theme.INK, theme.MUTED, theme.GOOD, theme.BAD, theme.INFO, theme.WARN
plt.rcParams.update({"font.family": ["Inter", "DejaVu Sans"], "font.size": 9.5, "text.color": INK, "axes.facecolor": BG, "figure.facecolor": BG, "savefig.facecolor": BG,
                     "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.spines.left": False, "axes.spines.bottom": False, "ytick.left": False, "xtick.bottom": False, "axes.grid": False, "axes.unicode_minus": False})


def canvas(h, n=1, **k):
    return plt.subplots(n, 1, figsize=(4.5, h), dpi=200, **k)


def save(fig, name):
    fig.savefig(name, dpi=200)
    plt.close(fig)
    print(f"{name} written")


def dates(ax, ds, n=4):
    at = [round(i * (len(ds) - 1) / (n - 1)) for i in range(n)]
    ax.set_xticks(at, [f"{ds[i].day} {ds[i]:%b}" for i in at])
    ax.get_xticklabels()[0].set_ha("left"); ax.get_xticklabels()[-1].set_ha("right")


def avg(c, n, last):
    return [sum(c[i - n + 1:i + 1]) / n if i >= n - 1 else None for i in range(len(c) - last, len(c))]


def spread(vals, gap):
    """Nudge label positions apart so they never overlap; keeps their order."""
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    out = list(vals)
    for a, b in zip(order, order[1:]):
        out[b] = max(out[b], out[a] + gap)
    shift = (sum(out) - sum(vals)) / len(vals) if vals else 0
    return [x - shift for x in out]


def map_(_):
    import strategies
    with open(strategies.STATS, encoding="utf-8") as fh:
        bench = json.load(fh)["benchmark"]
    cats = {**strategies.catalogue(), **strategies.catalogue("screens")}; got = strategies.saved(cats)
    pts = [(r["portfolio"]["fall"], r["portfolio"]["cagr"], k, r["proof"]) for k, r in got.items() if r.get("portfolio")]
    low = min((p[1] for p in pts if p[1] > -15), default=-5) - 2; out = [p for p in pts if p[1] <= -15]; pts = [p for p in pts if p[1] > -15]
    fig, ax = canvas(5); col = {"good": UP, "mixed": BLUE, "weak": GOLD, "failed": DOWN}
    ax.axhline(bench["cagr"], color=GRID, lw=1, zorder=0); ax.axvline(bench["fall"], color=GRID, lw=1, zorder=0); ax.plot(bench["fall"], bench["cagr"], "D", ms=8, color=INK, zorder=3)
    ax.annotate(bench["name"], (bench["fall"], bench["cagr"]), xytext=(-8, 7), textcoords="offset points", ha="right", fontsize=9, fontweight="bold", color=INK)
    ax.set_xlim(min(p[0] for p in pts) - 4, max(p[0] for p in pts) + 9); ax.set_ylim(low, max(p[1] for p in pts) + 3)
    taken = [(x - .8, x + .8, y) for x, y, _, _ in pts] + [(bench["fall"] - 11, bench["fall"] + 1, bench["cagr"] + .7)]
    for x, y, k, pr in sorted(pts, key=lambda p: -p[1]):
        ax.plot(x, y, "o", ms=8, color=col.get(pr, MUTED), zorder=3); w = len(k) * .95
        spots = [(x + 1.3, y, "left"), (x - 1.3, y, "right"), (x, y + .95, "center"), (x, y - .95, "center"), (x + 1, y - .8, "left"), (x - 1, y + .8, "right")]
        box = lambda s: (s[0] - {"left": 0, "right": w, "center": w / 2}[s[2]], s[0] + {"left": w, "right": 0, "center": w / 2}[s[2]], s[1])
        hits = lambda s: sum(box(s)[0] < b and box(s)[1] > a and abs(s[1] - c) < .75 for a, b, c in taken)
        s = min(spots, key=hits); taken.append(box(s)); ax.text(s[0], s[1], k, ha=s[2], va="center", fontsize=8.6, color=INK)
    ax.set_xlabel("Worst fall, %"); ax.set_ylabel("Return a year, %"); ax.grid(color=GRID, lw=.4, alpha=.5)
    ax.legend(handles=[plt.Line2D([], [], marker="o", ls="", ms=7, color=c, label=t) for t, c in (("proof good", UP), ("mixed", BLUE), ("weak", GOLD), ("failed", DOWN))], loc="lower center", bbox_to_anchor=(.45, -.24), ncol=4, frameon=False, fontsize=8.6, handletextpad=.1, columnspacing=1)
    fig.subplots_adjust(left=.13, right=.97, top=.97, bottom=.21)
    if out: fig.text(.03, .012, "Off the chart: " + ", ".join(f"{k} ({y:+.0f}% a year, fell {x:.0f}%)" for x, y, k, _ in out), fontsize=8, color=MUTED)
    save(fig, "map.png")


def trend(_):
    fig, axs = canvas(4.7, 3)
    for ax, (name, lab) in zip(axs, (("nifty 50", "Nifty 50"), ("nifty midcap 150", "Midcap 150"), ("nifty smallcap 250", "Smallcap 250"))):
        rows = mscan.series(name); c = [r["c"] for r in rows]; n = 125; x = range(n)
        a50, a200 = avg(c, 50, n), avg(c, 200, n)
        ax.plot(x, a200, color=GOLD, lw=1.6); ax.plot(x, a50, color=BLUE, lw=1.6); ax.plot(x, c[-n:], color=INK, lw=2)
        ax.plot(n - 1, c[-1], "o", ms=6, color=INK, mec=BG, mew=1.5)
        gap = (c[-1] / a200[-1] - 1) * 100
        ax.set_title(lab, loc="left", fontsize=10.5, fontweight="bold", color=INK, pad=5)
        ax.set_title(f"{'▲' if gap >= 0 else '▼'} {abs(gap):.1f}% {'above' if gap >= 0 else 'below'} 200-day", loc="right", fontsize=9.5, color=UP if gap >= 0 else DOWN, pad=5)
        ax.set_yticks([]); ax.set_xlim(0, n + 1)
        dates(ax, [r["d"] for r in rows[-n:]]) if ax is axs[-1] else ax.set_xticks([])
    fig.legend(handles=[plt.Line2D([], [], color=k, lw=2, label=t) for k, t in ((INK, "Price"), (BLUE, "50-day average"), (GOLD, "200-day average"))], loc="lower center", ncol=3, frameon=False, fontsize=9, handlelength=1.3, columnspacing=1.4)
    fig.subplots_adjust(left=.04, right=.96, top=.94, bottom=.125, hspace=.34)
    save(fig, "trend.png")


def sectors(_):
    data = sorted(json.load(open("market.json", encoding="utf-8"))["sectors"], key=lambda s: -s["m1"])
    data = data if len(data) <= 10 else data[:5] + data[-5:]
    fig, ax = canvas(3.3)
    top = max(abs(s["m1"]) for s in data) * 1.0
    for i, s in enumerate(data):
        v = s["m1"]; col = UP if v >= 0 else DOWN
        ax.barh(-i, v, height=.58, color=col)
        ax.text(v + (top * .04 if v >= 0 else -top * .04), -i, f"{v:+.1f}", va="center", ha="left" if v >= 0 else "right", fontsize=9.5, color=INK)
        ax.text(-top * .06 if v >= 0 else top * .06, -i, s["name"].replace("Healthcare Index", "Healthcare").replace("India ", ""), va="center", ha="right" if v >= 0 else "left", fontsize=9.5, color=MUTED)
    ax.axvline(0, color=MUTED, lw=.8)
    ax.set_xlim(-top * 1.35, top * 1.35); ax.set_yticks([]); ax.set_xticks([])
    fig.subplots_adjust(left=.03, right=.97, top=.98, bottom=.02)
    save(fig, "sectors.png")


def flows(_):
    rows = [(d, *v[:2]) for d, v in sorted(mdata.flow_rows().items()) if None not in v[:2]][-10:]
    if len(rows) < 3:
        sys.exit("flows: too little data for a chart")
    fig, ax = canvas(2.7)
    for i, (d, f, g) in enumerate(rows):
        ax.bar(i - .2, f, width=.36, color=BLUE); ax.bar(i + .2, g, width=.36, color=GOLD)
    ax.axhline(0, color=MUTED, lw=.8)
    ax.set_xticks(range(len(rows)), [f"{r[0].day} {r[0]:%b}" if i in (0, len(rows) // 2, len(rows) - 1) else "" for i, r in enumerate(rows)])
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}"); ax.grid(axis="y", color=GRID, lw=.7); ax.set_axisbelow(True)
    fig.legend(handles=[Rectangle((0, 0), 1, 1, color=BLUE, label=f"Foreign (FII) {sum(r[1] for r in rows):+,.0f} cr"), Rectangle((0, 0), 1, 1, color=GOLD, label=f"Domestic (DII) {sum(r[2] for r in rows):+,.0f} cr")],
               loc="upper left", ncol=2, frameon=False, fontsize=9, handlelength=.9, handleheight=.9, bbox_to_anchor=(.02, 1))
    fig.subplots_adjust(left=.14, right=.98, top=.87, bottom=.11)
    save(fig, "flows.png")


def oi(a):
    import csv, zipfile
    sym = (a or ["NIFTY"])[0].upper()
    d, body = mdata.latest(lambda d: f"/content/fo/BhavCopy_NSE_FO_0_0_0_{d:%Y%m%d}_F_0000.csv.zip", raw=True)
    if not body:
        sys.exit("oi: no F&O file")
    z = zipfile.ZipFile(io.BytesIO(body))
    rows = [r for r in csv.DictReader(io.StringIO(z.read(z.namelist()[0]).decode())) if r["TckrSymb"] == sym and r["OptnTp"] in ("CE", "PE") and r["XpryDt"] >= str(mdata.NOW.date())]
    if not rows:
        sys.exit(f"oi: {sym} has no options")
    exp = min(r["XpryDt"] for r in rows); rows = [r for r in rows if r["XpryDt"] == exp]
    spot, lot = float(rows[0]["UndrlygPric"]), 1e5
    ks = sorted({float(r["StrkPric"]) for r in rows}); oi_ = {(float(r["StrkPric"]), r["OptnTp"]): float(r["OpnIntrst"]) / lot for r in rows}
    step = 100 if sym == "NIFTY" else None
    ks = [k for k in ks if not step or k % step == 0]
    mid = min(range(len(ks)), key=lambda i: abs(ks[i] - spot)); ks = ks[max(0, mid - 7):mid + 8]
    fig, ax = canvas(3.9)
    top = max(max(oi_.get((k, t), 0) for k in ks) for t in ("CE", "PE"))
    for i, k in enumerate(ks):
        for t, sg, col in (("PE", -1, UP), ("CE", 1, DOWN)):
            v = oi_.get((k, t), 0)
            ax.barh(i, sg * v, left=sg * top * .17, height=.62, color=col)
            if v == max(oi_.get((q, t), 0) for q in ks):
                ax.text(sg * (v + top * .2), i, f"{v:.0f}", va="center", ha="left" if sg > 0 else "right", fontsize=9.5)
        ax.text(0, i, f"{k:,.0f}", ha="center", va="center", fontsize=8.6, color=MUTED)
    y = sum(1 for k in ks if k < spot) - .5
    ax.axhline(y, color=MUTED, lw=1.2, ls=(0, (5, 3)))
    ax.text(top * 1.36, y + .12, f"now {spot:,.0f}", ha="right", va="bottom", fontsize=9, color=INK)
    ax.text(-top * 1.36, len(ks) + .1, "Puts: support", color=INK, fontsize=9.5, fontweight="bold"); ax.text(top * 1.36, len(ks) + .1, "Calls: resistance", color=INK, fontsize=9.5, fontweight="bold", ha="right")
    ax.set_xlim(-top * 1.38, top * 1.38); ax.set_ylim(-.7, len(ks) + .8); ax.set_xticks([]); ax.set_yticks([])
    fig.text(.5, .015, f"{sym} options, {(e := mdata.dt.date.fromisoformat(exp)).day} {e:%b} expiry, open interest in lakh, {d.day} {d:%b} close", ha="center", fontsize=8.4, color=MUTED)
    fig.subplots_adjust(left=.03, right=.97, top=.99, bottom=.06)
    save(fig, f"oi_{sym}.png")


def stock(a):
    sym = a[0].upper(); opt = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    n = int(opt.pop("days", 110)); rows = mscan.series(sym)
    if len(rows) < 30:
        sys.exit(f"stock: no price history for {sym}")
    c = [r["c"] for r in rows]; n = min(n, len(rows)); view = rows[-n:]
    fig, (ax, av) = canvas(3.9, 2, gridspec_kw={"height_ratios": [5, 1]}, sharex=True)
    for i, r in enumerate(view):
        o, h, l, k = (r[q] or r["c"] for q in "ohlc"); col = UP if k >= o else DOWN
        ax.plot([i, i], [l, h], color=col, lw=.8, solid_capstyle="butt")
        ax.add_patch(Rectangle((i - .36, min(o, k)), .72, max(abs(k - o), (c[-1]) * .0006), facecolor=BG if k >= o else col, edgecolor=col, lw=.8, zorder=3))
        av.bar(i, r["v"], width=.72, color=col, alpha=.75)
    for m, col in ((50, BLUE), (200, GOLD)):
        if len(c) >= m + 5:
            ax.plot(range(n), avg(c, m, n), color=col, lw=1.5, zorder=2)
    lv = {k: float(v) for k, v in opt.items() if k in ("entry", "stop", "t1", "t2")}
    end = n + 1
    if "entry" in lv and "stop" in lv:
        ax.add_patch(Rectangle((n - 22, lv["stop"]), 23, lv["entry"] - lv["stop"], color=DOWN, alpha=.17, lw=0))
    if "entry" in lv and "t1" in lv:
        ax.add_patch(Rectangle((n - 22, lv["entry"]), 23, lv["t1"] - lv["entry"], color=UP, alpha=.17, lw=0))
    if "zone" in opt:
        lo, hi = map(float, opt["zone"].split(":")); ax.axhspan(lo, hi, color=BLUE, alpha=.16, lw=0)
        ax.text(1, hi, f"Buy zone {lo:,.0f} to {hi:,.0f}", va="bottom", fontsize=9, color=INK)
    seen = [r["l"] or r["c"] for r in view] + [r["h"] or r["c"] for r in view] + [v for v in lv.values()] + ([lo, hi] if "zone" in opt else [])
    a0, a1 = min(seen), max(seen); pad = (a1 - a0) * .06; ax.set_ylim(a0 - pad, a1 + pad)
    tags = [("Now", c[-1], INK)] + [({"entry": "Buy", "stop": "Stop", "t1": "Target 1", "t2": "Target 2"}[k], v, {"entry": BLUE, "stop": DOWN}.get(k, UP)) for k, v in lv.items()]
    for (t, v, col), y in zip(tags, spread([t[1] for t in tags], (a1 - a0) * .145)):
        ax.axhline(v, color=col, lw=1, ls=(0, (5, 3)), xmax=n / (n * 1.0 + 1), zorder=1)
        ax.text(1.02, y, f"{t}\n{v:,.0f}" if v >= 1000 else f"{t}\n{v:,.1f}", transform=ax.get_yaxis_transform(), va="center", fontsize=8.6, color=INK, linespacing=1.05, clip_on=False)
        ax.plot([1.004, 1.004], [y - (a1 - a0) * .035, y + (a1 - a0) * .035], transform=ax.get_yaxis_transform(), color=col, lw=2.5, clip_on=False)
    ax.set_xlim(-1, end); ax.set_yticks([]); av.set_yticks([]); dates(av, [r["d"] for r in view])
    fig.legend(handles=[plt.Line2D([], [], color=BLUE, lw=2, label="50-day avg"), plt.Line2D([], [], color=GOLD, lw=2, label="200-day avg")], loc="upper left", ncol=2, frameon=False, fontsize=8.8, handlelength=1.2, bbox_to_anchor=(.01, 1.005))
    fig.subplots_adjust(left=.02, right=.83, top=.92, bottom=.08, hspace=.05)
    save(fig, f"stock_{sym}.png")


if __name__ == "__main__":
    a = sys.argv[1:]; cmds = {"trend": trend, "map": map_, "sectors": sectors, "flows": flows, "oi": oi, "stock": stock}
    if not a or a[0] not in cmds or (a[0] == "stock" and len(a) < 2):
        sys.exit(__doc__)
    runlog.track("charts", a)
    cmds[a[0]](a[1:])
