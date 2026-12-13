"""The run: collect -> normalize -> crawl -> dedupe -> merge + validate -> score -> export.

Every step can run again safely: raw records upsert by (source, source_id), the crawl queue skips finished
sites, clusters and leads are rebuilt from stored data. The run id is a hash of the config, so submitting
the same config twice resumes the same run instead of starting a second one.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from leadlist.crawl import Crawler, Fetcher, HttpFetcher, RobotsCache, http_client
from leadlist.dedupe import find_duplicates
from leadlist.emails import DnsMx, EmailValidator, MxLookup
from leadlist.export import write_csv, write_xlsx
from leadlist.merge import build_leads
from leadlist.models import RawCompany, RunConfig, RunState
from leadlist.normalize import normalize_company
from leadlist.scoring import score_lead
from leadlist.sources import SourceClient, read_csv
from leadlist.store import ControlStore, DataStore

log = logging.getLogger(__name__)


def run_id_for(config: RunConfig) -> str:
    return hashlib.sha256(config.model_dump_json().encode()).hexdigest()[:12]


@dataclass
class Deps:
    control: ControlStore
    data_dir: Path
    sources: SourceClient | None = None
    mx: MxLookup = field(default_factory=DnsMx)
    fetcher_factory: Callable[[httpx.AsyncClient], Fetcher] = HttpFetcher
    browser: Fetcher | None = None
    crawl_host_delay: float = 1.0
    crawl_retry_wait: float = 1.0
    transport: httpx.AsyncBaseTransport | None = None  # tests route the crawler to fake sites


@dataclass
class RunResult:
    run_id: str
    counts: dict[str, int]
    xlsx: Path
    csv: Path
    seconds: dict[str, float]


def collect(config: RunConfig, deps: Deps) -> list[RawCompany]:
    records: list[RawCompany] = []
    for path in config.csv_files:
        records.extend(read_csv(Path(path)))
    if deps.sources:
        for area in config.overpass_areas:
            records.extend(deps.sources.overpass(area, config.osm_tags))
        for country in config.wikidata_countries:
            records.extend(deps.sources.wikidata(country, config.wikidata_industries))
    return records


def run(config: RunConfig, deps: Deps) -> RunResult:
    rid = run_id_for(config)
    deps.control.create_run(rid, config.name, config.model_dump_json())
    store = DataStore(deps.data_dir / f"{rid}.duckdb")
    counts: dict[str, int] = {}
    seconds: dict[str, float] = {}

    def step(name: str) -> float:
        deps.control.update_run(rid, state=RunState.RUNNING, step=name, counts=counts)
        return time.perf_counter()

    try:
        t = step("collect")
        counts["raw_records"] = store.upsert_raw(collect(config, deps))
        seconds["collect"] = time.perf_counter() - t

        t = step("normalize")
        companies = [normalize_company(r) for r in store.raw()]
        licenses = {r.license for r in store.raw()}
        counts["companies"] = len(companies)
        seconds["normalize"] = time.perf_counter() - t

        t = step("crawl")
        if config.crawl:
            sites = {c.domain: f"https://{c.domain}/" for c in companies if c.domain}
            store.enqueue_sites(sites)
            stats = asyncio.run(_crawl(store, config, deps))
            counts |= {
                "sites_done": stats.sites_done,
                "sites_dead": stats.sites_dead,
                "sites_blocked": stats.sites_blocked,
                "pages_fetched": stats.pages_fetched,
            }
        seconds["crawl"] = time.perf_counter() - t

        t = step("dedupe")
        match = find_duplicates(companies, config.match_threshold)
        store.save_clusters(match.clusters)
        counts["clusters"] = len(set(match.clusters.values()))
        seconds["dedupe"] = time.perf_counter() - t

        t = step("merge")
        suppressed = deps.control.suppressed()
        validator = EmailValidator(deps.mx, suppressed)
        facts = store.site_facts()
        leads = build_leads(companies, match.clusters, facts, validator.check, config.retention_days, suppressed)
        for lead in leads:
            lead.score, lead.score_reasons = score_lead(lead, config.icp, facts.get(lead.domain or ""))
        store.save_leads(leads)
        counts["leads"] = len(leads)
        counts["leads_with_email"] = sum(1 for lead in leads if lead.emails)
        seconds["merge"] = time.perf_counter() - t

        t = step("export")
        out = deps.data_dir / rid
        xlsx = write_xlsx(leads, config, counts, licenses, out / "leads.xlsx")
        csv_path = write_csv(leads, out / "leads.csv")
        seconds["export"] = time.perf_counter() - t

        deps.control.update_run(rid, state=RunState.DONE, step=None, counts=counts, error=None)
        log.info("run %s done: %s", rid, counts)
        return RunResult(rid, counts, xlsx, csv_path, seconds)
    except Exception as e:
        deps.control.update_run(rid, state=RunState.FAILED, counts=counts, error=f"{type(e).__name__}: {e}"[:500])
        raise
    finally:
        store.close()


async def _crawl(store: DataStore, config: RunConfig, deps: Deps):  # type: ignore[no-untyped-def]
    async with http_client(config.user_agent, transport=deps.transport) as client:
        crawler = Crawler(
            store,
            deps.fetcher_factory(client),
            RobotsCache(client, config.user_agent),
            deps.browser,
            max_pages=config.max_pages_per_site,
            host_delay=deps.crawl_host_delay,
            retry_wait=deps.crawl_retry_wait,
        )
        return await crawler.run()
