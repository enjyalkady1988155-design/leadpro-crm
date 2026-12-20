#!/usr/bin/env python3
"""LeadPro CRM — Pilot Kit engine. Python stdlib only, offline, NO sending.

Pipeline stages + due follow-ups + stale leads + Daily Brief + audit log.
Dedupe, simple scoring, suppression/opt-out respected. There is deliberately
no email/WhatsApp/SMS code in this file: follow-ups are listed for a human
to do manually from their own account.
"""
import argparse, csv, json, re, sys
from datetime import date, timedelta
from pathlib import Path

STAGES = ["new", "contacted", "qualified", "booked", "won", "lost", "opt_out"]
ACTIVE = {"new", "contacted", "qualified", "booked"}
STAGE_SCORE = {"new": 10, "contacted": 25, "qualified": 50, "booked": 80,
               "won": 100, "lost": 0, "opt_out": 0}
# Allowed forward moves; lost/opt_out reachable from anywhere active.
TRANSITIONS = {
    "new": {"contacted", "qualified", "lost", "opt_out"},
    "contacted": {"qualified", "booked", "lost", "opt_out"},
    "qualified": {"booked", "won", "lost", "opt_out"},
    "booked": {"won", "lost", "opt_out"},
    "won": set(), "lost": {"new"}, "opt_out": set(),
}
FIELDS = ["id", "name", "phone", "email", "source", "service_interest",
          "stage", "created_date", "last_contact_date", "next_followup_date",
          "opt_out", "notes"]
TRUE = {"1", "true", "yes", "y", "نعم"}


def norm_phone(p):
    d = re.sub(r"\D", "", p or "")
    if d.startswith("00"):
        d = d[2:]
    return d


def norm_email(e):
    return (e or "").strip().lower()


def parse_date(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def is_suppressed(lead):
    return bool(lead.get("opt_out")) or lead.get("stage") == "opt_out"


def score(lead, today=None):
    """0-100. Suppressed/lost always 0 so they never top a follow-up list."""
    if is_suppressed(lead) or lead.get("stage") == "lost":
        return 0
    today = today or date.today()
    s = STAGE_SCORE.get(lead.get("stage", "new"), 10)
    if norm_phone(lead.get("phone")):
        s += 5
    if norm_email(lead.get("email")):
        s += 5
    if (lead.get("service_interest") or "").strip():
        s += 5
    last = parse_date(lead.get("last_contact_date")) or parse_date(lead.get("created_date"))
    if last:
        age = (today - last).days
        if age <= 2:
            s += 5
        elif age > 14:
            s -= 10
    return max(0, min(100, s))


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.audit_path = self.path.with_suffix(".audit.jsonl")
        self.leads = []
        if self.path.exists():
            self.leads = json.loads(self.path.read_text(encoding="utf-8")).get("leads", [])

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"leads": self.leads}, ensure_ascii=False, indent=2),
                             encoding="utf-8")

    def audit(self, action, detail):
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"date": date.today().isoformat(), "action": action, "detail": detail}
        with self.audit_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def next_id(self):
        return max([l.get("id", 0) for l in self.leads], default=0) + 1


def clean_row(row, new_id, today):
    stage = (row.get("stage") or "new").strip().lower()
    if stage not in STAGES:
        stage = "new"
    opt = str(row.get("opt_out") or "").strip().lower() in TRUE
    if opt:
        stage = "opt_out"
    return {
        "id": new_id,
        "name": (row.get("name") or "").strip(),
        "phone": norm_phone(row.get("phone")),
        "email": norm_email(row.get("email")),
        "source": (row.get("source") or "").strip(),
        "service_interest": (row.get("service_interest") or "").strip(),
        "stage": stage,
        "created_date": (row.get("created_date") or today.isoformat()).strip(),
        "last_contact_date": (row.get("last_contact_date") or "").strip(),
        "next_followup_date": (row.get("next_followup_date") or "").strip(),
        "opt_out": opt,
        "notes": (row.get("notes") or "").strip(),
    }


def dedupe(leads):
    """Merge duplicates by phone, else email. Opt-out always wins (suppression
    must survive a merge); furthest stage wins; earliest created kept."""
    seen, out, merged = {}, [], 0
    for lead in leads:
        key = ("p", lead["phone"]) if lead["phone"] else \
              ("e", lead["email"]) if lead["email"] else ("id", lead["id"])
        if key not in seen:
            seen[key] = lead
            out.append(lead)
            continue
        merged += 1
        keep = seen[key]
        if is_suppressed(lead) or is_suppressed(keep):
            keep["opt_out"] = True
            keep["stage"] = "opt_out"
        elif STAGES.index(lead["stage"]) > STAGES.index(keep["stage"]):
            keep["stage"] = lead["stage"]
        for f in FIELDS:
            if f not in ("id", "stage", "opt_out") and not keep.get(f) and lead.get(f):
                keep[f] = lead[f]
        if lead.get("notes") and lead["notes"] not in keep.get("notes", ""):
            keep["notes"] = (keep["notes"] + " | " + lead["notes"]).strip(" |")
    return out, merged


def import_csv(store, csv_path, today=None):
    today = today or date.today()
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    added = 0
    for row in rows:
        if not (row.get("name") or row.get("phone") or row.get("email")):
            continue
        store.leads.append(clean_row(row, store.next_id(), today))
        added += 1
    store.leads, merged = dedupe(store.leads)
    store.save()
    store.audit("import", {"file": str(csv_path), "rows": added, "merged_duplicates": merged,
                           "total_leads": len(store.leads)})
    return added, merged


