import pytest

from leadlist.models import RawCompany
from leadlist.normalize import (
    company_domain,
    name_key,
    normalize_company,
    normalize_name,
    normalize_phone,
    normalize_postcode,
)


@pytest.mark.parametrize(
    ("raw", "want"),
    [
        ("ACME GmbH", "acme"),
        ("Acme Ltd.", "acme"),
        ("Acme, Inc", "acme"),
        ("Acme & Sons Holding B.V.", "acme and sons holding"),
        ("  Müller   Bau  AG ", "muller bau"),
        ("The Coffee Company LLC", "coffee company"),
        ("Société Générale S.A.", "societe generale"),
        ("GmbH", "gmbh"),  # never strip to empty
    ],
)
def test_normalize_name(raw: str, want: str) -> None:
    assert normalize_name(raw) == want


def test_name_key_is_order_free() -> None:
    assert name_key("Bau Müller GmbH") == name_key("Müller Bau AG")


@pytest.mark.parametrize(
    ("url", "want"),
    [
        ("https://www.acme.co.uk/contact", "acme.co.uk"),
        ("acme.de", "acme.de"),
        ("http://shop.acme.com.au", "acme.com.au"),
        ("https://www.facebook.com/acme", None),  # social profile, not a company site
        ("https://linkedin.com/company/acme", None),
        ("not a url", None),
        (None, None),
    ],
)
def test_company_domain(url: str | None, want: str | None) -> None:
    assert company_domain(url) == want


@pytest.mark.parametrize(
    ("raw", "country", "want"),
    [
        ("030 1234567", "DE", "+49301234567"),
        ("+49 (0)30 123 4567", None, "+49301234567"),
        ("(212) 555-0175", "US", "+12125550175"),
        ("12", "DE", None),
        ("", "DE", None),
    ],
)
def test_normalize_phone(raw: str, country: str | None, want: str | None) -> None:
    assert normalize_phone(raw, country) == want


def test_normalize_postcode() -> None:
    assert normalize_postcode(" sw1a 1aa ") == "SW1A1AA"
    assert normalize_postcode(None) is None


def test_normalize_company_builds_the_row() -> None:
    raw = RawCompany(
        source="osm",
        source_id="node/1",
        name="Acme GmbH",
        website="https://www.acme.de/",
        phone="030 1234567",
        email=" Info@Acme.de ",
        city=" Berlin ",
        postcode="10115",
        country="de",
        license="ODbL-1.0",
    )
    c = normalize_company(raw)
    assert c.uid == "osm:node/1"
    assert (c.name_norm, c.domain, c.phone_e164, c.email, c.city_norm, c.country) == (
        "acme",
        "acme.de",
        "+49301234567",
        "info@acme.de",
        "berlin",
        "DE",
    )
