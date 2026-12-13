# Runbook

## Deploy
1. `cd deploy/terraform`, copy `terraform.tfvars.example` to `terraform.tfvars`, `export TF_VAR_hcloud_token=...`, `terraform init && terraform apply`.
2. Point the API domain at `server_ipv4`.
3. Copy the repo to `/opt/leadlist`, write `.env` from `.env.example` (keys from the password manager).
4. `docker compose up -d`. Check: `curl https://<api_domain>/healthz`.

## A run failed
1. `GET /v1/runs/{id}`: `error` and `step` say where.
2. Source API down (Overpass, Wikidata): Huey retries 3 times, 60 s apart. After that, resubmit the same config: it resumes the same run.
3. Splink error on a large list: the run stops on purpose (rules would merge wrong companies). Check the input for a column full of one value, then rerun.

## Dead letters (sites the crawler gave up on)
`uv run leadlist dead-letters examples/<config>.yaml` lists domain, attempts and last error.
- `HTTP 5xx` or timeouts: requeue later with `--requeue`.
- `robots.txt disallows` or `bot protection`: leave it. Do not bypass.

## Opt-out or objection
`uv run leadlist suppress person@company.com` or `POST /v1/suppressions`. A domain blocks the whole company. Re-export: suppressed data is dropped at merge time.

## Retention
Each row has "Retain until". Delete run folders older than the policy: `data/<run_id>.duckdb` and `data/<run_id>/`.

## Backups
`/data` holds everything (SQLite control store, DuckDB run files, exports). Hetzner daily backups are on; copy `/data` off the VM weekly.
