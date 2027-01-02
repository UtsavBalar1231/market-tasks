"""Everything except prices: money flows, options, surveillance lists, pledges, filings, company accounts, documents, board meetings, IPOs.
All from public pages, without a login.

  python3 mdata.py flows [N]                 FII/DII cash, last N sessions (default 5) with totals
  python3 mdata.py fno [NIFTY | SYM ...]     PCR, big OI strikes, futures build-up, who holds index futures, F&O ban list
  python3 mdata.py flags SYM ...             ASM/GSM/ESM, F&O ban, insolvency, pledge %, insider and SAST trades (90 days)
  python3 mdata.py filings [--since "YYYY-MM-DD HH:MM"] [--all | SYM ...]
                                             NSE announcements: your universe stocks, every company (--all, material ones only), or named stocks
  python3 mdata.py fund SYM ...              Screener: 8 quarters, annual record, CAGRs, PEG, cash flow, ownership, P/E against its 5- and 10-year median, peers, documents
  python3 mdata.py doc URL [word ...]        PDF or page as text (saved to a file); with words, only the passages that mention them
  python3 mdata.py calendar [DAYS] [SYM ...] board meetings and results dates on NSE (default: 10 days, universe)
  python3 mdata.py ipo                       IPOs open, upcoming and recently closed on NSE

Each block prints its source and date. "n/a" means the source had nothing or did not answer; it never means zero.
"""
import hashlib, math
import csv, datetime as dt, html, io, json, os, re, statistics, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, zipfile

import config, runlog

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
NOW = dt.datetime.now(IST)
ARC, API, SCR = "https://nsearchives.nseindia.com", "https://www.nseindia.com/api/", "https://www.screener.in"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Safari/537.36"
MEMO, LAST = {}, {}


def get(url, raw=False, tries=2):
    """Body of a URL or None. Waits a second between calls to the same site."""
    if url in MEMO:
        return MEMO[url]
    host, body, err = urllib.parse.urlparse(url).netloc, None, ""
    for n in range(tries):
        time.sleep(max(0, 1 - (time.time() - LAST.get(host, 0))) + n * 2)
        LAST[host] = time.time()
        try:
            ref = "https://www.nseindia.com/" if "nse" in host else f"https://{host}/"
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*", "Referer": ref})
            body = urllib.request.urlopen(req, timeout=40).read()
            break
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}"
            if e.code in (401, 403, 404, 429):
                break
        except Exception as e:
            err = type(e).__name__
    if body is None and err != "HTTP 404":
        print(f"NOTE {host} did not answer ({err}): {url[:110]}")
        runlog.problem(f"{host} did not answer ({err}): {url[:110]}", key=host.replace("www.", "").split(".")[0] + "-no-answer")
    MEMO[url] = body if raw or body is None else body.decode("utf-8", "replace")
    return MEMO[url]


def api(path, **q):
    body = get(API + path + ("?" + urllib.parse.urlencode(q) if q else ""))
    try:
        return json.loads(body) if body else None
    except ValueError:
        print(f"NOTE NSE {path} sent a page instead of data")
        runlog.problem(f"NSE {path} sent a page instead of data", key=f"nse-{path}")
        return None


def latest(make, raw=False, back=8):
    """Newest daily NSE file, looking back a few days: (date, body)."""
    for n in range(back):
        d = NOW.date() - dt.timedelta(days=n)
        if d.weekday() < 5:
            body = get(ARC + make(d), raw)
            if body and not body[:200].lstrip().lower().startswith(b"<" if raw else "<"):
                return d, body
    return None, None


def num(x):
    try:
        value = float(re.sub(r"[,%₹\s]", "", str(x)))
        return value if math.isfinite(value) else None
    except ValueError:
        return None


def s(x, p=1, sign=False):
    return "n/a" if x is None else f"{x:{'+' if sign else ''},.{p}f}"


def text(x):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", x or ""))).strip()


def universe():
    import mscan
    return {r["symbol"]: r["bucket"] for r in mscan.universe()}


def day(x, *fmts):
    for f in fmts:
        try:
            return dt.datetime.strptime(x.strip(), f)
        except (ValueError, AttributeError):
            pass


def holidays():
    """NSE trading holidays this year."""
    return {day(r["tradingDate"], "%d-%b-%Y").date() for r in (api("holiday-master", type="trading") or {}).get("CM", [])}


# flows
def flow_rows():
    """{date: (fii_net, dii_net, source)} for every session the sources list."""
    rows = {}
    page = text(get("https://www.5paisa.com/share-market-today/fii-dii-data"))
    v = r"(-?[\d,]+\.\d+)"
    for m in re.finditer(r"(\d{1,2} [A-Z][a-z]{2} \d{4}) " + " ".join([v] * 6), page):
        d = day(m[1], "%d %b %Y").date()
        rows.setdefault(d, (num(m[4]), num(m[7]), "5paisa"))
    for r in api("fiidiiTradeReact") or []:
        d = day(r["date"], "%d-%b-%Y").date()
        old = rows.get(d, (None, None, ""))
        rows[d] = (num(r["netValue"]), old[1], "NSE") if r["category"].startswith("FII") else (old[0], num(r["netValue"]), "NSE")
    return rows


