"""Offline tests of delivery history. Never access real settings or a provider."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import datetime as dt
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import config, delivery, history


class Delivery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(temp.name)
        self.profile = Path(temp.name) / "profile"
        self.settings = dict(config.DEFAULTS, delivery="gmail", email="reader@example.com")
        for mock in (patch.object(config, "home", side_effect=lambda *p: str(self.profile.joinpath(*p))),
                     patch.object(config, "get", side_effect=self.settings.__getitem__)):
            mock.start()
            self.addCleanup(mock.stop)
        Path("out").mkdir()
        self.files = ["out/email.txt", "out/report.html", "out/preview.html", "out/Daily full report.pdf"]
        for file in self.files:
            Path(file).write_text("test", encoding="utf-8")
        self.content = {"date": str(dt.date.today()), "task": "B", "subject": "本日の注目株", "lesson": {"id": "volume"}}

    def generate(self):
        return delivery.generate(self.content, self.files)

    def test_stale_and_edited_digest(self):
        day = self.content["date"]
        data = dict(as_of=day, days=60, run_ids=[], records=[], LEDGER=[])
        data["IDEAS LEDGER"] = []
        history.check_digest(data, day)
        with self.assertRaises(ValueError):
            history.check_digest(dict(data, LEDGER=[["fake"]]), day)
        delivery.import_sent(day, "B", "Evening scan", "corrected", "changed")
        with self.assertRaises(ValueError):
            history.check_digest(data, day)

    def test_failure_retry_and_receipt(self):
        run = self.generate()
        self.assertEqual(history.emails(), [])
        with self.assertRaises(ValueError):
            delivery.transition(run, "delivered", "id1")
        delivery.transition(run, "approve")
        delivery.transition(run, "send-ready")
        delivery.transition(run, "failed", "timeout")
        self.assertEqual(history.emails(), [])
        with self.assertRaises(ValueError):
            delivery.transition(run, "retry")
        with self.assertRaises(ValueError):
            delivery.transition(self.generate(), "approve")
        delivery.transition(run, "retry", "--verified-unsent")
        delivery.transition(run, "send-ready")
        for _ in range(2):
            self.assertEqual(delivery.transition(run, "delivered", "id1"), "delivered")
        with self.assertRaises(ValueError):
            delivery.transition(run, "send-ready")
        self.assertEqual([r["content"] for r in history.emails()], [self.content])

    def test_double_dispatch_and_corrected_report(self):
        def approve(run):
            try:
                delivery.transition(run, "approve")
                return run
            except ValueError:
                return None
        with ThreadPoolExecutor(2) as pool:
            winners = list(filter(None, pool.map(approve, [self.generate(), self.generate()])))
        self.assertEqual(len(winners), 1)
        delivery.transition(winners[0], "send-ready")
        delivery.transition(winners[0], "delivered", "id1")
        Path("out/email.txt").write_text("correction", encoding="utf-8")
        run = self.generate()
        delivery.transition(run, "approve")
        delivery.transition(run, "send-ready")
        with self.assertRaises(ValueError):
            delivery.transition(run, "delivered", "id1")
        delivery.transition(run, "delivered", "id2")
        self.assertEqual(len(history.emails()), 2)

    def test_delayed_import_and_outage(self):
        day = str(dt.date.today() - dt.timedelta(days=31))
        Path("sent.txt").write_text(f"SUBJECT: Localized\nDATE: {day}\nTASK: B\n\nbody", encoding="utf-8")
        Path("import.json").write_text(json.dumps([
            {"subject": "Evening scan", "body": "missing date"},
            {"date": day + "T19:00:00Z", "subject": "Evening scan", "body": "next day"}]), encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(history.add(["sent.txt", "import.json", "sent.txt"]), 2)
        self.assertEqual([x["date"] for x in history.emails()], [day, str(dt.date.today() - dt.timedelta(days=30))])

    def test_reconcile_sent_import(self):
        run = self.generate()
        delivery.transition(run, "approve")
        delivery.transition(run, "send-ready")
        delivery.import_sent(self.content["date"], "B", self.content["subject"], "test", "id1")
        self.assertEqual(delivery.transition(run, "status")["state"], "delivered")
        self.assertEqual(history.emails()[0]["content"], self.content)

    def test_export_and_snapshot(self):
        self.settings["delivery"] = "file"
        run = self.generate()
        delivery.transition(run, "approve")
        with self.assertRaises(OSError):
            delivery.transition(run, "export", "out")
        self.assertEqual(history.emails(), [])
        delivery.transition(run, "export", "private")
        self.assertEqual(len(list(Path("private").iterdir())), 2)
        digest = delivery.snapshot("backup.db")
        with self.assertRaises(ValueError):
            delivery.restore("backup.db", digest)
        self.profile = Path.cwd() / "restored"
        with self.assertRaises(ValueError):
            delivery.restore("backup.db", "wrong")
        delivery.restore("backup.db", digest)
        self.assertEqual(history.emails()[0]["content"], self.content)

    def test_modified_files_recipient_and_fixture(self):
        with self.assertRaises(ValueError):
            delivery.transition(delivery.generate(dict(self.content, fixture=True), self.files), "approve")
        run = self.generate()
        self.settings["email"] = "other@example.com"
        with self.assertRaises(ValueError):
            delivery.transition(run, "approve")
        self.settings["email"] = "reader@example.com"
        Path("out/preview.html").write_text("changed", encoding="utf-8")
        with self.assertRaises(ValueError):
            delivery.transition(run, "approve")

    def test_example_build_has_no_effect_on_ledger(self):
        import mail
        Path("market.json").write_text('{"indices":[],"sectors":[],"regime":{}}', encoding="utf-8")
        Path("history.json").write_text("{}", encoding="utf-8")
        for file in ("trend.png", "stock_EXAMPLECO.png"):
            Path(file).write_bytes(b"fixture")
        with patch.object(mail, "pdf", return_value=False), redirect_stdout(io.StringIO()):
            run = mail.build(ROOT / "guides/examples/B.json")
        self.assertEqual(delivery.transition(run, "status")["state"], "generated")
        self.assertEqual(history.emails(), [])
        self.assertIn("data:image/png", Path("out/preview.html").read_text(encoding="utf-8"))

    def test_followup_revisions_are_instrument_specific(self):
        first = {"id": "breadth", "instrument": "A", "follow_up": "2027-01-10"}
        other = dict(first, instrument="B")
        revision = dict(first, follow_up="2027-02-10")
        records = [{"lesson": item} for item in (first, other, revision)]
        self.assertEqual(history.due_lessons(records, dt.date(2027, 1, 11)), [other])
