# Hospital Infection Case Review and Reporting System

A desktop workbench plus CLI for reviewing microbiology-positive cases against
WS/T 857—2025 and WS/T 312—2009 rules, producing traceable draft decisions,
Appendix B exports and an auditable reporting chain.

> Chinese is the primary language of this project. See `README.md` for the
> complete Chinese manual, configuration tables, screenshots and command
> reference. This English summary is provided for repository visitors.

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env          # fill credentials only for real integrations
python -m infection_review.cli doctor
python -m infection_review.cli draft --sample samples/case_001
python -m pytest -q
PYTHONPATH=src python scripts/verify_closed_loop.py
```

## Layout

| Path | Purpose |
|---|---|
| `src/infection_review/` | Evidence, connectors, ledger, rules, pipeline, cards, model gateway and PySide6 desktop UI |
| `rules/` | Versioned YAML rule packs (WS/T 857—2025, WS/T 312—2009 Appendix B, field mapping) |
| `samples/` | De-identified case, 220 generated cases, 520 Synthea-schema encounters, golden excerpts and boundary cases |
| `fixtures/gold/` | 63 labelled gold cases (54 negatives) with verbatim corpus provenance |
| `docs/screenshots/` | Real terminal and real Qt-rendered desktop screenshots |
| `tests/` | 142 pytest cases covering every task |

All patient identifiers are placeholders or hashes. No real PHI is included.
The upstream monitoring platform has no open API; exports are submission drafts
for manual upload by infection-control staff.

---

## Follow Us

Scan the QR code to follow our official account for updates and community access:

![Follow Us](qrcode.jpg)