import pytest

from leadlist.dedupe import deterministic_clusters, find_duplicates, pair_scores
from leadlist.models import RawCompany
from leadlist.normalize import normalize_company
from leadlist.synthetic import generate


def company(uid: str, name: str, website: str | None = None, phone: str | None = None, city: str | None = "Berlin"):
    src, sid = uid.split(":")
    return normalize_company(
        RawCompany(
            source=src, source_id=sid, name=name, website=website, phone=phone, city=city, country="DE", license="t"
        )
    )


def test_rules_join_same_domain_phone_and_close_names() -> None:
    cs = [
        company("a:1", "Acme GmbH", website="https://acme.de"),
        company("b:1", "ACME AG", website="http://www.acme.de/kontakt"),
        company("c:1", "Acme Roasting", phone="030 1234567"),
        company("d:1", "Acme Rosting GmbH", phone="+49 30 1234567"),
        company("e:1", "Beta Bau GmbH", website="https://beta.de"),
        company("f:1", "Acme GmbH", website="https://acme-hamburg.de", city="Hamburg"),
    ]
    c = deterministic_clusters(cs)
    assert c["a:1"] == c["b:1"]
    assert c["c:1"] == c["d:1"]
    assert c["e:1"] != c["a:1"]
    assert c["f:1"] != c["a:1"]  # same name, other site, other city


def test_pair_scores() -> None:
    truth = {"a": "1", "b": "1", "c": "2", "d": "2"}
    pred = {"a": "x", "b": "x", "c": "y", "d": "z"}
    s = pair_scores(pred, truth)
    assert (s.precision, s.recall, s.true_pairs, s.predicted_pairs) == (1.0, 0.5, 2, 1)


def test_small_input_uses_rules() -> None:
    raws, _ = generate(20, seed=1)
    assert find_duplicates([normalize_company(r) for r in raws]).method == "rules"


@pytest.mark.slow
def test_splink_finds_most_duplicates_on_synthetic_data() -> None:
    raws, truth = generate(600, seed=3)
    result = find_duplicates([normalize_company(r) for r in raws], threshold=0.9)
    assert result.method == "splink"
    s = pair_scores(result.clusters, truth)
    assert s.precision >= 0.9, s
    assert s.recall >= 0.85, s


def test_large_input_does_not_fall_back_to_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    import leadlist.dedupe as d

    def boom(*_a, **_k):
        raise RuntimeError("EM did not converge")

    monkeypatch.setattr(d, "splink_clusters", boom)
    raws, _ = generate(300, seed=2)
    rows = [normalize_company(r) for r in raws]
    assert d.find_duplicates(rows).method == "rules"  # ~560 rows: small enough for the fallback
    monkeypatch.setattr(d, "MAX_RULES_FALLBACK_ROWS", 100)
    with pytest.raises(RuntimeError):
        d.find_duplicates(rows)
