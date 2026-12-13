"""Benchmarks: dedupe accuracy and speed at several sizes, and crawler throughput against fake sites.

    uv run python bench/bench.py            -> bench/results.json
Crawl test: 300 fake sites, 40 ms server latency per page, 4 pages per site, 8 sites at a time.
"""

from __future__ import annotations

import asyncio
import json
import platform
import tempfile
import time
from pathlib import Path

import httpx

from leadlist.crawl import Crawler, HttpFetcher, RobotsCache, http_client
from leadlist.dedupe import deterministic_clusters, pair_scores, splink_clusters
from leadlist.normalize import normalize_company
from leadlist.store import DataStore
from leadlist.synthetic import generate


def dedupe_rows() -> list[dict[str, object]]:
    out = []
    for n in (1_000, 10_000, 50_000):
        raws, truth = generate(n, seed=11)
        rows = [normalize_company(r) for r in raws]
        t = time.perf_counter()
        s = pair_scores(splink_clusters(rows), truth)
        ts = time.perf_counter() - t
        t = time.perf_counter()
        d = pair_scores(deterministic_clusters(rows), truth)
        td = time.perf_counter() - t
        out.append(
            {
                "companies": n,
                "records": len(rows),
                "splink": {**s.__dict__, "seconds": round(ts, 1)},
                "rules": {**d.__dict__, "seconds": round(td, 1)},
            }
        )
        print(out[-1], flush=True)
    return out


def crawl_row(sites: int = 300) -> dict[str, object]:
    async def handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.04)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        links = "".join(f'<a href="/{p}">{p}</a>' for p in ("kontakt", "about", "impressum"))
        body = f"<html><title>{request.url.host}</title><body>{links}<a href='mailto:info@{request.url.host}'>m</a></body></html>"
        return httpx.Response(200, headers={"content-type": "text/html"}, text=body)

    async def go(store: DataStore) -> tuple[float, object]:
        async with http_client("bench/1.0", transport=httpx.MockTransport(handler)) as client:
            c = Crawler(store, HttpFetcher(client), RobotsCache(client, "bench/1.0"), host_delay=0.25, concurrency=8)
            t = time.perf_counter()
            stats = await c.run()
            return time.perf_counter() - t, stats

    with tempfile.TemporaryDirectory() as d:
        store = DataStore(Path(d) / "b.duckdb")
        store.enqueue_sites({f"site{i}.de": f"https://site{i}.de/" for i in range(sites)})
        secs, stats = asyncio.run(go(store))
        store.close()
    return {
        "sites": sites,
        "seconds": round(secs, 1),
        "sites_per_min": round(sites / secs * 60),
        "pages": stats.pages_fetched,
        "host_delay_s": 0.25,
        "concurrency": 8,
    }  # type: ignore[attr-defined]


if __name__ == "__main__":
    result = {
        "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
        "crawl": crawl_row(),
        "dedupe": dedupe_rows(),
    }
    Path("bench/results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["crawl"]))
