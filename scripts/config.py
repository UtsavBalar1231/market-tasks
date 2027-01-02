"""The user's settings, from $CHARTMUNSHI_CONFIG, ./config.json or ~/.chartmunshi/config.json, whichever exists first. Anything missing uses the default.

  python3 config.py show          the settings in use and where they came from
  python3 config.py check FILE    check a config file before saving it
  python3 config.py export        everything personal in one block: settings, own rules, own strategies. Mail it to yourself to use it on another device
  python3 config.py import FILE   set this machine or cloud run up from such a block (the file may be the whole email)
"""
import json, os, sys

DEFAULTS = {
    "profile": "balanced",                                          # careful, balanced or bold: sets every line marked (p). Any setting you write yourself wins over the profile
    "max_risk": "medium", "min_reward": "low",                      # (p) low, medium, high: which strategies and screens "auto" may pick, by their test results
    "experimental": False,                                          # (p) also use risky or less proven ones, at a smaller size
    "swing": "auto",                                                # "auto", or a list of names. ["auto", "-gap", "rocket"] = auto without gap, plus rocket
    "long_term": ["growth", "compounder", "steady"],                # (p) same choices as swing
    "buckets": ["Midcap", "Smallcap"],                              # (p) Largecap, Midcap, Smallcap, Microcap
    "extra_stocks": [],                                             # NSE symbols to scan on top of those groups
    "min_price": 50,
    "capital": 0,                                                   # trading money in rupees, to turn sizes into shares; 0 = show percentages only
    "risk_pct": {"Largecap": 1.0, "Midcap": 1.0, "Smallcap": 0.75, "Microcap": 0.5},  # (p) % of capital lost if the stop is hit
    "max_position_pct": {"Largecap": 25, "Midcap": 20, "Smallcap": 12, "Microcap": 5},  # (p)
    "max_sector_pct": 35, "max_open_risk_pct": 6, "max_open_calls": 8,                    # (p)
    "weak_market": "small",                                         # (p) small (half size), cash (no new swing trades), normal
    "strategy_settings": {}, "screen_settings": {},                 # change a built-in without editing it: {"breakout": {"max_days": 20}}
    "avoid_sectors": [], "max_pledge_pct": 10, "watchlist": [],     # sectors: part of NSE's industry name, such as "Metals"
    "holdings_file": "",                                            # a private CSV on this machine: symbol,quantity,average_price
    "name": "", "email": "", "delivery": "file",                    # delivery: gmail or file
    "theme": "catppuccin",                                          # muted pastels; see theme.py for the others
    "detail": "short",                                              # short = 30-second email, normal = about twice that
    "language": "English"}
PROFILES = {
    "careful": {"min_reward": "medium", "long_term": ["steady", "compounder"], "buckets": ["Largecap", "Midcap"], "risk_pct": {"Largecap": .5, "Midcap": .5, "Smallcap": .25, "Microcap": .25}, "max_position_pct": {"Largecap": 15, "Midcap": 10, "Smallcap": 5, "Microcap": 2}, "max_open_risk_pct": 3, "max_open_calls": 6, "weak_market": "cash"},
    "balanced": {},
    "bold": {"max_risk": "high", "experimental": True, "long_term": ["growth", "rising-star", "compounder", "turnaround"], "buckets": ["Midcap", "Smallcap", "Microcap"], "risk_pct": {"Largecap": 1.25, "Midcap": 1.25, "Smallcap": 1.0, "Microcap": .75}, "max_position_pct": {"Largecap": 25, "Midcap": 20, "Smallcap": 15, "Microcap": 7}, "max_open_risk_pct": 9, "max_open_calls": 10}}
LEVELS, GROUPS = {"low", "medium", "high"}, {"Largecap", "Midcap", "Smallcap", "Microcap"}
CHOICES = {"profile": set(PROFILES), "max_risk": LEVELS, "min_reward": LEVELS, "buckets": GROUPS, "weak_market": {"small", "cash", "normal"}, "delivery": {"gmail", "file"}, "detail": {"short", "normal"},
           "theme": {"catppuccin", "evergreen", "rose-pine", "nord", "tokyo-night", "gruvbox", "midnight", "latte"}}
LIMITS = {"risk_pct": (0, 3), "max_position_pct": (0, 50), "max_sector_pct": (0, 100), "max_open_risk_pct": (0, 20), "max_open_calls": (0, 50), "max_pledge_pct": (-1, 100), "min_price": (-1, 1e6), "capital": (-1, 1e12)}  # above the first, at most the second
PLACES = [os.environ.get("CHARTMUNSHI_CONFIG"), "config.json", os.path.expanduser("~/.chartmunshi/config.json")]
PATH = next((p for p in PLACES if p and os.path.exists(p)), None)


