"""Playwright fetcher for JavaScript-rendered sites. Only used when the plain HTML is an empty app shell."""

from __future__ import annotations

from types import TracebackType

from playwright.async_api import Browser, Playwright, async_playwright

from leadlist.crawl import Page


class BrowserFetcher:
    def __init__(self, user_agent: str, timeout_ms: int = 15_000) -> None:
        self.user_agent, self.timeout_ms = user_agent, timeout_ms
        self._pw: Playwright | None = None
        self._browser: Browser | None = None

    async def __aenter__(self) -> BrowserFetcher:
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(headless=True)
        return self

    async def __aexit__(self, *exc: type[BaseException] | BaseException | TracebackType | None) -> None:
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()

    async def get(self, url: str) -> Page:
        if not self._browser:
            raise RuntimeError("use BrowserFetcher as an async context manager")
        context = await self._browser.new_context(user_agent=self.user_agent, java_script_enabled=True)
        try:
            page = await context.new_page()
            # Block heavy assets: we only need the DOM text.
            await page.route("**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2,mp4}", lambda route: route.abort())
            res = await page.goto(url, wait_until="networkidle", timeout=self.timeout_ms)
            return Page(url=page.url, status=res.status if res else 0, html=await page.content())
        finally:
            await context.close()
