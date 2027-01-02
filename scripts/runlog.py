"""Keeps a log of the commands and problems of a run in runlog.jsonl. mail.py prints it at the bottom of the email.

  python3 runlog.py add KIND KEY "what went wrong" --effect "..." --instead "..." --fix "..." [--seen N]
  python3 runlog.py show

KIND  broken   a step or source failed and nothing replaced it
      degraded it worked, but with an older, thinner, partial or second-hand source
      wrong    a mistake or contradiction: in an earlier email, between two sources, or in this prompt or these tools
      unsure   a number or claim in the email that could not be confirmed, or is your own estimate
      friction slow, confusing or wasted effort: an unclear instruction, a retry, a permission nobody answered, a step cut short
KEY   short-name-with-dashes that stays the same every time this problem comes back (e.g. fii-dii-late, peer-pe-missing)
"""
import atexit, datetime as dt, json, os, signal, sys, time

PATH = os.environ.get("RUNLOG", "runlog.jsonl")
KINDS = ("broken", "degraded", "wrong", "unsure", "friction")
START, STATE = time.time(), {"ok": True}


def write(**row):
    row["at"] = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).strftime("%H:%M:%S")
    with open(PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def problem(what, key="", kind="degraded", **more):
    write(type="problem", auto=True, kind=kind, key=key, what=what, **more)


def track(tool, args):
    """Log this command with its duration and outcome when the process ends."""
    if hasattr(signal, "SIGPIPE"):  # not on Windows
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    hook = sys.excepthook

    def crash(t, e, tb):
        STATE["ok"] = False
        problem(f"{tool} {' '.join(args)[:80]} crashed: {t.__name__}: {str(e)[:160]}", key=f"{tool}-{args[0] if args else 'run'}-crash", kind="broken")
        hook(t, e, tb)
    sys.excepthook = crash
    atexit.register(lambda: write(type="command", cmd=f"{tool} {' '.join(args)}"[:160], secs=round(time.time() - START, 1), ok=STATE["ok"]))


def rows():
    if not os.path.exists(PATH):
        return []
    with open(PATH, encoding="utf-8") as fh:
        return [json.loads(x) for x in fh if x.strip()]


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["show"]:
        for r in rows():
            print(json.dumps(r, ensure_ascii=False))
    elif a[:1] == ["add"] and len(a) >= 4 and a[1] in KINDS:
        opt = {a[i][2:]: a[i + 1] for i in range(4, len(a) - 1, 2)}
        bad = set(opt) - {"effect", "instead", "fix", "seen"}
        if bad or len(a) % 2:
            sys.exit(f"Unknown or incomplete option: {', '.join(bad) or a[-1]}")
        write(type="problem", auto=False, kind=a[1], key=a[2], what=a[3], **opt)
        print("logged")
    else:
        sys.exit(__doc__)
