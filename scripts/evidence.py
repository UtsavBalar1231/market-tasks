"""Validate research content before rendering. No network or delivery side effects."""
import datetime as dt
import json
import math
import re
from pathlib import Path
from urllib.parse import urlsplit

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
FIELDS = ("symbol", "bucket", "strategy", "called", "entry", "stop", "t1",
          "size_pct", "status", "initial_stop", "sector")
HEADER = "SYMBOL | bucket | strategy | date called | entry | stop | 2R | size % | status | initial stop | sector"
CHECKS = ("flags_clear", "filings_checked", "calendar_clear", "surveillance_clear",
          "current_prices", "history_complete", "fresh_trigger", "strategy_eligible")
BUY = {"BUY", "BUY NOW", "ACCUMULATE", "ACCUMULATE BELOW", "GO"}
NUMBER = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?")
SKIP = {"refs", "symbol", "tone", "file", "chart_file", "num", "type", "url",
        "links", "date", "levels", "checks", "id", "follow_up"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def present(x):
    return isinstance(x, str) and bool(x.strip())


def number(x):
    return type(x) in (float, int) and math.isfinite(x)


def timestamp(value):
    when = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(when.tzinfo, "evidence timestamps need a timezone")
    return when


def observations(c):
    sources = {url for name, url in c.get("sources", []) if present(name) and
               urlsplit(url).scheme in ("http", "https") and urlsplit(url).hostname}
    require(sources, "cite sources with labels and URLs")
    cutoff = dt.datetime.fromisoformat(c["date"] + "T" + c["time"]).replace(tzinfo=IST)
    facts = c.get("observations")
    require(isinstance(facts, dict) and facts, "observations missing")
    for key, fact in facts.items():
        require(present(key) and fact["url"] in sources, f"{key}: source not cited")
        require(all(present(fact.get(k)) for k in ("instrument", "page", "period", "unit",
                                                   "revision", "metric")), f"{key}: incomplete provenance")
        require(fact["basis"] in ("standalone", "consolidated", "market"), f"{key}: unknown basis")
        require(timestamp(fact["published"]) <= timestamp(fact["retrieved"]) <= cutoff,
                f"{key}: look-ahead or incorrect observation time")
        require(number(fact["value"]) or present(fact["value"]), f"{key}: missing value")
        require(fact["kind"] in ("quote", "filing", "news", "estimate", "derived", "scan"),
                f"{key}: unknown source type")
        if fact["kind"] == "derived":
            a, b = (facts[i] for i in fact["inputs"])
            require(all(a[k] == b[k] == fact[k] for k in ("instrument", "basis", "period")),
                    f"{key}: incompatible periods, instruments or accounting basis")
            require(a["unit"] == b["unit"], f"{key}: incompatible units")
            x, y = a["value"], b["value"]
            result = {"ratio": lambda: x / y, "percent": lambda: 100 * x / y,
                      "difference": lambda: x - y}[fact["op"]]()
            require(math.isclose(result, fact["value"], abs_tol=1e-8), f"{key}: incorrect arithmetic")
    return facts


def numbers(x):
    if isinstance(x, dict):
        for k, v in x.items():
            if k not in SKIP:
                yield from numbers(v)
    elif isinstance(x, list):
        for v in x:
            yield from numbers(v)
    elif number(x):
        yield float(x)
    elif isinstance(x, str):
        for token in NUMBER.findall(re.sub(r"https?://\S+", "", x)):
            yield float(token.replace(",", ""))


def support(item, facts, label):
    refs = item.get("refs")
    require(isinstance(refs, list) and refs and all(i in facts for i in refs),
            f"{label}: cite observation IDs in refs")
    cited = [facts[i] for i in refs]
    for x in numbers(item):
        require(any(number(f["value"]) and math.isclose(x, f["value"], abs_tol=1e-8)
                    for f in cited), f"{label}: unsupported number {x:g}")
    return cited


def journal(c, facts, records):
    lesson = c["lesson"]
    require(all(present(lesson.get(k)) for k in ("id", "instrument", "prior", "alternative",
                                                  "invalidation", "test")), "incomplete lesson")
    require(dt.date.fromisoformat(lesson["follow_up"]) > dt.date.fromisoformat(c["date"]),
            "choose a future follow-up date")
    require(c.get("know") and c["know"][0]["title"].rstrip().endswith(("?", "？")),
            "open Worth knowing with the lesson question")
    require(lesson["refs"] == c["know"][0]["refs"], "link the lesson and its observation")
    cited = support(lesson, facts, "lesson")
    require(any(f["instrument"] == lesson["instrument"] for f in cited), "lesson instrument mismatch")
    def fingerprint(f):
        return tuple(f[k] for k in ("instrument", "metric", "period", "value", "revision"))
    past = [r for r in records if r.get("lesson", {}).get("id") == lesson["id"]]
    if past:
        seen = {fingerprint(r["observations"][i]) for r in past for i in r["lesson"]["refs"]}
        require(any(fingerprint(f) not in seen for f in cited), "repeated lesson needs fresh evidence")


def set_or_check(obj, key, value):
    require(key not in obj or obj[key] == value, f"{key} contradicts the position")
    obj[key] = value


def clear(item, facts, task, day):
    require(item["action"] in BUY, "unsupported sizing action")
    checks = item.get("checks", {})
    require(all(checks.get(k) is True for k in CHECKS), f"{item['symbol']}: incomplete action checks")
    require(any(f["kind"] == "filing" and f["instrument"] == item["symbol"] for f in facts),
            f"{item['symbol']}: filing evidence missing")


    if task == "C":
        market = json.loads(Path("market.json").read_text(encoding="utf-8"))
        require(market["blockers"] == [] and item["symbol"] in market["eligible_symbols"],
                "long-term prices unavailable")
        shortlist = json.loads(Path("longterm.json").read_text(encoding="utf-8"))
        def matches(r):
            filing = r["filing"]
            return (r["symbol"] == item["symbol"] and r["as_of"] == day and r["review_gaps"] == []
                    and r["price_session"] == market["session"] and r["price_blockers"] == []
                    and any(f["instrument"] == item["symbol"] and f["kind"] == "filing" and
                            f["url"] == filing["url"] and f["revision"] == filing["revision"] and
                            f["basis"] == filing["basis"] and timestamp(f["published"]) ==
                            timestamp(filing["filed_at"]) for f in facts))
        require(any(matches(r) for r in shortlist), "long-term filing not verified")


def check_action(item, task, history):
    action = item["action"]
    allowed = {"A": {"GO", "CANCEL", "EXIT AT OPEN"},
               "B": {"BUY", "CANCEL", "RAISE STOP", "EXIT", "PENDING"},
               "C": {"BUY NOW", "ACCUMULATE BELOW", "WAIT FOR"},
               "D": {"REVIEW", "EXIT", "PAUSE"}}
    require(action in allowed[task] | {"HOLD", "WATCH", "WAIT", "AVOID", "NO TRADE", "SKIP"},
            f"unsupported action for task {task}")
    if task == "C" and action in BUY:
        require(not list(numbers(item.get("line", ""))), "keep long-term moves unsized")
    if task != "B":
        require(not item.get("levels"), "only task B may size a trade")
    if task == "A" and action == "GO":
        import strategies
        row = next((r for r in history.get("LEDGER", []) if len(r) >= 11 and
                    r[0] == item["symbol"] and r[8] == "pending"), None)
        require(row and strategies.sizing_reviewed(row[2]), "GO needs a reviewed, delivered pending call")
        if "line" in item:
            require(item["line"] == f"Near ₹{row[4]}. Stop ₹{row[5]}. Allocate {row[7]}%.",
                    "GO differs from the pending call")


def check_live(p, day, history):
    if p.get("action") == "BUY":
        market = json.loads(Path("market.json").read_text(encoding="utf-8"))
        require(market["session"] == day and market["blockers"] == [] and
                market["regime"][p["bucket"]]["call"] in ("RISK-ON", "RISK-OFF", "NEUTRAL"),
                "market session stale or blocked")
        import strategies
        require(p["symbol"] in market["eligible_symbols"], "ineligible symbol")
        require(strategies.sizing_reviewed(p["strategy"]), "lifecycle results pending review")
        scan = json.loads(Path("triggers.json").read_text(encoding="utf-8"))
        require(any(t["signal_date"] == day and p["size_pct"] <= t["size_pct"] and
                    p["sector"] == t["industry"] and all(t[k] == p[k] for k in
                    ("symbol", "strategy", "bucket", "entry", "stop")) for t in scan["triggers"]),
                "no corresponding sized trigger today")
        return
    old = next((r for r in history.get("LEDGER", []) if len(r) >= 9 and
                (r[0], r[2], r[3]) == (p["symbol"], p["strategy"], p["called"])), None)
    require(old and old[1] == p["bucket"] and (len(old) < 11 or p["sector"] == old[10]),
            "unrecognized prior position")
    if old[8] in ("closed", "cancelled"):
        require(p["status"] == old[8], "cannot reopen a finished call")
        return
    calls = json.loads(Path("open_calls.json").read_text(encoding="utf-8"))
    require(any(r["asof"] == day and p["entry"] == (r["fill"] or r["reference"]) and
                p["size_pct"] == r.get("size_pct", float(str(old[7]).rstrip("%"))) and
                all(r[k] == p[k] for k in ("symbol", "strategy", "called", "stop", "initial_stop", "status"))
                for r in calls), "position differs from current replay")


def ledger(c, facts, history):
    import lifecycle
    rows = c["positions"]
    by_name = {p["symbol"]: p for p in rows}
    require(len(by_name) == len(rows), "duplicate ledger symbol")
    previous = {r[0] for r in history.get("LEDGER", []) if len(r) >= 9 and
                r[8].lower() in ("open", "pending")}
    require(previous <= by_name.keys(), "carry forward prior open and pending calls")
    lines = [HEADER]
    for p in rows:
        check_action(p, "B", history)
        require(all(present(p[k]) and not any(s in p[k] for s in "\n\r|")
                    for k in ("symbol", "bucket", "strategy", "sector")), "invalid ledger text")
        require(dt.date.fromisoformat(p["called"]) <= dt.date.fromisoformat(c["date"]), "future call")
        require(p["status"] in ("open", "pending", "closed", "cancelled"), "unknown call status")
        require(all(number(p[k]) and p[k] > 0 for k in ("entry", "initial_stop", "stop", "size_pct"))
                and p["initial_stop"] < p["entry"] and p["stop"] >= p["initial_stop"], "invalid levels")
        set_or_check(p, "t1", round(p["entry"] + 2 * (p["entry"] - p["initial_stop"]), 2))
        cited = support({k: p[k] for k in ("entry", "initial_stop", "stop", "size_pct", "refs")},
                        {i: f for i, f in facts.items() if f["instrument"] == p["symbol"]}, p["symbol"])
        by_status = {"open": {"HOLD", "EXIT", "RAISE STOP"}, "closed": {"EXIT"},
                     "pending": {"BUY", "PENDING", "WAIT"}, "cancelled": {"CANCEL"}}
        require(p["action"] in by_status[p["status"]], "inconsistent position action")
        if p["status"] == "pending" and p["symbol"] not in previous:
            require(p["called"] == c["date"] and p.get("action") == "BUY", "stale new call")
        if p.get("action") == "BUY":
            require(p["status"] == "pending" and p["called"] == c["date"] and
                    p["symbol"] not in previous and p["stop"] == p["initial_stop"], "invalid new BUY")
            clear(p, cited, c["task"], c["date"])
        if not c.get("fixture"):
            check_live(p, c["date"], history)
        lines.append(" | ".join(str(p[k]) for k in FIELDS))
    errors = lifecycle.portfolio_errors(rows)
    require(not errors, ", ".join(errors))
    set_or_check(c["machine"], "LEDGER", "\n".join(lines))
    return by_name


def validate(c, history):
    names = {s["name"].strip().casefold() for s in c["steps"]}
    require(len(names) == len(c["steps"]) and "" not in names and
            [s.get("id") for s in c["steps"]] == list(range(1, len(names) + 1)),
            "use distinct step names and consecutive step IDs")
    facts = observations(c)
    journal(c, facts, history.get("records", []))
    support(dict(why=c["why"], verdict=c["verdict"], refs=c["refs"]), facts, "summary")
    for key in ("tiles", "charts", "near", "know", "next"):
        for item in c.get(key, []):
            support(item, facts, key)
    positions = ledger(c, facts, history) if c["task"] == "B" else {}
    require(all(present(v) for v in c.get("machine", {}).values()), "empty machine section")
    moves = c.get("moves", [])
    require(len({m["symbol"] for m in moves}) == len(moves), "duplicate move")
    buys = {p["symbol"] for p in positions.values() if p.get("action") == "BUY"}
    for m in moves:
        sym, action = m["symbol"], m["action"]
        check_action(m, c["task"], history)
        if c["task"] == "B" and (sym in positions or action not in {"WATCH", "WAIT", "AVOID", "NO TRADE", "SKIP"}):
            require(sym in positions, "missing ledger position")
            p = positions[sym]
            require(action == p["action"], "move differs from ledger action")
            if action == "BUY":
                line = (f"Near ₹{p['entry']}, ceiling ₹{round(p['entry'] * 1.03, 2):g}. "
                        f"Stop ₹{p['stop']}. Allocate {p['size_pct']}%.")
                set_or_check(m, "line", line)
            elif action in ("HOLD", "RAISE STOP"):
                require(p["status"] == "open", "not an open call")
                set_or_check(m, "line", f"Current stop ₹{p['stop']}.")
            else:
                support(m, facts, sym)
        else:
            cited = support(m, facts, sym)
            if action in BUY:
                clear(m, cited, c["task"], c["date"])
    require(buys <= {m["symbol"] for m in moves}, "missing BUY move")
    detailed = set()
    require(any(b["type"] in ("stock", "item", "table", "text", "bullets") for b in c["report"]),
            "missing analysis")
    for b in c["report"]:
        if b["type"] == "section" and not list(numbers(b)):
            continue
        cited = support(b, facts, "report")
        if b["type"] == "text":
            require(len(b["text"].split()) > 1, "explain the evidence")
        if b["type"] == "stock":
            sym = b["symbol"]
            check_action(b, c["task"], history)
            move = next((m for m in moves if m["symbol"] == sym), None)
            require((move and b["action"] == move["action"]) or
                    (not move and b["action"] not in BUY), "stock block differs from moves")
            require(any(f["instrument"] == sym for f in cited), "wrong stock evidence")
            require(sym not in detailed, "duplicate stock report")
            detailed.add(sym)
            if sym in positions:
                p = positions[sym]
                require(b["action"] == p["action"] and b["bucket"] == p["bucket"],
                        "report differs from ledger")
                set_or_check(b, "levels", dict(entry=p["entry"], stop=p["stop"], t1=p["t1"], size=p["size_pct"]))
            elif c["task"] == "B":
                require(not b.get("levels") and b["action"] not in BUY, "no matching position")
            elif b["action"] in BUY or b.get("levels"):
                clear(b, cited, c["task"], c["date"])
            if b["action"] in BUY:
                require(b.get("business_view") in ("neutral", "supports") and b.get("rows"),
                        "missing or adverse business review")
    require(buys <= detailed, "missing BUY analysis")
    require(all(m["symbol"] in detailed for m in moves if m["action"] in BUY),
            "add a stock report for each actionable move")
