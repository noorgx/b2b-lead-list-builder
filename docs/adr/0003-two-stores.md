# 3. SQLite for control, DuckDB per run for data

Date: 2026-12-13. Status: accepted.

## Context
The API and the worker are separate processes. Dedupe and export scan whole columns.

## Decision
- Control store: SQLite in WAL mode (runs, suppression list). Safe for several processes.
- Run store: one DuckDB file per run, written only by the worker. Raw records upsert on `source:source_id`, the crawl queue and page cache live next to the data, leads are rebuilt from it.
- Queue: Huey on SQLite (3 retries, 60 s delay). No Redis to run.

## Consequences
- One VM, no database server. Backups are file copies of `/data`.
- A run id is a hash of its config: resubmitting resumes the same run file.
- Moving to Postgres + a real broker is an option once several workers on several machines are needed.
