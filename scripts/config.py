"""The user's choices. Looked for in $CHARTMUNSHI_CONFIG, ./config.json, then ~/.chartmunshi/config.json; anything missing uses the default.

  python3 config.py show          the settings in use and where they came from
  python3 config.py check FILE    check a config file before saving it
  python3 config.py export        everything personal in one block: settings, own rules, own strategies. Mail it to yourself to use it on another device
  python3 config.py import FILE   set this machine or cloud run up from such a block (the file may be the whole email)
"""
import json, os, sys

DEFAULTS = {
    "name": "", "email": "", "delivery": "file",                    # delivery: gmail or file
    "buckets": ["Midcap", "Smallcap"],                              # Largecap, Midcap, Smallcap
    "swing": ["breakout", "base", "pullback", "leader", "gap"],     # see strategies/; bounce is off: it lost money in our test
    "long_term": ["growth", "compounder", "turnaround", "cheap"],
    "weak_market": "small",                                         # small (half size), cash (no new swing trades), normal
    "risk_pct": {"Largecap": 1.0, "Midcap": 1.0, "Smallcap": 0.75}, # % of capital lost if the stop is hit
    "max_position_pct": {"Largecap": 25, "Midcap": 20, "Smallcap": 12},
    "max_open_risk_pct": 6, "max_open_calls": 8,
    "avoid_sectors": [], "max_pledge_pct": 10, "watchlist": [],
    "holdings_file": "",                                            # a private CSV on this machine: symbol,quantity,average_price
    "strategy_settings": {},                                        # change a built-in without editing it: {"breakout": {"max_days": 20}}
    "theme": "catppuccin",                                          # muted pastels; see theme.py for the others
    "detail": "short",                                              # short = 30-second email, normal = about twice that
    "language": "English"}
CHOICES = {"buckets": {"Largecap", "Midcap", "Smallcap"}, "long_term": {"growth", "compounder", "turnaround", "cheap"},
           "weak_market": {"small", "cash", "normal"}, "delivery": {"gmail", "file"}, "detail": {"short", "normal"}, "theme": {"catppuccin", "evergreen", "rose-pine", "nord", "tokyo-night", "gruvbox", "midnight", "latte"}}
PLACES = [os.environ.get("CHARTMUNSHI_CONFIG"), "config.json", os.path.expanduser("~/.chartmunshi/config.json")]
PATH = next((p for p in PLACES if p and os.path.exists(p)), None)


def check(c):
    bad = [f"unknown setting: {k}" for k in c if k not in DEFAULTS]
    for k, ok in CHOICES.items():
        v = c.get(k, DEFAULTS[k])
        wrong = set(v if isinstance(v, list) else [v]) - ok
        if wrong:
            bad.append(f"{k}: {', '.join(map(str, wrong))} is not one of {', '.join(sorted(ok))}")
    if not c.get("buckets", DEFAULTS["buckets"]):
        bad.append("buckets is empty")
    if c.get("delivery") == "gmail" and "@" not in c.get("email", ""):
        bad.append("delivery is gmail but email is empty")
    for k, v in c.get("risk_pct", {}).items():
        if not isinstance(v, (int, float)) or not 0 < v <= 3:
            bad.append(f"risk_pct {k}: {v} should be above 0 and at most 3")
    return bad


def home(*parts):
    """A path in the user's own folder: where their config file is, else ~/.chartmunshi. Updates of the plugin never touch it."""
    return os.path.join(os.path.dirname(os.path.abspath(PATH)) if PATH else os.path.expanduser("~/.chartmunshi"), *parts)


_C = None


def load():
    c = json.load(open(PATH, encoding="utf-8")) if PATH else {}
    bad = check(c)
    if bad:
        sys.exit(f"Problems in {PATH}:\n- " + "\n- ".join(bad))
    return {k: {**v, **c[k]} if isinstance(v, dict) and v and k in c else c.get(k, v) for k, v in DEFAULTS.items()}


def get(key):
    global _C
    _C = _C or load()
    return _C[key]


MARK = "CHARTMUNSHI SETTINGS"


def read(p):
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def export():
    d = home("strategies"); own = {f[:-5]: json.loads(read(os.path.join(d, f))) for f in sorted(os.listdir(d)) if f.endswith(".json")} if os.path.isdir(d) else {}
    tests = json.loads(read(home("strategy_stats.json")) or "{}")
    print(f"{MARK}\n" + json.dumps({"config": json.loads(read(PATH)) if PATH else {}, "my_rules": read(home("my-rules.md")), "strategies": own, "strategy_stats": tests}, indent=1, ensure_ascii=False) + f"\nEND {MARK}")


def bring_in(path):
    """Accepts plain text or the JSON a mail tool returned. Only known settings and valid strategy files are written."""
    import re
    t = read(path)
    try:
        j = json.loads(t); t = j.get("plaintextBody") or j.get("body") or t
    except (ValueError, AttributeError):
        pass
    m = re.search(rf"{MARK}\s*(\{{.*\}})\s*END {MARK}", t, re.S)
    if not m:
        sys.exit("No settings block found in that file")
    b = json.loads(m[1]); bad = check(b.get("config", {}))
    if bad:
        sys.exit("Settings not used:\n- " + "\n- ".join(bad))
    d = os.path.expanduser("~/.chartmunshi"); os.makedirs(os.path.join(d, "strategies"), exist_ok=True)
    def put(name, x):
        with open(os.path.join(d, name), "w", encoding="utf-8") as fh: fh.write(x if isinstance(x, str) else json.dumps(x, indent=1, ensure_ascii=False))
    put("config.json", b.get("config", {}))
    if b.get("my_rules"): put("my-rules.md", b["my_rules"])
    if b.get("strategy_stats"): put("strategy_stats.json", b["strategy_stats"])
    for k, v in (b.get("strategies") or {}).items():
        if re.fullmatch(r"[a-z0-9-]{1,40}", k): put(f"strategies/{k}.json", v)
    print(f"Settings in place in {d}: {len(b.get('strategies') or {})} own strategies, {'own rules' if b.get('my_rules') else 'no own rules'}")


def hello():
    """Once per machine: tell a new user that setup is waiting."""
    d = os.path.expanduser("~/.chartmunshi"); mark = os.path.join(d, ".greeted")
    if PATH or os.path.exists(mark):
        return
    os.makedirs(d, exist_ok=True); open(mark, "w").close()
    print("The ChartMunshi plugin is installed but not set up. In your first reply, add one line: ChartMunshi needs a 3-minute setup; say \"set up ChartMunshi\" to start.")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a in (["hello"], ["export"]) or a[:1] == ["import"] and len(a) == 2:
        sys.exit({"hello": hello, "export": export, "import": lambda: bring_in(a[1])}[a[0]]())
    if a == ["show"]:
        print(f"From {PATH or 'the defaults (no config file yet: run the setup skill)'}"); print(json.dumps(load(), indent=1, ensure_ascii=False))
    elif len(a) == 2 and a[0] == "check":
        bad = check(json.load(open(a[1], encoding="utf-8")))
        sys.exit("Problems:\n- " + "\n- ".join(bad)) if bad else print("OK")
    else:
        sys.exit(__doc__)