def flows(a):
    n, rows = int(a[0]) if a else 5, flow_rows()
    if not rows:
        return print("FII/DII: n/a")
    keep = sorted(rows, reverse=True)[:n]
    print("FII/DII cash, net ₹ crore (provisional exchange figures)\ndate,fii_net,dii_net,source")
    for d in keep:
        print(f"{d:%a %d %b %Y},{s(rows[d][0], 0, True)},{s(rows[d][1], 0, True)},{rows[d][2]}")
    print(f"TOTAL {len(keep)} sessions: FII {s(sum(rows[d][0] or 0 for d in keep), 0, True)}, DII {s(sum(rows[d][1] or 0 for d in keep), 0, True)}")
    m = [d for d in rows if (d.year, d.month) == (keep[0].year, keep[0].month)]
    print(f"{keep[0]:%b} so far ({len(m)} sessions listed): FII {s(sum(rows[d][0] or 0 for d in m), 0, True)}, DII {s(sum(rows[d][1] or 0 for d in m), 0, True)}")
    if NOW.weekday() < 5 and keep[0] != NOW.date():
        print(f"NOTE newest figure is for {keep[0]:%d %b}; today's usually appears in the evening")


# futures and options
def ban():
    t = get(ARC + "/content/fo/fo_secban.csv") or ""
    return (re.search(r"Trade Date (\S+?):", t) or [0, "n/a"])[1], re.findall(r"^\d+,(\S+)", t, re.M)


def fno(names):
    d, body = latest(lambda d: f"/content/fo/BhavCopy_NSE_FO_0_0_0_{d:%Y%m%d}_F_0000.csv.zip", raw=True)
    bd, bl = ban()
    print(f"F&O ban list for {bd}: {', '.join(bl) or 'none'}")
    if not body:
        return print("F&O end-of-day file: n/a")
    z = zipfile.ZipFile(io.BytesIO(body))
    want = [x.upper() for x in names] or ["NIFTY"]
    rows = [r for r in csv.DictReader(io.StringIO(z.read(z.namelist()[0]).decode())) if r["TckrSymb"] in want]
    print(f"NSE F&O end-of-day file, session {d:%a %d %b %Y}")
    for sym in want:
        mine = [r for r in rows if r["TckrSymb"] == sym]
        if not mine:
            print(f"{sym}: not in F&O"); continue
        fut = sorted((r for r in mine if r["FinInstrmTp"] in ("STF", "IDF")), key=lambda r: r["XpryDt"])
        opt = [r for r in mine if r["FinInstrmTp"] in ("STO", "IDO")]
        oi = sum(num(r["OpnIntrst"]) for r in fut); ch = sum(num(r["ChngInOpnIntrst"]) for r in fut)
        if fut:
            near = fut[0]
            px = (num(near["ClsPric"]) / num(near["PrvsClsgPric"]) - 1) * 100 if num(near["PrvsClsgPric"]) else 0
            pct = ch / (oi - ch) * 100 if oi - ch else 0
            kind = "little change" if abs(pct) < 1 else ("long build-up" if px > 0 else "short build-up") if ch > 0 else ("short covering" if px > 0 else "long unwinding")
            print(f"{sym} futures: spot {near['UndrlygPric']}, near month {near['ClsPric']} ({px:+.1f}%), open interest {pct:+.1f}% across expiries: {kind}")
        side = lambda rs, t: sum(num(r["OpnIntrst"]) for r in rs if r["OptnTp"] == t)
        exps = sorted({r["XpryDt"] for r in opt if r["XpryDt"] >= str(NOW.date())})
        month = [max(x for x in exps if x[:7] == m) for m in sorted({x[:7] for x in exps})][:2]
        if side(opt, "CE"):
            print(f"{sym} PCR by open interest, all expiries: {side(opt, 'PE') / side(opt, 'CE'):.2f}")
        for x in list(dict.fromkeys(exps[:1] + month)):
            e = [r for r in opt if r["XpryDt"] == x]
            ce, pe = side(e, "CE"), side(e, "PE")
            if not ce:
                continue
            top = lambda t, k="OpnIntrst": ", ".join(f"{num(r['StrkPric']):g}" for r in sorted((r for r in e if r["OptnTp"] == t), key=lambda r: -num(r[k]))[:3])
            print(f"  {x}{' (monthly)' if x in month else ''}: PCR {pe / ce:.2f}; most call OI {top('CE')}; most put OI {top('PE')}; most calls added {top('CE', 'ChngInOpnIntrst')}; most puts added {top('PE', 'ChngInOpnIntrst')}")
    if "NIFTY" in want:
        pd, p = latest(lambda d: f"/content/nsccl/fao_participant_oi_{d:%d%m%Y}.csv")
        for r in csv.reader(io.StringIO(p or "")):
            if r and r[0] in ("FII", "Client", "Pro"):
                print(f"  {r[0]} index futures {pd:%d %b}: {num(r[1]):,.0f} long, {num(r[2]):,.0f} short ({num(r[1]) / (num(r[1]) + num(r[2])) * 100:.0f}% long)")


