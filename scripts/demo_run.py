"""Demo run on synthetic data, no network: 150 companies (about 30% duplicate variants) with fake websites behind
httpx.MockTransport, through the real pipeline (crawl, dedupe, validate, score, Excel). Writes data/demo/<run_id>/leads.xlsx.
Usage: uv run python scripts/demo_run.py"""

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import httpx  # noqa: E402

from leadlist.models import IcpRule, RunConfig  # noqa: E402
from leadlist.pipeline import Deps, run  # noqa: E402
from leadlist.store import ControlStore  # noqa: E402
from tests.fakes import FakeMx, FakeWeb, html  # noqa: E402

rng = random.Random(11)  # noqa: S311 (demo data, not security)
CITIES = {
    "DE": ["Berlin", "Hamburg", "München", "Köln", "Leipzig"],
    "AT": ["Wien", "Graz"],
    "CH": ["Zürich", "Basel"],
    "GB": ["London", "Leeds"],
}
FORMS = {"DE": "GmbH", "AT": "GmbH", "CH": "AG", "GB": "Ltd"}
TLD = {"DE": "de", "AT": "at", "CH": "ch", "GB": "co.uk"}
TRADES = [
    ("Spedition", "logistics freight warehousing"),
    ("Logistik", "logistics contract warehousing"),
    ("Kaffeerösterei", "coffee roasting wholesale"),
    ("Frachtdienst", "freight forwarding road transport"),
    ("Bau", "construction"),
    ("Druckerei", "printing"),
]
NAMES = [
    "Albers",
    "Brandt",
    "Corvus",
    "Dahl",
    "Eber",
    "Falk",
    "Gerber",
    "Hansen",
    "Iser",
    "Jung",
    "Kraft",
    "Lindner",
    "Möller",
    "Nord",
    "Ostwind",
    "Pohl",
    "Quast",
    "Rhein",
    "Sauer",
    "Thal",
    "Ulmen",
    "Vogt",
    "Weiss",
    "Zander",
    "Alpen",
    "Brück",
    "Delta",
    "Elbe",
    "Fjord",
    "Greif",
]


def main() -> None:
    out = ROOT / "data" / "demo"
    out.mkdir(parents=True, exist_ok=True)
    web, mx_domains, rows = FakeWeb(), set(), ["Company,Website,Phone,City,Country,E-Mail"]
    for i in range(150):
        country = rng.choices(list(CITIES), [0.6, 0.15, 0.1, 0.15])[0]
        trade, words = rng.choice(TRADES)
        base = f"{rng.choice(NAMES)} {trade}"
        name = f"{base} {FORMS[country]}"
        dom = f"{base.lower().replace(' ', '-').replace('ö', 'oe').replace('ü', 'ue').replace('ä', 'ae')}-{i}.{TLD[country]}"
        city = rng.choice(CITIES[country])
        phone = (
            f"0{rng.randint(30, 89)} {rng.randint(100000, 9999999)}"
            if country != "GB"
            else f"020 {rng.randint(1000, 9999)} {rng.randint(1000, 9999)}"
        )
        rows.append(f"{name},https://www.{dom},{phone},{city},{country},")
        for _ in range(rng.choices([0, 1, 2], [0.7, 0.22, 0.08])[0]):  # duplicate variants as they appear in real lists
            v = rng.choice([name.upper(), base, f"{base} {FORMS[country]}.", name.replace("oe", "ö")])
            rows.append(f"{v},{rng.choice([dom, dom + '/kontakt', ''])},{rng.choice(['', phone])},{city},{country},")
        if rng.random() < 0.06:
            web.page(dom, "/", html("", 500))  # dead site: retried, then dead-lettered
            continue
        employees = rng.choice([8, 25, 60, 140, 320, 900])
        web.page(dom, "/robots.txt", httpx.Response(200, text="User-agent: *\nDisallow: /intern/\n"))
        web.page(
            dom,
            "/",
            html(
                f"<html><head><title>{base}</title><meta name='description' content='{words}, {employees} employees'></head><body>"
                f"<a href='/kontakt'>Kontakt</a> <a href='/impressum'>Impressum</a> <a href='/intern/team'>Team</a><p>{words}</p>"
                f"<p>{employees} Mitarbeiter</p></body></html>"
            ),
        )
        first = rng.choice(["anna", "jonas", "lea", "max", "sophie", "tom"])
        web.page(
            dom,
            "/kontakt",
            html(
                f"<a href='mailto:info@{dom}'>Mail</a> <a href='tel:{phone}'>Tel</a> <p>Vertrieb: {first}.{rng.choice(['berg', 'roth', 'klein'])}@{dom}</p>"
            ),
        )
        web.page(dom, "/impressum", html(f"<p>{name}, {city}. vertrieb [at] {dom.replace('.', ' [dot] ', 1)}</p>"))
        web.page(dom, "/intern/team", html(f"<p>private@{dom}</p>"))  # disallowed by robots: never fetched
        if rng.random() > 0.08:
            mx_domains.add(dom)
    csv = out / "client-list.csv"
    csv.write_text("\n".join(rows) + "\n", encoding="utf-8")
    control = ControlStore(out / "control.sqlite")
    deps = Deps(
        control=control,
        data_dir=out,
        mx=FakeMx(mx_domains),
        transport=web.transport(),
        crawl_host_delay=0,
        crawl_retry_wait=0.01,
    )
    config = RunConfig(
        name="Demo: DACH logistics prospects",
        csv_files=(str(csv),),
        icp=IcpRule(
            countries=("DE", "AT", "CH"),
            industries=("logistics", "freight"),
            keywords=("warehousing", "forwarding"),
            min_employees=20,
            max_employees=500,
        ),
    )
    result = run(config, deps)
    print(len(rows) - 1, "input rows;", result.counts, "\n", result.xlsx)


if __name__ == "__main__":
    main()
