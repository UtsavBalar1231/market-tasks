"""Prices, breadth, sectors and the market regime for NSE stocks.

History comes from eod2_data (NSE end-of-day mirror on GitHub, split/bonus adjusted, synced about weekly).
Sessions after eod2's last sync are filled from NSE itself, first source that has the session wins:
  file   NSE's own daily files from nsearchives.nseindia.com (delivery included)
  mcp    NSE's official MCP server, end of day (no delivery)
  live   NSE's official MCP server, live market, after 15:40 IST (last trade, not official close: provisional)
  extra  --extra CSV files (candles the run fetched itself)
A split or bonus after eod2's last sync is adjusted using NSE corporate actions.
Unknown jumps, ISIN changes and stale or provisional histories are excluded from
breadth. market.json reports eligibility for 205 sessions (200 DMA and 5 days
back), source coverage and exclusion reasons. Commands:

  python3 mscan.py day                    trading-day check, data freshness, sessions still missing
  python3 mscan.py scan [--extra f.csv]   regime, breadth, sectors, top 20 per bucket, market.json
  python3 mscan.py show SYM ... [--extra] last 60 sessions per symbol (index names in quotes work too)
  python3 mscan.py week [--extra]         weekly scoreboard and market.json
  python3 mscan.py tech SYM ...           daily and weekly trend, RSI, MACD, ADX, MFI, OBV, ATR, supertrend, swing levels
  python3 mscan.py check SYM[:QTY[:AVG[:STOP]]] ...   holdings or open calls against stop, moving averages, 52-week range
  python3 mscan.py ca SYM ...             NSE corporate actions, last 12 months and announced
  python3 mscan.py deals                  latest NSE bulk and block deals in universe stocks
  python3 mscan.py pulse                  VIX, breadth, index P/E percentiles, strongest and weakest indices
  python3 mscan.py live SYM ...           live NSE quotes, 1 to 3 minutes behind
  python3 mscan.py nse eod|live [TOOL [JSON]]   call any NSE MCP tool; without TOOL, list them

--extra CSV columns: symbol,date(YYYY-MM-DD),open,high,low,close,volume[,deliv_qty]
"""
import math, tempfile
import csv, functools, io, os, sys, json, time, datetime as dt, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor

import config, runlog

EOD2 = "https://raw.githubusercontent.com/BennyThadikaran/eod2_data/main/"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ALL_BUCKETS = {"Largecap": "nifty 100", "Midcap": "nifty midcap 150", "Smallcap": "nifty smallcap 250", "Microcap": "nifty microcap 250"}
LISTS = {"Largecap": "nifty100list", "Midcap": "niftymidcap150list", "Smallcap": "niftysmallcap250list", "Microcap": "niftymicrocap250_list"}
BUCKET_INDEX = {b: i for b, i in ALL_BUCKETS.items() if b in config.get("buckets")}
MIN_ADTV = {"Largecap": 50, "Midcap": 25, "Smallcap": 5, "Microcap": 2}  # least 20-day average turnover, ₹ crore
INDICES = ["nifty 50"] + list(BUCKET_INDEX.values()) + ["india vix"]
SECTORS = ["auto", "bank", "financial services", "fmcg", "it", "media", "metal", "pharma", "psu bank", "private bank",
           "realty", "healthcare index", "consumer durables", "oil & gas", "chemicals", "capital markets", "india defence",
           "energy", "infrastructure", "cpse", "pse", "india consumption", "commodities", "capital goods"]
CACHE = "mscan_cache"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
ASOF = dt.datetime.now(IST)  # one cutoff for the entire CLI run
SPARK = "▁▂▃▄▅▆▇█"
EXTRA, NOTES = {}, []
ARC = "https://nsearchives.nseindia.com"
ARC_UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Safari/537.36",
          "Accept": "*/*", "Referer": "https://www.nseindia.com/"}
MCP_URL = {"eod": "https://mcp.nseindia.in/bhavcopy/cm/mcp", "live": "https://mcp.nseindia.in/cmmkt/mcp"}


def cached(path):
    """Separate pre/post-close snapshots. Recheck failures after one minute."""
    try:
        st = os.stat(path)
        then = dt.datetime.fromtimestamp(st.st_mtime, IST)
        if then.date() != ASOF.date() or (then.time() >= dt.time(15, 40)) != (ASOF.time() >= dt.time(15, 40)):
            return None
        if time.time() - st.st_mtime < (3600 if st.st_size else 60):
            with open(path, encoding="utf-8") as fh:
                return fh.read()
    except FileNotFoundError:
        pass
    return None


def cache_write(path, body):
    os.makedirs(CACHE, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=CACHE, delete=False) as fh:
        fh.write(body)
    os.replace(fh.name, path)


def fetch(url):
    local = os.path.join(CACHE, urllib.parse.quote(url, safe=""))
    body = cached(local)
    if body is not None:
        return body or None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "mscan"})
        body = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
    except Exception:
        body = ""
    cache_write(local, body)
    return body or None


def eod2(path):
    return fetch(EOD2 + urllib.parse.quote(path))


def num(x):
    try:
        v = float(str(x).replace(",", ""))
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


SIZES = {"Largecap": 100, "Midcap": 150, "Smallcap": 250, "Microcap": 250}


def valid_lists(rows):
    names = {r["symbol"] for r in rows}
    return ("" not in names and len(names) == len(rows) == sum(SIZES.values())
            and all(sum(r["bucket"] == b for r in rows) == n for b, n in SIZES.items()))


