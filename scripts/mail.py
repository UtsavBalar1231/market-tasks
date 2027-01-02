"""Builds the email and the PDF from one content file.

  python3 mail.py build content.json     -> in out/: email.html, email.txt, the full report PDF, preview.html (to look at), send.json (what to pass to the send tool)
  python3 mail.py status|approve|send-ready RUN_ID
  python3 mail.py delivered RUN_ID MESSAGE_ID  -> only after provider confirmation
  python3 mail.py failed RUN_ID REASON
  python3 mail.py retry RUN_ID --verified-unsent
  python3 mail.py export RUN_ID NEW_DIRECTORY
  python3 mail.py example                -> a filled-in example content.json (evening scan, made-up companies) to copy the shape from

The email takes 30 seconds to read: one answer, what to do, two or three charts, next dates, and how the run went. The attached PDF holds
the analysis. If the email is too long the build fails, so cut words or move them to the report.

content.json
  task        A, B, C or D
  date, time  "2027-01-01", "19:40"
  subject     as the prompt says, ending in the answer: "[Stock Picks] Evening scan, 01 Jan 2027: no buys"
  verdict     {"text": "No buys today", "tone": "flat"}          the answer, at most 7 words
  why         one sentence, at most 22 words
  tiles       2 or 4 of {"label", "value", "note", "tone"}       value at most 12 characters, note at most 4 words
  moves       up to 5 of {"symbol", "action", "line", "tone"}    what to do; line at most 12 words. Empty list = "Nothing to do"
  charts      up to 3 of {"file", "title"}                       title = what the chart shows, at most 9 words
  near        up to 4 of {"symbol", "price", "trigger", "note"}  watchlist names closest to a buy; drawn as distance bars; note at most 7 words
  know        up to 3 of {"title", "line", "url"}                title at most 9 words, line at most 18
  next        up to 4 of {"date", "text"}                        text at most 8 words
  lesson, observations, refs, positions  see guides/email.md for required evidence and ledger rules
  steps       every numbered step of the prompt, in order: {"id", "name", "status", "note"}; status ok, partial, failed or skipped; any status but ok needs a note
  report      blocks for the PDF, as long as they need to be:
                {"type": "section", "title"}    {"type": "text", "text"}    {"type": "bullets", "items": [..]}    {"type": "chart", "file", "title"}
                {"type": "market"}              index, breadth, regime and sector tables from market.json
                {"type": "table", "head": [..], "rows": [[..]], "num": [column numbers to right-align]}
                {"type": "stock", "symbol", "name", "bucket", "action", "tone", "close", "levels": {"entry","stop","t1","t2","size"}, "chart_file",
                 "chart_view", "business_view" (supports, neutral, against), "rows": [["Chart", "text"], ["Business", "text"], ["Risks", "text"]]}
                {"type": "item", "tag", "title", "text", "links": [["label", "url"]]}
  sources     [["label", "url"], ..]
  machine     {"LEDGER": "lines", "CANDLES": "none", ..}          goes only into the plain-text body, where the next run reads it
Tones: good, bad, warn, info, flat. Text may use **bold** and [label](https://...). Everything else is escaped.
Problems come from runlog.py: add each one there before building. Tool failures are added by themselves.
"""
import base64, datetime as dt, html, json, os, re, shutil, subprocess, sys
from pathlib import Path

import config, delivery, evidence, history, runlog
from theme import CARD, INFO, INK, LINE, LINK, MUTED, PAGE, SOFT, TONE

NAMES = {"A": "Pre-market", "B": "Evening scan", "C": "Market news", "D": "Weekly review"}
STEPS = {"A": 5, "B": 9, "C": 8, "D": 13}  # numbered steps in each skill; step 1 is always the look back
BUDGET = {k: v * (2 if config.get("detail") == "normal" else 1) for k, v in {"A": 130, "B": 190, "C": 210, "D": 230}.items()}
KIND = {"broken": ("bad", "Broken"), "degraded": ("warn", "Second best"), "wrong": ("bad", "Wrong"), "unsure": ("warn", "Unsure"), "friction": ("info", "Friction")}
STATUS = {"ok": "good", "partial": "warn", "failed": "bad", "skipped": "flat"}
FONT = "-apple-system,'Google Sans',Roboto,'Segoe UI',Inter,Arial,sans-serif"
ERR, WARN = [], []


def esc(x):
    t = html.escape(str(x), quote=False)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", lambda m: f'<a href="{m[2]}" style="color:{LINK};text-decoration:underline">{m[1]}</a>', t)
    return re.sub(r"\*\*(.+?)\*\*", rf'<b style="color:{INK}">\1</b>', t)


