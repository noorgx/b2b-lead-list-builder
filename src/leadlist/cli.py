"""Command line. `leadlist run config.yaml` does everything; the other commands help operate it."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import httpx
import typer
import yaml

from leadlist.dedupe import find_duplicates, pair_scores
from leadlist.models import RunConfig
from leadlist.normalize import normalize_company
from leadlist.pipeline import Deps, run, run_id_for
from leadlist.settings import Settings
from leadlist.sources import SourceClient
from leadlist.store import ControlStore, DataStore
from leadlist.synthetic import generate

app = typer.Typer(no_args_is_help=True, add_completion=False)


def _load(path: Path) -> RunConfig:
    return RunConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


@app.command("run")
def run_cmd(config: Path, no_crawl: bool = False) -> None:
    """Collect, crawl, dedupe, validate, score and export."""
    s = Settings()
    logging.basicConfig(level=s.log_level)
    cfg = _load(config)
    if no_crawl:
        cfg = cfg.model_copy(update={"crawl": False})
    s.data_dir.mkdir(parents=True, exist_ok=True)
    client = httpx.Client(headers={"User-Agent": cfg.user_agent}, timeout=120)
    deps = Deps(
        control=ControlStore(s.control_db),
        data_dir=s.data_dir,
        sources=SourceClient(client, s.overpass_url, s.wikidata_url),
        crawl_host_delay=s.crawl_host_delay,
    )
    result = run(cfg, deps)
    typer.echo(
        json.dumps(
            {
                "run_id": result.run_id,
                "counts": result.counts,
                "xlsx": str(result.xlsx),
                "seconds": {k: round(v, 2) for k, v in result.seconds.items()},
            },
            indent=2,
        )
    )


@app.command()
def suppress(value: str, reason: str = "opt-out") -> None:
    """Add an email or domain to the suppression list."""
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    ControlStore(s.control_db).add_suppression(value, reason)
    typer.echo(f"suppressed {value.lower()}")


@app.command("dead-letters")
def dead_letters(config: Path, requeue: bool = False) -> None:
    """Show sites the crawler gave up on; --requeue to try them again."""
    s = Settings()
    store = DataStore(s.data_dir / f"{run_id_for(_load(config))}.duckdb")
    for domain, url, attempts, error in store.dead_letters():
        typer.echo(f"{domain}\t{attempts}\t{error}\t{url}")
    if requeue:
        typer.echo(f"requeued {store.requeue_dead()}")


@app.command()
def bench(companies: int = 5000, seed: int = 42) -> None:
    """Dedupe accuracy and speed on synthetic data with known duplicates."""
    raws, truth = generate(companies, seed)
    rows = [normalize_company(r) for r in raws]
    t = time.perf_counter()
    result = find_duplicates(rows)
    secs = time.perf_counter() - t
    s = pair_scores(result.clusters, truth)
    typer.echo(
        json.dumps(
            {
                "records": len(rows),
                "true_companies": len(set(truth.values())),
                "method": result.method,
                "seconds": round(secs, 2),
                **s.__dict__,
            }
        )
    )


if __name__ == "__main__":
    app()