def all_listed():
    """Use one complete snapshot. Mixing list vintages risks double counting."""
    out = []
    for b, name in LISTS.items():
        body = nse_get(f"/content/indices/ind_{name}.csv")
        for r in csv.DictReader(io.StringIO((body or "").lstrip("\ufeff"))):
            sym = (r.get("Symbol") or "").strip().upper()
            if sym and not sym.startswith("DUMMY"):
                out.append({"symbol": sym, "bucket": b, "industry": (r.get("Industry") or "").strip()})
    if valid_lists(out):
        return out
    runlog.problem("NSE lists incomplete or duplicated. Using the saved universe for context only", key="index-lists-old")
    with open(os.path.join(ROOT, "data", "universe.csv"), encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not valid_lists(rows):
        raise ValueError("Saved universe incomplete or duplicated")
    return [dict(r, saved=True) for r in rows]


@functools.lru_cache(None)
def universe():
    """Keep actual buckets even for extras outside the enabled size groups."""
    rows = all_listed()
    extras = {s.strip().upper() for s in config.get("extra_stocks") if s.strip()}
    chosen = {r["symbol"]: r for r in rows if r["bucket"] in BUCKET_INDEX or r["symbol"] in extras}
    for sym in sorted(extras - chosen.keys()):
        chosen[sym] = {"symbol": sym, "industry": "", "bucket": "Unclassified"}
    return list(chosen.values())


@functools.lru_cache(None)
def demergers():
    """{symbol: [ex-dates]}. On these days the price drops because a part of the company left, not because it fell."""
    import mdata
    out, now = {}, ASOF.date()
    with open(os.path.join(ROOT, "data", "demergers.csv"), encoding="utf-8") as fh:
        rows = [(r["symbol"], r["date"]) for r in csv.DictReader(fh)]
    for r in mdata.api("corporates-corporateActions", index="equities", from_date=f"{now - dt.timedelta(days=200):%d-%m-%Y}", to_date=f"{now:%d-%m-%Y}") or []:
        if any(w in (r.get("subject") or "").lower() for w in ("demerger", "de-merger", "spin", "scheme of arr")):
            rows.append((r["symbol"], str(dt.datetime.strptime(r["exDate"], "%d-%b-%Y").date())))
    for s, d in set(rows):
        out.setdefault(s, []).append(dt.date.fromisoformat(d))
    return out


def fix_jumps(sym, rows):
    """Preserve prices through unresolved jumps. Flag the event at its date."""
    out, known = [], demergers().get(sym, [])
    for i in range(1, len(rows)):
        prev, row = rows[i - 1], rows[i]
        if prev.get("isin") and row.get("isin") and prev["isin"] != row["isin"]:
            row["quarantine"] = f"{sym}: {row['d']} ISIN changed, verify corporate action or ticker reuse"
            out.append(row["quarantine"])
            continue
        if not prev["c"] or not row["o"]:
            continue
        f = row["o"] / prev["c"]
        if row["d"] in known and f < .97:
            adjust(rows[:i], row["d"], f, f"{sym}:listed demerger, open/close estimate")
        elif f > 1.6 or f < .7:
            row["quarantine"] = f"{sym}: {row['d']} opened {f - 1:+.0%} vs prior close, unresolved action or loss"
            out.append(row["quarantine"])
    return out


@functools.lru_cache(None)
def meta():
    try:
        m = json.loads(eod2("meta.json") or "{}")
        hol = {dt.datetime.strptime(k, "%d-%b-%Y").date() for k in m.get("holidays", {})}
    except (ValueError, TypeError, AttributeError):
        m, hol = {}, set()
    if not any(h.year == ASOF.year for h in hol):
        import mdata
        try:
            hol |= mdata.holidays()
        except (TypeError, ValueError, KeyError, AttributeError):
            NOTES.append("NSE holiday calendar could not be parsed")
    return m, hol


def sessions_after(a, b, hol):
    out, d = [], a + dt.timedelta(days=1)
    while d <= b:
        if d.weekday() < 5 and d not in hol:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


# NSE's official MCP servers (free, no login)
_MCP = {}


def mcp_rpc(server, method, params=None, notify=False):
    st = _MCP.setdefault(server, {"h": {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}, "id": 0})
    body = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        body["params"] = params
    if not notify:
        st["id"] += 1
        body["id"] = st["id"]
    req = urllib.request.Request(MCP_URL[server], data=json.dumps(body).encode(), headers=st["h"])
    with urllib.request.urlopen(req, timeout=40) as resp:
        if resp.headers.get("Mcp-Session-Id"):
            st["h"]["Mcp-Session-Id"] = resp.headers["Mcp-Session-Id"]
        text = resp.read().decode("utf-8", "replace")
        stream = "event-stream" in (resp.headers.get("Content-Type") or "")
    if notify:
        return None
    if stream:
        text = [x[5:] for x in text.splitlines() if x.startswith("data:")][-1]
    out = json.loads(text)
    if "error" in out:
        raise RuntimeError(out["error"])
    return out["result"]


def mcp_open(server):
    if server not in _MCP or "ready" not in _MCP[server]:
        mcp_rpc(server, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "mscan", "version": "1"}})
        mcp_rpc(server, "notifications/initialized", notify=True)
        _MCP[server]["ready"] = True


def mcp(server, tool, **args):
    """Result of one NSE MCP tool as parsed JSON, or None after two failed tries."""
    for attempt in range(2):
        try:
            mcp_open(server)
            res = mcp_rpc(server, "tools/call", {"name": tool, "arguments": args})
            out = json.loads("".join(c.get("text", "") for c in res["content"]))
            return None if res.get("isError") or (isinstance(out, dict) and out.get("error")) else out
        except Exception as e:
            err = e
            _MCP.pop(server, None)
            time.sleep(1 + attempt)
    note = f"NSE MCP {server}/{tool} failed: {type(err).__name__}"
    if note not in NOTES:
        NOTES.append(note)
    return None


def eq_row(q, close="close", o="open", h="high", l="low"):
    return {"SERIES": q.get("series"), "ISIN": q.get("isin"), "OPEN_PRICE": q[o], "HIGH_PRICE": q[h], "LOW_PRICE": q[l], "CLOSE_PRICE": q[close], "TTL_TRD_QNTY": q["volume"], "DELIV_QTY": ""}


LIVE_ALIAS = {"nifty smlcap": "nifty smallcap", "nifty fin service": "nifty financial services", "nifty pvt bank": "nifty private bank",
              "nifty healthcare": "nifty healthcare index", "nifty consr durbl": "nifty consumer durables", "nifty oil and gas": "nifty oil & gas",
              "nifty ind defence": "nifty india defence", "nifty capital mkt": "nifty capital markets", "nifty infra": "nifty infrastructure",
              "nifty consumption": "nifty india consumption"}


def mcp_indices(d):
    """All NSE index rows for exactly date d from the end-of-day server, else (today, after close) the live server."""
    snap = mcp("eod", "get_index_snapshot", date=str(d), filter="") or {}
    ix = {i["indexName"].lower(): {"Open Index Value": i.get("open"), "High Index Value": i.get("high"), "Low Index Value": i.get("low"),
                                   "Closing Index Value": i.get("close"), "Volume": i.get("volume"), "P/E": i.get("pe")}
          for i in snap.get("indices", []) if i.get("date") == str(d)}
    if ix:
        return ix, "mcp"
    now = ASOF
    if d == now.date() and now.time() >= dt.time(15, 40):
        for i in [x for g in ((mcp("live", "cm_get_live_indices", group="all", nameFilter="") or {}).get("indices") or {}).values() for x in g]:
            if (i.get("timeVal") or "").startswith(f"{d:%d-%b-%Y}"):
                n = i["indexName"].lower()
                n = LIVE_ALIAS.get(n, n.replace("nifty smlcap", "nifty smallcap"))
                ix[n] = {"Open Index Value": i["open"], "High Index Value": i["high"], "Low Index Value": i["low"], "Closing Index Value": i["last"], "Volume": 0, "P/E": ""}
    return ix, "live" if ix else None


def mcp_stock(sym, d, src):
    if src == "live":
        q = (mcp("live", "cm_get_stock_quote", symbol=sym) or {}).get("stock") or {}
        if q.get("latestTimestamp", "").startswith(str(d)) and q.get("openPrice"):
            return eq_row(q, "lastTradedPrice", "openPrice", "highPrice", "lowPrice")
        return None
    j = mcp("eod", "get_stock_history", symbol=sym, months=1, endDate=str(d)) or {}
    return next((eq_row(r) for r in j.get("data", []) if r["date"] == str(d)), None)


def prefill(symbols):
    """Load many stocks at once for the sessions that only the MCP servers have."""
    for d, src in list(SRC.items()):
        if src not in ("mcp", "live"):
            continue
        eq = _NSE[d][0]
        todo = [s for s in symbols if s not in eq]
        if src == "mcp":
            for i in range(0, len(todo), 50):
                for q in (mcp("eod", "get_bulk_quote", symbols=todo[i:i + 50]) or {}).get("quotes", []):
                    if q.get("date") == str(d) and q.get("close"):
                        eq[q["symbol"]] = eq_row(q)
            todo = [s for s in todo if s not in eq]
        with ThreadPoolExecutor(6) as ex:
            for s, row in zip(todo, ex.map(lambda s: mcp_stock(s, d, src), todo)):
                eq[s] = row


