from leadlist.emails import EmailValidator, classify_kind
from leadlist.models import EmailKind, EmailStatus


class FakeMx:
    def __init__(self, with_mx: set[str]) -> None:
        self.with_mx = with_mx
        self.calls = 0

    def has_mx(self, domain: str) -> bool:
        self.calls += 1
        return domain in self.with_mx


def make(suppressed: set[str] | None = None) -> tuple[EmailValidator, FakeMx]:
    mx = FakeMx({"acme.de", "gmail.com", "acme.com"})
    return EmailValidator(mx=mx, suppressed=suppressed or set()), mx


def test_role_address_on_company_domain_is_valid_role() -> None:
    v, _ = make()
    c = v.check("Info@ACME.de", company_domain="acme.de")
    assert (c.email, c.status, c.kind, c.domain_matches_company) == (
        "info@acme.de",
        EmailStatus.VALID,
        EmailKind.ROLE,
        True,
    )


def test_personal_address_is_flagged_as_personal_data() -> None:
    v, _ = make()
    c = v.check("jane.doe@acme.de", company_domain="acme.de")
    assert c.kind is EmailKind.PERSONAL
    assert c.status is EmailStatus.VALID


def test_free_mail_is_risky() -> None:
    v, _ = make()
    c = v.check("acme.shop@gmail.com", company_domain="acme.de")
    assert c.status is EmailStatus.RISKY
    assert "free_mail" in c.reasons
    assert not c.domain_matches_company


def test_no_mx_and_disposable_are_invalid() -> None:
    v, _ = make()
    assert v.check("sales@nomx.example", company_domain=None).status is EmailStatus.INVALID
    d = v.check("x@mailinator.com", company_domain=None)
    assert d.status is EmailStatus.INVALID
    assert "disposable" in d.reasons


def test_bad_syntax_is_invalid_without_dns() -> None:
    v, mx = make()
    assert v.check("not-an-email", company_domain=None).status is EmailStatus.INVALID
    assert mx.calls == 0


def test_suppressed_email_or_domain_wins() -> None:
    v, _ = make(suppressed={"info@acme.de", "acme.com"})
    assert v.check("info@acme.de", company_domain="acme.de").status is EmailStatus.SUPPRESSED
    assert v.check("sales@acme.com", company_domain="acme.com").status is EmailStatus.SUPPRESSED


def test_mx_lookups_are_cached_per_domain() -> None:
    v, mx = make()
    for local in ("info", "sales", "hello"):
        v.check(f"{local}@acme.de", company_domain="acme.de")
    assert mx.calls == 1


def test_classify_kind() -> None:
    assert classify_kind("kontakt") is EmailKind.ROLE
    assert classify_kind("j.doe") is EmailKind.PERSONAL
    assert classify_kind("x7") is EmailKind.UNKNOWN
