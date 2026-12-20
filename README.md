![LeadPro CRM](banner.svg)

# LeadPro CRM — Pilot Kit

**A lightweight, offline lead pipeline for small service businesses: CSV import with deduplication, pipeline stages, due follow-ups, stale-lead detection, opt-out suppression, and a generated Daily Brief — Python standard library only, and it never sends a message.**

![LeadPro demo preview](docs/screenshot.svg)

*Demo preview from a real run on the bundled synthetic demo data (`demo_leads.csv`, brief dated 2026-12-20). All names are DEMO examples.*

## What it does

- Imports leads from CSV, normalising phone formats (`+971 50 000 0001` and `00971500000001` are recognised as the same person) and merging duplicates by phone, else email.
- Tracks each lead through pipeline stages — `new → contacted → qualified → booked → won`, plus `lost` and `opt_out` — with only valid forward moves allowed.
- Scores every lead 0–100 (stage, contactability, service interest, recency) so follow-up lists are ordered by value, not by spreadsheet row.
- Generates a Daily Brief: pipeline counts, follow-ups due today or overdue, and stale leads with no contact in 7+ days.
- Enforces opt-out suppression everywhere: an opted-out lead can never appear in a follow-up list, can never be reactivated, and suppression always wins when duplicates merge.
- Keeps an append-only audit log of imports, stage changes, and briefs, and exports back to CSV with score and suppression flags.

## The problem

Small service businesses — clinics, salons, local services — lose enquiries because follow-ups live in chats and spreadsheets with no due-date discipline: the same person appears twice under two phone formats, a hot lead goes stale for two weeks, and someone who asked to stop being contacted gets messaged again. A full CRM subscription is overkill and another monthly cost; what the owner actually needs each morning is one honest page: who is due, who is stale, who must never be contacted.

## How it works

1. **Import & clean** (`leadpro.py: import_csv`, `clean_row`) — CSV rows are normalised (phone digits, lowercase email, validated stage, opt-out parsing including Arabic "نعم") and stored as local JSON.
2. **Dedupe** (`dedupe`) — duplicates merge by normalised phone, else email; the furthest stage wins, the earliest record is kept, notes are combined, and opt-out always wins so suppression survives a merge. Leads with no contact info are never merged into each other.
3. **Pipeline discipline** (`set_stage`, `TRANSITIONS`) — stage moves are validated (e.g. `won → contacted` is refused), suppressed leads cannot be reactivated, and a stage change can set the next follow-up date in the same step. Every change is audit-logged.
4. **Scoring** (`score`) — stage weight (new 10 → booked 80 → won 100) plus contactability and recency adjustments; suppressed and lost leads always score 0 so they never top a list.
5. **Daily Brief** (`daily_brief`) — pipeline counts, due/overdue follow-ups ordered by score, stale leads (7+ days silent), and the suppressed count, as Markdown. Sending is manual by design: there is deliberately no email/WhatsApp/SMS code in the file, and a test enforces that.

## Quick start

No dependencies — Python 3 standard library only.

```bash
# import the synthetic demo data (11 rows, 1 duplicate)
python3 leadpro.py --db /tmp/leadpro_demo.json import demo_leads.csv
# imported rows=11 duplicates_merged=1 total=10

# generate the Daily Brief (pinned date so the demo is reproducible)
python3 leadpro.py --db /tmp/leadpro_demo.json brief --today 2026-12-20

# other commands
python3 leadpro.py --db /tmp/leadpro_demo.json list
python3 leadpro.py --db /tmp/leadpro_demo.json stage 1 booked --followup-days 2
python3 leadpro.py --db /tmp/leadpro_demo.json optout 3
python3 leadpro.py --db /tmp/leadpro_demo.json export leads_out.csv

# tests
python3 -m unittest test_leadpro -v
```

## Example output

Real output of the demo brief above (also saved in `output/demo_daily_brief.md`):

