"""Turn raw source records into comparable values. Pure functions, no I/O."""

from __future__ import annotations

import re
import unicodedata

import phonenumbers
import tldextract

from leadlist.models import Company, RawCompany

# Offline public-suffix list snapshot bundled with tldextract: same result on every machine, no network call.
_extract = tldextract.TLDExtract(suffix_list_urls=())

LEGAL_SUFFIXES = {
    "gmbh", "ag", "kg", "ug", "ohg", "gbr", "ev", "mbh", "co",
    "ltd", "limited", "plc", "llp", "llc", "inc", "incorporated", "corp", "corporation",
    "sa", "sas", "sarl", "srl", "spa", "bv", "nv", "ab", "as", "oy", "aps", "sl", "kft", "sro", "pty",
}  # fmt: skip
# Generic words dropped only when they end the name and no legal form came after them:
# "Acme Group" -> "acme", but "Acme Holding B.V." keeps "holding", "The Coffee Company LLC" keeps "company".
_TRAILING_ONLY = {"holding", "group", "company", "co"}

NOT_COMPANY_SITES = {
    "facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com", "youtube.com", "tiktok.com",
    "google.com", "goo.gl", "yelp.com", "tripadvisor.com", "wikipedia.org", "wikidata.org", "booking.com",
    "gelbeseiten.de", "yellowpages.com", "xing.com", "github.io",
}  # fmt: skip


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")


def normalize_name(name: str) -> str:
    """Lowercase, ASCII, no punctuation, no legal form. 'Acme & Sons GmbH' -> 'acme and sons'."""
    s = _fold(name).lower().replace("&", " and ")
    s = re.sub(r"\b([a-z])\.(?=[a-z]\.)", r"\1", s)  # s.a. -> sa., b.v. -> bv.
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    words = s.split()
    if words and words[0] == "the":
        words = words[1:]
    kept = list(words)
    popped_legal = False
    while len(kept) > 1 and kept[-1] in LEGAL_SUFFIXES:
        kept.pop()
        popped_legal = True
    if not popped_legal and len(kept) > 1 and kept[-1] in _TRAILING_ONLY:
        kept.pop()
    return " ".join(kept) if kept else " ".join(words)


def name_key(name: str) -> str:
    """Sorted tokens: catches word-order swaps ('Bau Mueller' vs 'Mueller Bau')."""
    return " ".join(sorted(normalize_name(name).split()))


def company_domain(url: str | None) -> str | None:
    """Registrable domain of a company website, or None for social profiles and junk."""
    if not url:
        return None
    candidate = url.strip().lower()
    if " " in candidate or "." not in candidate:
        return None
    parts = _extract(candidate)
    if not parts.domain or not parts.suffix:
        return None
    registered = f"{parts.domain}.{parts.suffix}"
    return None if registered in NOT_COMPANY_SITES else registered


def normalize_phone(raw: str | None, country: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    try:
        num = phonenumbers.parse(raw, (country or "").upper() or None)
    except phonenumbers.NumberParseException:
        return None
    if not phonenumbers.is_possible_number(num) or len(str(num.national_number)) < 6:
        return None
    return phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.E164)


def normalize_postcode(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = re.sub(r"[^A-Za-z0-9]", "", raw).upper()
    return cleaned or None


def normalize_city(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    return re.sub(r"\s+", " ", _fold(raw).lower()).strip()


def normalize_company(raw: RawCompany) -> Company:
    country = raw.country.upper() if raw.country else None
    return Company(
        uid=f"{raw.source}:{raw.source_id}",
        source=raw.source,
        name=raw.name.strip(),
        name_norm=normalize_name(raw.name),
        domain=company_domain(raw.website) or (company_domain(raw.email.split("@")[-1]) if raw.email else None),
        phone_e164=normalize_phone(raw.phone, country),
        email=raw.email.strip().lower() if raw.email else None,
        city_norm=normalize_city(raw.city),
        postcode_norm=normalize_postcode(raw.postcode),
        country=country,
        industry=raw.industry,
        employees=raw.employees,
    )
