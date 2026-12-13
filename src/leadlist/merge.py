"""Survivorship: build one golden record per cluster, and remember which source gave each field."""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import date, timedelta

from leadlist.models import Company, EmailCheck, EmailKind, EmailStatus, Lead, PageFacts
from leadlist.normalize import normalize_phone

SOURCE_PRIORITY = {"csv": 0, "wikidata": 1, "osm": 2}


def _priority(c: Company) -> tuple[int, int]:
    filled = sum(
        v is not None for v in (c.domain, c.phone_e164, c.email, c.city_norm, c.postcode_norm, c.industry, c.employees)
    )
    return SOURCE_PRIORITY.get(c.source.split(":")[0], 9), -filled


def _pick[T](members: list[Company], get: Callable[[Company], T | None]) -> tuple[T | None, str | None]:
    """Most common non-empty value; ties go to the higher-priority source."""
    values = [(get(c), c.source) for c in members if get(c) is not None]
    if not values:
        return None, None
    counts = Counter(v for v, _ in values)
    best = max(counts.values())
    for v, src in values:  # members are pre-sorted by priority
        if counts[v] == best:
            return v, src
    return None, None


def email_rank(e: EmailCheck) -> tuple[int, int, int]:
    status = {EmailStatus.VALID: 0, EmailStatus.RISKY: 1}.get(e.status, 9)
    kind = {EmailKind.ROLE: 0, EmailKind.UNKNOWN: 1, EmailKind.PERSONAL: 2}[e.kind]
    return status, 0 if e.domain_matches_company else 1, kind


def lead_id(domain: str | None, uids: list[str]) -> str:
    """Stable across runs: from the domain when there is one."""
    return hashlib.sha1((domain or min(uids)).encode(), usedforsecurity=False).hexdigest()[:12]


def build_leads(
    companies: list[Company],
    clusters: dict[str, str],
    facts: dict[str, PageFacts],
    check_email: Callable[[str, str | None], EmailCheck],
    retention_days: int,
    suppressed: set[str],
    today: date | None = None,
) -> list[Lead]:
    groups: dict[str, list[Company]] = defaultdict(list)
    for c in companies:
        groups[clusters.get(c.uid, c.uid)].append(c)
    retain = (today or date.today()) + timedelta(days=retention_days)
    leads: list[Lead] = []
    for members in groups.values():
        members.sort(key=_priority)
        domain, dom_src = _pick(members, lambda c: c.domain)
        if domain and domain in suppressed:
            continue  # the whole company opted out
        name, name_src = members[0].name, members[0].source
        city, city_src = _pick(members, lambda c: c.city_norm)
        country, _ = _pick(members, lambda c: c.country)
        industry, ind_src = _pick(members, lambda c: c.industry)
        employees = max((c.employees for c in members if c.employees is not None), default=None)
        site = facts.get(domain) if domain else None

        phones = list(dict.fromkeys(c.phone_e164 for c in members if c.phone_e164))
        for raw in site.phones if site else ():
            p = normalize_phone(raw, country)
            if p and p not in phones:
                phones.append(p)

        raw_emails = {c.email for c in members if c.email} | set(site.emails if site else ())
        checks = [check_email(e, domain) for e in sorted(raw_emails)]
        checks = sorted((e for e in checks if e.status in (EmailStatus.VALID, EmailStatus.RISKY)), key=email_rank)

        provenance = {"name": name_src}
        for field, src in (("domain", dom_src), ("city", city_src), ("industry", ind_src)):
            if src:
                provenance[field] = src
        if site and site.pages_fetched:
            provenance["emails"] = "website"
            provenance["socials"] = "website"
        if employees is not None:
            provenance["employees"] = next(c.source for c in members if c.employees == employees)

        leads.append(
            Lead(
                lead_id=lead_id(domain, [c.uid for c in members]),
                name=name,
                domain=domain,
                website=f"https://{domain}" if domain else None,
                phones=phones,
                emails=checks,
                city=city.title() if city else None,
                country=country,
                industry=industry,
                employees=employees,
                socials=list(site.socials) if site else [],
                sources=sorted({c.source for c in members}),
                source_records=len(members),
                provenance=provenance,
                retain_until=retain,
            )
        )
    return leads