# surveillance, pledge, insiders
def flags(names):
    d, body = latest(lambda d: f"/content/cm/REG1_IND{d:%d%m%y}.csv")
    reg = {r["Symbol"]: r for r in csv.DictReader(io.StringIO(body or ""))}
    bd, bl = ban()
    since = NOW.date() - dt.timedelta(days=90)
    print(f"Surveillance file {d or 'n/a'} [NSE]; ban list for {bd} [NSE]; pledge, insider and SAST [NSE disclosures]")
    for x in names:
        x = x.upper(); r, out = reg.get(x), []
        if r:
            for k, v in r.items():
                v = (v or "").strip()
                if not k or v in ("", "100") or k in ("ScripCode", "Symbol", "Nse Exclusive", "Status", "Series"):
                    continue
                short = re.search(r"\(([^)]*(?:ASM|IRP))\)", k)
                if k in ("GSM", "ESM") or short:
                    out.append(f"{short[1] if short else k} stage {v}")
                elif k in ("Default", "Pledge", "Total Pledge", "Loss making", "Social Media Platforms", "Unsolicited_SMS", "ICA") or "encumbered" in k or "moved out" in k:
                    out.append(k.strip(" ."))
        state = "not in the file" if not r else ", ".join(out) or "no ASM, GSM or ESM"
        pl = api("corporate-pledgedata", index="equities", symbol=x)
        p = (pl or {}).get("data") or []
        pledge = "n/a" if pl is None else (f"{p[0]['percPromoterShares'].strip()}% of the promoter holding pledged ({p[0]['shp']}; promoters own {p[0]['percPromoterHolding'].strip()}%)" if p else "no pledge record on NSE")
        print(f"\n{x}: {state}{'; SERIES ' + r['Series'] if r and r['Series'] not in ('EQ', '') else ''}{'; IN F&O BAN' if x in bl else ''}\n  Pledge: {pledge}")
        j = api("corporates-pit", symbol=x, index="equities")
        t = [q for q in (j or {}).get("data", []) if (day(q.get("date"), "%d-%b-%Y %H:%M") or NOW.replace(year=1990)).date() >= since and "ESOP" not in (q["acqMode"] or "")]
        for q in t[:8]:
            print(f"  Insider {q['date'][:11]}: {q['acqName']} ({q['personCategory']}) {q['tdpTransactionType']} {q['secAcq']} shares, ₹{(num(q['secVal']) or 0) / 1e7:.2f} cr, {q['acqMode']}")
        if not t:
            print("  Insider trades, last 90 days: " + ("n/a" if j is None else "none"))
    j = api("corporate-sast-reg29", index="equities", from_date=f"{since:%d-%m-%Y}", to_date=f"{NOW:%d-%m-%Y}")
    hit = [q for q in (j or {}).get("data", []) if q["symbol"] in {n.upper() for n in names}]
    for q in hit[:20]:
        print(f"SAST {q['timestamp'][:11]} {q['symbol']}: {q['acquirerName']}{' (promoter group)' if q['promoterType'] == 'Y' else ''} {q['acqSaleType']} {q['noOfShareAcq'] or q['noOfShareSale']} shares, {q['acquisitionMode']}, holds {q['totAftShare']}% after")
    if not hit:
        print("SAST disclosures, last 90 days: " + ("n/a" if j is None else "none for these names"))


# filings
DULL = re.compile(r"registrar|share transfer agent|\bESG\b|opening of (?:a )?new branch|newspaper|book closure", re.I)
NOISE = re.compile(r"newspaper|trading window|certificate under|structural digital|esop|loss of share|duplicate share|investor complaint|book closure|iepf", re.I)
KEY = re.compile(r"order|contract|result|outcome of board|acquisition|merger|demerger|scheme|credit rating|resignation|auditor|capacity|production|pledge|default|litigation|action\(s\)|preferential|qip|buyback|bonus|split|"
                 r"press release|investor presentation|analysts|con\. call|transcript|closure|fraud|insolvency|open offer|business update|clarification|joint venture|agreement|disinvest", re.I)
RESULTS = re.compile(r"financial result|investor presentation|transcript|con\. call|analysts/institutional", re.I)