def nse_get(path):
    """A daily report straight from NSE's archive; only successful downloads are cached."""
    local = os.path.join(CACHE, "nse_" + os.path.basename(path))
    body = cached(local)
    if body is not None:
        return body
    try:
        body = urllib.request.urlopen(urllib.request.Request(ARC + path, headers=ARC_UA), timeout=30).read().decode("utf-8", "replace")
    except Exception:
        body = ""
    if not body.lstrip("\ufeff").startswith(("SYMBOL", "Index Name", "Date", "Company Name")):  # an error page, not a report
        body = ""
    cache_write(local, body)
    return body


def parse_eq(body, d):
    eq = {}
    for r in csv.DictReader(io.StringIO(body or "")):
        r = {k.strip(): (v or "").strip() for k, v in r.items() if k}
        if r.get("SERIES") in ("EQ", "BE") and r.get("DATE1") and dt.datetime.strptime(r["DATE1"], "%d-%b-%Y").date() == d:
            eq[r["SYMBOL"]] = r
    return eq


def parse_idx(body, d):
    ix = {}
    for r in csv.DictReader(io.StringIO(body or "")):
        r = {k.strip(): (v or "").strip() for k, v in r.items() if k}
        if r.get("Index Name") and r.get("Index Date") == f"{d:%d-%m-%Y}":
            ix[r["Index Name"].lower()] = r
    return ix


_NSE, SRC = {}, {}


def nse_files(d):
    """NSE's session d as ({SYMBOL: row}, {index name lower: row}) from the first source that has it; SRC[d] names the source."""
    if d not in _NSE:
        tag = f"{d:%d%m%Y}"
        paths = f"sec_bhavdata_full_{tag}.csv", f"ind_close_all_{tag}.csv"
        src, eq = "file", parse_eq(nse_get("/products/content/" + paths[0]), d)
        ix = parse_idx(nse_get("/content/indices/" + paths[1]), d)
        parse_from_archive = bool(ix)
        if not ix or not eq:
            mix, msrc = mcp_indices(d)
            ix = ix or mix
            src = src if eq else msrc
        if not ix:
            NOTES.append(f"No index data for {d}")
        elif not parse_from_archive:
            for item in ix.values():
                item["src"] = msrc
        _NSE[d] = (eq, ix)
        if src:
            SRC[d] = src
    return _NSE[d]


def stock_row(sym, d):
    eq = nse_files(d)[0]
    if sym not in eq and SRC.get(d) in ("mcp", "live"):
        eq[sym] = mcp_stock(sym, d, SRC[d])
    return eq.get(sym)


_IDX_MCP = {}


def index_row(key, d):
    """NSE's daily index file leaves out a few indices (Nifty Capital Goods), so those come from the MCP server."""
    ix = nse_files(d)[1]
    if key not in ix and SRC.get(d) == "file":
        if d not in _IDX_MCP:
            data, source = mcp_indices(d)
            _IDX_MCP[d] = {k: dict(v, src=source) for k, v in data.items()}
        return _IDX_MCP[d].get(key)
    return ix.get(key)


