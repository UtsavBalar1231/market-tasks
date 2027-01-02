"""Redraws the README pictures and the tables in strategies/README.md. Run it after a new official test.

  python3 docs/make.py          needs Google Chrome and playwright

The emails use made-up companies and made-up prices.
"""
import datetime as dt, json, os, random, re, subprocess, sys, tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SCRIPTS = os.path.join(ROOT, "scripts")


def fake(name, seed, drift, n=420, start=100, vol=.011):
    r = random.Random(seed); c = start; rows = []; d = dt.date(2025, 5, 23)
    while len(rows) < n:
        d += dt.timedelta(days=1)
        if d.weekday() > 4: continue
        o = c * (1 + r.gauss(0, vol / 3)); c = o * (1 + r.gauss(drift, vol)); hi, lo = max(o, c) * (1 + abs(r.gauss(0, vol / 2))), min(o, c) * (1 - abs(r.gauss(0, vol / 2)))
        rows.append({"d": d, "o": o, "h": hi, "l": lo, "c": c, "v": r.uniform(.6, 1.5) * 1e6 * (1.5 if c > o else 1), "dlv": None, "pe": None, "series": "EQ", "src": "made up"})
    k = 500 / rows[-1]["c"] if name == "EXAMPLECO" else 1
    for x in rows:
        for q in "ohlc": x[q] *= k
    return rows


def page(theme):
    """Runs in its own process, because the theme is read once at import."""
    sys.path.insert(0, SCRIPTS)
    with open("config.json", "w") as fh: json.dump({"theme": theme, "email": "you@example.com", "delivery": "gmail"}, fh)
    import mscan
    made = {"nifty 50": fake("a", 4, .0006), "nifty midcap 150": fake("b", 9, .0005), "nifty smallcap 250": fake("c", 21, .0007), "EXAMPLECO": fake("EXAMPLECO", 12, .0022, vol=.019)}
    mscan.series = lambda n: made.get(n) or made["nifty 50"]
    import charts, mail
    charts.trend([]); charts.stock(["EXAMPLECO", "--entry", "500", "--stop", "455", "--t1", "590"]); charts.map_([])
    with open("market.json", "w") as fh: json.dump({"indices": [], "breadth": {}, "regime": {}, "sectors": []}, fh)
    with open("history.json", "w") as fh: fh.write("{}")
    with open(os.path.join(ROOT, "guides", "examples", "B.json"), encoding="utf-8") as fh: c = json.load(fh)
    last = made["nifty midcap 150"][-1]["c"] / (sum(r["c"] for r in made["nifty midcap 150"][-200:]) / 200) - 1
    c["charts"][0]["title"] = f"Midcaps are {abs(last) * 100:.0f}% {'above' if last > 0 else 'under'} their 200-day average"
    c["report"] = c["report"][2:]   # the market tables would need real prices
    with open("content.json", "w", encoding="utf-8") as fh: json.dump(c, fh)
    mail.build("content.json")


def shoot(src, dst, height, width=390, top=0):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); pg = b.new_page(viewport={"width": width, "height": height}, device_scale_factor=2)
        if src.endswith(".svg"):
            with open(src) as fh: pg.set_content(f'<body style="margin:0">{fh.read()}</body>')
        else: pg.goto("file://" + src)
        pg.screenshot(path=dst, full_page=not src.endswith(".svg"), clip={"x": 0, "y": top, "width": width, "height": height}); b.close()


def between(text, tag, new):
    return re.sub(rf"<!-- {tag} -->.*?<!-- /{tag} -->", lambda m: f"<!-- {tag} -->\n{new}\n<!-- /{tag} -->", text, flags=re.S)


def tables():
    sys.path.insert(0, SCRIPTS)
    import mdata, strategies as S
    with open(S.STATS, encoding="utf-8") as fh: b = json.load(fh)
    out, ev = "", ""
    for kind, head in (("strategies", "Swing and position strategies"), ("screens", "Long-term screens (price rules only, bought and held for a year)")):
        cat = S.catalogue(kind); res = S.saved(cat); rows = []
        for k in sorted(cat, key=lambda k: (S.PROOF.index(res[k]["proof"]), -res[k]["portfolio"]["cagr"])):
            r, p = res[k], res[k]["portfolio"]
            rows.append(f"| {cat[k]['name']} (`{k}`) | {r['risk']} | {r['reward']} | {r['proof']} | {p['cagr']:+.0f}% | -{p['fall']:.0f}% | {r['all']['edge']:+.1f}% | {r['all']['win']}% | {r['all']['days']} |"); ev += f"- **{cat[k]['name']}.** {cat[k]['evidence']}\n"
        out += f"\n**{head}**\n\n| | Risk | Reward | Proof | A year | Worst fall | Per trade, against its group | Won | Sessions held |\n|---|---|---|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n"
    n = b["benchmark"]
    through = b.get("through") or {"2027-01-02": "2026-12-24"}.get(b["tested"], "unknown")
    out = (f"Historical simulation from {b['from']} through {through}, {b['cost_pct']}% costs. "
           f"The {n['name']} ({n.get('dividends', 'price index')}) returned {n['cagr']:.0f}% a year "
           f"and fell {n['fall']:.0f}% at its worst.\n" + out)
    nums = "These are the numbers a screen can use:\n\n| Name | Meaning |\n|---|---|\n" + "\n".join(f"| `{k}` | {v} |" for k, v in mdata.NUMBERS.items())
    p = os.path.join(ROOT, "strategies", "README.md")
    with open(p, encoding="utf-8") as fh: t = fh.read()
    for tag, new in (("table", out.strip()), ("evidence", ev.strip()), ("numbers", nums)): t = between(t, tag, new)
    with open(p, "w", encoding="utf-8") as fh: fh.write(t)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        page(sys.argv[1]); sys.exit()
    me = os.path.abspath(__file__); docs = os.path.dirname(me); start = os.getcwd()
    for theme in ("evergreen", "catppuccin"):
        d = tempfile.mkdtemp(); subprocess.run([sys.executable, me, theme], cwd=d, check=True, env={**os.environ, "CHARTMUNSHI_CONFIG": os.path.join(d, "config.json")}, stdout=subprocess.DEVNULL)
        shoot(os.path.join(d, "out", "preview.html"), os.path.join(docs, f"email-{theme}.png"), 1180)
        if theme == "evergreen": shoot(os.path.join(d, "out", "report.html"), os.path.join(docs, "report-stock.png"), 1180)
        else: os.replace(os.path.join(d, "map.png"), os.path.join(docs, "risk-reward.png"))
    shoot(os.path.join(docs, "icon.svg"), os.path.join(ROOT, ".claude-plugin", "icon.png"), 512, 512)
    os.chdir(tempfile.mkdtemp()); os.environ["CHARTMUNSHI_CONFIG"] = "none"; tables()
