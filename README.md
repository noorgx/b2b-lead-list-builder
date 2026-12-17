# B2B Lead List Builder: company and contact lists from public, licensed sources

Showcase project. Collect, crawl company sites, remove duplicates, validate emails, score against an ideal customer profile, export to Excel. Tests and benchmarks use synthetic data and fake websites.

- **Sources:** OpenStreetMap (Overpass, ODbL), Wikidata (SPARQL, CC0), the client's own CSV.
- **Dedupe:** Splink on DuckDB, F1 0.974 on 93,953 records in 5.0 s.
- **Crawl:** 455 sites/min on 300 fake sites, robots.txt respected, 1 req/s per host.
- **Score:** 0 to 100 from ICP rules, with reasons.
- **Export:** Excel (Leads, Emails, Sources and licenses, Data dictionary, GDPR notes, Run) and CSV.

![Leads sheet: score, best email and status, phones in E.164, merged-record count, source per lead](docs/screenshots/01-leads.png)

## Results

| What | Result |
|---|---|
| Tests | **64** passing: unit, crawler against fake sites, sources, end-to-end run, API, real Chromium |
| Dedupe, 1,856 records | precision **1.000**, recall 0.965, F1 0.982 |
| Dedupe, 18,817 records | precision **0.999**, recall 0.959, F1 0.979, 2.1 s |
| Dedupe, 93,953 records | precision **0.996**, recall 0.953, F1 0.974, 5.0 s |
| Same 93,953 with plain rules | precision **0.096**: why Splink ([ADR 2](docs/adr/0002-splink-for-matching.md)) |
| Crawl, 300 fake sites, 4 pages each | **455 sites/min** at 0.25 s per-host delay, 8 sites at a time |
| Hosting | one Hetzner cx22 VM, about **5 EUR a month** |

Benchmarks: `uv run python bench/bench.py` on a laptop (Windows, Python 3.13). Results in [bench/results.json](bench/results.json). CI fails if dedupe F1 on 10,000 synthetic companies drops below 0.95.

## What testing found

1. **Plain rules do not scale for matching.** On 93,953 records they reach precision 0.096; Splink reaches 0.996 ([ADR 2](docs/adr/0002-splink-for-matching.md)).

## How it works

| Step | How |
|---|---|
| Collect | OpenStreetMap (Overpass, ODbL), Wikidata (SPARQL, CC0), the client's own CSV |
| Clean | Legal forms stripped, registrable domain, E.164 phones, postcodes, city names |
| Crawl | Home + contact, imprint, team pages; robots.txt, 1 req/s per host, retries, page cache, Playwright for JS-only sites |
| Dedupe | Splink (probabilistic record linkage) on DuckDB; rules for small lists |
| Merge | One golden record per company, source kept for every field |
| Validate | Email syntax, MX record, disposable and free-mail lists, role vs personal, opt-out list |
| Score | 0 to 100 from ICP rules (country, industry, keywords, size, email, phone, website), with reasons |
| Export | Excel (Leads, Emails, Sources and licenses, Data dictionary, GDPR notes, Run) and CSV |

Design:
- Pure core (normalize, emails, extract, merge, scoring) with I/O at the edges (sources, crawler, browser, stores). One composition point: `pipeline.Deps`.
- Idempotent runs: run id = hash of the config; raw records upsert on `source:source_id`; finished sites are not crawled again.
- Durable crawl queue with retries and dead letters (`leadlist dead-letters --requeue`).
- Contract: [openapi.json](openapi.json), generated from the routes, checked in CI. Errors as RFC 9457 problem JSON.
- API key auth (constant-time compare), Prometheus metrics, health check.
- Ethics: no CAPTCHA or bot-protection bypass, no logins, no SMTP probing ([ADR 4](docs/adr/0004-email-checks-without-smtp.md)).
- GDPR: provenance, suppression list, retention date per row, personal emails labelled ([ADR 5](docs/adr/0005-gdpr-by-design.md)).

Repo map:

| Path | What |
|---|---|
| `src/leadlist/` | pipeline, sources, crawler, dedupe, merge, scoring, export, API, CLI, worker |
| `tests/` | unit and integration tests, fake sites (`tests/fakes.py`) |
| `bench/` | benchmark script and results |
| `examples/` | run configs and a sample CSV |
| `deploy/` | Terraform (Hetzner), Prometheus |
| `docs/adr/` | decisions with sources |

## Screenshots

Demo run on synthetic data (`uv run python scripts/demo_run.py`, no network): 204 input rows with duplicate variants and fake company websites, through the real pipeline. 164 leads, 143 sites crawled, 7 dead sites retried then dead-lettered, 429 pages fetched, 133 leads with a validated email. Sheets are rendered from the generated `leads.xlsx`.

<!-- gallery:screenshots:start -->
5 screenshots from local runs (showcase, not client data).

