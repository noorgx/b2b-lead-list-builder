"""DTOs shared by every step. Pydantic validates at each boundary (sources, files, API)."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RawCompany(Frozen):
    """One record as a source gave it. (source, source_id) is the idempotency key."""

    source: str
    source_id: str
    name: str
    website: str | None = None
    phone: str | None = None
    email: str | None = None
    street: str | None = None
    city: str | None = None
    postcode: str | None = None
    country: str | None = None  # ISO 3166-1 alpha-2 when known
    industry: str | None = None
    employees: int | None = None
    license: str  # data license of the source, e.g. ODbL-1.0, CC0-1.0


class Company(Frozen):
    """A raw record after normalization. Still one row per source record."""

    uid: str  # source:source_id
    source: str
    name: str
    name_norm: str
    domain: str | None
    phone_e164: str | None
    email: str | None
    city_norm: str | None
    postcode_norm: str | None
    country: str | None
    industry: str | None
    employees: int | None


class EmailStatus(StrEnum):
    VALID = "valid"  # syntax ok, domain has MX
    RISKY = "risky"  # role, free mail or catch-all domain
    INVALID = "invalid"  # bad syntax, no MX, disposable
    SUPPRESSED = "suppressed"  # on the opt-out list


class EmailKind(StrEnum):
    ROLE = "role"  # info@, sales@: no person behind it
    PERSONAL = "personal"  # jane.doe@: personal data under GDPR
    UNKNOWN = "unknown"


class EmailCheck(Frozen):
    email: str
    status: EmailStatus
    kind: EmailKind
    reasons: tuple[str, ...] = ()
    domain_matches_company: bool = False


class PageFacts(Frozen):
    """What the crawler pulled out of one company website."""

    domain: str
    emails: tuple[str, ...] = ()
    phones: tuple[str, ...] = ()
    socials: tuple[str, ...] = ()
    title: str | None = None
    description: str | None = None
    keywords: tuple[str, ...] = ()
    pages_fetched: int = 0


class Lead(BaseModel):
    """Golden record: one company after dedupe and merge."""

    lead_id: str
    name: str
    domain: str | None
    website: str | None
    phones: list[str] = Field(default_factory=list)
    emails: list[EmailCheck] = Field(default_factory=list)
    city: str | None = None
    country: str | None = None
    industry: str | None = None
    employees: int | None = None
    socials: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    source_records: int = 1
    provenance: dict[str, str] = Field(default_factory=dict)  # field -> source
    score: int = 0
    score_reasons: list[str] = Field(default_factory=list)
    retain_until: date | None = None


class IcpRule(Frozen):
    """Ideal customer profile. Each rule adds points when it matches."""

    countries: tuple[str, ...] = ()
    industries: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    min_employees: int | None = None
    max_employees: int | None = None


class RunConfig(Frozen):
    """Everything a run needs. Its hash is the run id, so the same config resumes the same run."""

    name: str = Field(min_length=1, max_length=80)
    overpass_areas: tuple[str, ...] = ()  # ISO 3166-2 codes, e.g. "DE-BE"
    osm_tags: tuple[str, ...] = ("office=company",)
    wikidata_countries: tuple[str, ...] = ()  # Wikidata QIDs, e.g. "Q183"
    wikidata_industries: tuple[str, ...] = ()
    csv_files: tuple[str, ...] = ()
    crawl: bool = True
    max_pages_per_site: int = Field(default=4, ge=1, le=20)
    match_threshold: float = Field(default=0.9, gt=0, lt=1)
    icp: IcpRule = IcpRule()
    retention_days: int = Field(default=365, ge=30, le=1095)
    user_agent: str = "leadlist/1.0 (+https://example.com/bot)"


class RunState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class RunStatus(BaseModel):
    run_id: str
    name: str
    state: RunState
    step: str | None = None
    counts: dict[str, int] = Field(default_factory=dict)
    error: str | None = None


class SuppressionIn(Frozen):
    value: str = Field(min_length=3, max_length=254)  # an email or a domain
    reason: str = Field(default="opt-out", max_length=200)
