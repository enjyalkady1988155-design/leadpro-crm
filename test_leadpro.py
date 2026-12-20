import csv, json, tempfile, unittest
from datetime import date
from pathlib import Path
import leadpro as lp

TODAY = date(2026, 12, 20)

def lead(**kw):
    base = dict(id=1, name="T", phone="971500000001", email="t@example.com",
                source="", service_interest="Botox", stage="new",
                created_date="2026-12-19", last_contact_date="",
                next_followup_date="", opt_out=False, notes="")
    base.update(kw); return base

class TestLeadPro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = lp.Store(Path(self.tmp.name) / "db.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_norm_phone_formats_match(self):
        self.assertEqual(lp.norm_phone("+971 50 000 0001"), lp.norm_phone("00971500000001"))

    def test_dedupe_by_phone_merges(self):
        out, merged = lp.dedupe([lead(id=1), lead(id=2, name="Dup", stage="qualified")])
        self.assertEqual((len(out), merged), (1, 1))
        self.assertEqual(out[0]["stage"], "qualified")  # furthest stage wins

    def test_dedupe_optout_always_wins(self):
        out, _ = lp.dedupe([lead(id=1, stage="qualified"),
                            lead(id=2, opt_out=True, stage="opt_out")])
        self.assertTrue(lp.is_suppressed(out[0]))
        self.assertEqual(lp.score(out[0], TODAY), 0)

    def test_dedupe_by_email_when_no_phone(self):
        out, merged = lp.dedupe([lead(id=1, phone=""), lead(id=2, phone="")])
        self.assertEqual((len(out), merged), (1, 1))

    def test_no_contact_info_never_merged(self):
        out, merged = lp.dedupe([lead(id=1, phone="", email=""),
                                 lead(id=2, phone="", email="")])
        self.assertEqual((len(out), merged), (2, 0))

    def test_score_stage_order_and_bounds(self):
        self.assertLess(lp.score(lead(stage="new"), TODAY),
                        lp.score(lead(stage="qualified"), TODAY))
        self.assertTrue(0 <= lp.score(lead(stage="won"), TODAY) <= 100)
        self.assertEqual(lp.score(lead(stage="lost"), TODAY), 0)

    def test_due_followups_excludes_suppressed_and_future(self):
        leads = [lead(id=1, next_followup_date="2026-12-20"),
                 lead(id=2, phone="2", next_followup_date="2026-12-25"),
                 lead(id=3, phone="3", opt_out=True, stage="opt_out",
                      next_followup_date="2026-12-18"),
                 lead(id=4, phone="4", stage="won", next_followup_date="2026-12-18")]
        self.assertEqual([l["id"] for l in lp.due_followups(leads, TODAY)], [1])

    def test_stale_detection(self):
        leads = [lead(id=1, last_contact_date="2026-12-01"),
                 lead(id=2, phone="2", last_contact_date="2026-12-19")]
        self.assertEqual([l["id"] for l in lp.stale_leads(leads, TODAY)], [1])

    def test_invalid_stage_move_refused(self):
        self.store.leads = [lead(stage="won")]; self.store.save()
        with self.assertRaises(ValueError):
            lp.set_stage(self.store, 1, "contacted", today=TODAY)

    def test_suppressed_lead_cannot_be_reactivated(self):
        self.store.leads = [lead(opt_out=True, stage="opt_out")]; self.store.save()
        with self.assertRaises(ValueError):
            lp.set_stage(self.store, 1, "contacted", today=TODAY)

    def test_stage_change_sets_followup_and_audit(self):
        self.store.leads = [lead()]; self.store.save()
        out = lp.set_stage(self.store, 1, "contacted", followup_days=2, today=TODAY)
        self.assertEqual(out["next_followup_date"], "2026-12-22")
        audit = Path(self.tmp.name, "db.audit.jsonl").read_text(encoding="utf-8")
        self.assertIn("stage_change", audit)

    def test_optout_clears_followup(self):
        self.store.leads = [lead(next_followup_date="2026-12-20")]; self.store.save()
        out = lp.set_stage(self.store, 1, "opt_out", today=TODAY)
        self.assertTrue(out["opt_out"]); self.assertEqual(out["next_followup_date"], "")

    def test_import_csv_dedupes_and_audits(self):
        p = Path(self.tmp.name) / "in.csv"
        p.write_text("name,phone,email,stage,opt_out\n"
                     "A,+971500000001,a@example.com,new,\n"
                     "A2,00971500000001,a@example.com,contacted,\n"
                     "B,+971500000002,b@example.com,contacted,yes\n", encoding="utf-8")
        added, merged = lp.import_csv(self.store, p, today=TODAY)
        self.assertEqual((added, merged, len(self.store.leads)), (3, 1, 2))
        b = next(l for l in self.store.leads if l["name"] == "B")
        self.assertTrue(lp.is_suppressed(b))
        self.assertIn("import", Path(self.tmp.name, "db.audit.jsonl").read_text(encoding="utf-8"))

    def test_brief_counts_and_no_suppressed_in_due(self):
        leads = [lead(id=1, name="Due", next_followup_date="2026-12-19"),
                 lead(id=2, name="Gone", phone="9", opt_out=True, stage="opt_out",
                      next_followup_date="2026-12-19")]
        text = lp.daily_brief(leads, TODAY)
        self.assertIn("Follow-ups due today or overdue (1)", text)
        self.assertIn("Suppressed/opt-out (never contact): 1", text)
        due_section = text.split("Stale leads")[0]
        self.assertNotIn("Gone", due_section)

    def test_export_csv_has_score_and_suppressed(self):
        self.store.leads = [lead()]; self.store.save()
        p = Path(self.tmp.name) / "out.csv"
        lp.export_csv(self.store, p)
        rows = list(csv.DictReader(p.open(encoding="utf-8")))
        self.assertEqual(len(rows), 1)
        self.assertIn("score", rows[0]); self.assertEqual(rows[0]["suppressed"], "False")

    def test_no_sending_code(self):
        src = Path(lp.__file__).read_text(encoding="utf-8").lower()
        for banned in ("smtplib", "requests.", "urllib", "socket", "sendmail"):
            self.assertNotIn(banned, src)

if __name__ == "__main__":
    unittest.main(verbosity=2)