def mcp_history(sym, months=24):
    """Daily candles from the MCP server for a stock eod2 does not carry, split and bonus adjusted."""
    rows, end = {}, "today"
    for _ in range(months // 3):
        j = mcp("eod", "get_stock_history", symbol=sym, months=3, endDate=end)
        if not j or not j.get("data"):
            break
        for r in j["data"]:
            d = dt.date.fromisoformat(r["date"])
            if d > last_session(meta()[1]):
                continue
            rows[d] = {"d": d, "o": r["open"], "h": r["high"], "l": r["low"], "c": r["close"], "v": r["volume"], "dlv": None, "pe": None,
                       "series": r.get("series"), "isin": r.get("isin"), "src": "mcp"}
        if not rows:
            break
        end = str(min(rows) - dt.timedelta(days=1))
    out = [rows[d] for d in sorted(rows)]
    for a in actions(sym, out[0]["d"], out[-1]["d"]) if out else []:
        adjust(out, dt.date.fromisoformat(a["exDate"]), a.get("adjustmentFactor") or 1, f"{sym}:NSE MCP {a.get('purpose', 'action')}")
    return out


def actions(sym, a, b):
    return (mcp("eod", "get_corporate_actions", symbol=sym, fromDate=str(a), toDate=str(b)) or {}).get("actions", [])


def adjust(rows, ex, f, evidence="NSE MCP"):
    f = num(f)
    if not f or f <= 0 or f == 1:
        return
    event = {"id": f"{ex}:{evidence}:{f}", "date": str(ex), "factor": f, "evidence": evidence}
    for r in rows:
        if r["d"] < ex and event not in r.get("adjustments", []):
            if "raw" not in r:
                r["raw"] = {k: r.get(k) for k in ("o", "h", "l", "c", "v", "dlv")}
            r.setdefault("adjustments", []).append(event)
            r.update({k: r[k] and r[k] * f for k in "ohlc"}, v=r["v"] / f,
                     dlv=r.get("dlv") and r["dlv"] / f)


def load_extra(paths):
    for p in paths:
        for r in csv.reader(open(p, encoding="utf-8")):
            if len(r) < 7 or r[0].strip().lower() == "symbol":
                continue
            d = dt.date.fromisoformat(r[1].strip())
            EXTRA.setdefault(r[0].strip().lower(), {})[d] = {
                "d": d, "o": num(r[2]), "h": num(r[3]), "l": num(r[4]), "c": num(r[5]), "v": num(r[6]) or 0,
                "dlv": num(r[7]) if len(r) > 7 else None, "pe": None, "series": "EQ", "src": "extra"}


_SER = {}


def last_session(hol):
    """Newest date whose session can be complete: today only on a trading day after 15:40 IST."""
    now = ASOF
    d = now.date() if now.time() >= dt.time(15, 40) else now.date() - dt.timedelta(days=1)
    while d.weekday() >= 5 or d in hol:
        d -= dt.timedelta(days=1)
    return d


def series(name):
    key = name.lower()
    if key in _SER:
        return _SER[key]
    cutoff = last_session(meta()[1])
    rows = []
    for r in csv.DictReader(io.StringIO(eod2(f"daily/{key}.csv") or "")):
        c = num(r.get("Close"))
        if c is not None:
            try:
                day = dt.date.fromisoformat(r.get("Date") or "")
            except ValueError:
                NOTES.append(f"{name}: discarded a mirror record with an invalid date")
                continue
            rows.append({"d": day, "o": num(r.get("Open")), "h": num(r.get("High")), "l": num(r.get("Low")),
                         "c": c, "v": num(r.get("Volume")) or 0, "dlv": num(r.get("DLV_QTY")), "pe": num(r.get("P/E")),
                         "series": r.get("Series") or "EQ", "isin": r.get("ISIN"), "src": "eod2"})
    is_index = key.startswith("nifty") or key == "india vix"
    rows = [r for r in rows if r["d"] <= cutoff]
    if not rows and not is_index:
        rows = mcp_history(name.upper())
    if not rows and not is_index:
        rows = sorted((r for r in EXTRA.get(key, {}).values() if r["d"] <= cutoff), key=lambda x: x["d"])
        if rows:
            NOTES.extend(fix_jumps(name.upper(), rows))
        _SER[key] = rows
        return rows
    last = rows[-1]["d"] if rows else ASOF.date() - dt.timedelta(days=30)
    _, hol = meta()
    for d in sessions_after(last, last_session(hol), hol):
        r = index_row(key, d) if is_index else None
        if r and num(r["Closing Index Value"]):
            rows.append({"d": d, "o": num(r["Open Index Value"]), "h": num(r["High Index Value"]), "l": num(r["Low Index Value"]),
                         "c": num(r["Closing Index Value"]), "v": num(r.get("Volume")) or 0, "dlv": None, "pe": num(r.get("P/E")),
                         "series": "IDX", "src": r.get("src", "file")})
            continue
        r = None if is_index else stock_row(name.upper(), d)
        if r and num(r["CLOSE_PRICE"]):
            if rows and num(r["OPEN_PRICE"]) and rows[-1]["c"] and not .85 <= num(r["OPEN_PRICE"]) / rows[-1]["c"] <= 1.6:
                gap = f"{name}: {d} opened {num(r['OPEN_PRICE']) / rows[-1]['c'] - 1:+.0%} vs prior close"
                f = [a for a in actions(name.upper(), d, d) if a.get("exDate") == str(d)
                     and (num(a.get("adjustmentFactor")) or 0) > 0 and num(a["adjustmentFactor"]) != 1]
                for a in f:
                    adjust(rows, d, a["adjustmentFactor"], f"{name}:NSE MCP {a.get('purpose', 'action')}")
                NOTES.append(gap + (f"; adjusted for {f[0].get('purpose', 'NSE action')}" if f else "; no split or bonus found on NSE, check the news"))
            rows.append({"d": d, "o": num(r["OPEN_PRICE"]), "h": num(r["HIGH_PRICE"]), "l": num(r["LOW_PRICE"]),
                         "c": num(r["CLOSE_PRICE"]), "v": num(r["TTL_TRD_QNTY"]) or 0, "dlv": num(r.get("DELIV_QTY")), "pe": None,
                         "series": r["SERIES"], "isin": r.get("ISIN"), "src": SRC.get(d, "file")})
    last = rows[-1]["d"] if rows else dt.date.min
    rows += sorted((x for x in EXTRA.get(key, {}).values() if last < x["d"] <= cutoff), key=lambda x: x["d"])
    if not is_index:
        NOTES.extend(x for x in fix_jumps(name.upper(), rows) if x.split()[1] > str(ASOF.date() - dt.timedelta(days=400)))
    _SER[key] = rows
    return rows


def sma(xs, n, end=None):
    xs = xs[:end] if end else xs
    return sum(xs[-n:]) / n if len(xs) >= n else None


def rsi(c, n=14):
    # plain 14-day averages (Cutler), so values differ a little from charting sites that use Wilder's
    if len(c) <= n:
        return None
    d = [c[i] - c[i - 1] for i in range(len(c) - n, len(c))]
    g, l = sum(max(x, 0) for x in d), sum(max(-x, 0) for x in d)
    return 100.0 if l == 0 else 100 - 100 / (1 + g / l)


def ret(xs, n):
    return round((xs[-1] / xs[-1 - n] - 1) * 100, 1) if len(xs) > n and xs[-1 - n] else None


NICE = {"it": "IT", "psu": "PSU", "fmcg": "FMCG", "cpse": "CPSE", "pse": "PSE", "vix": "VIX", "&": "&"}


def nice(name):
    return " ".join(NICE.get(w, w.capitalize()) for w in name.split())


def spark(xs):
    lo, hi = min(xs), max(xs)
    return "".join(SPARK[int((x - lo) / (hi - lo) * 7) if hi > lo else 3] for x in xs)


def stock_metrics(sym, bucket, ic):
    rows = series(sym)
    if len(rows) < 60 or any((num(r.get("c")) or 0) <= 0 for r in rows[-252:]):
        return None
    c = [r["c"] for r in rows]; h = [r["h"] or r["c"] for r in rows]; l = [r["l"] or r["c"] for r in rows]; v = [r["v"] for r in rows]
    tr = [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]
    atr = sum(tr[-14:]) / 14
    s20, s50, s150, s200 = (sma(c, n) for n in (20, 50, 150, 200))
    s200p = sma(c, 200, end=-20)
    hi, lo = max(h[-252:]), min(l[-252:])
    rs = [r["c"] / ic[r["d"]] for r in rows if r["d"] in ic]
    dl = [r["dlv"] / r["v"] * 100 for r in rows[-21:-1] if r["dlv"] is not None and 0 <= r["dlv"] <= r["v"] and r["v"]]
    last, avgv = rows[-1], sum(v[-21:-1]) / 20
    up = sum(v[i] for i in range(-50, 0) if c[i] > c[i - 1]); dn = sum(v[i] for i in range(-50, 0) if c[i] < c[i - 1])
    m = {"symbol": sym, "bucket": bucket, "asof": str(last["d"]), "src": last["src"], "series": last["series"],
         "close": round(c[-1], 2), "chg_pct": round((c[-1] / c[-2] - 1) * 100, 2), "sma20": round(s20, 2), "sma50": round(s50, 2),
         "sma150": s150 and round(s150, 2), "sma200": s200 and round(s200, 2), "sma200_20d_ago": s200p and round(s200p, 2),
         "hi52": round(hi, 2), "pct_from_hi52": round((c[-1] / hi - 1) * 100, 2), "pct_above_lo52": round((c[-1] / lo - 1) * 100, 2),
         "atr14": round(atr, 2), "atr_pct": round(atr / c[-1] * 100, 2), "rsi14": round(rsi(c), 1),
         "vol_x20": round(v[-1] / avgv, 2) if avgv else None,
         "deliv_pct": round(last["dlv"] / last["v"] * 100, 1) if last["dlv"] is not None and 0 <= last["dlv"] <= last["v"] and last["v"] else None,
         "deliv_avg20": round(sum(dl) / len(dl), 1) if dl else None,
         "adtv_cr": round(sum(r["c"] * r["v"] for r in rows[-20:]) / 20 / 1e7, 1),
         "ret_1m": ret(c, 21), "ret_3m": ret(c, 63), "rs_3m": ret(rs, 63), "rs_at_high": len(rs) > 200 and rs[-1] >= 0.98 * max(rs[-252:]),
         "ext_atr_sma50": round((c[-1] - s50) / atr, 1) if atr else None, "range15_pct": round((max(h[-15:]) - min(l[-15:])) / c[-1] * 100, 1),
         "updown_vol_50d": round(up / dn, 2) if dn else None, "spark30": spark(c[-30:])}
    f = []
    if s200 and s200p and c[-1] > s50 > s150 > s200 and s200 > s200p and m["pct_above_lo52"] >= 25 and m["pct_from_hi52"] >= -25:
        f.append("TREND")
    if m["pct_from_hi52"] >= -5: f.append("NEAR_HIGH")
    if c[-1] >= max(h[-252:-1]): f.append("NEW_HIGH")
    if m["vol_x20"] and m["vol_x20"] >= 1.5: f.append("VOLUME")
    if m["deliv_pct"] and m["deliv_avg20"] and m["deliv_pct"] > m["deliv_avg20"]: f.append("DELIVERY")
    if m["range15_pct"] <= 2.5 * m["atr_pct"]: f.append("TIGHT")
    if (abs(c[-1] - s20) <= atr or abs(c[-1] - s50) <= atr) and c[-1] > s50 and m["vol_x20"] and m["vol_x20"] < 1: f.append("PULLBACK")
    if m["rs_at_high"]: f.append("RS_HIGH")
    if (m["ext_atr_sma50"] or 0) > 4 or m["rsi14"] > 80: f.append("EXTENDED")
    if m["series"] == "BE": f.append("T2T")
    if not s200: f.append("SHORT_HISTORY")
    m["flags"] = " ".join(f)
    m["score"] = sum(x in f for x in ("TREND", "NEAR_HIGH", "VOLUME", "DELIVERY", "TIGHT", "PULLBACK", "RS_HIGH")) - 2 * ("EXTENDED" in f) - 5 * ("T2T" in f)
    return m


def idx_text(name):
    s = series(name)
    c = [r["c"] for r in s]
    problem = history_problem(s, 200)
    if problem:
        return f"{nice(name)} unavailable ({problem})"
    pe = s[-1].get("pe")
    return (f"{nice(name)}: {c[-1]:.2f} as of {s[-1]['d']} [{s[-1]['src']}] ({ret(c, 1):+}% day, {ret(c, 5):+}% 1w, {ret(c, 21):+}% 1m, "
            f"{ret(c, 63):+}% 3m) vs50DMA {(c[-1] / sma(c, 50) - 1) * 100:+.1f}% vs200DMA {(c[-1] / sma(c, 200) - 1) * 100:+.1f}%" + (f" P/E {pe:g}" if pe else ""))


def sectors():
    if history_problem(series("nifty 50"), 64):
        return []
    n = [r["c"] for r in series("nifty 50")]
    out = []
    for s in SECTORS:
        rows = series("nifty " + s)
        c = [r["c"] for r in rows]
        if rows and rows[-1]["d"] != series("nifty 50")[-1]["d"]:
            NOTES.append(f"Nifty {nice(s)} left out of the sector table: its last value is from {rows[-1]['d']}")
        elif not history_problem(rows, 64):
            out.append((ret(c, 21) - ret(n, 21), ret(c, 5) - ret(n, 5), ret(c, 63) - ret(n, 63), "Nifty " + nice(s)))
    out.sort(key=lambda t: -(t[0] + t[1]))
    print("Sectors vs Nifty (1m / 1w / 3m, pp), strongest first: " + "; ".join(f"{x[3]} {x[0]:+.1f}/{x[1]:+.1f}/{x[2]:+.1f}" for x in out))
    return out


# data for the email and the charts
def regime(name, a50, a200):
    """One fixed rule, so every task calls the same regime. a50/a200 = % of the bucket's stocks above their 50 and 200 DMA."""
    problem = history_problem(series(name), 200)
    if problem or a50 is None or a200 is None:
        return {"call": "UNKNOWN", "why": problem or "no eligible breadth observations"}
    c = [r["c"] for r in series(name)]
    d50, d200 = (c[-1] / sma(c, 50) - 1) * 100, (c[-1] / sma(c, 200) - 1) * 100
    if d200 < 0 or (d50 < 0 and a200 < 40):
        call = "RISK-OFF"
    elif d50 > 0 and a50 >= 50:
        call = "RISK-ON"
    else:
        call = "NEUTRAL"
    why = f"index {d200:+.1f}% from its 200 DMA ({sma(c, 200):,.0f}) and {d50:+.1f}% from its 50 DMA ({sma(c, 50):,.0f}); {a50:.0f}% of stocks above their 50 DMA, {a200:.0f}% above their 200 DMA"
    return {"call": call, "why": why}


def history_problem(rows, minimum=205):
    """An observation is current only against the expected close, never the newest stock."""
    if not rows:
        return "missing"
    hol = meta()[1]
    cutoff = last_session(hol)
    if rows[-1]["d"] != cutoff:
        return "stale"
    if rows[-1].get("src") not in ("file", "mcp", "eod2"):
        return "provisional"
    if len(rows) < minimum:
        return "short"
    recent = rows[-minimum:]
    if any(r.get("src") not in ("file", "mcp", "eod2") for r in recent):
        return "provisional history"
    if any(r.get("quarantine") for r in rows[-max(minimum, 252):]):
        return "unresolved jump"
    if any((num(r.get("c")) or 0) <= 0 for r in recent):
        return "invalid close"
    dates = [r["d"] for r in recent]
    if dates != sorted(set(dates)):
        return "duplicate or unordered dates"
    expected = sessions_after(cutoff - dt.timedelta(days=7), cutoff, hol)
    if not set(expected).issubset(dates):
        return "missing recent session"
    return None


def market_blockers():
    hol = meta()[1]
    reasons = []
    if not any(h.year == ASOF.year for h in hol):
        reasons.append("missing holiday calendar")
    if any(r.get("saved") for r in universe()):
        reasons.append("saved universe")
    problem = history_problem(series("nifty 50"), 200)
    if problem:
        reasons.append("Nifty 50: " + problem)
    return reasons


def stock_blockers(rows):
    if not rows or rows[-1].get("series") != "EQ": return ["not verified EQ"]
    if any((num(r.get(k)) or 0) <= 0 for r in rows[-205:] for k in ("o", "h", "l", "v")):
        return ["missing or invalid OHLCV"]
    return []


def call_blockers(symbol, bucket):
    reasons = market_blockers()
    if bucket not in BUCKET_INDEX or not any(u["symbol"] == symbol and u["bucket"] == bucket for u in universe()):
        return reasons + ["outside configured buckets"]
    index = BUCKET_INDEX[bucket]
    if problem := history_problem(series(index), 200): reasons.append(f"{index}: {problem}")
    rows = series(symbol)
    if problem := history_problem(rows): return reasons + [f"{symbol}: {problem}"]
    return reasons + stock_blockers(rows)


def coverage(uni):
    counts = dict(selected=len(uni), fetched=0, current=0, provisional=0, eligible=0,
                  excluded=0, reasons={}, exclusions={})
    for u in uni:
        sym = u["symbol"]
        rows = series(sym)
        counts["fetched"] += bool(rows)
        current = bool(rows and rows[-1]["d"] == last_session(meta()[1]))
        counts["current"] += current
        counts["provisional"] += current and rows[-1].get("src") not in ("file", "mcp", "eod2")
        reason = history_problem(rows) if u["bucket"] in BUCKET_INDEX else "outside configured buckets"
        if reason:
            counts["excluded"] += 1
            counts["reasons"][reason] = counts["reasons"].get(reason, 0) + 1
            counts["exclusions"][sym] = reason
        else:
            counts["eligible"] += 1
    return counts


def breadth(uni):
    out = {}
    for b in BUCKET_INDEX:
        group = [u for u in uni if u["bucket"] == b]
        counts = coverage(group)
        n = counts["eligible"]
        up50 = up200 = was50 = was200 = 0
        for u in group:
            if u["symbol"] in counts["exclusions"]:
                continue
            c = [r["c"] for r in series(u["symbol"])]
            up50 += c[-1] > sma(c, 50)
            up200 += c[-1] > sma(c, 200)
            was50 += c[-6] > sma(c, 50, -5)
            was200 += c[-6] > sma(c, 200, -5)
        out[b] = {k: round(v * 100 / n) if n else None for k, v in
                  (("a50", up50), ("a200", up200), ("a50_week_ago", was50), ("a200_week_ago", was200))}
        out[b].update(stocks=n, coverage=counts)
    return out


def load_all(uni):
    with ThreadPoolExecutor(16) as ex:
        list(ex.map(lambda n: eod2(f"daily/{n.lower()}.csv"), [u["symbol"] for u in uni] + INDICES + ["nifty " + s for s in SECTORS]))
    prefill([u["symbol"] for u in uni])


def write_market(names, br, sec, counts=None):
    """market.json: the market blocks in mail.py and charts.py read this file."""
    idx = []
    for name in names:
        s = series(name); c = [r["c"] for r in s]
        if history_problem(s, 200):
            continue
        idx.append({"name": nice(name), "date": str(s[-1]["d"]), "src": s[-1]["src"], "close": c[-1], "d1": ret(c, 1), "w1": ret(c, 5), "m1": ret(c, 21), "m3": ret(c, 63),
                    "vs50": round((c[-1] / sma(c, 50) - 1) * 100, 1), "vs200": round((c[-1] / sma(c, 200) - 1) * 100, 1), "pe": s[-1].get("pe")})
    reg = {b: regime(BUCKET_INDEX[b], br[b]["a50"], br[b]["a200"]) for b in br}
    blockers = market_blockers()
    eligible = []
    events = {}
    if counts is None: counts = coverage(universe())
    # The regime already checks the index, and coverage checked each stock's history.
    for u in universe():
        sym, bucket = u["symbol"], u["bucket"]
        rows = series(sym)
        if (not blockers and bucket in reg and reg[bucket]["call"] != "UNKNOWN"
                and sym not in counts["exclusions"] and not stock_blockers(rows)):
            eligible.append(sym)
        for r in rows[-252:]:
            if r.get("quarantine"):
                events.setdefault(sym, []).append({"date": str(r["d"]), "quarantine": r["quarantine"]})
            for event in r.get("adjustments", []):
                if event not in events.setdefault(sym, []):
                    events[sym].append(event)
    market = {"asof": ASOF.isoformat(), "session": str(last_session(meta()[1])),
              "coverage": counts, "blockers": blockers,
              "eligible_symbols": eligible, "actions": events,
              "indices": idx, "breadth": br, "regime": reg,
              "sectors": [{"name": x[3][6:], "m1": round(x[0], 1), "w1": round(x[1], 1), "m3": round(x[2], 1)} for x in sec]}
    with tempfile.NamedTemporaryFile("w", dir=".", delete=False, encoding="utf-8") as fh:
        json.dump(market, fh, indent=1)
    os.replace(fh.name, "market.json")
    if market["blockers"]:
        print("NEW CALLS BLOCKED: " + ", ".join(market["blockers"]))
    for b in br:
        if not br[b]["stocks"]:
            print(f"{b} breadth unavailable, no eligible stocks")
            continue
        print(f"{b} breadth: {br[b]['a50']}% above 50 DMA (a week ago {br[b]['a50_week_ago']}%), {br[b]['a200']}% above 200 DMA (a week ago {br[b]['a200_week_ago']}%), {br[b]['stocks']} stocks")
    for b, r in reg.items():
        print(f"REGIME {b}: {r['call']} ({r['why']})")
    print("Market blocks for the email: market.json (mail.py reads it)")


# commands
def cmd_day():
    now = ASOF; today = now.date()
    m, hol = meta()
    trading = today.weekday() < 5 and today not in hol
    closed = now.time() >= dt.time(15, 40)
    last = max((r["d"] for r in series("nifty 50") if r["src"] == "eod2"), default=None)
    if last is None:
        print(f"NOW {now:%Y-%m-%d %a %H:%M} IST | TRADING_DAY unknown | HISTORY_LAST unavailable")
        print("NEW CALLS BLOCKED: missing Nifty 50 mirror history")
        return
    upto = today if (trading and closed) else today - dt.timedelta(days=1)
    missing = sessions_after(last, upto, hol)
    covered = [d for d in missing if nse_files(d) and d in SRC]
    if not any(h.year == today.year for h in hol):
        NOTES.append(f"the holiday calendar has no {today.year} dates yet; before relying on TRADING_DAY, check today against NSE's holiday list by web search")
    if trading and closed and today in missing and today not in covered:
        NOTES.append("Today's close is missing. Verify the session against the exchange calendar")
    state = ("yes" if trading else "no") if any(h.year == today.year for h in hol) else "unknown"
    print(f"NOW {now:%Y-%m-%d %a %H:%M} IST | TRADING_DAY {state} | MARKET {'closed' if closed or not trading else 'open'}")
    print(f"HISTORY_LAST {last} (eod2_data)")
    print("SESSIONS_AFTER_HISTORY " + (",".join(map(str, missing)) or "none"))
    print("FILLED_FROM_NSE " + (", ".join(f"{d} [{SRC[d]}]" for d in covered) or "none") + "  (file = official close with delivery, mcp = official close, live = last trade, provisional)")
    print("STILL_MISSING " + (",".join(str(d) for d in missing if d not in covered) or "none") + "  <- fill these with --extra candles")
    for n in NOTES:
        print("NOTE " + n)


def cmd_scan():
    uni = universe()
    load_all(uni)
    for name in INDICES:
        print(idx_text(name))
    pulse()
    counts = coverage(uni)
    newest = str(last_session(meta()[1]))
    print(f"Session {newest}: " + ", ".join(f"{k}={v}" for k, v in counts.items() if k != "exclusions"))
    if counts["current"] < counts["selected"]:
        runlog.problem(f"{counts['selected'] - counts['current']} selected stocks lack the {newest} close", key="stocks-missing-session")
    out = []
    indices = {b: {r["d"]: r["c"] for r in series(name) if r["c"]} for b, name in BUCKET_INDEX.items()}
    for u in uni:
        if u["symbol"] in counts["exclusions"]:
            continue
        m = stock_metrics(u["symbol"], u["bucket"], indices[u["bucket"]])
        if m:
            out.append(m)
    for b in BUCKET_INDEX:
        bb = [m for m in out if m["bucket"] == b]
        print(f"{b}: {sum(m['pct_from_hi52'] >= 0 for m in bb)} at a 52-week high, {sum(m['chg_pct'] > 0 for m in bb)}/{len(bb)} up on their last session")
    sec = sectors()
    write_market(INDICES, breadth(uni), sec, counts)
    for n in NOTES:
        print("NOTE " + n)
    fname = f"scan_{newest.replace('-', '')}.csv"
    if not out:
        print("No eligible stocks. No ranking produced.")
        with open(fname, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerow(["symbol", "asof"])
        return
    with open(fname, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
    cols = ["symbol", "asof", "close", "chg_pct", "score", "flags", "pct_from_hi52", "vol_x20", "deliv_pct", "deliv_avg20", "rsi14", "atr_pct", "rs_3m", "adtv_cr"]
    for b in BUCKET_INDEX:
        ok = [m for m in out if m["bucket"] == b and m["close"] >= 50 and m["adtv_cr"] >= MIN_ADTV[b] and "T2T" not in m["flags"]]
        top = sorted(ok, key=lambda m: (-m["score"], -(m["rs_3m"] or 0)))[:20]
        print(f"\nTop 20 {b} (price >= 50, 20d avg turnover >= {MIN_ADTV[b]} cr, not T2T); full table {fname}\n" + ",".join(cols))
        for m in top:
            print(",".join(str(m[k]) for k in cols))


def pulse():
    """Market state from the NSE MCP servers. Each line is skipped if its tool fails."""
    m = mcp("eod", "get_market_mood", date="today")
    if m:
        s, v = m.get("stock_breadth") or {}, m.get("india_vix") or {}
        print(f"NSE mood {m['date']} [mcp]: {s.get('up')} up / {s.get('down')} down of {s.get('stocks')} mainboard stocks ({s.get('up_pct')}% up)"
              + (f"; VIX {v['level']}, {v['change_1d_pct']:+}% day, percentile {v['range']['percentile']} of the last {v['range']['trading_days']} sessions" if v.get("range") else ""))
    w = mcp("live", "cm_get_market_wrap")
    if w and w.get("fiftyTwoWeek"):
        print(f"52-week extremes {w['date']} {w['time']} [live{'' if w.get('final') else ', INTRADAY'}]: {w['fiftyTwoWeek']['newHighs']} new highs, {w['fiftyTwoWeek']['newLows']} new lows")
    for n in [nice(x) for x in INDICES if x != "india vix"]:
        q = mcp("eod", "get_index_valuation", indexName=n, months=60, date="today")
        if q and q.get("pe"):
            print(f"{n} P/E {q['pe']['current']} (median {q['pe']['median']}, percentile {q['pe']['percentile']}), P/B {q['pb']['current']} (percentile {q['pb']['percentile']}) "
                  f"against {q['window_from']} to {q['window_to']} [mcp]")


def cmd_pulse():
    pulse()
    for p in ("1D", "1W", "1M", "3M"):
        j = mcp("eod", "get_index_movers", date="today", period=p, n=5, scope="equity")
        if j:
            side = lambda k: ", ".join(f"{x['index']} {x['return_pct']:+}" for x in j.get(k, []))
            print(f"Indices {p} to {j['date']}: strongest {side('gainers')} | weakest {side('losers')}")
    for n in NOTES:
        print("NOTE " + n)


def ema(xs, n):
    out = [sum(xs[:n]) / n]
    for x in xs[n:]:
        out.append(out[-1] + (x - out[-1]) * 2 / (n + 1))
    return out


def wilder(xs, n):
    out = [sum(xs[:n]) / n]
    for x in xs[n:]:
        out.append((out[-1] * (n - 1) + x) / n)
    return out


def adx(h, l, c, n=14):
    tr, up, dn = [], [], []
    for i in range(1, len(c)):
        u, d = h[i] - h[i - 1], l[i - 1] - l[i]
        up.append(u if u > d and u > 0 else 0); dn.append(d if d > u and d > 0 else 0)
        tr.append(max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])))
    t, p, m = wilder(tr, n), wilder(up, n), wilder(dn, n)
    pdi, mdi = [100 * a / b if b else 0 for a, b in zip(p, t)], [100 * a / b if b else 0 for a, b in zip(m, t)]
    return wilder([100 * abs(a - b) / (a + b) if a + b else 0 for a, b in zip(pdi, mdi)], n)[-1], pdi[-1], mdi[-1]


