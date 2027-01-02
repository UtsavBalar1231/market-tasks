"""The memory. Every run starts by reading back what earlier runs sent, so nothing is forgotten, repeated or contradicted by accident.

  python3 history.py add FILE ...     put past emails in the archive: plain text, or the JSON a mail tool returned (one message, or several)
  python3 history.py digest [DAYS]    read the archive (default 21 days): open calls, ideas, every stock's last verdicts, problems that keep coming back, missed runs
  python3 history.py stock SYM ...    everything earlier emails said about a stock

The archive is the history folder next to the user's config file. mail.py adds each email it builds. The digest is saved as history.json.
"""
import datetime as dt, json, os, re, sys

import config, runlog

KINDS = {"pre-market": "A", "evening scan": "B", "market news": "C", "weekly market review": "D"}
NAMES = {"A": "Pre-market", "B": "Evening scan", "C": "Market news", "D": "Weekly review"}
HEADS = ("LEDGER", "IDEAS LEDGER", "RECORD", "RUN LOG", "STEPS", "CANDLES", "DATA GAPS", "SOURCES", "YOUR MOVES", "FULL REPORT", "WORTH KNOWING", "NEXT UP", "AT A GLANCE", "CLOSEST TO A BUY", "WATCHLIST", "THEMES")
WORDS = r"(BUY NOW|BUY|ACCUMULATE|WAIT|AVOID|WATCH|NO TRADE|HOLD|EXIT|CANCEL|GO|SELL|RAISE STOP|BOOK HALF|TENDER|SKIP|PAUSE)"


def folder():
    p = config.home("history"); os.makedirs(p, exist_ok=True)
    return p


def kind(subject):
    return next((k for w, k in KINDS.items() if w in subject.lower()), None)


def keep(body, subject, date):
    k = kind(subject)
    if not k:
        return None
    p = os.path.join(folder(), f"{date}_{k}.txt")
    open(p, "w", encoding="utf-8").write(f"SUBJECT: {subject}\nDATE: {date}\n\n{body}")
    return p


def add(paths):
    n = 0
    for p in paths:
        t = open(p, encoding="utf-8", errors="replace").read()
        try:
            found = []
            def walk(x):
                if isinstance(x, dict):
                    if x.get("subject") and (x.get("plaintextBody") or x.get("body")): found.append(x)
                    for v in x.values(): walk(v)
                elif isinstance(x, list):
                    for v in x: walk(v)
            walk(json.loads(t))
            for m in found:
                when = dt.datetime.fromisoformat(m["date"].replace("Z", "+00:00")).astimezone(dt.timezone(dt.timedelta(hours=5, minutes=30))).date() if "T" in str(m.get("date", "")) else dt.date.today()
                n += bool(keep(m.get("plaintextBody") or m["body"], m["subject"], when))
        except ValueError:
            s = re.search(r"^SUBJECT: (.+)", t, re.M); d = re.search(r"^DATE: (\S+)", t, re.M)
            n += bool(s and d and keep(t.split("\n\n", 1)[-1], s[1], d[1]))
    print(f"{n} past emails archived in {folder()}")


def sections(t):
    out, cur = {}, "TOP"
    for ln in t.splitlines():
        h = re.match(r"^(?:\d\d\s+)?([A-Z][A-Z ,]+?)(?: \(.*\))?:?$", ln.strip())
        r = re.match(r"^RECORD:\s*(.+)", ln)
        if r: out["RECORD"] = [r[1]]; continue
        if h and h[1] in HEADS: cur = h[1]; out.setdefault(cur, []); continue
        out.setdefault(cur, []).append(ln)
    return out


def emails(days=21):
    since, out = dt.date.today() - dt.timedelta(days=days), []
    for f in sorted(os.listdir(folder())):
        m = re.match(r"(\d{4}-\d\d-\d\d)_([ABCD])\.txt$", f)
        if m and dt.date.fromisoformat(m[1]) >= since:
            t = open(os.path.join(folder(), f), encoding="utf-8").read(); out.append({"date": m[1], "kind": m[2], "text": t, "parts": sections(t)})
    return out


def table(lines):
    return [[x.strip() for x in ln.split("|")] for ln in lines if ln.count("|") >= 2 and not ln.upper().startswith(("SYMBOL", "KIND |"))]


_LOGS = None


def streak(key):
    """In how many of the last emails of any kind, counting back without a break per kind, this problem was already logged."""
    global _LOGS
    if _LOGS is None:
        _LOGS = {}
        for e in emails():
            _LOGS.setdefault(e["kind"], []).append({r[1] for r in table(e["parts"].get("RUN LOG", []))})
    best = 0
    for runs in _LOGS.values():
        n = 0
        for keys in reversed(runs):
            if key not in keys: break
            n += 1
        best = max(best, n)
    return best


def verdicts(es):
    """{symbol: [(date, kind, action, line)]}, from lines such as 'BUY XYZ: ...' or 'XYZ: WAIT. ...'."""
    out = {}
    for e in es:
        for ln in e["text"].splitlines():
            m = re.match(rf"^-?\s*{WORDS} ([A-Z0-9&-]{{2,15}}):\s*(.+)", ln)
            a, s, x = (m[1], m[2], m[3]) if m else (None,) * 3
            if not m and (m := re.match(rf"^-?\s*([A-Z0-9&-]{{2,15}})(?: \([^)]*\))?\s*(?:[:-]|\b)\s*{WORDS}\b[:.,]?\s*(.*)", ln)):
                s, a, x = m[1], m[2], m[3]
            if s and s not in ("NO", "THE", "GO") and not s.isdigit():
                seen = out.setdefault(s, [])
                if (e["date"], e["kind"], a) not in [q[:3] for q in seen]: seen.append((e["date"], e["kind"], a, x[:160]))
    return out


