"""Polite website crawler.

Per site: robots.txt check, home page plus up to N contact-like pages.
Rules: one request at a time per host with a minimum delay (or the site's Crawl-delay), global concurrency cap,
10 s timeout, 2 MB cap, HTML only, retries with backoff on 429/5xx/network errors, page cache with TTL.
A site that keeps failing goes to the dead-letter state with its last error. Never solves CAPTCHAs or
evades bot protection: a 403 or a challenge page is recorded and skipped.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Protocol
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential_jitter

from leadlist.extract import extract_page, merge_facts, pick_follow_links
from leadlist.models import PageFacts
from leadlist.store import DataStore

MAX_BYTES = 2_000_000


class RetryableHttp(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status


class Blocked(Exception):
    """403, robots.txt disallow or a bot challenge. Not retried."""


@dataclass
class Page:
    url: str
    status: int
    html: str | None


class Fetcher(Protocol):
    async def get(self, url: str) -> Page: ...


class HttpFetcher:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def get(self, url: str) -> Page:
        async with self.client.stream("GET", url) as res:
            if res.status_code == 429 or res.status_code >= 500:
                raise RetryableHttp(res.status_code)
            ctype = res.headers.get("content-type", "")
            if res.status_code >= 400 or "html" not in ctype:
                return Page(str(res.url), res.status_code, None)
            body = bytearray()
            async for chunk in res.aiter_bytes():
                body.extend(chunk)
                if len(body) > MAX_BYTES:
                    break
            return Page(str(res.url), res.status_code, body.decode(res.encoding or "utf-8", errors="replace"))


def needs_browser(html: str) -> bool:
    """A JS app shell with almost no text: render it with Playwright."""
    text_len = len(" ".join(html.split()))
    return text_len < 600 and ('id="root"' in html or 'id="app"' in html or "enable javascript" in html.lower())


def looks_like_challenge(html: str) -> bool:
    low = html.lower()
    return any(s in low for s in ("cf-challenge", "captcha", "are you a robot", "challenge-platform"))


class RobotsCache:
    def __init__(self, client: httpx.AsyncClient, user_agent: str) -> None:
        self.client = client
        self.user_agent = user_agent
        self.cache: dict[str, RobotFileParser] = {}

    async def parser(self, url: str) -> RobotFileParser:
        root = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        if root not in self.cache:
            rp = RobotFileParser()
            try:
                res = await self.client.get(urljoin(root, "/robots.txt"))
                if res.status_code >= 500:
                    rp.parse(["User-agent: *", "Disallow: /"])  # server trouble: stay out for now
                elif res.status_code >= 400:
                    rp.parse([])  # no robots.txt: allowed
                else:
                    rp.parse(res.text.splitlines())
            except httpx.HTTPError:
                rp.parse(["User-agent: *", "Disallow: /"])
            self.cache[root] = rp
        return self.cache[root]

    async def allowed(self, url: str) -> bool:
        return (await self.parser(url)).can_fetch(self.user_agent, url)

    async def delay(self, url: str, default: float) -> float:
        d = (await self.parser(url)).crawl_delay(self.user_agent)
        return max(float(d), default) if d else default


@dataclass
class HostLimiter:
    """One request at a time per host, at least `delay` seconds apart."""

    clock: Callable[[], float] = time.monotonic
    locks: dict[str, asyncio.Lock] = field(default_factory=dict)
    last: dict[str, float] = field(default_factory=dict)

    async def wait(self, host: str, delay: float) -> asyncio.Lock:
        lock = self.locks.setdefault(host, asyncio.Lock())
        await lock.acquire()
        gap = self.last.get(host, -1e9) + delay - self.clock()
        if gap > 0:
            await asyncio.sleep(gap)
        return lock

    def done(self, host: str, lock: asyncio.Lock) -> None:
        self.last[host] = self.clock()
        lock.release()


@dataclass
class CrawlStats:
    sites_done: int = 0
    sites_dead: int = 0
    sites_blocked: int = 0
    pages_fetched: int = 0
    cache_hits: int = 0
    browser_renders: int = 0


class Crawler:
    def __init__(
        self,
        store: DataStore,
        fetcher: Fetcher,
        robots: RobotsCache,
        browser: Fetcher | None = None,
        *,
        concurrency: int = 8,
        host_delay: float = 1.0,
        max_pages: int = 4,
        max_attempts: int = 3,
        cache_ttl: timedelta = timedelta(days=7),
        retry_wait: float = 1.0,
    ) -> None:
        self.store, self.fetcher, self.robots, self.browser = store, fetcher, robots, browser
        self.sem = asyncio.Semaphore(concurrency)
        self.limiter = HostLimiter()
        self.host_delay, self.max_pages, self.max_attempts = host_delay, max_pages, max_attempts
        self.cache_ttl, self.retry_wait = cache_ttl, retry_wait
        self.stats = CrawlStats()

    async def _fetch(self, url: str) -> str | None:
        cached = self.store.cached_page(url, self.cache_ttl)
        if cached is not None:
            self.stats.cache_hits += 1
            return cached[1]
        if not await self.robots.allowed(url):
            raise Blocked(f"robots.txt disallows {url}")
        host = urlparse(url).netloc
        delay = await self.robots.delay(url, self.host_delay)
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential_jitter(multiplier=self.retry_wait, max=self.retry_wait * 8),
            retry=retry_if_exception(lambda e: isinstance(e, RetryableHttp | httpx.TransportError)),
            reraise=True,
        ):
            with attempt:
                lock = await self.limiter.wait(host, delay)
                try:
                    page = await self.fetcher.get(url)
                finally:
                    self.limiter.done(host, lock)
        self.stats.pages_fetched += 1
        if page.status == 403 or (page.html and looks_like_challenge(page.html)):
            raise Blocked(f"bot protection at {url}")
        html = page.html
        if html and self.browser and needs_browser(html):
            self.stats.browser_renders += 1
            html = (await self.browser.get(url)).html
        self.store.cache_page(url, page.status, html)
        return html

    async def crawl_site(self, domain: str, url: str) -> PageFacts:
        async with self.sem:
            home = await self._fetch(url)
            if not home:
                return PageFacts(domain=domain)
            pages = [extract_page(home, url, domain)]
            for link in pick_follow_links(home, url, domain, self.max_pages - 1):
                try:
                    html = await self._fetch(link)
                except Blocked:
                    continue
                if html:
                    pages.append(extract_page(html, link, domain))
            return merge_facts(pages, domain)

    async def run(self) -> CrawlStats:
        async def one(domain: str, url: str) -> None:
            try:
                facts = await self.crawl_site(domain, url)
                self.store.finish_site(domain, facts)
                self.stats.sites_done += 1
            except Blocked as e:
                self.store.fail_site(domain, str(e), max_attempts=1)  # straight to dead letters, no retry
                self.stats.sites_blocked += 1
            except Exception as e:
                if self.store.fail_site(domain, f"{type(e).__name__}: {e}", self.max_attempts) == "dead":
                    self.stats.sites_dead += 1

        for _ in range(self.max_attempts):
            batch = self.store.pending_sites(self.max_attempts)
            if not batch:
                break
            await asyncio.gather(*(one(d, u) for d, u, _ in batch))
        return self.stats


def http_client(
    user_agent: str, timeout: float = 10.0, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=transport,
        headers={"User-Agent": user_agent, "Accept": "text/html,application/xhtml+xml"},
        timeout=httpx.Timeout(timeout),
        follow_redirects=True,
        limits=httpx.Limits(max_connections=32, max_keepalive_connections=16),
    )