```markdown
# LeadPro Daily Brief — 2026-12-20

Total leads: 10 | Suppressed/opt-out (never contact): 1

## Pipeline
- new: 2
- contacted: 2
- qualified: 2
- booked: 1
- won: 1
- lost: 1
- opt_out: 1

## Follow-ups due today or overdue (3)
- [score 70] DEMO Sara Example — qualified — due 2026-12-20 — Botox consult
- [score 65] DEMO Mariam Example — qualified — due 2026-12-18 — PRP
- [score 40] DEMO Omar Example — contacted — due 2026-12-19 — Filler

## Stale leads, no contact in 7+ days (2)
- [score 65] DEMO Mariam Example — qualified — last contact 2026-12-06
- [score 40] DEMO Omar Example — contacted — last contact 2026-12-08

_Sending is manual only: LeadPro never messages anyone.
Opted-out leads are excluded above._
```

The demo CSV deliberately includes a duplicate row (merged), an opted-out lead with an overdue follow-up date (excluded), and stale leads — so the brief proves the safety behaviour, not just the happy path.

## Features

- CSV import with phone/email normalisation and safe deduplication.
- Validated pipeline stages with an audit log (`.audit.jsonl`) for every import, stage change, and brief.
- Explainable 0–100 lead scoring; suppressed/lost always 0.
- Due/overdue follow-up list and 7-day stale detection, ordered by score.
- Opt-out suppression that survives merges and blocks reactivation.
- CSV export with score + suppressed columns.
- Zero cost, fully offline, local JSON store, **no sending capability by design** (enforced by a test that scans the source for sending libraries).

## Tech stack

Python 3 (standard library only: `csv`, `json`, `re`, `argparse`, `datetime`), CSV/JSON/Markdown in and out. No database server, no API keys, no network.

## Tests

Verified by actually running them:

```bash
python3 -m unittest test_leadpro -v   # Ran 16 tests ... OK
python3 leadpro.py --db /tmp/leadpro_demo.json import demo_leads.csv
# imported rows=11 duplicates_merged=1 total=10
```

**16/16 tests passing** — phone-format matching, dedupe by phone/email, opt-out winning merges, no-contact leads never merging, score ordering and bounds, due/stale detection excluding suppressed and future leads, invalid stage moves refused, suppressed reactivation refused, follow-up dating + audit log, opt-out clearing follow-ups, import dedupe + audit, brief counts, CSV export shape, and the no-sending-code guarantee.

## Original vs ready-made

The engine — dedupe rules, stage machine, scoring, suppression semantics, Daily Brief — is original work in pure Python stdlib; nothing is vendored or forked. Ready-made alternatives are full CRMs: open-source ones such as **atomic-crm** or Twenty, and SaaS such as HubSpot's free tier. Those are the right choice for a sales team that needs multi-user accounts, email integration, and a web UI — and they cost hosting/setup time, data residency decisions, and ongoing administration. LeadPro is deliberately the lightweight pilot stage before that: one file, offline, zero cost, proves the follow-up discipline on a client's real list in days, and its CSV export is the migration path into a full CRM if the pilot earns it. It also refuses to send messages, which full CRMs treat as a feature and this pilot treats as a safety boundary.

## Where it sits in the portfolio

LeadPro is the **pipeline-management stage of the leads line**: GCC prospect qualification → ReachPilot list cleaning → **LeadPro pipeline** → JARVIS/ZA clinic follow-up. ReachPilot cleans a raw list; LeadPro is where cleaned, consented leads live day to day (stages, due dates, suppression); JARVIS/ZA handle the clinic conversation itself. It is sold as an upsell inside an existing client relationship, not as a standalone cold offer — the stages complement each other rather than duplicating a CRM.

## Status (honest)

Working pilot kit, tests green, demo reproducible from the bundled synthetic data. Pre-revenue: ready for a first client, none claimed. It is a single-user offline tool by design — no multi-user sync, no web UI, no message sending; those are deliberate pilot boundaries, not missing features.

## Privacy note

This repository contains no client data, no prospect lists, no credentials and no personal contact details. Demo/sample data is synthetic (`DEMO … Example`, `example.com` addresses). Real lead data stays in the operator's local JSON store; the audit log records actions, and opted-out people are suppressed rather than deleted silently or contacted again.

---
Part of the portfolio of **Enjy Alkady** — AI operations & automation for small businesses (Egypt / GCC). More projects: https://github.com/enjyalkady1988155-design
