"""Background queue (Huey on SQLite). The API enqueues, the worker process runs the pipeline.

3 retries with a 60 s delay for transient failures (source API down). A run that still fails keeps its
error in the runs table, and its data file stays, so the next attempt resumes instead of starting over.
"""

from __future__ import annotations

import logging

import httpx
from huey import SqliteHuey

from leadlist.models import RunConfig
from leadlist.pipeline import Deps, run
from leadlist.settings import Settings
from leadlist.sources import SourceClient
from leadlist.store import ControlStore

settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
huey = SqliteHuey(filename=str(settings.queue_db))
log = logging.getLogger(__name__)


def make_deps(s: Settings) -> Deps:
    client = httpx.Client(headers={"User-Agent": s.user_agent}, timeout=httpx.Timeout(120))
    return Deps(
        control=ControlStore(s.control_db),
        data_dir=s.data_dir,
        sources=SourceClient(client, s.overpass_url, s.wikidata_url),
        crawl_host_delay=s.crawl_host_delay,
    )


@huey.task(retries=3, retry_delay=60, context=True)  # type: ignore[untyped-decorator]
def run_pipeline(config_json: str, task=None) -> dict[str, int]:  # type: ignore[no-untyped-def]
    config = RunConfig.model_validate_json(config_json)
    log.info("run %s attempt %s", config.name, 4 - (task.retries if task else 3))
    return run(config, make_deps(settings)).counts