<table>
<tr><td width="50%" valign="top"><a href="docs/screenshots/01-leads.png"><img src="docs/screenshots/01-leads.png" alt="Leads sheet: score, best email and status, phones in E.164, merged-record count, source per lead"></a><br><sub>Leads sheet: score, best email and status, phones in E.164, merged-record count, source per lead</sub></td><td width="50%" valign="top"><a href="docs/screenshots/02-emails.png"><img src="docs/screenshots/02-emails.png" alt="Emails sheet: 399 addresses, role vs personal, on-domain check"></a><br><sub>Emails sheet: 399 addresses, role vs personal, on-domain check</sub></td></tr>
<tr><td width="50%" valign="top"><a href="docs/screenshots/04-dictionary.png"><img src="docs/screenshots/04-dictionary.png" alt="Data dictionary shipped inside every export"></a><br><sub>Data dictionary shipped inside every export</sub></td><td width="50%" valign="top"><a href="docs/screenshots/05-gdpr.png"><img src="docs/screenshots/05-gdpr.png" alt="GDPR notes: lawful basis, opt-outs, retention, count of personal emails"></a><br><sub>GDPR notes: lawful basis, opt-outs, retention, count of personal emails</sub></td></tr>
<tr><td width="50%" valign="top"><a href="docs/screenshots/07-api.png"><img src="docs/screenshots/07-api.png" alt="API: runs, export, suppressions, metrics"></a><br><sub>API: runs, export, suppressions, metrics</sub></td></tr>
</table>
<!-- gallery:screenshots:end -->

## Architecture

<!-- gallery:architecture:start -->
Nine draw.io diagrams; source in `docs/diagrams/architecture.drawio`. Click for full size.

<table>
<tr><td width="33%" valign="top"><a href="docs/diagrams/1-context.png"><img src="docs/diagrams/1-context.png" alt="1. System context"></a><br><sub>1. System context</sub></td><td width="33%" valign="top"><a href="docs/diagrams/2-containers.png"><img src="docs/diagrams/2-containers.png" alt="2. Containers"></a><br><sub>2. Containers</sub></td><td width="33%" valign="top"><a href="docs/diagrams/3-deployment.png"><img src="docs/diagrams/3-deployment.png" alt="3. Deployment"></a><br><sub>3. Deployment</sub></td></tr>
<tr><td width="33%" valign="top"><a href="docs/diagrams/4-data-flow.png"><img src="docs/diagrams/4-data-flow.png" alt="4. Data flow"></a><br><sub>4. Data flow</sub></td><td width="33%" valign="top"><a href="docs/diagrams/5-sequence.png"><img src="docs/diagrams/5-sequence.png" alt="5. Sequence: crawl one site"></a><br><sub>5. Sequence: crawl one site</sub></td><td width="33%" valign="top"><a href="docs/diagrams/6-use-cases.png"><img src="docs/diagrams/6-use-cases.png" alt="6. Use cases"></a><br><sub>6. Use cases</sub></td></tr>
<tr><td width="33%" valign="top"><a href="docs/diagrams/7-modules.png"><img src="docs/diagrams/7-modules.png" alt="7. Modules"></a><br><sub>7. Modules</sub></td><td width="33%" valign="top"><a href="docs/diagrams/8-data-model.png"><img src="docs/diagrams/8-data-model.png" alt="8. ERD"></a><br><sub>8. ERD</sub></td><td width="33%" valign="top"><a href="docs/diagrams/9-state-machines.png"><img src="docs/diagrams/9-state-machines.png" alt="9. States"></a><br><sub>9. States</sub></td></tr>
</table>
<!-- gallery:architecture:end -->

## Run it

```bash
uv sync && uv run playwright install chromium
uv run leadlist run examples/clean-my-list.yaml --no-crawl   # data/<run_id>/leads.xlsx
uv run leadlist run examples/berlin-coffee.yaml              # OSM + crawl, polite: takes a while
uv run leadlist suppress jane@example.com                     # opt-out
uv run leadlist bench --companies 10000                       # dedupe accuracy
```

API and worker:

```bash
cp .env.example .env && docker compose up -d
curl -X POST localhost:8000/v1/runs -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
  -d '{"name":"berlin","overpass_areas":["DE-BE"],"icp":{"countries":["DE"]}}'
```

Tests: `uv run pytest`. Deploy: [docs/runbook.md](docs/runbook.md).

## Cloud version

Terraform for Hetzner (`deploy/`): one cx22 VM, about 5 EUR a month. Steps: [docs/runbook.md](docs/runbook.md).

## Decisions

<!-- gallery:decisions:start -->
- [1. Public, licensed sources only](docs/adr/0001-public-licensed-sources.md)
- [2. Splink for entity matching](docs/adr/0002-splink-for-matching.md)
- [3. SQLite for control, DuckDB per run for data](docs/adr/0003-two-stores.md)
- [4. Email checks without SMTP probing](docs/adr/0004-email-checks-without-smtp.md)
- [5. GDPR built into the data, not a footnote](docs/adr/0005-gdpr-by-design.md)
- [6. Crawler: plain HTTP first, browser only for JavaScript shells](docs/adr/0006-crawler-politeness.md)
<!-- gallery:decisions:end -->

## Limits

- Tests and benchmarks use synthetic data and fake websites; no live crawl numbers.
- No CAPTCHA or bot-protection bypass, no logins, no SMTP probing.
