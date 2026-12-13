"""Entity matching: which records are the same company.

Splink (probabilistic record linkage, Fellegi-Sunter model, DuckDB backend) for normal runs.
Small inputs cannot train a model, so below MIN_SPLINK_ROWS a deterministic rule set is used instead.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass

import pandas as pd
from rapidfuzz.distance import JaroWinkler

from leadlist.models import Company

MIN_SPLINK_ROWS = 200
# Rules lose precision fast as lists grow (0.93 at 1.9k records, 0.10 at 94k in bench/results.json).
# Above this size a Splink failure stops the run instead of silently merging the wrong companies.
MAX_RULES_FALLBACK_ROWS = 2_000
log = logging.getLogger(__name__)


class UnionFind:
    def __init__(self, items: list[str]) -> None:
        self.parent = {i: i for i in items}

    def find(self, x: str) -> str:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)

    def clusters(self) -> dict[str, str]:
        return {i: self.find(i) for i in self.parent}


def deterministic_clusters(companies: list[Company], name_threshold: float = 0.94) -> dict[str, str]:
    """Same domain, or same phone, or near-identical name in the same city/country."""
    uf = UnionFind([c.uid for c in companies])
    by_key: dict[tuple[str, str], list[str]] = defaultdict(list)
    for c in companies:
        if c.domain:
            by_key[("domain", c.domain)].append(c.uid)
        if c.phone_e164:
            by_key[("phone", c.phone_e164)].append(c.uid)
    for uids in by_key.values():
        for other in uids[1:]:
            uf.union(uids[0], other)
    blocks: dict[tuple[str | None, str], list[Company]] = defaultdict(list)
    for c in companies:
        blocks[(c.country, c.name_norm[:3])].append(c)
    for group in blocks.values():
        for i, a in enumerate(group):
            for b in group[i + 1 :]:
                same_place = not a.city_norm or not b.city_norm or a.city_norm == b.city_norm
                different_sites = a.domain and b.domain and a.domain != b.domain
                if (
                    same_place
                    and not different_sites
                    and JaroWinkler.similarity(a.name_norm, b.name_norm) >= name_threshold
                ):
                    uf.union(a.uid, b.uid)
    return uf.clusters()


def to_frame(companies: list[Company]) -> pd.DataFrame:
    rows = [
        {
            "unique_id": c.uid,
            "name_norm": c.name_norm,
            "name_key": " ".join(sorted(c.name_norm.split())),
            "name_prefix": c.name_norm[:4],
            "domain": c.domain,
            "phone": c.phone_e164,
            "city": c.city_norm,
            "postcode": c.postcode_norm,
            "country": c.country,
        }
        for c in companies
    ]
    return pd.DataFrame(rows)


def splink_clusters(companies: list[Company], threshold: float = 0.9, seed: int = 7) -> dict[str, str]:
    import splink.comparison_library as cl
    from splink import Linker, SettingsCreator, block_on
    from splink.backends.duckdb import DuckDBAPI

    logging.getLogger("splink").setLevel(
        logging.ERROR
    )  # "unable to train m value" notes are expected on sparse columns
    db = DuckDBAPI()
    sdf = db.register(to_frame(companies), table_name="companies")
    settings = SettingsCreator(
        link_type="dedupe_only",
        comparisons=[
            cl.JaroWinklerAtThresholds("name_norm", [0.95, 0.88, 0.8]),
            cl.ExactMatch("domain"),
            cl.ExactMatch("phone"),
            cl.ExactMatch("city").configure(term_frequency_adjustments=True),
            cl.ExactMatch("postcode"),
        ],
        blocking_rules_to_generate_predictions=[
            block_on("domain"),
            block_on("phone"),
            block_on("name_prefix", "country"),
            block_on("name_key"),
        ],
        retain_intermediate_calculation_columns=False,
    )
    linker = Linker(sdf, settings, log_level=logging.WARNING)
    linker.training.estimate_probability_two_random_records_match([block_on("domain")], recall=0.7)
    linker.training.estimate_u_using_random_sampling(max_pairs=2e6, seed=seed)
    linker.training.estimate_parameters_using_expectation_maximisation(block_on("name_prefix", "country"))
    linker.training.estimate_parameters_using_expectation_maximisation(block_on("domain"))
    pred = linker.inference.predict(threshold_match_probability=0.2)
    clustered = linker.clustering.cluster_pairwise_predictions_at_threshold(pred, threshold_match_probability=threshold)
    frame = clustered.as_pandas_dataframe()  # type: ignore[no-untyped-call]
    return {str(u): str(c) for u, c in zip(frame["unique_id"], frame["cluster_id"], strict=True)}


@dataclass(frozen=True)
class MatchResult:
    clusters: dict[str, str]  # uid -> cluster id
    method: str


def find_duplicates(companies: list[Company], threshold: float = 0.9) -> MatchResult:
    if len(companies) < MIN_SPLINK_ROWS:
        return MatchResult(deterministic_clusters(companies), "rules")
    try:
        return MatchResult(splink_clusters(companies, threshold), "splink")
    except Exception as e:
        if len(companies) > MAX_RULES_FALLBACK_ROWS:
            raise
        log.warning("splink failed on %d rows, falling back to rules: %s", len(companies), e)
        return MatchResult(deterministic_clusters(companies), "rules")


@dataclass(frozen=True)
class PairScores:
    precision: float
    recall: float
    f1: float
    true_pairs: int
    predicted_pairs: int


def _pairs(clusters: dict[str, str]) -> set[tuple[str, str]]:
    groups: dict[str, list[str]] = defaultdict(list)
    for uid, cid in clusters.items():
        groups[cid].append(uid)
    out: set[tuple[str, str]] = set()
    for members in groups.values():
        members.sort()
        out.update((a, b) for i, a in enumerate(members) for b in members[i + 1 :])
    return out


def pair_scores(predicted: dict[str, str], truth: dict[str, str]) -> PairScores:
    p, t = _pairs(predicted), _pairs(truth)
    tp = len(p & t)
    precision = tp / len(p) if p else 1.0
    recall = tp / len(t) if t else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return PairScores(round(precision, 4), round(recall, 4), round(f1, 4), len(t), len(p))
