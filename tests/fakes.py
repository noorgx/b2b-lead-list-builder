"""Fake websites behind httpx.MockTransport, and a fake MX lookup. No real network in tests."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable

import httpx

Handler = Callable[[httpx.Request], httpx.Response]


def html(body: str, status: int = 200) -> httpx.Response:
    return httpx.Response(status, headers={"content-type": "text/html; charset=utf-8"}, text=body)


class FakeWeb:
    """host -> path -> response (or a list of responses served in order, last one repeats)."""

    def __init__(self) -> None:
        self.routes: dict[str, dict[str, list[httpx.Response] | Handler]] = defaultdict(dict)
        self.hits: dict[str, int] = defaultdict(int)

    def page(self, host: str, path: str, *responses: httpx.Response) -> None:
        self.routes[host][path] = list(responses)

    def handler(self, request: httpx.Request) -> httpx.Response:
        host, path = request.url.host, request.url.path
        self.hits[f"{host}{path}"] += 1
        route = self.routes.get(host, {}).get(path)
        if route is None:
            return httpx.Response(404, text="not found")
        if callable(route):
            return route(request)
        return route.pop(0) if len(route) > 1 else route[0]

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


class FakeMx:
    def __init__(self, domains: set[str] | None = None, accept_all: bool = False) -> None:
        self.domains, self.accept_all = domains or set(), accept_all

    def has_mx(self, domain: str) -> bool:
        return self.accept_all or domain in self.domains


ACME_HOME = """<html><head><title>Acme Roasters</title><meta name="description" content="Specialty coffee roastery in Berlin"></head>
<body><a href="/kontakt">Kontakt</a> <a href="/private/team">Team</a> <a href="/impressum">Impressum</a>
<a href="https://www.linkedin.com/company/acme-roasters">in</a><p>coffee roasting wholesale cafes</p></body></html>"""
ACME_KONTAKT = """<html><body><a href="mailto:info@acme-roasters.de">Mail</a> <a href="tel:+49 30 1234567">Tel</a>
<p>Vertrieb: jana.berg@acme-roasters.de</p></body></html>"""
ACME_IMPRESSUM = "<html><body><p>Acme Roasters GmbH, Berlin. sales [at] acme-roasters [dot] de</p></body></html>"


def acme_site(web: FakeWeb, host: str = "acme-roasters.de") -> None:
    web.page(host, "/robots.txt", httpx.Response(200, text="User-agent: *\nDisallow: /private/\n"))
    web.page(host, "/", html(ACME_HOME))
    web.page(host, "/kontakt", html(ACME_KONTAKT))
    web.page(host, "/impressum", html(ACME_IMPRESSUM))
    web.page(host, "/private/team", html("<p>secret@acme-roasters.de</p>"))
