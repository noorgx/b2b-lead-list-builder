# 2. Splink for entity matching

Date: 2026-12-13. Status: accepted.

## Context
The same company shows up with different names ("ACME GmbH", "Acme Roasters"), website forms and phone formats across sources.

## Options compared on synthetic data with known duplicates (bench/results.json)
| Records | Splink precision / recall / F1 | Rules precision / recall / F1 |
|---|---|---|
| 1,856 | 1.000 / 0.965 / 0.982 | 0.925 / 0.966 / 0.945 |
| 18,817 | 0.999 / 0.959 / 0.979 | 0.507 / 0.957 / 0.663 |
| 93,953 | 0.996 / 0.953 / 0.974 (5.0 s) | 0.096 / 0.961 / 0.175 |

Also considered: dedupe.io library (needs labelled pairs from a human for each dataset), plain fuzzy matching with RapidFuzz (same weakness as the rules: no weights per field).

## Decision
Splink 5 (Fellegi-Sunter model, DuckDB backend). Blocking on domain, phone, name prefix + country, and sorted name tokens. Comparisons: Jaro-Winkler on the name, exact on domain, phone, city (term-frequency adjusted) and postcode. Parameters learned by EM, no labels needed. Below 200 records, rules are used (EM cannot train). Above 2,000 records a Splink failure stops the run instead of falling back to rules.

## Consequences
- CI fails if F1 on 10,000 synthetic companies drops below 0.95.
- Splink 5 needs inputs registered with `DuckDBAPI.register()` (changed from Splink 4).
- Source: [Splink docs](https://moj-analytical-services.github.io/splink/).