def supertrend(h, l, c, n=10, k=3):
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]
    a = wilder(tr, n)
    up = dn = None
    bull = True
    for j, i in enumerate(range(n - 1, len(c))):
        mid = (h[i] + l[i]) / 2
        u, d = mid + k * a[j], mid - k * a[j]
        if up is not None:
            u = u if u < up or c[i - 1] > up else up
            d = d if d > dn or c[i - 1] < dn else dn
            bull = c[i] >= d if bull else c[i] > u
        up, dn = u, d
    return ("up", dn) if bull else ("down", up)


def bars(rows):
    return ([r["h"] or r["c"] for r in rows], [r["l"] or r["c"] for r in rows], [r["c"] for r in rows], [r["v"] for r in rows])


def weekly(rows):
    wk = {}
    for r in rows:
        k = r["d"].isocalendar()[:2]
        h, l = r["h"] or r["c"], r["l"] or r["c"]
        if k in wk:
            w = wk[k]
            w.update(h=max(w["h"], h), l=min(w["l"], l), c=r["c"], v=w["v"] + r["v"], d=r["d"])
        else:
            wk[k] = {"d": r["d"], "h": h, "l": l, "c": r["c"], "v": r["v"]}
    return list(wk.values())


def f2(x):
    return "n/a" if x is None else f"{x:.2f}"


