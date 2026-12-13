"""Email checks without sending mail: syntax, MX record, disposable and free-mail lists, role vs personal.

No SMTP probing (RCPT TO): it is unreliable, gets IPs blocklisted, and many providers treat it as abuse.
"""

from __future__ import annotations

import re
from functools import lru_cache
from importlib import resources
from typing import Protocol

import dns.exception
import dns.resolver
from email_validator import EmailNotValidError, validate_email

from leadlist.models import EmailCheck, EmailKind, EmailStatus

ROLE_LOCALS = {
    "info", "contact", "kontakt", "hello", "hallo", "office", "sales", "vertrieb", "support", "service",
    "admin", "team", "mail", "enquiries", "enquiry", "inquiries", "hr", "jobs", "careers", "karriere",
    "billing", "accounts", "marketing", "press", "presse", "media", "booking", "reservations", "orders",
    "shop", "welcome", "general", "post", "zentrale", "reception", "noreply", "no-reply",
}  # fmt: skip


def _load_list(name: str) -> frozenset[str]:
    text = resources.files("leadlist.data").joinpath(name).read_text(encoding="utf-8")
    return frozenset(line.strip().lower() for line in text.splitlines() if line.strip() and not line.startswith("#"))


DISPOSABLE = _load_list("disposable_domains.txt")
FREE_MAIL = _load_list("free_mail_domains.txt")


class MxLookup(Protocol):
    def has_mx(self, domain: str) -> bool: ...


class DnsMx:
    """Real DNS: MX record, or an A record as the RFC 5321 fallback. 3 s timeout."""

    def __init__(self, timeout: float = 3.0) -> None:
        self.resolver = dns.resolver.Resolver()
        self.resolver.lifetime = timeout

    def has_mx(self, domain: str) -> bool:
        for rtype in ("MX", "A"):
            try:
                if self.resolver.resolve(domain, rtype):
                    return True
            except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers):
                continue
            except dns.exception.Timeout:
                return False
        return False


def classify_kind(local: str) -> EmailKind:
    base = local.lower().split("+")[0]
    if base in ROLE_LOCALS:
        return EmailKind.ROLE
    if re.fullmatch(r"[a-z]{1,20}[._-][a-z]{2,30}", base) or re.fullmatch(r"[a-z]{3,20}", base):
        return EmailKind.PERSONAL
    return EmailKind.UNKNOWN


class EmailValidator:
    def __init__(self, mx: MxLookup, suppressed: set[str]) -> None:
        self.suppressed = {s.lower() for s in suppressed}
        self._has_mx = lru_cache(maxsize=10_000)(mx.has_mx)

    def check(self, raw: str, company_domain: str | None) -> EmailCheck:
        try:
            info = validate_email(raw.strip(), check_deliverability=False)
        except EmailNotValidError:
            return EmailCheck(
                email=raw.strip().lower(), status=EmailStatus.INVALID, kind=EmailKind.UNKNOWN, reasons=("syntax",)
            )
        email = info.normalized.lower()
        local, domain = email.rsplit("@", 1)
        kind = classify_kind(local)
        matches = bool(company_domain) and (domain == company_domain or domain.endswith(f".{company_domain}"))

        if email in self.suppressed or domain in self.suppressed:
            return EmailCheck(
                email=email,
                status=EmailStatus.SUPPRESSED,
                kind=kind,
                reasons=("suppression_list",),
                domain_matches_company=matches,
            )
        if domain in DISPOSABLE:
            return EmailCheck(
                email=email,
                status=EmailStatus.INVALID,
                kind=kind,
                reasons=("disposable",),
                domain_matches_company=matches,
            )
        if not self._has_mx(domain):
            return EmailCheck(
                email=email, status=EmailStatus.INVALID, kind=kind, reasons=("no_mx",), domain_matches_company=matches
            )
        reasons: list[str] = []
        if domain in FREE_MAIL:
            reasons.append("free_mail")
        if company_domain and not matches and domain not in FREE_MAIL:
            reasons.append("other_domain")
        status = EmailStatus.RISKY if reasons else EmailStatus.VALID
        return EmailCheck(email=email, status=status, kind=kind, reasons=tuple(reasons), domain_matches_company=matches)