def plain(x):
    return re.sub(r"\*\*(.+?)\*\*", r"\1", re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1 (\2)", str(x)))


def words(x):
    return len(re.findall(r"\S+", re.sub(r"\]\([^)]*\)", "]", str(x))))


def table(inner, style="", bg=""):
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"{f" bgcolor={chr(34)}{bg}{chr(34)}" if bg else ""} style="border-collapse:separate;{f"background-color:{bg};" if bg else ""}{style}">{inner}</table>'


def card(inner, pad="18px"):
    return table(f'<tr><td style="padding:{pad}">{inner}</td></tr>', "border-radius:16px;margin:0 0 12px", CARD)


def chip(text, tone, size=12):
    bg, fg = TONE[tone]
    return f'<span style="display:inline-block;background-color:{bg};color:{fg};font-size:{size}px;font-weight:700;line-height:1.3;padding:4px 9px;border-radius:8px;white-space:nowrap">{esc(text)}</span>'


def head(t, sub=""):
    return f'<div style="font-size:17px;font-weight:700;color:{INK};margin:0 0 {2 if sub else 12}px">{esc(t)}</div>' + (f'<div style="font-size:13px;color:{MUTED};margin:0 0 12px">{esc(sub)}</div>' if sub else "")


def tone(d):
    t = d.get("tone", "flat")
    if t not in TONE:
        ERR.append(f'unknown tone "{t}": use {", ".join(TONE)}'); t = "flat"
    return t


class Images:
    """cid references for the email, file paths for the PDF."""
    def __init__(self, inline):
        self.inline, self.files = inline, []

    def tag(self, path, alt):
        if not os.path.exists(path):
            ERR.append(f"chart file {path} does not exist: run charts.py"); return ""
        if self.inline:
            self.files.append(path); src = f"cid:att{len(self.files) - 1}"
        else:
            src = "data:image/png;base64," + base64.b64encode(Path(path).read_bytes()).decode("ascii")
        return f'<img src="{src}" alt="{html.escape(plain(alt))}" width="100%" style="display:block;width:100%;height:auto;border-radius:12px">'


# pieces used by both layers
def tiles(ts):
    out = ""
    for i in range(0, len(ts), 2):
        cells = ""
        for j, t in enumerate(ts[i:i + 2]):
            bg, fg = TONE[tone(t)]
            cells += ('<td width="2%" style="width:2%;font-size:0">&nbsp;</td>' if j else "") + (
                f'<td width="49%" bgcolor="{bg}" style="width:49%;background-color:{bg};border-radius:12px;padding:10px 12px;vertical-align:top"><div style="font-size:12px;color:{fg}">{esc(t["label"])}</div>'
                f'<div style="font-size:19px;font-weight:700;color:{INK};line-height:1.25">{esc(t["value"])}</div><div style="font-size:12px;color:{fg}">{esc(t.get("note", ""))}</div></td>')
        out += f'<tr>{cells}</tr><tr><td colspan="3" height="8" style="height:8px;font-size:0;line-height:0">&nbsp;</td></tr>'
    return table(out)


def problem_rows():
    """Problems in the log: repeats of one key merged, worst first."""
    got = {}
    for r in runlog.rows():
        if r["type"] == "problem":
            k = r["key"] or re.sub(r"\W+", "-", r["what"].lower())[:40]
            if k in got:
                got[k]["times"] += 1
                if not r["auto"]:
                    got[k].update({q: v for q, v in r.items() if v})
            else:
                got[k] = {**r, "key": k, "times": 1}
    for k, r in got.items():
        r["seen"] = max(int(r.get("seen") or 1), history.streak(k) + 1)
    return sorted(got.values(), key=lambda r: list(KIND).index(r["kind"]))


def commands():
    c = [r for r in runlog.rows() if r["type"] == "command"]
    return len(c), sum(not r["ok"] for r in c), sum(r["secs"] for r in c)


def health_bar(steps):
    cells = "".join((f'<td width="3" style="width:3px;font-size:0">&nbsp;</td>' if i else "") +
                    f'<td height="26" align="center" bgcolor="{TONE[STATUS[s["status"]]][0]}" style="height:26px;background-color:{TONE[STATUS[s["status"]]][0]};color:{TONE[STATUS[s["status"]]][1]};border-radius:6px;font-size:12px;font-weight:700">{"✓" if s["status"] == "ok" else "–" if s["status"] == "skipped" else "✕" if s["status"] == "failed" else "!"}</td>'
                    for i, s in enumerate(steps))
    return table(f"<tr>{cells}</tr>", "table-layout:fixed")


# the email
def near_bars(items):
    out = ""
    for n in items:
        p, t = float(n["price"]), float(n["trigger"])
        gap = (t / p - 1) * 100
        fill = max(4, min(96, round(100 - abs(gap) * 10)))
        where = f"{abs(gap):.1f}% {'to go' if gap > 0 else 'above the level' if gap < 0 else 'at the level'}"
        out += (f'<div style="margin:0 0 14px">{table(f"""<tr><td style="font-size:15px;font-weight:700;color:{INK}">{esc(n["symbol"])}</td><td align="right" style="font-size:13px;color:{SOFT}">{where}</td></tr>""")}'
                + table(f'<tr><td width="{fill}%" height="8" bgcolor="{INFO}" style="width:{fill}%;height:8px;background-color:{INFO};font-size:0;line-height:0;border-radius:4px 0 0 4px">&nbsp;</td><td height="8" bgcolor="{LINE}" style="height:8px;background-color:{LINE};font-size:0;line-height:0;border-radius:0 4px 4px 0">&nbsp;</td></tr>', "margin:5px 0")
                + f'<div style="font-size:13px;color:{MUTED}">₹{p:,.2f} now, needs a close at ₹{t:,.2f}. {esc(n.get("note", ""))}</div></div>')
    return out


def email_html(c, img, probs):
    d = dt.date.fromisoformat(c["date"])
    bg, fg = TONE[tone(c["verdict"])]
    body = (f'<div style="font-size:12px;color:{MUTED};margin:0 0 10px">{NAMES[c["task"]]} · {d:%a} {d.day} {d:%b} · {esc(c["time"])} · 30-second read</div>'
            + table(f'<tr><td style="padding:16px 18px"><div style="font-size:25px;font-weight:800;line-height:1.2;color:{INK}">{esc(c["verdict"]["text"])}</div><div style="font-size:15px;line-height:1.45;color:{fg};margin-top:6px">{esc(c["why"])}</div></td></tr>', "border-radius:14px;margin:0 0 10px", bg)
            + tiles(c.get("tiles", [])))
    out = card(body, "16px 16px 8px")
    mv = c.get("moves", [])
    rows = "".join(f'<tr><td style="padding:{0 if i == 0 else 12}px 0 {0 if i == len(mv) - 1 else 12}px;{"" if i == len(mv) - 1 else f"border-bottom:1px solid {LINE}"}">{chip(m["action"], tone(m))} <span style="font-size:16px;font-weight:700;color:{INK}">&nbsp;{esc(m["symbol"])}</span><div style="font-size:15px;line-height:1.45;color:{SOFT};margin-top:5px">{esc(m["line"])}</div></td></tr>' for i, m in enumerate(mv))
    out += card(head("Your moves") + (table(rows) if mv else f'<div style="font-size:15px;color:{SOFT}">Nothing to do. No orders, no changes.</div>'))
    for ch in c.get("charts", []):
        out += card(f'<div style="font-size:16px;font-weight:700;line-height:1.3;color:{INK};margin:0 0 10px">{esc(ch["title"])}</div>' + img.tag(ch["file"], ch["title"]), "16px 12px 12px")
    if c.get("near"):
        out += card(head("Closest to a buy", "The fuller the bar, the nearer the price") + near_bars(c["near"]), "18px 18px 4px")
    if c.get("know"):
        ks = c["know"]
        out += card(head("Worth knowing") + "".join(f'<div style="margin:0 0 {0 if i == len(ks) - 1 else 14}px"><div style="font-size:15px;font-weight:700;color:{INK};line-height:1.35">{esc(k["title"])}</div><div style="font-size:15px;line-height:1.45;color:{SOFT}">{esc(k["line"])}{f""" <a href="{html.escape(k["url"])}" style="color:{LINK}">Source</a>""" if k.get("url") else ""}</div></div>' for i, k in enumerate(ks)))
    if c.get("lesson"):
        lesson = c["lesson"]
        out += card(head("What would change this?", lesson["follow_up"]) + esc(lesson["test"]))
    if c.get("next"):
        out += card(head("Next up") + table("".join(f'<tr><td width="78" style="width:78px;padding:5px 0;vertical-align:top;font-size:14px;font-weight:700;color:{LINK};white-space:nowrap">{esc(n["date"])}</td><td style="padding:5px 0;font-size:15px;color:{SOFT}">{esc(n["text"])}</td></tr>' for n in c["next"])))
    ok = sum(s["status"] == "ok" for s in c["steps"])
    new = sum(int(p.get("seen") or 1) <= 1 for p in probs)
    lines = "".join(f'<div style="margin:12px 0 0">{chip(KIND[p["kind"]][1], KIND[p["kind"]][0], 11)}{f""" <span style="font-size:12px;color:{MUTED}">&nbsp;seen {p["seen"]} runs in a row</span>""" if int(p.get("seen") or 1) > 1 else ""}<div style="font-size:14px;line-height:1.45;color:{SOFT};margin-top:4px">{esc(short(p["what"]))}</div></div>' for p in probs[:6])
    more = f'<div style="font-size:13px;color:{MUTED};margin-top:12px">{len(probs) - 6} more in the report.</div>' if len(probs) > 6 else ""
    out += card(head("How this run went", f"{ok} of {len(c['steps'])} steps clean · {len(probs)} problem{'' if len(probs) == 1 else 's'}" + (f", {new} new" if probs else "")) + health_bar(c["steps"]) + lines + more)
    out += f'<div style="font-size:13px;line-height:1.5;color:{MUTED};padding:4px 8px 0;text-align:center">Full analysis, sources and the detailed fault log are in the attached PDF.<br>Research only. Nothing was ordered.</div>'
    pre = esc(f'{c["verdict"]["text"]}. {c["why"]}')
    return f'<div style="display:none;max-height:0;overflow:hidden">{pre}</div>' + table(f'<tr><td align="center" style="padding:10px 6px 24px">{table(f"<tr><td>{out}</td></tr>", "max-width:520px;margin:0 auto;text-align:left")}</td></tr>', f"font-family:{FONT};color:{INK}", PAGE)


def short(t, n=150):
    t = str(t)
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


# the report
def cells(head_, rows, num=()):
    th = "".join(f'<td style="padding:0 8px 6px 0;font-size:11px;color:{MUTED};border-bottom:1px solid {LINE};{"text-align:right" if i in num else ""}">{esc(h)}</td>' for i, h in enumerate(head_))
    tr = "".join("<tr>" + "".join(f'<td style="padding:7px 8px 7px 0;font-size:13px;line-height:1.4;color:{INK if i == 0 else SOFT};border-bottom:1px solid {LINE};vertical-align:top;{"text-align:right;white-space:nowrap" if i in num else ""}">{esc(x)}</td>' for i, x in enumerate(r)) + "</tr>" for r in rows)
    return table(f"<tr>{th}</tr>{tr}")


def sg(v):
    return "n/a" if v is None else f"{'▲' if v > 0 else '▼' if v < 0 else '●'} {abs(v):.1f}"


def market_block():
    if not os.path.exists("market.json"):
        ERR.append("market.json is missing: run mscan.py scan or week first"); return ""
    m = json.loads(Path("market.json").read_text(encoding="utf-8"))
    out = card(head("Indices", "% change; distance from the moving averages") + cells(["Index", "Close", "Day", "Week", "Month", "vs 200 DMA"], [[f'**{i["name"]}**', f'{i["close"]:,.2f}', sg(i["d1"]), sg(i["w1"]), sg(i["m1"]), sg(i["vs200"])] for i in m["indices"]], (1, 2, 3, 4, 5)))
    for b, r in m["regime"].items():
        t = {"RISK-ON": "good", "RISK-OFF": "bad"}.get(r["call"], "warn")
        out += card(f'{chip(b + ": " + r["call"], t)}<div style="font-size:13px;line-height:1.5;color:{SOFT};margin-top:8px">{esc(r["why"][0].upper() + r["why"][1:])}.</div>')
    return out + card(head("Sectors against Nifty", "Percentage points") + cells(["Sector", "1 week", "1 month", "3 months"], [[s["name"], sg(s["w1"]), sg(s["m1"]), sg(s["m3"])] for s in sorted(m["sectors"], key=lambda s: -s["m1"])], (1, 2, 3)))


def block(b, img):
    k = b.get("type")
    if k == "section":
        return f'<div style="font-size:21px;font-weight:800;color:{INK};margin:22px 4px 12px;break-after:avoid">{esc(b["title"])}</div>'
    if k == "text":
        return card("".join(f'<p style="font-size:14px;line-height:1.55;color:{SOFT};margin:{0 if i == 0 else 10}px 0 0">{esc(p)}</p>' for i, p in enumerate(str(b["text"]).split("\n\n"))))
    if k == "bullets":
        return card("".join(f'<div style="font-size:14px;line-height:1.5;color:{SOFT};margin:{0 if i == 0 else 8}px 0 0;padding-left:14px;border-left:3px solid {LINE}">{esc(x)}</div>' for i, x in enumerate(b["items"])))
    if k == "chart":
        return card(head(b["title"]) + img.tag(b["file"], b["title"]), "16px 12px 12px")
    if k == "market":
        return market_block()
    if k == "table":
        return card((head(b["title"]) if b.get("title") else "") + cells(b["head"], b["rows"], b.get("num", ())))
    if k == "item":
        links = " · ".join(f'<a href="{html.escape(u)}" style="color:{LINK}">{esc(l)}</a>' for l, u in b.get("links", []))
        return card((f'<div style="font-size:12px;color:{MUTED}">{esc(b["tag"])}</div>' if b.get("tag") else "") + f'<div style="font-size:15px;font-weight:700;line-height:1.35;color:{INK};margin:3px 0 5px">{esc(b["title"])}</div><div style="font-size:14px;line-height:1.5;color:{SOFT}">{esc(b["text"])}</div>' + (f'<div style="font-size:12px;margin-top:6px">{links}</div>' if links else ""))
    if k == "stock":
        view = lambda v: {"supports": "good", "against": "bad"}.get(v, "warn")
        lv = b.get("levels") or {}
        t = ([{"label": n, "value": str(lv[q]), "tone": w} for q, n, w in (("entry", "Reference / fill", "info"), ("stop", "Stop", "bad"), ("t1", "2R stop review", "good"), ("t2", "Target 2", "good"), ("size", "Size, % of capital", "flat")) if lv.get(q)])
        return card(f'{chip(b["action"], tone(b))} <span style="font-size:18px;font-weight:800;color:{INK}">&nbsp;{esc(b["symbol"])}</span><div style="font-size:13px;color:{MUTED};margin:5px 0 10px">{esc(b.get("name", ""))} · {esc(b.get("bucket", ""))} · ₹{esc(b["close"])}</div>'
                    + (img.tag(b["chart_file"], b["symbol"] + " price chart") + '<div style="height:10px"></div>' if b.get("chart_file") else "") + (tiles(t) if t else "")
                    + "".join(chip(f"{n}: {b[q]}", view(b[q])) + "&nbsp; " for q, n in (("chart_view", "Chart"), ("business_view", "Business")) if b.get(q))
                    + "".join(f'<div style="margin-top:10px"><div style="font-size:12px;font-weight:700;color:{MUTED}">{esc(a)}</div><div style="font-size:14px;line-height:1.5;color:{SOFT}">{esc(x)}</div></div>' for a, x in b.get("rows", [])))
    ERR.append(f'unknown report block type "{k}"')
    return ""


def fault_log(c, probs):
    n, bad, secs = commands()
    out = f'<div style="font-size:21px;font-weight:800;color:{INK};margin:22px 4px 12px">Fault log</div>'
    out += card(head("Steps", f"{n} tool commands, {bad} crashed, {secs:.0f} seconds of tool time") + "".join(
        f'<div style="margin:0 0 9px;font-size:13px;line-height:1.45;color:{SOFT}">{chip(s["status"], STATUS[s["status"]], 11)} &nbsp;<b style="color:{INK}">{i}. {esc(s["name"])}</b>{"<br>" + esc(s["note"]) if s.get("note") else ""}</div>' for i, s in enumerate(c["steps"], 1)))
    for p in probs:
        meta = [f'seen {p["seen"]} runs in a row' if int(p.get("seen") or 1) > 1 else "new", f'{p["times"]}× this run' if p["times"] > 1 else "", "caught by the tools" if p["auto"] else ""]
        out += card(f'{chip(KIND[p["kind"]][1], KIND[p["kind"]][0], 11)} <span style="font-size:12px;color:{MUTED}">&nbsp;{esc(p["key"])} · {" · ".join(x for x in meta if x)}</span><div style="font-size:14px;line-height:1.5;color:{INK};margin:6px 0 0">{esc(p["what"])}</div>'
                    + "".join(f'<div style="font-size:13px;line-height:1.5;color:{SOFT};margin-top:4px"><b style="color:{MUTED}">{lab}</b> {esc(p[q])}</div>' for q, lab in (("effect", "Effect on this email:"), ("instead", "Used instead:"), ("fix", "Suggested fix:")) if p.get(q)))
    return out


def report_html(c, probs):
    img = Images(False); d = dt.date.fromisoformat(c["date"])
    out = f'<div style="font-size:12px;color:{MUTED};margin:4px">{NAMES[c["task"]]} · {d:%a} {d.day} {d:%b %Y} · {esc(c["time"])} IST · full report</div><div style="font-size:26px;font-weight:800;line-height:1.2;color:{INK};margin:4px 4px 6px">{esc(c["verdict"]["text"])}</div><div style="font-size:15px;line-height:1.5;color:{SOFT};margin:0 4px 16px">{esc(c["why"])}</div>'
    out += "".join(block(b, img) for b in c.get("report", []))
    if c.get("lesson"):
        lesson = c["lesson"]
        out += card(head("Test the idea", lesson["follow_up"]) + cells(
            ["Question", "Evidence and uncertainty"],
            [["Previous expectation", lesson["prior"]], ["Observation", c["know"][0]["line"]],
             ["Alternative", lesson["alternative"]], ["Invalidation", lesson["invalidation"]],
             ["Next check", lesson["test"]]]))
        out += card(head("Evidence") + cells(["ID", "Observation", "Source"], [
            [key, f"{f['instrument']} · {f['metric']} · {f['value']} {f['unit']} · {f['period']}",
             f"[{f['kind']}, {f['page']}]({f['url']})"] for key, f in c["observations"].items()]))
    out += fault_log(c, probs)
    if c.get("sources"):
        out += f'<div style="font-size:21px;font-weight:800;color:{INK};margin:22px 4px 12px">Sources</div>' + card("".join(f'<div style="font-size:12px;line-height:1.4;margin:0 0 7px"><a href="{html.escape(u)}" style="color:{LINK}">{esc(l)}</a></div>' for l, u in c["sources"]))
    return f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>@page{{size:430px 932px;margin:0;background:{PAGE}}}html,body{{margin:0;background:{PAGE};-webkit-print-color-adjust:exact}}body{{padding:16px 12px;box-decoration-break:clone;-webkit-box-decoration-break:clone;font-family:{FONT}}}table,img,p{{break-inside:avoid}}</style><body>{out}</body>'


def report_text(c):
    out = []
    for b in c.get("report", []):
        k = b.get("type")
        if k == "section": out.append(f"\n{b['title'].upper()}")
        elif k == "text": out.append(plain(b["text"]))
        elif k == "bullets": out += ["- " + plain(x) for x in b["items"]]
        elif k == "table": out += [" | ".join(plain(x) for x in r) for r in [b["head"]] + b["rows"]]
        elif k == "item": out.append(f"{b.get('tag', '')}: {plain(b['title'])}. {plain(b['text'])}" + "".join(f" [{l}: {u}]" for l, u in b.get("links", [])))
        elif k == "stock":
            out.append(f"{b['symbol']} ({b.get('bucket', '')}) {b['action']} at ₹{b['close']}. " + " ".join(f"{q} {v};" for q, v in (b.get("levels") or {}).items()) + " " + " ".join(f"{a}: {plain(x)}" for a, x in b.get("rows", [])))
        elif k == "market" and os.path.exists("market.json"):
            m = json.loads(Path("market.json").read_text(encoding="utf-8"))
            out += [f"{i['name']} {i['close']:,.2f} ({i['date']}): day {i['d1']}%, week {i['w1']}%, month {i['m1']}%" for i in m["indices"]] + [f"{q}: {r['call']}, {r['why']}" for q, r in m["regime"].items()]
    return out


def email_text(c, probs):
    o = [c["verdict"]["text"] + ". " + plain(c["why"]), "", "YOUR MOVES"] + ([f"{m['action']} {m['symbol']}: {plain(m['line'])}" for m in c.get("moves", [])] or ["Nothing to do."])
    if c.get("tiles"): o += ["", "AT A GLANCE"] + [f"{t['label']}: {t['value']} {t.get('note', '')}".strip() for t in c["tiles"]]
    if c.get("near"): o += ["", "CLOSEST TO A BUY"] + [f"{n['symbol']}: {n['price']} now, trigger {n['trigger']}. {n.get('note', '')}" for n in c["near"]]
    if c.get("know"): o += ["", "WORTH KNOWING"] + [f"{k['title']}: {plain(k['line'])} {k.get('url', '')}".strip() for k in c["know"]]
    if c.get("lesson"):
        o += [f"Follow up {c['lesson']['follow_up']}: {c['lesson']['test']}"]
    if c.get("next"): o += ["", "NEXT UP"] + [f"{n['date']}: {n['text']}" for n in c["next"]]
    o += ["", "FULL REPORT"] + report_text(c)
    o += ["", "STEPS"] + [f"{i}. {s['name']}: {s['status']}{'. ' + s['note'] if s.get('note') else ''}" for i, s in enumerate(c["steps"], 1)]
    clean = lambda x: str(x or "").replace("|", "/").replace("\n", " ")
    o += ["", "RUN LOG", "kind | key | seen | what | effect | instead | fix"] + ([" | ".join(clean(x) for x in (p["kind"], p["key"], p.get("seen") or 1, p["what"], p.get("effect"), p.get("instead"), p.get("fix"))) for p in probs] or ["none"])
    if c.get("sources"): o += ["", "SOURCES"] + [f"{l}: {u}" for l, u in c["sources"]]
    for k, v in c.get("machine", {}).items():
        o += ["", k, str(v).strip()]
    return "\n".join(o) + "\n"


# checks
def check(c, probs):
    for k in ("task", "date", "time", "subject", "verdict", "why", "steps"):
        if not c.get(k):
            ERR.append(f"{k} is missing")
    if ERR:
        return
    if c["task"] not in NAMES:
        ERR.append("task must be A, B, C or D"); return
    if os.path.exists("history.json"):
        try:
            with open("history.json", encoding="utf-8") as fh:
                digest = json.load(fh)
            if not c.get("fixture"):
                history.check_digest(digest, c["date"])
            evidence.validate(c, digest)
        except (ValueError, TypeError, KeyError, AttributeError, OSError, ArithmeticError) as exc:
            ERR.append(f"evidence check failed: {exc}")
    def cap(x, n, what):
        if words(x) > n: ERR.append(f"{what} is {words(x)} words, the limit is {n}: {short(x, 70)}")
    def few(key, n):
        if len(c.get(key, [])) > n: ERR.append(f"{key} has {len(c[key])} entries, the limit is {n}: keep the most important, the rest goes in the report")
    cap(c["verdict"]["text"], 7, "verdict"); cap(c["why"], 22, "why")
    for key, n in (("tiles", 4), ("moves", 5), ("charts", 3), ("near", 4), ("know", 3), ("next", 4)): few(key, n)
    for t in c.get("tiles", []):
        if len(str(t["value"])) > 12: ERR.append(f"tile value too long: {t['value']}")
        cap(t.get("note", ""), 4, f"tile note ({t['label']})")
    if c.get("lesson"): cap(c["lesson"].get("test", ""), 18, "lesson test")
    for m in c.get("moves", []): cap(m.get("line", ""), 12, f"move {m['symbol']}")
    for x in c.get("charts", []): cap(x["title"], 9, "chart title")
    for n in c.get("near", []): cap(n.get("note", ""), 7, f"near {n['symbol']}")
    for k in c.get("know", []): cap(k["title"], 9, "know title"); cap(k["line"], 18, "know line")
    for n in c.get("next", []): cap(n["text"], 8, "next")
    if not c.get("charts"): ERR.append("an email needs at least one chart")
    if not c.get("report"): ERR.append("report is empty: the full analysis belongs there")
    total = sum(words(x) for x in [c["verdict"]["text"], c["why"]] + [m["line"] for m in c.get("moves", [])] + [x["title"] for x in c.get("charts", [])] + [n.get("note", "") for n in c.get("near", [])] + [k["title"] + " " + k["line"] for k in c.get("know", [])] + [n["text"] for n in c.get("next", [])])
    total += words((c.get("lesson") or {}).get("test", ""))
    if total > BUDGET[c["task"]]: ERR.append(f"the email is {total} words, the limit is {BUDGET[c['task']]}")
    if len(c["steps"]) != STEPS[c["task"]]: ERR.append(f"steps has {len(c['steps'])} entries; task {c['task']} has {STEPS[c['task']]}: report every one")
    if not os.path.exists("history.json"): ERR.append("the look back was not done: run history.py digest first (step 1)")
    for s in c["steps"]:
        if s.get("status") not in STATUS: ERR.append(f"step {s.get('name')}: status must be {', '.join(STATUS)}")
        elif s["status"] != "ok" and not s.get("note"): ERR.append(f"step {s['name']} is {s['status']}: say why in note")
    rough = [s for s in c["steps"] if s.get("status") in ("partial", "failed")]
    if len(rough) > len(probs): ERR.append(f"{len(rough)} steps are partial or failed but only {len(probs)} problems are logged: add the missing ones with runlog.py")
    for p in probs:
        if not p["auto"] and not (p.get("effect") and p.get("fix")): ERR.append(f"problem {p['key']} needs --effect and --fix")
    links = [k.get("url") for k in c.get("know", [])] + [u for b in c.get("report", []) for _, u in b.get("links", [])] + [u for _, u in c.get("sources", [])]
    for u in links:
        if u and not re.match(r"https?://", str(u)): ERR.append(f"link must start with https://: {short(u, 60)}")
    gaps = len(re.findall(r"\bn/a\b", json.dumps([c.get(k) for k in ("tiles", "near", "moves", "know", "report")])))
    if gaps and not probs: ERR.append(f"the content says n/a {gaps} times but no problem is logged: log what was missing")
    if c["task"] == "B" and not {"LEDGER", "CANDLES"} <= set(c.get("machine", {})): ERR.append("machine needs LEDGER and CANDLES")
    if c["task"] == "C" and "IDEAS LEDGER" not in c.get("machine", {}): ERR.append("machine needs IDEAS LEDGER")
    if c["task"] == "D" and "RECORD" not in c.get("machine", {}): ERR.append("machine needs RECORD")


def pdf(src, dst):
    chrome = next((p for p in (shutil.which(x) for x in ("google-chrome", "google-chrome-beta", "chromium", "chromium-browser", "chrome")) if p), None)
    if chrome:
        try:
            subprocess.run([chrome, "--headless", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={os.path.abspath(dst)}", "file://" + os.path.abspath(src)], capture_output=True, timeout=90)
        except subprocess.TimeoutExpired:
            pass
    return os.path.exists(dst) and os.path.getsize(dst) > 2000


def build(path):
    ERR.clear()
    try:
        c = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError as e:
        sys.exit(f"NOT BUILT. {path} is not valid JSON: {e}")
    os.makedirs("out", exist_ok=True)
    probs = problem_rows(); check(c, probs)
    if ERR:
        sys.exit("NOT BUILT. Fix these:\n- " + "\n- ".join(ERR))
    img = Images(True)
    name = f"{c['date']} {NAMES[c['task']]} full report"
    Path("out/report.html").write_text(report_html(c, probs), encoding="utf-8")
    rep = f"out/{name}.pdf"
    Path(rep).unlink(missing_ok=True)
    if not ERR and not pdf("out/report.html", rep):
        runlog.problem("The PDF could not be made (no Chrome here), so the report is attached as an HTML file", key="report-pdf-failed")
        probs = problem_rows(); rep = f"out/{name}.html"; Path(rep).write_text(report_html(c, probs), encoding="utf-8")
    h = email_html(c, img, probs)
    if re.search(r"background\s*:", h): ERR.append("background: is stripped when the mail is sent; use background-color")
    if len(h.encode()) > 90_000: ERR.append(f"the email HTML is {len(h.encode()) // 1000} KB; Gmail cuts off mail near 100 KB")
    if ERR:
        sys.exit("NOT BUILT. Fix these:\n- " + "\n- ".join(dict.fromkeys(ERR)))
    Path("out/email.html").write_text(h, encoding="utf-8")
    Path("out/email.txt").write_text(email_text(c, probs), encoding="utf-8")
    ref = lambda p: f"sha256:{delivery.checksum(p)}:{os.path.abspath(p)}"
    att = [{"filename": os.path.basename(f), "mimeType": "image/png", "inline": True, "content": ref(f)} for f in img.files]
    att.append({"filename": os.path.basename(rep), "mimeType": "application/pdf" if rep.endswith("pdf") else "text/html", "content": ref(rep)})
    message = {"to": [config.get("email")], "subject": c["subject"], "htmlBody": ref("out/email.html"),
               "body": ref("out/email.txt"), "attachments": att}
    Path("out/send.json").write_text(json.dumps(message, indent=1, ensure_ascii=False), encoding="utf-8")
    view = h
    for n, f in enumerate(img.files):
        view = view.replace(f"cid:att{n}", "data:image/png;base64," + base64.b64encode(Path(f).read_bytes()).decode("ascii"))
    Path("out/preview.html").write_text('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><body style="margin:0;background:' + PAGE + '">' + view, encoding="utf-8")
    run = delivery.generate(c, ["out/send.json", "out/email.txt", "out/email.html", "out/preview.html", rep, *img.files])
    Path("out/run-id.txt").write_text(run, encoding="utf-8")
    print(f"Run {run} generated. Follow guides/delivery.md before sending or exporting.")
    print(f"BUILT. Email {len(h) // 1000} KB, {len(img.files)} charts, report {os.path.getsize(rep) // 1000} KB, {len(probs)} problems logged")
    print(Path("out/send.json").read_text(encoding="utf-8"))
    return run


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "build":
        build(a[1])
    elif (len(a) == 2 and a[0] in ("approve", "send-ready", "status")) or (
            len(a) == 3 and a[0] in ("failed", "delivered", "retry", "export")):
        try:
            print(json.dumps(delivery.transition(a[1], a[0], *a[2:]), ensure_ascii=False))
        except (OSError, ValueError) as exc:
            sys.exit(str(exc))
    elif a[:1] == ["example"]:
        print((Path(__file__).resolve().parents[1] / "guides/examples/B.json").read_text(encoding="utf-8"))
    else:
        sys.exit(__doc__)
