import httpx
import pytest
import respx

from leadlist.sources import OVERPASS_URL, WIKIDATA_URL, SourceClient, overpass_query, wikidata_query

OVERPASS_JSON = {
    "elements": [
        {
            "type": "node",
            "id": 101,
            "tags": {
                "name": "Acme Roasters",
                "office": "company",
                "website": "https://acme-roasters.de",
                "phone": "+49 30 1234567;+49 30 7654321",
                "addr:street": "Hauptstr.",
                "addr:housenumber": "5",
                "addr:city": "Berlin",
                "addr:postcode": "10115",
            },
        },
        {
            "type": "way",
            "id": 7,
            "center": {"lat": 1, "lon": 2},
            "tags": {"office": "company", "website": "https://x.de"},
        },
    ]
}

WIKIDATA_JSON = {
    "results": {
        "bindings": [
            {
                "item": {"value": "http://www.wikidata.org/entity/Q42"},
                "itemLabel": {"value": "Beta Logistics"},
                "website": {"value": "https://beta-logistics.de"},
                "employees": {"value": "250"},
                "countryCode": {"value": "DE"},
                "industryLabel": {"value": "logistics"},
            },
            {"item": {"value": "http://www.wikidata.org/entity/Q42"}, "itemLabel": {"value": "Beta Logistics"}},
        ]
    }
}


def test_query_builders() -> None:
    q = overpass_query("DE-BE", ("office=company", "craft"))
    assert (
        'area["ISO3166-2"="DE-BE"]' in q
        and 'nwr["office"="company"]["website"](area.a);' in q
        and 'nwr["craft"]["contact:website"]' in q
    )
    w = wikidata_query("Q183", ("Q1",))
    assert "wd:Q183" in w and "VALUES ?industry { wd:Q1 }" in w


@respx.mock
def test_overpass_records_carry_license_and_skip_nameless() -> None:
    respx.post(OVERPASS_URL).mock(return_value=httpx.Response(200, json=OVERPASS_JSON))
    recs = SourceClient(httpx.Client()).overpass("DE-BE", ("office=company",))
    assert len(recs) == 1
    r = recs[0]
    assert (r.source_id, r.phone, r.street, r.country, r.industry, r.license) == (
        "node/101",
        "+49 30 1234567",
        "Hauptstr. 5",
        "DE",
        "office=company",
        "ODbL-1.0",
    )


@respx.mock
def test_wikidata_dedupes_rows_per_item() -> None:
    respx.post(WIKIDATA_URL).mock(return_value=httpx.Response(200, json=WIKIDATA_JSON))
    recs = SourceClient(httpx.Client()).wikidata("Q183", ())
    assert [(r.source_id, r.employees, r.license) for r in recs] == [("Q42", 250, "CC0-1.0")]


@respx.mock
def test_retries_429_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("time.sleep", lambda _s: None)
    route = respx.post(OVERPASS_URL).mock(side_effect=[httpx.Response(429), httpx.Response(200, json=OVERPASS_JSON)])
    assert len(SourceClient(httpx.Client()).overpass("DE-BE", ("office=company",))) == 1
    assert route.call_count == 2


@respx.mock
def test_bad_query_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("time.sleep", lambda _s: None)
    route = respx.post(OVERPASS_URL).mock(return_value=httpx.Response(400, text="parse error"))
    with pytest.raises(httpx.HTTPStatusError):
        SourceClient(httpx.Client()).overpass("DE-BE", ("office=company",))
    assert route.call_count == 1