def cmd_tech(names):
    for s in names:
        rows = series(s)
        if len(rows) < 60:
            print(f"\n{s}: only {len(rows)} sessions, too few"); continue
        h, l, c, v = bars(rows)
        e20, e12, e26 = ema(c, 20)[-1], ema(c, 12), ema(c, 26)
        macd = [a - b for a, b in zip(e12[-len(e26):], e26)]
        sig = ema(macd, 9)[-1]
        ax, pdi, mdi = adx(h, l, c)
        st, sv = supertrend(h, l, c)
        atr = sum(max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(len(c) - 14, len(c))) / 14
        tp = [(a + b + d) / 3 for a, b, d in zip(h, l, c)]
        pos = sum(tp[i] * v[i] for i in range(-14, 0) if tp[i] > tp[i - 1]); neg = sum(tp[i] * v[i] for i in range(-14, 0) if tp[i] < tp[i - 1])
        obv = [0]
        for i in range(1, len(c)):
            obv.append(obv[-1] + (v[i] if c[i] > c[i - 1] else -v[i] if c[i] < c[i - 1] else 0))
        lows = [(rows[i]["d"], l[i]) for i in range(max(len(l) - 120, 3), len(l) - 3) if l[i] == min(l[i - 3:i + 4])]
        highs = [(rows[i]["d"], h[i]) for i in range(max(len(h) - 120, 3), len(h) - 3) if h[i] == max(h[i - 3:i + 4])]
        w = weekly(rows); wh, wl, wc = [x["h"] for x in w], [x["l"] for x in w], [x["c"] for x in w]
        s10, s30, s30p = sma(wc, 10), sma(wc, 30), sma(wc, 30, -4)
        print(f"\n{s} {rows[-1]['d']} [{rows[-1]['src']}] close {c[-1]:.2f}")
        print(f"  Daily: EMA20 {e20:.2f}, SMA50 {f2(sma(c, 50))}, SMA200 {f2(sma(c, 200))}, RSI14 {rsi(c):.1f}, MACD hist {macd[-1] - sig:+.2f}, ADX14 {ax:.1f} (+DI {pdi:.1f}, -DI {mdi:.1f}), "
              f"MFI14 {100 * pos / (pos + neg) if pos + neg else 50:.0f}, ATR14 {atr:.2f} ({atr / c[-1] * 100:.1f}%), supertrend(10,3) {st} at {sv:.2f}, OBV {'above' if obv[-1] > sma(obv, 20) else 'below'} its 20-day average")
        if s30:
            wst = supertrend(wh, wl, wc) if len(wc) > 20 else None
            print(f"  Weekly ({len(wc)} bars, last one {'complete' if w[-1]['d'].weekday() == 4 else 'may be partial'}): 10w avg {s10:.2f}, 30w avg {s30:.2f} ({'rising' if s30p and s30 > s30p else 'falling'}), RSI14 {rsi(wc):.1f}"
                  + (f", supertrend {wst[0]} at {wst[1]:.2f}" if wst else ""))
        print("  Swing lows " + (", ".join(f"{p:.2f} ({d:%d %b})" for d, p in lows[-4:]) or "none") + " | swing highs " + (", ".join(f"{p:.2f} ({d:%d %b})" for d, p in highs[-4:]) or "none"))
    for n in NOTES:
        print("NOTE " + n)


