![LeadPro CRM](banner.svg)

# LeadPro CRM — Pilot Kit

Lightweight offline lead pipeline: stages, due follow-ups, stale-lead detection and a daily brief.

## The problem
Small service businesses lose enquiries because follow-ups live in chats and spreadsheets with no due-date discipline.

## What was built
A zero-cost offline Python engine: CSV import, deduplication, lead scoring, pipeline stages, opt-out suppression (opted-out leads never appear in follow-ups), stale detection, audit log and a generated daily brief. No sending capability by design. Ships with synthetic demo data only.

## Tech
Python (stdlib only), CSV/JSON/Markdown outputs

## Tests / verification
Automated tests: 16/16 passing. Synthetic demo: 11 rows -> 10 leads after dedupe, 3 due follow-ups, 2 stale, 1 opt-out excluded.

## Status (honest)
Working pilot kit, ready for a first client. Pre-revenue.

## Privacy note
This repository contains no client data, no prospect lists, no credentials and no personal contact details. Demo/sample data is synthetic.

---
Part of the portfolio of **Enjy Alkady** — AI operations & automation for small businesses (Egypt / GCC). More projects: https://github.com/enjyalkady1988155-design
