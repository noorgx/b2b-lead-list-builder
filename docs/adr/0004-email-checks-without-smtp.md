# 4. Email checks without SMTP probing

Date: 2026-12-13. Status: accepted.

## Context
Many "email verifiers" connect to the mail server and send RCPT TO without sending mail.

## Decision
Syntax (email-validator), MX or A record (dnspython, 3 s timeout, cached per domain), disposable and free-mail lists, role vs personal local part, match against the company domain, suppression list. No SMTP probing.

## Why
SMTP probing gets the sending IP blocklisted, many servers accept every address (catch-all) or reject all probes, and some providers treat it as abuse. The result would look precise but not be.

## Consequences
- Status is valid / risky / invalid / suppressed. Risky means "check before use", not "bad".
- Personal addresses are flagged as personal data for GDPR handling.