def cmd_check(items):
    print("symbol,date,source,close,day_pct,stop,vs_stop_pct,status,sma50,sma200,rsi14,atr14,pct_from_hi52,value,pnl,pnl_pct")
    value = cost = 0
    for it in items:
        sym, *x = it.split(":")
        qty, avg, stop = ([num(i) for i in x] + [None] * 3)[:3]
        rows = series(sym)
        problem = history_problem(rows, 20)
        if problem:
            print(f"{sym},n/a: {problem}")
            continue
        h, l, c, _ = bars(rows)
        atr = sum(max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(len(c) - 14, len(c))) / 14
        status = "no stop" if not stop else "BELOW STOP" if c[-1] <= stop else "TOUCHED TODAY" if l[-1] <= stop else "WITHIN 1 ATR" if c[-1] - stop <= atr else "ok"
        val, pnl = qty and qty * c[-1], qty and avg and qty * (c[-1] - avg)
        if pnl is not None:
            value += val; cost += qty * avg
        print(",".join(str(i) for i in (sym, rows[-1]["d"], rows[-1]["src"], c[-1], ret(c, 1), stop or "", round((c[-1] / stop - 1) * 100, 1) if stop else "", status,
                                         f2(sma(c, 50)), f2(sma(c, 200)), round(rsi(c), 1), round(atr, 2), round((c[-1] / max(h[-252:]) - 1) * 100, 1),
                                         round(val) if val else "", round(pnl) if pnl is not None else "", round((c[-1] / avg - 1) * 100, 1) if avg else "")))
    if cost:
        print(f"TOTAL cost {cost:.0f}, value {value:.0f}, P&L {value - cost:+.0f} ({(value / cost - 1) * 100:+.1f}%)")
    for n in NOTES:
        print("NOTE " + n)