def set_stage(store, lead_id, stage, followup_days=None, today=None):
    today = today or date.today()
    if stage not in STAGES:
        raise ValueError(f"unknown stage: {stage}")
    lead = next((l for l in store.leads if l["id"] == lead_id), None)
    if lead is None:
        raise ValueError(f"no lead id {lead_id}")
    if is_suppressed(lead) and stage != "opt_out":
        raise ValueError("lead is opted out / suppressed; stage change refused")
    if stage != lead["stage"] and stage not in TRANSITIONS[lead["stage"]]:
        raise ValueError(f"invalid move {lead['stage']} -> {stage}")
    old = lead["stage"]
    lead["stage"] = stage
    lead["last_contact_date"] = today.isoformat()
    if stage == "opt_out":
        lead["opt_out"] = True
        lead["next_followup_date"] = ""
    elif followup_days is not None:
        lead["next_followup_date"] = (today + timedelta(days=followup_days)).isoformat()
    store.save()
    store.audit("stage_change", {"id": lead_id, "from": old, "to": stage})
    return lead


def due_followups(leads, today):
    out = []
    for l in leads:
        if is_suppressed(l) or l["stage"] not in ACTIVE:
            continue
        d = parse_date(l.get("next_followup_date"))
        if d and d <= today:
            out.append(l)
    return sorted(out, key=lambda l: (-score(l, today), l["next_followup_date"]))


def stale_leads(leads, today, stale_days=7):
    out = []
    for l in leads:
        if is_suppressed(l) or l["stage"] not in ACTIVE:
            continue
        last = parse_date(l.get("last_contact_date")) or parse_date(l.get("created_date"))
        if last and (today - last).days >= stale_days:
            out.append(l)
    return sorted(out, key=lambda l: -score(l, today))


def daily_brief(leads, today=None, stale_days=7):
    today = today or date.today()
    counts = {s: sum(1 for l in leads if l["stage"] == s) for s in STAGES}
    due, stale = due_followups(leads, today), stale_leads(leads, today, stale_days)
    suppressed = sum(1 for l in leads if is_suppressed(l))
    lines = [f"# LeadPro Daily Brief — {today.isoformat()}", "",
             f"Total leads: {len(leads)} | Suppressed/opt-out (never contact): {suppressed}", "",
             "## Pipeline", ""]
    lines += [f"- {s}: {counts[s]}" for s in STAGES]
    lines += ["", f"## Follow-ups due today or overdue ({len(due)})", ""]
    lines += [f"- [score {score(l, today)}] {l['name'] or '(no name)'} — {l['stage']} — "
              f"due {l['next_followup_date']} — {l['service_interest'] or '—'} — "
              f"{l['phone'] or l['email'] or 'no contact info'}" for l in due] or ["- None 🎉"]
    lines += ["", f"## Stale leads, no contact in {stale_days}+ days ({len(stale)})", ""]
    lines += [f"- [score {score(l, today)}] {l['name'] or '(no name)'} — {l['stage']} — "
              f"last contact {l['last_contact_date'] or l['created_date']}" for l in stale] or ["- None"]
    lines += ["", "_Sending is manual only: LeadPro never messages anyone. "
              "Opted-out leads are excluded above._", ""]
    return "\n".join(lines)


def export_csv(store, out_path):
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS + ["score", "suppressed"])
        w.writeheader()
        for l in store.leads:
            w.writerow({**{k: l.get(k, "") for k in FIELDS},
                        "score": score(l), "suppressed": is_suppressed(l)})


def main(argv=None):
    ap = argparse.ArgumentParser(description="LeadPro CRM Pilot Kit (offline, no sending)")
    ap.add_argument("--db", default="leadpro_db.json")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("import"); p.add_argument("csv")
    p = sub.add_parser("stage"); p.add_argument("id", type=int); p.add_argument("stage")
    p.add_argument("--followup-days", type=int, default=None)
    p = sub.add_parser("optout"); p.add_argument("id", type=int)
    p = sub.add_parser("brief"); p.add_argument("--out", default=None)
    p.add_argument("--today", default=None, help="YYYY-MM-DD override (demo/testing)")
    p = sub.add_parser("export"); p.add_argument("csv")
    sub.add_parser("list")
    a = ap.parse_args(argv)
    store = Store(a.db)
    today = parse_date(a.today) if getattr(a, "today", None) else date.today()
    try:
        if a.cmd == "import":
            added, merged = import_csv(store, a.csv)
            print(f"imported rows={added} duplicates_merged={merged} total={len(store.leads)}")
        elif a.cmd == "stage":
            lead = set_stage(store, a.id, a.stage, a.followup_days)
            print(f"lead {lead['id']} -> {lead['stage']} next_followup={lead['next_followup_date'] or '-'}")
        elif a.cmd == "optout":
            lead = set_stage(store, a.id, "opt_out")
            print(f"lead {lead['id']} suppressed (opt-out)")
        elif a.cmd == "brief":
            text = daily_brief(store.leads, today)
            store.audit("brief", {"date": today.isoformat(), "leads": len(store.leads)})
            if a.out:
                Path(a.out).write_text(text, encoding="utf-8")
                print(f"brief written: {a.out}")
            print(text)
        elif a.cmd == "export":
            export_csv(store, a.csv); print(f"exported {len(store.leads)} leads -> {a.csv}")
        elif a.cmd == "list":
            for l in sorted(store.leads, key=lambda x: -score(x)):
                print(f"{l['id']:>3} [{score(l):>3}] {l['stage']:<10} {l['name'] or '(no name)'}"
                      f"{' SUPPRESSED' if is_suppressed(l) else ''}")
    except (ValueError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
