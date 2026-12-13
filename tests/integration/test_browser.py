"""Playwright renders a JavaScript-only page that plain HTTP sees as an empty shell."""

import asyncio

import pytest
from pytest_httpserver import HTTPServer

from leadlist.browser import BrowserFetcher
from leadlist.crawl import needs_browser
from leadlist.extract import extract_page

SHELL = """<!doctype html><html><head><title>Zeta</title></head><body><div id="root"></div>
<script>
document.getElementById('root').innerHTML =
  '<h1>Zeta Analytics</h1><a href="mailto:hello@zeta-analytics.io">Contact</a>';
</script></body></html>"""


@pytest.mark.integration
def test_browser_renders_js_shell(httpserver: HTTPServer) -> None:
    httpserver.expect_request("/").respond_with_data(SHELL, content_type="text/html")
    assert needs_browser(SHELL)

    async def go() -> str | None:
        async with BrowserFetcher("leadlist-test/1.0") as b:
            return (await b.get(httpserver.url_for("/"))).html

    html = asyncio.run(go())
    assert html is not None
    facts = extract_page(html, httpserver.url_for("/"), "zeta-analytics.io")
    assert facts.emails == ("hello@zeta-analytics.io",)


def test_plain_pages_do_not_need_a_browser() -> None:
    assert not needs_browser(
        "<html><body>" + "<p>Real content about our company and services.</p>" * 20 + "</body></html>"
    )
