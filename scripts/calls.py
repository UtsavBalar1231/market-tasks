"""Versioned local call replays. Only calls in delivered ledgers enter the scorecard."""
import contextlib
import json
import os
import sqlite3

import config
import lifecycle


def ledger():
    if not os.path.isfile("history.json"):
        return {}, {}
    with open("history.json", encoding="utf-8") as fh:
        history = json.load(fh)
    rows = {(r[0].upper(), r[2], r[3]): r for r in history.get("LEDGER", []) if len(r) >= 9}
    originals = {}
    for record in history.get("records", []):
        for position in record.get("positions", []):
            if position.get("action") == "BUY" and position.get("called") == record.get("date"):
                key = position["symbol"].upper(), position["strategy"], position["called"]
                originals[key] = dict(position, time=record.get("time"))
    return rows, originals


def record(call, row, original=None):
    """Keep original quoted terms and distinct revisions. Rechecking is idempotent."""
    key = "|".join(call[k] for k in ("symbol", "strategy", "called"))
    os.makedirs(config.home(), exist_ok=True)
    with contextlib.closing(sqlite3.connect(config.home("calls.sqlite3"))) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS revisions(
            id INTEGER PRIMARY KEY, call TEXT, asof TEXT, data TEXT,
            recorded TEXT DEFAULT CURRENT_TIMESTAMP)""")
        db.execute("BEGIN IMMEDIATE")
        latest = db.execute("SELECT data FROM revisions WHERE call=? ORDER BY asof DESC,id DESC LIMIT 1", (key,)).fetchone()
        if latest:
            prior = json.loads(latest[0])
            if any(prior[k] != call[k] for k in ("reference", "initial_stop", "rules")):
                raise ValueError("original levels or rules changed, reconcile before scoring")
            reserved = prior.get("reserved_pct")
            call["called_time_ist"] = prior.get("called_time_ist")
        else:
            # A legacy ledger might contain a revised stop and an unknown original entry.
            if len(row) < 10 or float(row[9]) != call["initial_stop"]:
                raise ValueError("original stop missing or inconsistent")
            reserved = None
        if original:
            if original["entry"] != call["reference"] or original["initial_stop"] != call["initial_stop"]:
                raise ValueError("signal history no longer agrees with the delivered quote")
            reserved = float(original["size_pct"])
            call["called_time_ist"] = original["time"]
        if reserved is None and row[8].lower() == "pending":
            if float(row[4]) != call["reference"]:
                raise ValueError("quoted entry changed, reconcile before scoring")
            reserved = float(str(row[7]).rstrip("%"))
        if reserved is None:
            raise ValueError("missing original risk reservation, recover the pending call")
        call["reserved_pct"] = reserved
        if call["fill"]:
            call.update(lifecycle.sized_fill(call["reference"], call["initial_stop"],
                                            reserved, call["fill"], config.get("capital")))
        data = json.dumps(call, sort_keys=True, allow_nan=False)
        if not latest or data != latest[0]:
            db.execute("INSERT INTO revisions(call,asof,data) VALUES(?,?,?)", (key, call["asof"], data))


def scorecard():
    """Latest version per distinct call, with realized and floating returns separated."""
    path = config.home("calls.sqlite3")
    if not os.path.isfile(path):
        return {}
    out = {}
    with contextlib.closing(sqlite3.connect(path)) as db:
        for data, in db.execute("""SELECT data FROM (
            SELECT data,ROW_NUMBER() OVER (PARTITION BY call ORDER BY asof DESC,id DESC) AS n
            FROM revisions) WHERE n=1"""):
            call = json.loads(data)
            group = out.setdefault(call["strategy"], dict(calls=0, triggered=0, closed=0, wins=0,
                                                         total_r=0., unrealized_r=0.))
            group["calls"] += 1
            group["triggered"] += int(call["fill"] is not None)
            if call["status"] == "closed":
                group["closed"] += 1
                group["wins"] += int(call["realized_r"] > 0)
                group["total_r"] += call["realized_r"]
            elif call["status"] == "open":
                group["unrealized_r"] += call["unrealized_r"]
    return out
