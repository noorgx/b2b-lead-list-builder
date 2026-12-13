# 5. GDPR built into the data, not a footnote

Date: 2026-12-13. Status: accepted.

## Decision
- Every lead keeps its sources and per-field provenance.
- Suppression list (email or whole domain) is checked before anything is exported; suppressed data never reaches a file.
- Each row has a "Retain until" date from the run config (default 365 days).
- Personal emails are labelled; the workbook has a GDPR notes sheet (lawful basis, Art. 14 notice, objections, ePrivacy/UWG warning).
- Only public business pages are read; no login areas, no private social profiles.

## Consequences
- The client still owns the legitimate interest assessment; the tool gives them the facts to write it.
