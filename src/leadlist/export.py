"""Excel and CSV output. The workbook carries its own data dictionary, source licenses and GDPR notes."""

from __future__ import annotations

import csv
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.worksheet.worksheet import Worksheet

from leadlist.models import EmailKind, Lead, RunConfig

LEAD_COLUMNS = [
    ("Score", 8), ("Company", 32), ("Website", 30), ("Best email", 30), ("Email status", 12), ("Email type", 11),
    ("Other emails", 36), ("Phone", 17), ("City", 16), ("Country", 8), ("Industry", 22), ("Employees", 10),
    ("LinkedIn", 34), ("Sources", 18), ("Records merged", 9), ("Why this score", 44), ("Retain until", 12), ("Lead ID", 14),
]  # fmt: skip

LICENSES = {
    "ODbL-1.0": "OpenStreetMap: (c) OpenStreetMap contributors, ODbL 1.0. Attribution required; share-alike for derived databases.",
    "CC0-1.0": "Wikidata: CC0 1.0, no restrictions.",
    "customer-provided": "Client list: client's own data, client is controller.",
    "synthetic": "Synthetic demo data.",
}

DICTIONARY = [
    ("Score", "0 to 100 from the ICP rules in the run config; see 'Why this score'."),
    ("Email status", "valid = syntax ok and domain accepts mail (MX). risky = free mail or other domain. Invalid and opted-out addresses are removed."),
    ("Email type", "role = info@, sales@ (no person). personal = a named person: personal data under GDPR."),
    ("Sources", "Where the record came from. One company can come from several sources (Records merged)."),
    ("Retain until", "Delete or re-confirm the record after this date (retention policy)."),
    ("Lead ID", "Stable id from the company domain; same company keeps its id across runs."),
]  # fmt: skip

GDPR_NOTES = [
    "Purpose: B2B prospecting. Lawful basis: legitimate interest (Art. 6(1)(f) GDPR). Run and file a legitimate interest assessment before outreach.",
    "Data minimisation: only business contact data from public company sources; no private social profiles, no scraping behind logins.",
    "Personal emails (type 'personal') identify a person: inform them at first contact (Art. 14) and honour objections at once.",
    "Opt-outs: add the email or domain to the suppression list (CLI 'leadlist suppress' or POST /v1/suppressions). Suppressed data never reaches an export.",
    "Retention: each row carries a 'Retain until' date. Delete or refresh after it.",
    "ePrivacy / PECR and local rules on cold email still apply (e.g. Germany UWG s.7 needs prior consent for B2B email in many cases).",
    "Sources respected robots.txt and rate limits; no CAPTCHA or bot-protection bypass.",
]

HEADER_FILL = PatternFill("solid", fgColor="1F2937")
HEADER_FONT = Font(color="FFFFFF", bold=True)


def _linkedin(lead: Lead) -> str:
    return next((s for s in lead.socials if "linkedin.com" in s), "")


def lead_row(lead: Lead) -> list[object]:
    best = lead.emails[0] if lead.emails else None
    return [
        lead.score,
        lead.name,
        lead.website or "",
        best.email if best else "",
        best.status.value if best else "",
        best.kind.value if best else "",
        ", ".join(e.email for e in lead.emails[1:]),
        lead.phones[0] if lead.phones else "",
        lead.city or "",
        lead.country or "",
        lead.industry or "",
        lead.employees if lead.employees is not None else "",
        _linkedin(lead),
        ", ".join(lead.sources),
        lead.source_records,
        "; ".join(lead.score_reasons),
        lead.retain_until.isoformat() if lead.retain_until else "",
        lead.lead_id,
    ]


def _header(ws: Worksheet, cols: list[tuple[str, int]]) -> None:
    for i, (title, width) in enumerate(cols, start=1):
        cell = ws.cell(row=1, column=i, value=title)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "C2"


def _table(ws: Worksheet, name: str, n_cols: int, n_rows: int) -> None:
    if n_rows == 0:
        return
    ref = f"A1:{get_column_letter(n_cols)}{n_rows + 1}"
    t = Table(displayName=name, ref=ref)
    t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(t)


def _text_sheet(wb: Workbook, title: str, rows: list[tuple[str, ...]], widths: list[int]) -> None:
    ws = wb.create_sheet(title)
    for r in rows:
        ws.append(list(r))
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for row in ws.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws["A1"].font = Font(bold=True)


def write_xlsx(leads: list[Lead], config: RunConfig, counts: dict[str, int], licenses: set[str], path: Path) -> Path:
    leads = sorted(leads, key=lambda lead: (-lead.score, lead.name.lower()))
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Leads"
    _header(ws, LEAD_COLUMNS)
    for lead in leads:
        ws.append(lead_row(lead))
        r = ws.max_row
        if lead.website:
            ws.cell(row=r, column=3).hyperlink = lead.website
        if lead.emails:
            ws.cell(row=r, column=4).hyperlink = f"mailto:{lead.emails[0].email}"
    _table(ws, "Leads", len(LEAD_COLUMNS), len(leads))
    if leads:
        ws.conditional_formatting.add(
            f"A2:A{len(leads) + 1}",
            ColorScaleRule(
                start_type="num",
                start_value=0,
                start_color="F8D7DA",
                mid_type="num",
                mid_value=50,
                mid_color="FFF3CD",
                end_type="num",
                end_value=100,
                end_color="D1E7DD",
            ),
        )

    em = wb.create_sheet("Emails")
    em_cols = [
        ("Lead ID", 14),
        ("Company", 30),
        ("Email", 34),
        ("Status", 10),
        ("Type", 10),
        ("On company domain", 12),
        ("Notes", 24),
    ]
    _header(em, em_cols)
    n = 0
    for lead in leads:
        for e in lead.emails:
            em.append(
                [
                    lead.lead_id,
                    lead.name,
                    e.email,
                    e.status.value,
                    e.kind.value,
                    "yes" if e.domain_matches_company else "no",
                    ", ".join(e.reasons),
                ]
            )
            n += 1
    _table(em, "Emails", len(em_cols), n)

    src_counts = Counter(s for lead in leads for s in lead.sources)
    _text_sheet(
        wb,
        "Sources",
        [
            ("Source", "Leads with this source"),
            *[(s, str(c)) for s, c in src_counts.most_common()],
            ("", ""),
            ("License", "Terms"),
            *[(lic, LICENSES.get(lic, lic)) for lic in sorted(licenses)],
        ],
        [22, 100],
    )
    _text_sheet(wb, "Data dictionary", [("Column", "Meaning"), *DICTIONARY], [18, 110])
    personal = sum(1 for lead in leads for e in lead.emails if e.kind is EmailKind.PERSONAL)
    _text_sheet(
        wb,
        "GDPR notes",
        [
            ("GDPR and outreach notes",),
            *[(n,) for n in GDPR_NOTES],
            (f"This file holds {personal} personal email addresses.",),
        ],
        [130],
    )
    run_rows = [
        ("Run", config.name),
        ("Generated (UTC)", datetime.now(UTC).strftime("%Y-%m-%d %H:%M")),
        *[(k, str(v)) for k, v in counts.items()],
    ]
    _text_sheet(wb, "Run", [(k, v) for k, v in run_rows], [26, 60])

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def write_csv(leads: list[Lead], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as fh:  # BOM: Excel opens UTF-8 correctly
        w = csv.writer(fh)
        w.writerow([c for c, _ in LEAD_COLUMNS])
        for lead in sorted(leads, key=lambda lead: (-lead.score, lead.name.lower())):
            w.writerow(lead_row(lead))
    return path
