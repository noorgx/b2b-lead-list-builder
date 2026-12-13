"""Pull contact facts out of company web pages. Pure functions over HTML text."""

from __future__ import annotations

import re
from collections import Counter
from urllib.parse import urljoin, urlparse

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from leadlist.models import PageFacts
from leadlist.normalize import company_domain

EMAIL_RE = re.compile(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,24}", re.I)
# "sales [at] acme [dot] de", "sales(at)acme.de"
OBFUSCATED_RE = re.compile(
    r"([a-z0-9._%+-]+)\s*[\[(]\s*at\s*[\])]\s*([a-z0-9-]+(?:\s*(?:[\[(]\s*dot\s*[\])]|\.)\s*[a-z0-9-]+)+)", re.I
)
ASSET_SUFFIX = re.compile(r"\.(png|jpe?g|gif|svg|webp|css|js)$", re.I)
FOLLOW_RE = re.compile(r"contact|kontakt|about|ueber|uber|impressum|imprint|team|legal|company", re.I)
SOCIAL_HOSTS = (
    "linkedin.com/company",
    "x.com/",
    "twitter.com/",
    "facebook.com/",
    "instagram.com/",
    "xing.com/companies",
)
STOP = set(
    [
        "the",
        "and",
        "for",
        "with",
        "our",
        "you",
        "your",
        "are",
        "from",
        "this",
        "that",
        "will",
        "have",
        "more",
        "about",
        "home",
        "page",
        "all",
        "can",
        "und",
        "der",
        "die",
        "das",
        "mit",
        "fur",
        "von",
        "zu",
        "den",
        "des",
        "ist",
        "wir",
        "sie",
        "ein",
        "eine",
        "auf",
        "im",
        "in",
        "of",
        "to",
        "a",
        "an",
        "on",
        "at",
        "by",
        "or",
        "is",
        "be",
        "we",
        "it",
        "as",
    ]
)


def _clean_tree(html: str) -> HTMLParser:
    tree = HTMLParser(html)
    for node in tree.css("script, style, noscript, template"):
        node.decompose()
    return tree


def _emails_from_text(text: str) -> set[str]:
    found = {m.group(0).lower() for m in EMAIL_RE.finditer(text)}
    for m in OBFUSCATED_RE.finditer(text):
        host = re.sub(r"\s*[\[(]\s*dot\s*[\])]\s*|\s*\.\s*", ".", m.group(2))
        found.add(f"{m.group(1)}@{host}".lower())
    return {e.strip(".") for e in found if not ASSET_SUFFIX.search(e)}


def extract_page(html: str, base_url: str, domain: str) -> PageFacts:
    tree = _clean_tree(html)
    emails: set[str] = set()
    phones: list[str] = []
    socials: list[str] = []
    for a in tree.css("a[href]"):
        href = (a.attributes.get("href") or "").strip()
        low = href.lower()
        if low.startswith("mailto:"):
            emails |= _emails_from_text(href[7:].split("?")[0])
        elif low.startswith("tel:"):
            phones.append(href[4:].strip())
        elif any(h in low for h in SOCIAL_HOSTS):
            socials.append(urljoin(base_url, href))
    body = tree.body.text(separator=" ") if tree.body else ""
    emails |= _emails_from_text(body)

    title_node = tree.css_first("title")
    desc_node = tree.css_first('meta[name="description"]')
    title = title_node.text(strip=True) if title_node else None
    description = (desc_node.attributes.get("content") or "").strip() if desc_node else None

    words = re.findall(r"[a-z]{4,}", f"{title or ''} {description or ''} {body}".lower())
    keywords = tuple(w for w, _ in Counter(w for w in words if w not in STOP).most_common(15))
    return PageFacts(
        domain=domain,
        emails=tuple(sorted(emails)),
        phones=tuple(dict.fromkeys(phones)),
        socials=tuple(dict.fromkeys(socials)),
        title=title,
        description=description or None,
        keywords=keywords,
        pages_fetched=1,
    )


def pick_follow_links(html: str, base_url: str, domain: str, limit: int) -> list[str]:
    """Same-site links that usually hold contact data (contact, about, imprint, team), first `limit`."""
    tree = HTMLParser(html)
    out: list[str] = []
    for a in tree.css("a[href]"):
        href = (a.attributes.get("href") or "").strip()
        if not href or href.startswith(("mailto:", "tel:", "#", "javascript:")):
            continue
        url = urljoin(base_url, href).split("#")[0]
        if company_domain(url) != domain or urlparse(url).scheme not in ("http", "https"):
            continue
        if FOLLOW_RE.search(urlparse(url).path) and url not in out and url.rstrip("/") != base_url.rstrip("/"):
            out.append(url)
        if len(out) >= limit:
            break
    return out


def merge_facts(pages: list[PageFacts], domain: str) -> PageFacts:
    if not pages:
        return PageFacts(domain=domain)
    first = pages[0]
    return PageFacts(
        domain=domain,
        emails=tuple(sorted({e for p in pages for e in p.emails})),
        phones=tuple(dict.fromkeys(ph for p in pages for ph in p.phones)),
        socials=tuple(dict.fromkeys(s for p in pages for s in p.socials)),
        title=first.title,
        description=first.description,
        keywords=first.keywords,
        pages_fetched=len(pages),
    )
