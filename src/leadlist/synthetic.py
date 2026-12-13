"""Messy company data with known duplicates, for tests and the dedupe benchmark.

Each true company appears 1 to 4 times across fake sources with the noise real lists have: legal form
changes, typos, casing, '&' vs 'and', missing or reformatted websites and phones. Some different
companies share a name stem (hard negatives).
"""

from __future__ import annotations

import random

from faker import Faker

from leadlist.models import RawCompany

LOCALES = {"DE": "de_DE", "GB": "en_GB", "US": "en_US"}
SUFFIX = {
    "DE": ["GmbH", "AG", "GmbH & Co. KG", ""],
    "GB": ["Ltd", "Limited", "PLC", ""],
    "US": ["Inc", "LLC", "Corp", ""],
}
DIAL = {"DE": "+49", "GB": "+44", "US": "+1"}


def _typo(rng: random.Random, s: str) -> str:
    if len(s) < 5:
        return s
    i = rng.randrange(1, len(s) - 2)
    op = rng.choice(("swap", "drop", "dup"))
    if op == "swap":
        return s[:i] + s[i + 1] + s[i] + s[i + 2 :]
    if op == "drop":
        return s[:i] + s[i + 1 :]
    return s[:i] + s[i] + s[i:]


def generate(n_companies: int, seed: int = 42) -> tuple[list[RawCompany], dict[str, str]]:
    """Returns records and the truth map uid -> true company id."""
    rng = random.Random(seed)  # noqa: S311 (test data, not security)
    fakers = {c: Faker(loc) for c, loc in LOCALES.items()}
    for f in fakers.values():
        f.seed_instance(seed)
    records: list[RawCompany] = []
    truth: dict[str, str] = {}
    used_domains: set[str] = set()
    stems: list[tuple[str, str]] = []

    for k in range(n_companies):
        country = rng.choice(list(LOCALES))
        fk = fakers[country]
        if stems and rng.random() < 0.1:
            stem_country, stem = rng.choice(stems)  # hard negative: same stem, different company
            country, fk = stem_country, fakers[stem_country]
            base = f"{stem} {fk.word().capitalize()}"
        else:
            base = fk.last_name() + rng.choice(
                ["", f" {fk.word().capitalize()}", " & Partner", " Solutions", " Logistics"]
            )
            stems.append((country, base.split()[0]))
        slug = "".join(ch for ch in base.lower() if ch.isalnum())[:20]
        domain = f"{slug}{k}.{ {'DE': 'de', 'GB': 'co.uk', 'US': 'com'}[country] }"
        if domain in used_domains:
            domain = f"{slug}{k}x.com"
        used_domains.add(domain)
        city, postcode = fk.city(), fk.postcode()
        national = "".join(rng.choice("0123456789") for _ in range(9))
        true_id = f"T{k}"

        for j in range(rng.choices([1, 2, 3, 4], weights=[45, 30, 17, 8])[0]):
            name = f"{base} {rng.choice(SUFFIX[country])}".strip()
            if rng.random() < 0.25:
                name = _typo(rng, name)
            if rng.random() < 0.2:
                name = name.upper()
            if rng.random() < 0.3:
                name = name.replace("&", "and")
            website = None
            if rng.random() < 0.75:
                website = rng.choice(
                    [f"https://www.{domain}", f"http://{domain}/", f"{domain}", f"https://{domain}/contact"]
                )
            phone = None
            if rng.random() < 0.6:
                phone = rng.choice(
                    [f"{DIAL[country]} {national[:3]} {national[3:]}", f"0{national}", f"{DIAL[country]}{national}"]
                )
            rec = RawCompany(
                source=f"src{j % 3}",
                source_id=f"{k}-{j}",
                name=name,
                website=website,
                phone=phone,
                city=city if rng.random() < 0.9 else None,
                postcode=postcode if rng.random() < 0.8 else None,
                country=country,
                license="synthetic",
            )
            records.append(rec)
            truth[f"{rec.source}:{rec.source_id}"] = true_id
    rng.shuffle(records)
    return records, truth
