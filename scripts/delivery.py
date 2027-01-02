"""Local delivery journal. Only a provider receipt or a successful export commits a report."""
import contextlib, datetime as dt, hashlib, json, sqlite3, uuid
from pathlib import Path

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
    id TEXT PRIMARY KEY, day TEXT NOT NULL, task TEXT NOT NULL,
    subject TEXT NOT NULL, body TEXT NOT NULL, content TEXT NOT NULL,
    channel TEXT NOT NULL, recipient TEXT NOT NULL, manifest TEXT NOT NULL,
    report TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(
    seq INTEGER PRIMARY KEY, run TEXT NOT NULL REFERENCES runs(id),
    at TEXT DEFAULT CURRENT_TIMESTAMP, state TEXT NOT NULL, detail TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS by_run ON events(run,seq);
CREATE UNIQUE INDEX IF NOT EXISTS receipt ON events(detail) WHERE state='delivered';
CREATE UNIQUE INDEX IF NOT EXISTS sent_once ON events(run) WHERE state='delivered';
CREATE VIEW IF NOT EXISTS latest AS
    SELECT runs.*, seq, state, detail FROM runs JOIN events ON events.run=runs.id
    WHERE seq=(SELECT max(seq) FROM events WHERE run=runs.id);
"""


@contextlib.contextmanager
def journal(write=True):
    path = Path(config.home("history", "journal.sqlite3"))
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with contextlib.closing(sqlite3.connect(path, timeout=20)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        if write: db.execute("BEGIN IMMEDIATE")
        yield db


def event(db, run, state, detail=""):
    db.execute("INSERT INTO events(run,state,detail) VALUES(?,?,?)", (run, state, detail))


def checksum(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def generate(content, files):
    """Save the typed observations, thesis, trade records and rendered report together."""
    run = uuid.uuid4().hex
    day = dt.date.fromisoformat(content["date"]).isoformat()
    manifest = {str(Path(f).resolve()): checksum(f) for f in files}
    body = Path("out/email.txt").read_text(encoding="utf-8")
    report = Path("out/report.html").read_text(encoding="utf-8")
    with journal() as db:
        db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (run, day, content["task"], content["subject"], body,
                    json.dumps(content, allow_nan=False), config.get("delivery"), config.get("email"),
                    json.dumps(manifest), report))
        event(db, run, "generated")
    return run


def verify(row):
    if (row["channel"], row["recipient"]) != (config.get("delivery"), config.get("email")):
        raise ValueError("Delivery settings changed since the build")
    for name, digest in json.loads(row["manifest"]).items():
        if checksum(name) != digest:
            raise ValueError(f"Changed after build: {name}")


def confirm(db, run, receipt):
    existing = db.execute("SELECT run FROM events WHERE state='delivered' AND detail=?", (receipt,)).fetchone()
    if existing and existing[0] != run:
        raise ValueError("Receipt already associated with a different run")
    event(db, run, "delivered", receipt)


def transition(run, command, detail=""):
    """Send is an external operation. Authorize a single attempt before calling the provider."""
    with journal(command != "status") as db:
        row = db.execute("SELECT * FROM latest WHERE id=?", (run,)).fetchone()
        if not row: raise ValueError("Unknown run ID")
        state, channel = row["state"], row["channel"]
        if command == "status":
            return {key: row[key] for key in ("id", "day", "task", "subject", "channel", "recipient", "state", "detail")}
        if command in ("delivered", "failed", "export") and not detail.strip():
            raise ValueError("A receipt, reason or export path is required")
        if json.loads(row["content"]).get("fixture"):
            raise ValueError("Synthetic examples cannot be delivered")
        if command == "approve" and state == "generated":
            verify(row)
            # Two workers can build the same content, but only one may dispatch it.
            duplicate = db.execute("""SELECT id FROM latest WHERE day=:day AND task=:task
                AND subject=:subject AND body=:body AND channel=:channel AND recipient=:recipient
                AND id!=:id AND state!='generated'""", dict(row)).fetchone()
            if duplicate:
                raise ValueError(f"Already approved or sent as {duplicate[0]}")
            event(db, run, "approved")
        elif command == "send-ready" and channel == "gmail" and state == "approved":
            verify(row)
            event(db, run, "sending")
        elif command == "delivered" and channel == "gmail":
            receipt = "gmail:" + detail.strip()
            if state == "delivered" and row["detail"] == receipt:
                return state
            if state not in ("sending", "failed"):
                raise ValueError("No matching send attempt")
            confirm(db, run, receipt)
        elif command == "failed" and state == "sending":
            event(db, run, "failed", detail)
        elif command == "retry" and state == "failed" and detail == "--verified-unsent":
            verify(row)
            event(db, run, "approved", detail)
        elif command == "export" and state == "approved" and channel == "file":
            verify(row)
            dest = Path(detail).resolve()
            files = json.loads(row["manifest"])
            targets = {Path(f): digest for f, digest in files.items() if
                       Path(f).name == "preview.html" or (Path(f).suffix in (".pdf", ".html")
                       and Path(f).stem.endswith("full report"))}
            if len(targets) != 2 or "preview.html" not in {f.name for f in targets}:
                raise ValueError("Missing preview or report")
            dest.mkdir(mode=0o700)
            for path, digest in targets.items():
                target = dest / path.name
                target.write_bytes(path.read_bytes())
                if checksum(target) != digest:
                    raise ValueError("Export failed verification")
            confirm(db, run, "file:" + str(dest))
        else:
            raise ValueError(f"Cannot {command} a {channel} run in state {state}")
        return db.execute("SELECT state FROM latest WHERE id=?", (run,)).fetchone()[0]


def import_sent(day, task, subject, body, provider_id=""):
    """Only for confirmed sent items, never an unverified legacy build folder."""
    identity = json.dumps([day, task, subject, body.strip()])
    run = "import-" + hashlib.sha256(identity.encode()).hexdigest()
    receipt = "gmail:" + provider_id if provider_id else run
    with journal() as db:
        fields = (day, task, subject, body.strip())
        match = "day=? AND task=? AND subject=? AND trim(body, char(13)||char(10)||' ')=?"
        if db.execute(f"SELECT 1 FROM latest WHERE state='delivered' AND (detail=? OR ({match}))",
                      (receipt, *fields)).fetchone():
            return False
        attempt = db.execute(f"""SELECT id FROM latest WHERE {match} AND channel='gmail'
            AND state IN ('sending','failed') ORDER BY seq DESC LIMIT 1""", fields).fetchone()
        if attempt:
            run = attempt[0]
        else:
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (run, day, task, subject, body, "{}", "import", "", "{}", ""))
        confirm(db, run, receipt)
        return True


def delivered(since):
    with journal(write=False) as db:
        return db.execute("""SELECT id, day, task, subject, body, content FROM latest
            WHERE state='delivered' AND day>=? ORDER BY day, seq""",
            (since.isoformat(),)).fetchall()


def snapshot(path):
    """Create a consistent SQLite backup, with a separate checksum for transfer."""
    path = Path(path)
    path.touch(mode=0o600, exist_ok=False)
    with journal(write=False) as db, contextlib.closing(sqlite3.connect(path)) as backup:
        db.backup(backup)
    return checksum(path)


def restore(path, digest):
    """Recover into a fresh profile only. Never roll back newer receipts in place."""
    if checksum(path) != digest:
        raise ValueError("Snapshot checksum mismatch")
    with contextlib.closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as source:
        if source.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or source.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Invalid history snapshot")
        with journal() as db:
            if db.execute("SELECT 1 FROM runs LIMIT 1").fetchone():
                raise ValueError("Restore requires an empty journal")
            for table in ("runs", "events"):
                cols = [r[1] for r in db.execute(f"PRAGMA table_info({table})")]
                rows = source.execute(f"SELECT {','.join(cols)} FROM {table}")
                db.executemany(f"INSERT INTO {table} VALUES({','.join('?' for _ in cols)})", rows)