def filings(a):
    since, everyone = None, "--all" in a
    a = [x for x in a if x != "--all"]
    if "--since" in a:
        i = a.index("--since"); since = day(a[i + 1], "%Y-%m-%d %H:%M", "%Y-%m-%d"); del a[i:i + 2]
        if not since:
            sys.exit('--since needs "YYYY-MM-DD HH:MM"')
    names = [x.upper() for x in a]
    since = since or NOW.replace(tzinfo=None) - dt.timedelta(days=30 if names else 1)
    uni, rows, failed = universe(), [], []
    if names:
        for n in names:
            j = api("corporate-announcements", index="equities", symbol=n)
            rows += j or []; failed += [n] if j is None else []
    else:
        d = since.date()
        while d <= NOW.date():
            j = api("corporate-announcements", index="equities", from_date=f"{d:%d-%m-%Y}", to_date=f"{d:%d-%m-%Y}")
            rows += j or []; failed += [str(d)] if j is None else []
            d += dt.timedelta(days=1)
    seen, out = set(), []
    for r in rows:
        t = day(r["an_dt"], "%d-%b-%Y %H:%M:%S")
        what, desc = text(r["attchmntText"]), r["desc"] or ""
        if not t or t < since or r["seq_id"] in seen or NOISE.search(desc) or DULL.search(what):
            continue
        if not names and not everyone and r["symbol"] not in uni:
            continue
        if everyone and not KEY.search(desc + " " + what):
            continue
        seen.add(r["seq_id"]); out.append((t, r["symbol"], desc, what, r["attchmntFile"]))
    out.sort(reverse=True)
    for n in names:
        if n not in failed and not any(r["symbol"] == n for r in rows):
            print(f"NOTE nothing at all on NSE for {n}: check the symbol")
    print(f"NSE announcements since {since:%d %b %H:%M}: {len(rows)} filed, {len(out)} shown after dropping routine notices"
          + ("" if names or everyone else " and stocks outside the universe") + (f"; FAILED for {', '.join(failed)}" if failed else ""))
    shown = out[:150]
    for t, sym, desc, what, url in shown:
        what = re.sub(r"^.{0,90}?has (?:informed|submitted to) the Exchange(?:,)? (?:about|regarding|that)?\s*", "", what)
        tag = "RESULTS/CALL " if RESULTS.search(desc + what) else ""
        print(f"{t:%d %b %H:%M} | {sym}{' (' + uni[sym] + ')' if sym in uni else ''} | {tag}{desc} | {what[:220]} | {url}")
    if len(out) > len(shown):
        print(f"NOTE {len(out) - len(shown)} older filings not shown; use a later --since or name the stocks")