def cmd_ca(names):
    t = ASOF.date()
    for s in names:
        a = actions(s.upper(), t - dt.timedelta(days=365), t + dt.timedelta(days=120))
        print(f"{s}: " + ("; ".join(f"{x['exDate']}{' UPCOMING' if x['exDate'] > str(t) else ''} {x['purpose']}" for x in a) or "none found on NSE"))
    for n in NOTES:
        print("NOTE " + n)


def cmd_deals():
    uni = {u["symbol"] for u in universe()}
    for kind in ("bulk", "block"):
        rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(io.StringIO(nse_get(f"/content/equities/{kind}.csv")))]
        hit = [r for r in rows if r.get("Symbol") in uni]
        print(f"{kind.upper()} deals [NSE file], dates {', '.join(sorted({r['Date'] for r in rows if r.get('Date')})) or 'none'}: {len(rows)} in all, {len(hit)} in universe stocks")
        for r in hit:
            print("  " + " | ".join(r.get(k, "") for k in ("Date", "Symbol", "Client Name", "Buy/Sell", "Quantity Traded", "Trade Price / Wght. Avg. Price")))


def cmd_live(names):
    for s in names:
        q = (mcp("live", "cm_get_stock_quote", symbol=s.upper()) or {}).get("stock")
        print(f"{s}: " + (f"{q['lastTradedPrice']} ({q['perChange']:+}%) O {q['openPrice']} H {q['highPrice']} L {q['lowPrice']} vol {q['volume']} at {q['latestTimestamp']}" if q else "not found on NSE"))


def cmd_nse(a):
    server = a[0] if a and a[0] in MCP_URL else sys.exit("usage: mscan.py nse eod|live [TOOL [JSON]]")
    if len(a) > 1:
        print(json.dumps(mcp(server, a[1], **json.loads(a[2] if len(a) > 2 else "{}")), ensure_ascii=False))
    else:
        mcp_open(server)
        for t in mcp_rpc(server, "tools/list", {})["tools"]:
            print(t["name"], list(t["inputSchema"].get("properties", {})), t["description"].split("\n")[0][:160])


def cmd_show(names):
    for s in names:
        rows = series(s)
        if not rows:
            print(f"\n{s}: no data"); continue
        print(f"\n{s} last 60 sessions {spark([r['c'] for r in rows[-60:]])}: date,open,high,low,close,volume,deliv_pct,source")
        for r in rows[-60:]:
            dp = round(r["dlv"] / r["v"] * 100, 1) if r["dlv"] and r["v"] else ""
            print(f"{r['d']},{r['o']},{r['h']},{r['l']},{r['c']},{r['v']:.0f},{dp},{r['src']}")


def cmd_week():
    for name in INDICES + ["nifty bank"]:
        wk = {}
        for r in series(name):
            wk[r["d"].isocalendar()[:2]] = r["c"]
        w = list(wk.values())
        if len(w) < 50 or history_problem(series(name), 200):
            print(f"{nice(name)}: weekly comparison unavailable")
            continue
        print(idx_text(name) + f" | weekly close vs 20w avg {(w[-1] / sma(w, 20) - 1) * 100:+.1f}%, vs 50w avg {(w[-1] / sma(w, 50) - 1) * 100:+.1f}%")
    pulse()
    uni = universe()
    load_all(uni)
    sec = sectors()
    write_market(INDICES + ["nifty bank"], breadth(uni), sec)
    for n in NOTES:
        print("NOTE " + n)


if __name__ == "__main__":
    args = sys.argv[1:]
    runlog.track("mscan", args)
    if "--extra" in args:
        i = args.index("--extra"); load_extra(args[i + 1:]); args = args[:i]
    cmd = args[0] if args else "scan"
    {"day": cmd_day, "scan": cmd_scan, "week": cmd_week, "pulse": cmd_pulse, "tech": lambda: cmd_tech(args[1:]), "check": lambda: cmd_check(args[1:]),
     "ca": lambda: cmd_ca(args[1:]), "deals": cmd_deals, "live": lambda: cmd_live(args[1:]), "nse": lambda: cmd_nse(args[1:])}.get(cmd, lambda: cmd_show(args[1:]))()
    for n in dict.fromkeys(NOTES):
        if "adjusted for" not in n:
            runlog.problem(n, key="nse-mcp-failed" if "NSE MCP" in n else "mscan-note")
