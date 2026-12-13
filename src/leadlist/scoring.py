"""Explainable lead score, 0 to 100. Every point comes with a reason the sales team can read."""

from __future__ import annotations

from leadlist.models import EmailKind, EmailStatus, IcpRule, Lead, PageFacts

POINTS = {
    "country": 20,
    "industry": 20,
    "keywords": 15,
    "size": 15,
    "email": 15,
    "email_risky": 5,
    "phone": 5,
    "website": 10,
}


def score_lead(lead: Lead, icp: IcpRule, site: PageFacts | None) -> tuple[int, list[str]]:
    score, reasons = 0, []
    if icp.countries and lead.country in icp.countries:
        score += POINTS["country"]
        reasons.append(f"country {lead.country}")
    text = " ".join(
        filter(None, [lead.industry, site.description if site else None, *(site.keywords if site else ())])
    ).lower()
    hit = next((i for i in icp.industries if i.lower() in text), None)
    if hit:
        score += POINTS["industry"]
        reasons.append(f"industry '{hit}'")
    kw = [k for k in icp.keywords if k.lower() in text]
    if kw:
        score += POINTS["keywords"]
        reasons.append(f"keywords {', '.join(kw[:3])}")
    if lead.employees is not None and (icp.min_employees or icp.max_employees):
        lo, hi = icp.min_employees or 0, icp.max_employees or 10**9
        if lo <= lead.employees <= hi:
            score += POINTS["size"]
            reasons.append(f"{lead.employees} employees")
    best = lead.emails[0] if lead.emails else None
    if best and best.status is EmailStatus.VALID and best.domain_matches_company:
        score += POINTS["email"]
        reasons.append(f"verified {'role' if best.kind is EmailKind.ROLE else 'company'} email")
    elif best:
        score += POINTS["email_risky"]
        reasons.append("email needs review")
    if lead.phones:
        score += POINTS["phone"]
        reasons.append("phone")
    if site and site.pages_fetched:
        score += POINTS["website"]
        reasons.append("website reachable")
    return min(score, 100), reasons
