import asyncio
from pathlib import Path

import httpx
import pytest

from leadlist.crawl import Crawler, HttpFetcher, RobotsCache, http_client
from leadlist.store import DataStore
from tests.fakes import FakeWeb, acme_site, html

UA = "leadlist-test/1.0"


def crawl(web: FakeWeb, store: DataStore, sites: dict[str, str], **kw) -> object:
    async def go():
        async with http_client(UA, transport=web.transport()) as client:
            c = Crawler(store, HttpFetcher(client), RobotsCache(client, UA), host_delay=0, retry_wait=0.01, **kw)
            return await c.run()

    store.enqueue_sites(sites)
    return asyncio.run(go())


@pytest.fixture
def store(tmp_path: Path) -> DataStore:
    s = DataStore(tmp_path / "run.duckdb")
    yield s
    s.close()


def test_crawls_contact_pages_and_respects_robots(store: DataStore) -> None:
    web = FakeWeb()
    acme_site(web)
    stats = crawl(web, store, {"acme-roasters.de": "https://acme-roasters.de/"})
    facts = store.site_facts()["acme-roasters.de"]
    assert set(facts.emails) == {"info@acme-roasters.de", "jana.berg@acme-roasters.de", "sales@acme-roasters.de"}
    assert facts.phones == ("+49 30 1234567",)
    assert facts.pages_fetched == 3
    assert web.hits["acme-roasters.de/private/team"] == 0  # disallowed in robots.txt
    assert stats.sites_done == 1


def test_retries_a_flaky_site_then_succeeds(store: DataStore) -> None:
    web = FakeWeb()
    web.page("flaky.de", "/robots.txt", httpx.Response(404))
    web.page("flaky.de", "/", httpx.Response(503), httpx.Response(503), html("<a href='mailto:hi@flaky.de'>x</a>"))
    crawl(web, store, {"flaky.de": "https://flaky.de/"})
    assert store.site_facts()["flaky.de"].emails == ("hi@flaky.de",)
    assert web.hits["flaky.de/"] == 3


def test_a_site_that_keeps_failing_lands_in_dead_letters(store: DataStore) -> None:
    web = FakeWeb()
    web.page("down.de", "/robots.txt", httpx.Response(404))
    web.page("down.de", "/", httpx.Response(500))
    stats = crawl(web, store, {"down.de": "https://down.de/"}, max_attempts=2)
    dead = store.dead_letters()
    assert [d[0] for d in dead] == ["down.de"]
    assert dead[0][2] == 2 and "HTTP 500" in dead[0][3]
    assert stats.sites_dead == 1
    assert store.requeue_dead() == 1


def test_bot_protection_is_skipped_not_bypassed(store: DataStore) -> None:
    web = FakeWeb()
    web.page("guarded.de", "/robots.txt", httpx.Response(404))
    web.page("guarded.de", "/", html("<div class='cf-challenge'>Checking your browser</div>"))
    web.page("forbidden.de", "/robots.txt", httpx.Response(404))
    web.page("forbidden.de", "/", httpx.Response(403, headers={"content-type": "text/html"}, text="no"))
    stats = crawl(web, store, {"guarded.de": "https://guarded.de/", "forbidden.de": "https://forbidden.de/"})
    assert stats.sites_blocked == 2
    assert web.hits["guarded.de/"] == 1  # no retry against a challenge
    assert {d[0] for d in store.dead_letters()} == {"guarded.de", "forbidden.de"}


def test_robots_server_error_means_stay_out(store: DataStore) -> None:
    web = FakeWeb()
    web.page("busy.de", "/robots.txt", httpx.Response(503))
    web.page("busy.de", "/", html("<p>hi</p>"))
    crawl(web, store, {"busy.de": "https://busy.de/"})
    assert web.hits["busy.de/"] == 0


def test_second_run_uses_the_page_cache(store: DataStore) -> None:
    web = FakeWeb()
    acme_site(web)
    crawl(web, store, {"acme-roasters.de": "https://acme-roasters.de/"})
    first = web.hits["acme-roasters.de/"]
    store.con.execute("UPDATE crawl_tasks SET status = 'pending'")
    stats = crawl(web, store, {})
    assert web.hits["acme-roasters.de/"] == first
    assert stats.cache_hits == 3


def test_host_limiter_spaces_requests() -> None:
    from leadlist.crawl import HostLimiter

    async def go() -> float:
        lim = HostLimiter()
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        for _ in range(3):
            lock = await lim.wait("h", 0.05)
            lim.done("h", lock)
        return loop.time() - t0

    assert asyncio.run(go()) >= 0.1