def check(c):
    """What is wrong with these settings, as {setting: why}."""
    if not isinstance(c, dict):
        return {"file": "not a list of settings"}
    bad = {k: "unknown setting" for k in c if k not in DEFAULTS}
    for k, v in c.items():
        if k in bad: continue
        want = DEFAULTS[k]; num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
        if k in ("swing", "long_term"):
            if v != "auto" and not (isinstance(v, list) and all(isinstance(x, str) for x in v)): bad[k] = 'should be "auto" or a list of names'
        elif num(want) and not num(v) or not num(want) and not isinstance(v, type(want)):
            bad[k] = f"should look like {json.dumps(want)}"
        elif k in CHOICES and (wrong := set(v if isinstance(v, list) else [v]) - CHOICES[k]):
            bad[k] = f"{', '.join(map(str, wrong))} is not one of {', '.join(sorted(CHOICES[k]))}"
        elif k in LIMITS:
            lo, hi = LIMITS[k]
            for g, x in v.items() if isinstance(v, dict) else [("", v)]:
                if isinstance(v, dict) and g not in GROUPS: bad[k] = f"{g} is not a size group"
                elif not num(x) or not lo < x <= hi: bad[k] = f"{g} {x} should be above {lo} and at most {hi:g}".strip()
    if c.get("buckets") == []:
        bad["buckets"] = "is empty"
    if c.get("delivery") == "gmail" and "@" not in str(c.get("email", "")):
        bad["email"] = "delivery is gmail but there is no address"
    return bad


def home(*parts):
    """A path in the user's own folder: where their config file is, else ~/.chartmunshi. Updates of the plugin never touch it."""
    return os.path.join(os.path.dirname(os.path.abspath(PATH)) if PATH else os.path.expanduser("~/.chartmunshi"), *parts)


_C = None


def load():
    """Defaults, then the profile, then the user's own settings. A wrong setting falls back and is reported; it never stops a run."""
    try:
        c = json.loads(read(PATH)) if PATH else {}
    except ValueError as e:
        c = {}; complain(f"{PATH} is not valid JSON ({e}), so the defaults were used", "config-broken")
    for k, why in check(c).items():
        complain(f"Setting {k} ignored: {why}", f"config-{k}")
        if isinstance(c, dict): c.pop(k, None)
    c = c if isinstance(c, dict) else {}; out = dict(DEFAULTS)
    for layer in (PROFILES[c.get("profile", "balanced")], c):
        out.update({k: {**out[k], **v} if isinstance(v, dict) and k in LIMITS else v for k, v in layer.items()})
    return out


def complain(what, key):
    import runlog
    print(f"NOTE {what}")
    if not any(r.get("key") == key for r in runlog.rows()):
        runlog.problem(what, key=key, kind="broken")


def get(key):
    global _C
    _C = _C or load()
    return _C[key]


MARK = "CHARTMUNSHI SETTINGS"


def read(p):
    if not os.path.exists(p):
        return ""
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def export():
    def own(kind):
        d = home(kind)
        return {f[:-5]: json.loads(read(os.path.join(d, f))) for f in sorted(os.listdir(d)) if f.endswith(".json")} if os.path.isdir(d) else {}
    block = {"config": json.loads(read(PATH)) if PATH else {}, "my_rules": read(home("my-rules.md")), "strategies": own("strategies"), "screens": own("screens"), "strategy_stats": json.loads(read(home("strategy_stats.json")) or "{}")}
    print(f"{MARK}\n" + json.dumps(block, indent=1, ensure_ascii=False) + f"\nEND {MARK}")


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
    for k, why in bad.items():
        complain(f"Setting {k} left out: {why}", f"config-{k}"); b["config"].pop(k, None)
    d = os.path.expanduser("~/.chartmunshi"); os.makedirs(os.path.join(d, "strategies"), exist_ok=True); os.makedirs(os.path.join(d, "screens"), exist_ok=True)
    def put(name, x):
        with open(os.path.join(d, name), "w", encoding="utf-8") as fh: fh.write(x if isinstance(x, str) else json.dumps(x, indent=1, ensure_ascii=False))
    put("config.json", b.get("config", {}))
    if b.get("my_rules"): put("my-rules.md", b["my_rules"])
    if b.get("strategy_stats"): put("strategy_stats.json", b["strategy_stats"])
    for kind in ("strategies", "screens"):
        for k, v in (b.get(kind) or {}).items():
            if re.fullmatch(r"[a-z0-9-]{1,40}", k) and isinstance(v, dict): put(f"{kind}/{k}.json", v)
    print(f"Settings in place in {d}: {len(b.get('strategies') or {})} own strategies, {'own rules' if b.get('my_rules') else 'no own rules'}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["export"] or a[:1] == ["import"] and len(a) == 2:
        sys.exit({"export": export, "import": lambda: bring_in(a[1])}[a[0]]())
    if a == ["show"]:
        print(f"From {PATH or 'the defaults (no config file yet: run the setup skill)'}"); print(json.dumps(load(), indent=1, ensure_ascii=False))
    elif len(a) == 2 and a[0] == "check":
        bad = check(json.loads(read(a[1])))
        sys.exit("Problems:\n- " + "\n- ".join(f"{k}: {why}" for k, why in bad.items())) if bad else print("OK")
    else:
        sys.exit(__doc__)