def digest(days=21):
    es = emails(days); out = {"emails": [(e["date"], e["kind"]) for e in es]}
    print(f"LOOK BACK: {len(es)} earlier emails in {days} days" + (f", {es[0]['date']} to {es[-1]['date']}" if es else ". First run, or the archive is empty: fetch past emails and run history.py add"))
    if not es:
        runlog.problem("No earlier emails were found, so this run has no memory of past calls", key="history-empty")
    latest = {k: [e for e in es if e["kind"] == k][-1] for k in "ABCD" if any(e["kind"] == k for e in es)}
    for k, e in latest.items():
        top = [x for x in e["text"].split("\n\n", 1)[-1].splitlines() if x.strip() and x.strip() not in HEADS and "BOTTOM LINE" not in x][:2]
        print(f"  last {NAMES[k]} {e['date']}: {' '.join(top)[:230]}")
    for name, k in (("LEDGER", "B"), ("IDEAS LEDGER", "C")):
        src = next((e for e in reversed(es) if e["kind"] == k and name in e["parts"]), None); rows = table(src["parts"][name]) if src else []
        out[name] = rows; print(f"\n{name} ({src['date'] if src else 'none found'}): {len(rows)} rows")
        for r in rows: print("  " + " | ".join(r)[:260])
    rec = next((e["parts"]["RECORD"][0] for e in reversed(es) if e["parts"].get("RECORD")), None); out["RECORD"] = rec
    print(f"\nRECORD: {rec or 'none yet'}")
    v = verdicts(es); changed = {s: x for s, x in v.items() if len({q[2] for q in x}) > 1}; out["verdicts"] = v
    print(f"\nVERDICTS THAT CHANGED ({len(changed)}). Explain any further change; don't flip without a reason")
    for s, x in sorted(changed.items(), key=lambda q: q[1][-1][0], reverse=True)[:25]: print(f"  {s}: " + " -> ".join(f"{a} ({d[5:]} {k})" for d, k, a, _ in x[-5:]))
    same = [s for s, x in v.items() if s not in changed]
    if same: print(f"  unchanged: " + ", ".join(f"{s} {v[s][-1][2]}" for s in sorted(same)[:60]))
    logs = {}
    for e in es:
        for r in table(e["parts"].get("RUN LOG", [])):
            if len(r) >= 4: logs.setdefault(r[1], []).append((e["date"], e["kind"], r[0], r[3], r[6] if len(r) > 6 else ""))
    out["problems"] = logs; print(f"\nPROBLEMS LOGGED BEFORE ({len(logs)}), most frequent first. If one is back, use the same key")
    for k, x in sorted(logs.items(), key=lambda q: -len(q[1]))[:20]: print(f"  {k}: {len(x)} times, last {x[-1][0]} ({x[-1][2]}): {x[-1][3][:140]}" + (f" FIX: {x[-1][4][:120]}" if x[-1][4] else ""))
    gaps = [(e["date"], e["kind"], " ".join(e["parts"]["DATA GAPS"])[:400]) for e in es if e["parts"].get("DATA GAPS")]
    for d, k, g in gaps[-4:]: print(f"  older format, {d} {NAMES[k]}: {g}")
    missed = []
    if es:
        import mscan
        hol = mscan.meta()[1]; d = max(dt.date.fromisoformat(es[0]["date"]), dt.date.today() - dt.timedelta(days=10)); have = {(e["date"], e["kind"]) for e in es}; used = {e["kind"] for e in es}
        while d < dt.date.today():
            due = ("D",) if d.weekday() == 5 else () if d.weekday() == 6 else ("C",) if d in hol else ("A", "B", "C")
            missed += [(str(d), k) for k in due if k in used and (str(d), k) not in have]; d += dt.timedelta(days=1)
    out["missed"] = missed; print("\nRUNS WITH NO EMAIL, last 10 days: " + (", ".join(f"{d} {NAMES[k]}" for d, k in missed) or "none"))
    if missed: runlog.problem(f"{len(missed)} earlier runs left no email: " + ", ".join(f"{d} {NAMES[k]}" for d, k in missed), key="runs-missing", kind="broken", effect="Calls and news from those days were never reviewed", fix="Check those runs in the scheduled-task history")
    json.dump(out, open("history.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] not in ("add", "digest", "stock"): sys.exit(__doc__)
    runlog.track("history", a)
    if a[0] == "add": add(a[1:])
    elif a[0] == "digest": digest(int(a[1]) if len(a) > 1 else 21)
    else:
        for s in a[1:]:
            print(f"\n{s}")
            for e in emails(60):
                for ln in e["text"].splitlines():
                    if re.search(rf"(?<![A-Z0-9]){re.escape(s)}(?![A-Z0-9])", ln): print(f"  {e['date']} {NAMES[e['kind']]}: {ln.strip()[:420]}")
