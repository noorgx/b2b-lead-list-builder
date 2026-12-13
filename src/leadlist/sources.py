"""Public, licensed sources. Each returns RawCompany records tagged with the data license.

- OpenStreetMap via Overpass: businesses with a website tag in an area. License ODbL-1.0 (attribution required).
- Wikidata via SPARQL: companies by country and industry, with website and employee count. License CC0-1.0.
- CSV: the client's own list to clean and enrich.
"""

from __future__ import annotations

import csv
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential_jitter

from leadlist.models import RawCompany

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
WIKIDATA_URL = "https://query.wikidata.org/sparql"

# Wikidata types counted as a company
COMPANY_TYPES = ("Q4830453", "Q6881511", "Q783794", "Q891723", "Q18388277")


def overpass_query(area_iso: str, tags: tuple[str, ...], timeout: int = 90) -> str:
    """Businesses with a website in an ISO 3166-2 area, e.g. DE-BE, GB-LND."""
    selectors = []
    for tag in tags:
        key, _, value = tag.partition("=")
        cond = f'["{key}"="{value}"]' if value else f'["{key}"]'
        for field in ("website", "contact:website"):
            selectors.append(f'nwr{cond}["{field}"](area.a);')
    body = "\n  ".join(selectors)
    return f'[out:json][timeout:{timeout}];\narea["ISO3166-2"="{area_iso}"]->.a;\n(\n  {body}\n);\nout center tags;'


def _first(tags: dict[str, str], *keys: str) -> str | None:
    for k in keys:
        if tags.get(k):
            return tags[k].split(";")[0].strip()
    return None


def parse_overpass(payload: dict[str, Any], area_iso: str) -> Iterator[RawCompany]:
    country = area_iso.split("-")[0]
    for el in payload.get("elements", []):
        tags: dict[str, str] = el.get("tags", {})
        name = _first(tags, "name", "official_name", "brand")
        if not name:
            continue
        street = " ".join(x for x in (tags.get("addr:street"), tags.get("addr:housenumber")) if x) or None
        industry = next(
            (f"{k}={tags[k]}" for k in ("office", "craft", "shop", "amenity", "industrial") if k in tags), None
        )
        yield RawCompany(
            source="osm",
            source_id=f"{el['type']}/{el['id']}",
            name=name,
            website=_first(tags, "website", "contact:website", "url"),
            phone=_first(tags, "phone", "contact:phone"),
            email=_first(tags, "email", "contact:email"),
            street=street,
            city=tags.get("addr:city"),
            postcode=tags.get("addr:postcode"),
            country=(tags.get("addr:country") or country).upper(),
            industry=industry,
            license="ODbL-1.0",
        )


def wikidata_query(country_qid: str, industries: tuple[str, ...], limit: int = 2000) -> str:
    types = " ".join(f"wd:{t}" for t in COMPANY_TYPES)
    industry_filter = ""
    if industries:
        values = " ".join(f"wd:{q}" for q in industries)
        industry_filter = f"VALUES ?industry {{ {values} }} ?item wdt:P452 ?industry ."
    return f"""SELECT ?item ?itemLabel ?website ?employees ?countryCode ?industryLabel ?cityLabel WHERE {{
  VALUES ?type {{ {types} }}
  ?item wdt:P31 ?type ; wdt:P17 wd:{country_qid} ; wdt:P856 ?website .
  {industry_filter}
  OPTIONAL {{ ?item wdt:P1128 ?employees . }}
  OPTIONAL {{ ?item wdt:P452 ?industry . }}
  OPTIONAL {{ ?item wdt:P159 ?city . }}
  OPTIONAL {{ wd:{country_qid} wdt:P297 ?countryCode . }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
}} LIMIT {limit}"""


def parse_wikidata(payload: dict[str, Any]) -> Iterator[RawCompany]:
    seen: set[str] = set()
    for b in payload.get("results", {}).get("bindings", []):
        qid = b["item"]["value"].rsplit("/", 1)[-1]
        if qid in seen:  # one row per (item, industry, city) combination: keep the first
            continue
        seen.add(qid)
        employees = b.get("employees", {}).get("value")
        yield RawCompany(
            source="wikidata",
            source_id=qid,
            name=b.get("itemLabel", {}).get("value", qid),
            website=b.get("website", {}).get("value"),
            city=b.get("cityLabel", {}).get("value"),
            country=b.get("countryCode", {}).get("value"),
            industry=b.get("industryLabel", {}).get("value"),
            employees=int(float(employees)) if employees else None,
            license="CC0-1.0",
        )


def _retryable(e: BaseException) -> bool:
    """Network errors, 429 and 5xx. A 400 (bad query) fails the same way every time."""
    if isinstance(e, httpx.TransportError):
        return True
    return isinstance(e, httpx.HTTPStatusError) and (e.response.status_code == 429 or e.response.status_code >= 500)


_retry = retry(
    retry=retry_if_exception(_retryable),
    stop=stop_after_attempt(4),
    wait=wait_exponential_jitter(multiplier=2, max=30),
    reraise=True,
)


class SourceClient:
    """HTTP for the public APIs. Identifies itself with a User-Agent, as both services ask."""

    def __init__(
        self, client: httpx.Client, overpass_url: str = OVERPASS_URL, wikidata_url: str = WIKIDATA_URL
    ) -> None:
        self.client, self.overpass_url, self.wikidata_url = client, overpass_url, wikidata_url

    @_retry
    def _post(self, url: str, **kw: Any) -> dict[str, Any]:
        res = self.client.post(url, **kw)
        res.raise_for_status()
        data: dict[str, Any] = res.json()
        return data

    def overpass(self, area_iso: str, tags: tuple[str, ...]) -> list[RawCompany]:
        payload = self._post(self.overpass_url, data={"data": overpass_query(area_iso, tags)})
        return list(parse_overpass(payload, area_iso))

    def wikidata(self, country_qid: str, industries: tuple[str, ...]) -> list[RawCompany]:
        payload = self._post(
            self.wikidata_url,
            data={"query": wikidata_query(country_qid, industries)},
            headers={"Accept": "application/sparql-results+json"},
        )
        return list(parse_wikidata(payload))


CSV_ALIASES = {
    "name": ("name", "company", "company name", "firma", "organisation", "organization"),
    "website": ("website", "url", "web", "domain", "homepage"),
    "phone": ("phone", "telephone", "tel", "telefon"),
    "email": ("email", "e-mail", "mail"),
    "city": ("city", "town", "ort", "stadt"),
    "postcode": ("postcode", "zip", "postal code", "plz"),
    "country": ("country", "land", "country code"),
}


def read_csv(path: Path) -> Iterator[RawCompany]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        header = {h.strip().lower(): h for h in reader.fieldnames or []}
        cols = {
            field: next((header[a] for a in aliases if a in header), None) for field, aliases in CSV_ALIASES.items()
        }
        if not cols["name"]:
            raise ValueError(f"{path.name}: no company name column (tried {', '.join(CSV_ALIASES['name'])})")
        for i, row in enumerate(reader, start=2):
            name = (row.get(cols["name"] or "") or "").strip()
            if not name:
                continue

            def get(field: str, row: dict[str, str] = row) -> str | None:
                col = cols[field]
                return (row.get(col) or "").strip() or None if col else None

            yield RawCompany(
                source=f"csv:{path.stem}",
                source_id=str(i),
                name=name,
                website=get("website"),
                phone=get("phone"),
                email=get("email"),
                city=get("city"),
                postcode=get("postcode"),
                country=(get("country") or "")[:2].upper() or None,
                license="customer-provided",
            )
