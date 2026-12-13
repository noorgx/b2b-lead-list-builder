"""End to end: CSV list with duplicates -> crawl fake sites -> dedupe -> validate -> score -> Excel."""

from pathlib import Path

import pytest
from openpyxl import load_workbook

from leadlist.models import IcpRule, RunConfig, RunState
from leadlist.pipeline import Deps, run
from leadlist.store import ControlStore, DataStore
from tests.fakes import FakeMx, FakeWeb, acme_site, html

CSV = """Company,Website,Phone,City,Country,E-Mail
Acme Roasters GmbH,https://www.acme-roasters.de,030 1234567,Berlin,DE,
ACME ROASTERS,acme-roasters.de/kontakt,,Berlin,DE,
Acme Rösterei,,+49 30 1234567,Berlin,DE,
Beta Bau GmbH,https://beta-bau.de,,Hamburg,DE,beta.bau@gmail.com
Gamma Optout AG,https://gamma-optout.de,,Munich,DE,
Delta Down Ltd,https://delta-down.co.uk,,London,GB,
"""


@pytest.fixture
def setup(tmp_path: Path):
    csv_path = tmp_path / "list.csv"
    csv_path.write_text(CSV, encoding="utf-8")
    web = FakeWeb()
    acme_site(web)
    web.page("beta-bau.de", "/robots.txt", html("", 404))
    web.page(
        "beta-bau.de", "/", html("<title>Beta Bau</title><p>construction</p><a href='mailto:info@beta-bau.de'>m</a>")
    )
    web.page("gamma-optout.de", "/", html("<a href='mailto:info@gamma-optout.de'>m</a>"))
    web.page("delta-down.co.uk", "/", html("", 500))
    control = ControlStore(tmp_path / "control.sqlite")
    control.add_suppression("gamma-optout.de", "objected 2026-11-02")
    deps = Deps(
        control=control,
        data_dir=tmp_path,
        mx=FakeMx({"acme-roasters.de", "beta-bau.de", "gmail.com", "gamma-optout.de"}),
        transport=web.transport(),
        crawl_host_delay=0,
        crawl_retry_wait=0.01,
    )
    config = RunConfig(
        name="Berlin coffee test",
        csv_files=(str(csv_path),),
        icp=IcpRule(countries=("DE",), industries=("coffee",), keywords=("roast", "wholesale")),
    )
    return config, deps, web


def test_full_run(setup) -> None:
    config, deps, _web = setup
    result = run(config, deps)

    assert result.counts["raw_records"] == 6
    assert result.counts["leads"] == 3  # 3 Acme rows merged into 1, Gamma dropped (domain opted out): Acme, Beta, Delta
    assert result.counts["sites_dead"] == 1  # delta-down.co.uk keeps answering 500
    status = deps.control.get_run(result.run_id)
    assert status and status.state is RunState.DONE

    store = DataStore(deps.data_dir / f"{result.run_id}.duckdb")
    leads = {lead.name: lead for lead in store.leads()}
    store.close()
    acme = leads["Acme Roasters GmbH"]
    assert acme.source_records == 3
    assert acme.phones == ["+49301234567"]
    assert [e.email for e in acme.emails][:2] == ["info@acme-roasters.de", "sales@acme-roasters.de"]
    assert acme.score == 85, acme.score_reasons  # country, industry, keywords, email, phone, website
    beta = leads["Beta Bau GmbH"]
    assert [e.email for e in beta.emails] == [
        "info@beta-bau.de",
        "beta.bau@gmail.com",
    ]  # company domain first, free mail last
    assert not any("gamma" in name.lower() for name in leads)

    wb = load_workbook(result.xlsx)
    assert wb.sheetnames == ["Leads", "Emails", "Sources", "Data dictionary", "GDPR notes", "Run"]
    ws = wb["Leads"]
    assert ws["B2"].value == "Acme Roasters GmbH" and ws["A2"].value == 85
    assert ws["C2"].hyperlink.target == "https://acme-roasters.de"
    assert "Leads" in ws.tables
    assert any("customer-provided" in str(c.value) for row in wb["Sources"].iter_rows() for c in row)
    assert any("personal email" in str(r[0].value) for r in wb["GDPR notes"].iter_rows())
    assert result.csv.read_text(encoding="utf-8-sig").splitlines()[0].startswith("Score,Company,Website")


def test_rerun_is_idempotent(setup) -> None:
    config, deps, web = setup
    first = run(config, deps)
    pages_after_first = sum(web.hits.values())
    second = run(config, deps)
    assert second.run_id == first.run_id
    assert second.counts["raw_records"] == 6 and second.counts["leads"] == 3
    assert sum(web.hits.values()) == pages_after_first  # finished sites are not crawled again
