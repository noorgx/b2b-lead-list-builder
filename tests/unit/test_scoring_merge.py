from datetime import date

from leadlist.emails import EmailValidator
from leadlist.merge import build_leads, lead_id
from leadlist.models import EmailCheck, EmailKind, EmailStatus, IcpRule, Lead, PageFacts, RawCompany
from leadlist.normalize import normalize_company
from leadlist.scoring import POINTS, score_lead
from tests.fakes import FakeMx


def test_points_add_up_to_100() -> None:
    assert sum(v for k, v in POINTS.items() if k != "email_risky") == 100


def test_score_explains_itself() -> None:
    lead = Lead(
        lead_id="x",
        name="Acme",
        domain="acme.de",
        website=None,
        country="DE",
        employees=40,
        phones=["+49301234567"],
        emails=[
            EmailCheck(email="info@acme.de", status=EmailStatus.VALID, kind=EmailKind.ROLE, domain_matches_company=True)
        ],
    )
    site = PageFacts(domain="acme.de", description="Coffee roastery", keywords=("coffee", "wholesale"), pages_fetched=2)
    icp = IcpRule(
        countries=("DE",), industries=("coffee",), keywords=("wholesale",), min_employees=10, max_employees=200
    )
    score, reasons = score_lead(lead, icp, site)
    assert score == 100
    assert reasons[0] == "country DE" and "verified role email" in reasons


def test_merge_picks_values_and_keeps_provenance() -> None:
    raws = [
        RawCompany(
            source="osm",
            source_id="1",
            name="Acme",
            website="https://acme.de",
            city="berlin",
            country="DE",
            license="ODbL-1.0",
        ),
        RawCompany(
            source="wikidata",
            source_id="Q1",
            name="Acme GmbH",
            website="acme.de",
            employees=120,
            industry="food",
            country="DE",
            license="CC0-1.0",
        ),
    ]
    cs = [normalize_company(r) for r in raws]
    clusters = {c.uid: "c1" for c in cs}
    facts = {"acme.de": PageFacts(domain="acme.de", emails=("info@acme.de", "x@mailinator.com"), pages_fetched=1)}
    v = EmailValidator(FakeMx({"acme.de", "mailinator.com"}), set())
    [lead] = build_leads(cs, clusters, facts, v.check, retention_days=365, suppressed=set(), today=date(2026, 12, 13))
    assert lead.name == "Acme GmbH"  # wikidata outranks osm
    assert lead.employees == 120 and lead.provenance["employees"] == "wikidata"
    assert [e.email for e in lead.emails] == ["info@acme.de"]  # disposable dropped
    assert lead.retain_until == date(2027, 12, 13)
    assert lead.lead_id == lead_id("acme.de", [])


def test_suppressed_email_never_reaches_a_lead() -> None:
    cs = [
        normalize_company(
            RawCompany(source="csv", source_id="2", name="Acme", website="acme.de", email="ceo@acme.de", license="x")
        )
    ]
    v = EmailValidator(FakeMx({"acme.de"}), {"ceo@acme.de"})
    [lead] = build_leads(cs, {cs[0].uid: "c"}, {}, v.check, 365, suppressed={"ceo@acme.de"})
    assert lead.emails == []
