"""Downloads NSE's daily files since November 1994, plus the lists needed to clean them up. Can be stopped and started again.

  python3 research/download.py DATA_FOLDER [--from 1994-11-03] [--to 2026-12-31] [--only prices,delivery,indices,lists,factors]

One request every 1.5 seconds, so the whole thing takes about a night and 1 to 2 GB. Keep the data on your own machine: NSE's terms
don't allow passing it on. If NSE starts refusing, the script stops. Wait a few hours and run it again.
"""
import datetime as dt, io, json, os, sys, time, urllib.error, urllib.parse, urllib.request, zipfile

ARC = "https://nsearchives.nseindia.com"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Safari/537.36"
NEW = dt.date(2024, 7, 8)        # first day of the current file format
FIRST = {"prices": dt.date(1994, 11, 3), "delivery": dt.date(2003, 1, 1), "indices": dt.date(2012, 2, 21)}
IIMA = "https://faculty.iima.ac.in/iffm/Indian-Fama-French-Momentum/"
LISTS = {"symbolchange.csv": ARC + "/content/equities/symbolchange.csv", "namechange.csv": ARC + "/content/equities/namechange.csv", "listed.csv": ARC + "/content/equities/EQUITY_L.csv", "delisted.xlsx": ARC + "/content/equities/delisted.xlsx", "suspended.csv": ARC + "/content/equities/suspension.csv"}
JKP = "https://jkpfactors-data.s3.amazonaws.com/public/" + urllib.parse.quote("[ind]_[all_factors]_[monthly]_[vw_cap].zip")
PAUSE, LAST, BAD = 1.5, [0.0], [0]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """NSE sometimes answers with a redirect to a page that never loads. Don't follow it."""
    def redirect_request(self, *a): return None


OPEN = urllib.request.build_opener(NoRedirect())


def get(url):
    """Body, None when the file does not exist, or "moved" when NSE redirects, which can mean missing or not now. Stops the script when NSE keeps refusing."""
    for n in range(4):
        time.sleep(max(0, PAUSE - (time.time() - LAST[0])) + n * 20); LAST[0] = time.time()
        try:
            body = OPEN.open(urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*", "Referer": "https://www.nseindia.com/"}), timeout=60).read(); BAD[0] = 0
            return None if body[:200].lstrip().lower().startswith((b"<!doctype", b"<html")) else body
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            if e.code in (301, 302, 303, 307): return "moved"
            err = f"HTTP {e.code}"
        except Exception as e:
            err = type(e).__name__
    BAD[0] += 1; print(f"  gave up on {url}: {err}", flush=True)
    if BAD[0] >= 5: sys.exit("Five failures in a row. NSE may be refusing us; try again in a few hours.")
    return False


def url(kind, d):
    if kind == "prices":
        return f"{ARC}/content/cm/BhavCopy_NSE_CM_0_0_0_{d:%Y%m%d}_F_0000.csv.zip" if d >= NEW else f"{ARC}/content/historical/EQUITIES/{d.year}/{d:%b}/cm{d:%d%b%Y}bhav.csv.zip".replace(f"{d:%b}", f"{d:%b}".upper())
    return f"{ARC}/archives/equities/mto/MTO_{d:%d%m%Y}.DAT" if kind == "delivery" else f"{ARC}/content/indices/ind_close_all_{d:%d%m%Y}.csv"


def put(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as fh: fh.write(body)
    os.replace(path + ".part", path)   # so a stopped download never leaves half a file


def daily(root, kind, a, b):
    """Weekends are asked for too: NSE has held sessions on some Saturdays and Sundays."""
    gone = os.path.join(root, kind, "no-session.txt"); none = set()
    if os.path.exists(gone):
        with open(gone) as fh: none = set(fh.read().split())
    traded = {f[:-4] for _, _, fs in os.walk(os.path.join(root, "prices")) for f in fs}; d, got, moved = max(a, FIRST[kind]), 0, 0
    while d <= b:
        path = os.path.join(root, kind, str(d.year), f"{d}.csv")
        if str(d) not in none and not os.path.exists(path) and (kind == "prices" or str(d) in traded):
            body = get(url(kind, d)); moved = moved + 1 if body == "moved" else 0
            if moved == 40: print(f"  {kind}: NSE isn't handing these out now, stopped at {d}. Run it again another day with --only {kind}"); break
            if body == "moved": body = False
            if body and body[:2] == b"PK":
                with zipfile.ZipFile(io.BytesIO(body)) as z: body = z.read(z.namelist()[0])
            if body:
                put(path, body); got += 1
                if got % 100 == 0: print(f"  {kind}: {d}, {got} new files", flush=True)
            elif body is None and d < dt.date.today() - dt.timedelta(days=5):
                os.makedirs(os.path.dirname(gone), exist_ok=True)
                with open(gone, "a") as fh: fh.write(f"{d}\n")
        d += dt.timedelta(days=1)
    print(f"{kind}: {got} new files")


def lists(root, a, b):
    for name, u in LISTS.items():
        if isinstance(body := get(u), bytes): put(os.path.join(root, "lists", name), body)
    acts = []
    for y in range(1995, b.year + 1):
        for m1, m2 in (("01-01", "30-06"), ("01-07", "31-12")):
            body = get(f"https://www.nseindia.com/api/corporates-corporateActions?index=equities&from_date={m1}-{y}&to_date={m2}-{y}")
            try: acts += json.loads(body if isinstance(body, bytes) else b"[]")
            except ValueError: print(f"  corporate actions {y}: NSE sent a page instead of data")
    put(os.path.join(root, "lists", "actions.json"), json.dumps(acts).encode()); print(f"lists: {len(acts)} corporate actions")


def factors(root, a, b):
    """Published factor returns for India, to check our own results against."""
    import re
    page = (get(IIMA) or b"").decode("utf-8", "replace")
    for freq in ("Daily", "Monthly"):
        m = re.search(rf'DATA/[\d-]+_FourFactors_and_Market_Returns_{freq}_SurvivorshipBiasAdjusted\.csv', page)
        if m and (body := get(IIMA + m[0])): put(os.path.join(root, "factors", f"iima_{freq.lower()}.csv"), body)
        else: print(f"factors: IIM Ahmedabad's {freq.lower()} file was not found, look on {IIMA}")
    if body := get(JKP):
        with zipfile.ZipFile(io.BytesIO(body)) as z: put(os.path.join(root, "factors", "jkp_india_monthly.csv"), z.read(z.namelist()[0]))
    print("factors: done")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0].startswith("-"): sys.exit(__doc__)
    opt = dict(zip(a[1::2], a[2::2])); day = lambda k, x: dt.date.fromisoformat(opt.get(k, x)); start, end = day("--from", "1994-11-03"), day("--to", str(dt.date.today()))
    for k in opt.get("--only", "lists,factors,prices,delivery,indices").split(","):
        if k in FIRST: daily(a[0], k, start, end)
        else: {"lists": lists, "factors": factors}[k](a[0], start, end)
