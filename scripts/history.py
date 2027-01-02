"""Reads back what earlier runs sent, so a new run knows the open calls, the ideas and what went wrong before.

  python3 history.py add FILE ...     put past emails in the archive: plain text, or the JSON a mail tool returned (one message, or several)
  python3 history.py digest [DAYS]    read the archive (default 60 days): open calls, ideas, every stock's last verdicts, problems that keep coming back, missed runs
  python3 history.py snapshot NEW_FILE  back up the journal and print its checksum
  python3 history.py restore FILE SHA256  restore into an empty profile
  python3 history.py stock SYM ...    everything earlier emails said about a stock

The archive is the history folder next to the user's config file. Only confirmed deliveries and imported sent items appear here. The digest is saved as history.json.
"""
import datetime as dt, json, os, re, sys

from pathlib import Path

import config, delivery, runlog

KINDS = {"pre-market": "A", "evening scan": "B", "market news": "C", "weekly market review": "D", "weekly review": "D"}
NAMES = {"A": "Pre-market", "B": "Evening scan", "C": "Market news", "D": "Weekly review"}
HEADS = ("LEDGER", "IDEAS LEDGER", "RECORD", "RUN LOG", "STEPS", "CANDLES", "DATA GAPS", "SOURCES", "YOUR MOVES", "FULL REPORT", "WORTH KNOWING", "NEXT UP", "AT A GLANCE", "CLOSEST TO A BUY", "WATCHLIST", "THEMES")
WORDS = r"(BUY NOW|BUY|ACCUMULATE|WAIT|AVOID|WATCH|NO TRADE|HOLD|EXIT|CANCEL|GO|SELL|RAISE STOP|BOOK HALF|TENDER|SKIP|PAUSE)"


def folder():
    p = config.home("history"); os.makedirs(p, exist_ok=True)
    return p


def kind(subject):
    return next((k for w, k in KINDS.items() if w in subject.lower()), None)


def sent_date(value):
    if not isinstance(value, str):
        raise ValueError("missing sent date")
    if len(value) == 10:
        return dt.date.fromisoformat(value)
    stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("timestamp must include its timezone")
    return stamp.astimezone(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()


def messages(data):
    if isinstance(data, dict):
        if "subject" in data and ("plaintextBody" in data or "body" in data):
            yield data
        else:
            for v in data.values():
                yield from messages(v)
    elif isinstance(data, list):
        for v in data:
            yield from messages(v)


def add(paths):
    n = 0
    for p in paths:
        text = Path(p).read_text(encoding="utf-8")
        try:
            items = list(messages(json.loads(text)))
        except json.JSONDecodeError:
            head, _, body = text.partition("\n\n")
            fields = {k.lower(): v.strip() for k, sep, v in (line.partition(":") for line in head.splitlines()) if sep}
            items = [dict(fields, body=body)]
        for m in items:
            try:
                day = sent_date(m.get("date"))
                subject = m.get("subject")
                body = m.get("plaintextBody") or m.get("body")
                task = m.get("task") or kind(subject or "")
                if (not isinstance(subject, str) or not subject.strip() or not isinstance(body, str)
                        or not body.strip() or task not in NAMES):
                    raise ValueError("expected a task, subject and plain-text body")
                n += delivery.import_sent(str(day), task, subject, body, str(m.get("id") or ""))
            except (ValueError, TypeError, AttributeError) as exc:
                print(f"Skipped {p}: {exc}")
    print(f"{n} past emails archived in {folder()}")
    return n


def sections(t):
    out, cur = {}, "TOP"
    for ln in t.splitlines():
        h = re.match(r"^(?:\d\d\s+)?([A-Z][A-Z ,]+?)(?: \(.*\))?:?$", ln.strip())
        r = re.match(r"^RECORD:\s*(.+)", ln)
        if r: out["RECORD"] = [r[1]]; continue
        if h and h[1] in HEADS: cur = h[1]; out.setdefault(cur, []); continue
        out.setdefault(cur, []).append(ln)
    return out


def emails(days=60):
    since = dt.date.today() - dt.timedelta(days=days)
    out = []
    for row in delivery.delivered(since):
        text = f"SUBJECT: {row['subject']}\nDATE: {row['day']}\n\n{row['body']}"
        content = json.loads(row["content"])
        parts = sections(text)
        for key, value in content.get("machine", {}).items():
            parts[key] = str(value).splitlines()
        out.append({"date": row["day"], "kind": row["task"], "text": text, "parts": parts,
                    "id": row["id"], "content": content})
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


def due_lessons(records, today):
    """Only the latest revision for the same instrument and concept remains due."""
    latest = {}
    for record in records:
        item = record.get("lesson", {})
        if item.get("follow_up"):
            latest[item["instrument"], item["id"]] = item
    return sorted((item for item in latest.values() if dt.date.fromisoformat(item["follow_up"]) <= today),
                  key=lambda item: item["follow_up"])


def check_digest(data, day):
    """Reject stale or edited state before a report can rely on it."""
    days = data.get("days", 0)
    if type(days) is not int or not 30 <= days <= 36500 or data.get("as_of") != day:
        raise ValueError("Run history.py digest for the report date with at least 30 days")
    es = emails(days)
    if (data.get("run_ids") != [e["id"] for e in es] or
            data.get("records") != [e["content"] for e in es if e["content"]]):
        raise ValueError("Delivery history changed, refresh history.py digest")
    for name, kind in (("LEDGER", "B"), ("IDEAS LEDGER", "C")):
        latest = next((e for e in reversed(es) if e["kind"] == kind and name in e["parts"]), None)
        if data.get(name) != (table(latest["parts"][name]) if latest else []):
            raise ValueError("Ledger changed, refresh history.py digest")


def digest(days=60):
    es = emails(days); out = {"emails": [(e["date"], e["kind"]) for e in es]}
    out.update(days=days, as_of=str(dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()),
               run_ids=[e["id"] for e in es])
    out["records"] = [e["content"] for e in es if e["content"]]
    print(f"LOOK BACK: {len(es)} earlier emails in {days} days" + (f", {es[0]['date']} to {es[-1]['date']}" if es else ". First run, or the archive is empty: fetch past emails and run history.py add"))
    out["follow_ups_due"] = due_lessons(out["records"], dt.date.today())
    for item in out["follow_ups_due"]:
        print(f"  Follow-up due {item['follow_up']} {item['instrument']} ({item['id']}): {item['test']}")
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
    Path("history.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] not in ("add", "digest", "stock", "snapshot", "restore"): sys.exit(__doc__)
    runlog.track("history", a)
    if a[0] == "snapshot" and len(a) == 2: print(delivery.snapshot(a[1]))
    elif a[0] == "restore" and len(a) == 3: delivery.restore(*a[1:])
    elif a[0] in ("snapshot", "restore"): sys.exit(__doc__)
    elif a[0] == "add": add(a[1:])
    elif a[0] == "digest": digest(int(a[1]) if len(a) > 1 else 60)
    else:
        for s in a[1:]:
            print(f"\n{s}")
            for e in emails(60):
                for ln in e["text"].splitlines():
                    if re.search(rf"(?<![A-Z0-9]){re.escape(s)}(?![A-Z0-9])", ln): print(f"  {e['date']} {NAMES[e['kind']]}: {ln.strip()[:420]}")