# Screener fundamentals
def table(page, sec):
    """Section table as (column labels, {row label: [values as text]})."""
    i = page.find(f'<section id="{sec}"')
    part = page[i:page.find("</section>", i)] if i >= 0 else ""
    t = re.search(r'<table class="data-table.*?</table>', part, re.S)
    if not t:
        return [], {}
    head = [text(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", t[0], re.S)][1:]
    rows = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t[0][t[0].find("<tbody"):], re.S):
        td = [text(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(td) > 1:
            rows[td[0].strip(" +")] = td[1:]
    return head, rows


def pick(rows, *names):
    return next(([num(x) for x in rows[n]] for n in names if n in rows), [])


def cagr(xs, n):
    return ((xs[-1] / xs[-1 - n]) ** (1 / n) - 1) * 100 if len(xs) > n and xs[-1] and xs[-1 - n] and xs[-1] > 0 and xs[-1 - n] > 0 else None


def peers(page, me):
    links = re.findall(r'href="(/market/[^"]+)"', page)
    if not links:
        return
    body = get(SCR + max(links, key=len)) or ""
    t = re.search(r'<table class="data-table.*?</table>', body, re.S)
    if not t:
        return
    trs = re.findall(r"<tr[^>]*>(.*?)</tr>", t[0], re.S)
    head = [text(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", t[0], re.S)]
    head = head[:len(re.findall(r"<td", next((x for x in trs if "<td" in x), "")))]
    print("  Same industry on Screener, largest first: " + " | ".join(head[1:]))
    n = 0
    for tr in trs:
        td = [text(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(td) > 3 and td[0].strip(".").isdigit() and n < 8:
            n += 1
            print(f"    {' | '.join(td[1:])}{'  <- this stock' if '/company/' + me + '/' in tr else ''}")


METRICS = {}
NUMBERS = {"sales3": "3-year sales growth, % a year", "sales5": "same over 5 years", "eps3": "3-year growth in earnings per share, % a year", "eps5": "same over 5 years", "sales_yoy": "latest quarter sales growth on the same quarter last year, %", "profit_yoy": "same for net profit",
           "profit_yoy_low": "the weaker of the last two quarterly profit growth rates", "margin_change": "operating margin of the last 2 quarters minus the same quarters a year ago, points", "roce": "latest return on capital, % (return on equity for lenders)", "roce5": "5-year mean", "roce5_low": "lowest of the 5 years",
           "roce_recovery": "latest minus the lowest of five consecutive years", "cash": "3-year operating cash flow divided by net profit", "debt_equity": "debt divided by equity", "debt_change": "growth in debt over the last year, %", "pe": "P/E", "pe_vs_own": "P/E divided by its own 5-year median", "peg": "P/E divided by the lower of 3 and 5-year EPS growth, both at least 10%, six positive years, non-lenders only", "market_cap": "₹ crore"}


BANK = {"gnpa": "gross non-performing assets, %", "nnpa": "net non-performing assets, %",
        "credit_cost": "annualised credit cost, %", "capital_ratio": "capital adequacy ratio, %"}
NUMBERS.update(BANK)


def aligned(columns, values, anchor, count, step=12):
    """A fixed fiscal calendar. Do not slide observations over gaps or TTM."""
    missing = [None] * count
    if not anchor or len(columns) != len(values) or len(set(columns)) != len(columns):
        return missing
    try:
        end = dt.datetime.strptime(anchor, "%b %Y")
    except ValueError:
        return missing
    if (end.year, end.month) > (NOW.year, NOW.month):
        return missing
    cells = dict(zip(columns, values))
    result = []
    for offset in reversed(range(count)):
        year, month = divmod(end.year * 12 + end.month - 1 - step * offset, 12)
        result.append(cells.get(dt.date(year, month + 1, 1).strftime("%b %Y")))
    return result


def conversion(ocf, profit):
    if min(len(ocf), len(profit)) < 3 or None in ocf[-3:] + profit[-3:]:
        return None
    total = sum(profit[-3:])
    return sum(ocf[-3:]) / total if total > 0 else None


def valuation(ds, today):
    """Never carry a past positive P/E through a loss or a missing latest print."""
    ds = sorted(((d, v) for d, v in ds if d <= today), key=lambda row: row[0])
    if not ds or not ds[-1][1] or ds[-1][1] < 0 or (today - ds[-1][0]).days > 7:
        return None, {}
    if len(ds) > 1 and ds[-1][0] == ds[-2][0]:
        return None, {}
    end, current = ds[-1]
    history = {}
    for years in (5, 10):
        part = [(d, x) for d, x in ds if d >= end - dt.timedelta(days=365 * years) and x and x > 0]
        if len(part) >= 20:
            xs = [x for _, x in part]
            history[years] = (statistics.median(xs), sum(x < current for x in xs) / len(xs) * 100,
                              (end - part[0][0]).days / 365)
    return current, history


def fiscal_month(date):
    return date.year * 12 + date.month


def filing_review(symbol, basis, quarter, year, snapshot, now):
    """Match a locally reviewed revision to these exact statements as of this run."""
    match = dict(symbol=symbol, basis=basis, quarter=quarter, year=year)
    result = dict(**match, snapshot=snapshot, filed_at=None, revision=None, url=None)
    try:
        quarter_month, year_month = (fiscal_month(dt.datetime.strptime(label, "%b %Y"))
                                     for label in (quarter, year))
        if quarter_month - year_month not in (0, 3, 6, 9):
            return result
        if not 1 <= fiscal_month(now.astimezone(IST)) - quarter_month <= 6:
            return result
    except (TypeError, ValueError):
        return result
    try:
        with open(config.home("filings.json"), encoding="utf-8") as f:
            rows = json.load(f)
    except FileNotFoundError:
        return result
    except (OSError, ValueError):
        rows = None
    if not isinstance(rows, list):
        runlog.problem("Cannot read the filings.json review list", key="filings-invalid")
        return result
    latest = None
    for row in rows:
        if not isinstance(row, dict) or any(row.get(k) != v for k, v in match.items()):
            continue
        try:
            stamp = dt.datetime.fromisoformat(row["filed_at"].replace("Z", "+00:00"))
            if stamp.tzinfo is None or fiscal_month(stamp.astimezone(IST)) <= quarter_month:
                return result
            if stamp > now:
                continue
        except (AttributeError, ValueError, TypeError, KeyError):
            return result
        if latest is None or stamp > latest[0]:
            latest = stamp, row
        elif stamp == latest[0] and row != latest[1]:
            latest = stamp, {}  # conflicting revisions cannot be resolved by file order
    if latest:
        _, row = latest
        if (row.get("snapshot") == snapshot and re.fullmatch(r"https://[^/\s]+/\S+", str(row.get("url", "")))
                and isinstance(row.get("revision"), str) and row["revision"].strip()):
            result.update({k: row[k] for k in ("filed_at", "revision", "url")})
            result.update({k: num(row.get(k)) for k in BANK})
    return result


def numbers(M):
    """The figures a long-term screen can test. Missing observations stay unknown."""
    def mean(xs):
        return sum(xs) / len(xs) if xs and None not in xs else None

    def latest(xs):
        return xs[-1] if xs else None

    roce, pat, opm = M["roce"], M["pat_yoy"], M["opm"]
    five = roce[-5:] if len(roce) >= 5 and None not in roce[-5:] else []
    now, old = (mean(opm[-2:]), mean(opm[-6:-4])) if len(opm) >= 6 else (None, None)
    lender = M.get("lender", False)
    pe = M["pe"] if M["pe"] and M["pe"] > 0 else None
    growth = min(M["eps3"], M["eps5"]) if None not in (M["eps3"], M["eps5"]) else None
    peg = pe / growth if not lender and pe and growth and growth >= 10 and M.get("clean_eps") else None
    return {"sales3": M["sales3"], "sales5": M["sales5"], "eps3": M["eps3"], "eps5": M["eps5"],
            "sales_yoy": latest(M["sales_yoy"]), "profit_yoy": latest(pat),
            "profit_yoy_low": min(pat[-2:]) if len(pat) >= 2 and None not in pat[-2:] else None,
            "margin_change": now - old if now is not None and old is not None and not lender else None,
            "roce": latest(roce), "roce5": mean(five), "roce5_low": min(five) if five else None,
            "roce_recovery": roce[-1] - min(five) if five else None,
            "cash": None if lender else M["cash"], "debt_equity": None if lender else M["de"],
            "debt_change": M["debt_up"] * 100 if not lender and M["debt_up"] is not None else None,
            "pe": pe, "pe_vs_own": pe / M["pe5"] if pe and M["pe5"] and M["pe5"] > 0 else None,
            "peg": peg, "market_cap": M.get("mcap"),
            **{k: M.get("filing", {}).get(k) if lender else None for k in BANK}}


def number_test(rule, have):
    """One comparison such as "peg <= 1.5", with "or" between alternatives. An unknown figure fails."""
    def one(r):
        m = re.fullmatch(r"\s*([a-z_0-9]+)\s*(>=|<=|>|<)\s*(-?\d+(?:\.\d+)?)\s*", r)
        if not m or m[1] not in NUMBERS:
            raise ValueError(f"cannot read '{r.strip()}'. Write it as NAME >= NUMBER, with one of: {', '.join(NUMBERS)}")
        x, v = have[m[1]], float(m[3])
        return x is not None and {">=": x >= v, "<=": x <= v, ">": x > v, "<": x < v}[m[2]]
    return any([one(r) for r in rule.split(" or ")])


def review_gaps(M):
    gaps = []
    if not M["filing"]["url"]:
        gaps.append("unverified filing date or revision")
    if M["lender"]:
        gaps.extend(k for k in BANK if M["filing"].get(k) is None)
    return gaps


def score(screen, M):
    """(passed, tests, [missed]) of a screen's number tests for one company. Cash flow and debt tests are left out for lenders."""
    have = numbers(M); t = [(x["label"], number_test(x["rule"], have)) for x in screen.get("numbers", []) if not (M["lender"] and x.get("skip_lenders"))]
    return sum(ok for _, ok in t), len(t), [n for n, ok in t if not ok]


def fund(names):
    import strategies
    cat = strategies.catalogue("screens"); screens = {k: cat[k] for k in strategies.chosen(cat, strategies.saved(cat), "long_term")}
    for sym in names:
        sym = sym.upper(); METRICS.pop(sym, None)
        kind = None
        for path, k in ((f"/company/{urllib.parse.quote(sym)}/consolidated/", "consolidated"), (f"/company/{urllib.parse.quote(sym)}/", "standalone")):
            page = get(SCR + path)
            cols, q = table(page or "", "quarters")
            priced = re.search(r'Market Cap\s*</span>\s*<span class="nowrap value">.*?<span class="number">\s*[\d,.]+', page or "", re.S)
            if priced and cols and any(any(num(x) is not None for x in r) for r in q.values()):
                kind = k; break
        if not kind:
            print(f"\n{sym}: Screener page n/a (check the symbol)"); runlog.problem(f"Screener had no usable page for {sym}", key="screener-page-missing"); continue
        top = {text(a): text(b) for a, b in re.findall(r'<span class="name">(.*?)</span>\s*<span class="nowrap value">(.*?)</span>\s*</li>', page, re.S)}
        print(f"\n===== {sym} [{SCR}{path}, {kind}, ₹ crore] =====\n  " + "; ".join(f"{k} {v}" for k, v in top.items()))
        print("  Quarters: " + ", ".join(cols[-8:]))
        for k, v in q.items():
            if k not in ("Raw PDF",):
                print(f"    {k}: " + ", ".join(v[-8:]))
        quarterly = lambda *names: aligned(cols, pick(q, *names), cols[-1], 8, 3)
        sales, pat = quarterly("Sales", "Revenue"), quarterly("Net Profit")
        def yy(xs, i):
            latest, base = xs[-1 - i], xs[-5 - i]
            return (latest / base - 1) * 100 if latest is not None and base and base > 0 else None

        def yoy(xs):
            return ", ".join("n/a" if (change := yy(xs, i)) is None else f"{change:+.0f}%" for i in range(3, -1, -1))

        print(f"  YoY, last 4 quarters (oldest first): sales {yoy(sales)}; net profit {yoy(pat)}")
        pc, p = table(page, "profit-loss"); bc, b = table(page, "balance-sheet"); cc, c = table(page, "cash-flow"); rc, r = table(page, "ratios")
        years = [v for v in pc if not v.startswith("TTM")]
        year = years[-1] if years else None
        lender = any("Financing" in k or "NPA" in k for k in (*q, *p, *r))
        snapshot = hashlib.sha256(json.dumps([cols, q, pc, p, bc, b, cc, c, rc, r], sort_keys=True).encode()).hexdigest()
        filing = filing_review(sym, kind, cols[-1], year, snapshot, NOW)
        print(f"  Statements {year or 'n/a'} and {cols[-1]} as seen {NOW.isoformat()}. Snapshot {snapshot}")
        print(f"  Filing {filing['filed_at']}, revision {filing['revision']} {filing['url']}" if filing["url"]
              else "  Filing time and revision unknown. Verify the latest filing before using these figures.")
        if lender:
            print("  Lender review: " + ", ".join(f"{name} {s(filing.get(key))}" for key, name in BANK.items()))
        ann = lambda *names: aligned(pc, pick(p, *names), year, 11)
        S, N, E, I = ann("Sales", "Revenue"), ann("Net Profit"), ann("EPS in Rs"), ann("Interest")
        print("  Years: " + ", ".join(pc[-7:]))
        for k in ("Sales", "Revenue", "OPM %", "Financing Margin %", "Other Income", "Interest", "Net Profit", "EPS in Rs"):
            if k in p:
                print(f"    {k}: " + ", ".join(p[k][-7:]))
        for lab, xs in (("Sales", S), ("Net profit", N), ("EPS", E)):
            print(f"  {lab} CAGR: " + ", ".join(f"{n}y {s(cagr(xs, n))}%" if cagr(xs, n) is not None else f"{n}y n/a" for n in (3, 5, 10)))
        ocf = aligned(cc, pick(c, "Cash from Operating Activity"), year, 3)
        cash = None if lender else conversion(ocf, N)
        balance = lambda *names: aligned(bc, pick(b, *names), year, 3)
        eq, res, debt = balance("Equity Capital"), balance("Reserves"), balance("Borrowings", "Borrowing")
        de = None
        if not lender:
            print(f"  Operating cash flow ÷ net profit, 3 years: {s(cash, 2)} (cash flow {', '.join(s(x, 0) for x in ocf)})")
            if None not in (eq[-1], res[-1], debt[-1]) and eq[-1] + res[-1] > 0:
                de = debt[-1] / (eq[-1] + res[-1])
            print(f"  Debt ÷ equity {s(de, 2)} (borrowings {', '.join(s(x, 0) for x in debt)})")
        pbt = ann("Profit before tax")
        if pbt[-1] is not None and I[-1] and not lender:
            print(f"  Interest cover, last full year: {(pbt[-1] + I[-1]) / I[-1]:.1f}×")
        for k, v in r.items():
            print(f"  {k} ({', '.join(rc[-5:])}): " + ", ".join(v[-5:]))
        hc, h = table(page, "shareholding")
        if hc:
            print(f"  Shareholding ({', '.join(hc[-5:])}): " + "; ".join(f"{k} {', '.join(v[-5:])}" for k, v in h.items() if k != "No. of Shareholders"))
        cid = re.search(r'data-company-id="(\d+)"', page)
        pe, pe_now = {}, None
        if cid:
            j = get(f"{SCR}/api/company/{cid[1]}/chart/?q=Price+to+Earning-Median+PE-EPS&days=3652" + ("&consolidated=true" if kind == "consolidated" else ""))
            try:
                ds = [(dt.date.fromisoformat(a), num(b)) for a, b in next(x for x in json.loads(j)["datasets"] if x["metric"] == "Price to Earning")["values"]]
            except (TypeError, ValueError, KeyError, StopIteration):
                ds = []
            pe_now, pe = valuation(ds, NOW.date())
            if ds:
                print(f"  Latest P/E observation through today: {max((d for d, _ in ds if d <= NOW.date()), default='n/a')}, usable P/E {s(pe_now)}")
        for yrs, (med, rank, span) in pe.items():
            if yrs == 5 or span > 5.5:
                print(f"  P/E {pe_now:.1f} against its {min(yrs, span):.0f}-year median {med:.1f} (higher than {rank:.0f}% of that period)")
        if not pe:
            print("  P/E history: n/a"); runlog.problem(f"No P/E history on Screener for {sym}", key="pe-history-missing")
        opm = quarterly("OPM %")
        M = METRICS[sym] = {"lender": lender, "sales3": cagr(S, 3), "sales5": cagr(S, 5), "eps3": cagr(E, 3), "eps5": cagr(E, 5), "sales_yoy": [yy(sales, 1), yy(sales, 0)], "pat_yoy": [yy(pat, 1), yy(pat, 0)], "opm": opm,
                            "roce": aligned(rc, pick(r, "ROE %" if lender else "ROCE %"), year, 5),
                            "cash": cash, "de": de, "debt_up": debt[-1] / debt[-2] - 1 if debt[-1] is not None and debt[-2] else None,
                            "pe": pe_now, "pe5": pe[5][0] if 5 in pe and pe[5][2] >= 4.5 else None,
                            "clean_eps": all(x is not None and x > 0 for x in E[-6:]),
                            "filing": filing, "mcap": num(re.sub(r"[^\d.]", "", top.get("Market Cap", "")))}
        peg = numbers(M)["peg"]
        if peg is not None:
            print(f"  PEG {peg:.2f} (P/E {pe_now:.1f} ÷ lower 3/5-year EPS growth {min(M['eps3'], M['eps5']):.1f}%)")
        else:
            print("  PEG: n/a. Requires a non-lender, current positive P/E, six positive EPS years and 3/5-year growth both at least 10%.")
        if gaps := review_gaps(M):
            print("  Research only. Review needed: " + ", ".join(gaps))
        for st, (ok, n_, miss) in ((k, score(x, M)) for k, x in screens.items()):
            print(f"  Long-term fit, {st}: {ok} of {n_}" + (f"; misses {', '.join(miss)}" if miss else "; passes number tests only"))
        peers(page, sym)
        i = page.find('id="documents"'); docs = page[i:page.find("</section>", i)]
        k = docs.find("concalls flex-column")
        for li in re.findall(r"<li.*?</li>", docs[k:], re.S)[:4] if k > 0 else []:
            when = text((re.search(r'<div[^>]*nowrap[^>]*>(.*?)</div>', li, re.S) or [0, ""])[1])
            print(f"  Concall {when}: " + "; ".join(f"{text(b)} {u}" for u, b in re.findall(r'<a[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', li, re.S)))
        for cls, lab in (("annual-reports", "Annual report"), ("credit-ratings", "Credit rating")):
            k = docs.find(cls)
            for u, b in re.findall(r'<a[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', docs[k:k + 6000], re.S)[:2] if k > 0 else []:
                print(f"  {lab}: {text(b)} {u}")


# documents
def doc(a):
    url, words = a[0].split("#")[0].replace(" ", "%20"), [w.lower() for w in a[1:]]
    body = get(url, raw=True)
    if not body:
        sys.exit("Could not open it. Look for the same document on NSE (mdata.py filings SYM) or the company site.")
    os.makedirs("docs_cache", exist_ok=True)
    base = "docs_cache/" + re.sub(r"\W+", "_", url.split("//")[-1])[-90:]
    if body[:4] == b"%PDF":
        open(base + ".pdf", "wb").write(body)
        try:
            subprocess.run(["pdftotext", "-layout", base + ".pdf", base + ".txt"], check=True, capture_output=True)
            t = open(base + ".txt", encoding="utf-8", errors="replace").read()
        except (OSError, subprocess.CalledProcessError):
            try:
                import pypdf
            except ImportError:
                subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", "pypdf"])
                import pypdf
            t = "\f".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(body)).pages)
        pages = [p for p in t.split("\f")]
        if len(t.strip()) < 200:
            print(f"NOTE almost no text: a scanned PDF. Open {base}.pdf with the Read tool to view its pages.")
    else:
        h = body.decode("utf-8", "replace")
        t = text(re.sub(r"<(script|style).*?</\1>", " ", h, flags=re.S)); pages = [t]
    open(base + ".txt", "w", encoding="utf-8").write(t)
    print(f"{url}\n{len(pages)} pages, {len(t):,} characters, text in {base}.txt")
    if not words:
        print(t[:6000]); return print("... read the rest from the file" if len(t) > 6000 else "")
    for n, p in enumerate(pages, 1):
        for para in re.split(r"\n\s*\n", p):
            if any(w in para.lower() for w in words):
                print(f"[p{n}] {re.sub(chr(32) + '+', ' ', para).strip()[:700]}\n")


# calendar and IPOs
def calendar(a):
    days = int(a.pop(0)) if a and a[0].isdigit() else 10
    names, uni = {x.upper() for x in a}, universe()
    j = api("event-calendar")
    if j is None:
        return print("Board-meeting calendar: n/a")
    end, out = NOW.date() + dt.timedelta(days=days), []
    for r in j:
        d = day(r["date"], "%d-%b-%Y").date()
        if NOW.date() <= d <= end and (r["symbol"] in names if names else r["symbol"] in uni):
            out.append((d, r["symbol"], r["purpose"]))
    print(f"NSE board meetings to {end:%d %b} ({'named stocks' if names else 'universe'}): {len(out) or 'none'}. Dates appear here only once the company has told NSE.")
    for d, sym, p in sorted(out):
        print(f"{d:%a %d %b} | {sym}{' (' + uni[sym] + ')' if sym in uni else ''} | {p}")


def ipo(_):
    for lab, path, q in (("Open now", "ipo-current-issue", {}), ("Upcoming", "all-upcoming-issues", {"category": "ipo"})):
        j = api(path, **q)
        print(f"{lab} [NSE]: " + ("n/a" if j is None else "none listed" if not j else ""))
        for r in j or []:
            print(f"  {r.get('companyName')} | {r.get('series') or r.get('status')} | {r.get('issueStartDate')} to {r.get('issueEndDate')} | {r.get('issuePrice') or ''} | subscribed {r.get('noOfTime', 'n/a')}×")
    past = [(day(r.get("ipoEndDate"), "%d-%b-%Y"), r) for r in api("public-past-issues") or []]
    for d, r in sorted((x for x in past if x[0] and x[0].date() >= NOW.date() - dt.timedelta(days=10)), key=lambda x: x[0], reverse=True):
        print(f"  Closed {d:%d %b}: {r['company']} | {r['securityType']} | {r['priceRange']} | listing {r['listingDate']}")


if __name__ == "__main__":
    cmds = {"flows": flows, "fno": fno, "flags": flags, "filings": filings, "fund": fund, "doc": doc, "calendar": calendar, "ipo": ipo}
    a = sys.argv[1:]
    if not a or a[0] not in cmds or (a[0] in ("flags", "fund", "doc") and len(a) < 2):
        sys.exit(__doc__)
    runlog.track("mdata", a)
    cmds[a[0]](a[1:])
