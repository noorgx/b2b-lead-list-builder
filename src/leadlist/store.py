"""Storage.

Two stores on purpose:
- Control plane (SQLite, WAL): runs and the suppression list. API and worker processes share it safely.
- Data plane (DuckDB, one file per run): raw records, crawl queue, page cache, leads. Only the worker
  writes it; DuckDB is fast for the column scans that dedupe and export need.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb

from leadlist.models import Lead, PageFacts, RawCompany, RunState, RunStatus

DATA_SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_companies (
  uid VARCHAR PRIMARY KEY, source VARCHAR NOT NULL, source_id VARCHAR NOT NULL,
  payload JSON NOT NULL, license VARCHAR NOT NULL, fetched_at TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS crawl_tasks (
  domain VARCHAR PRIMARY KEY, url VARCHAR NOT NULL,
  status VARCHAR NOT NULL DEFAULT 'pending',      -- pending | done | dead
  attempts INTEGER NOT NULL DEFAULT 0, last_error VARCHAR, updated_at TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS page_cache (
  url VARCHAR PRIMARY KEY, status INTEGER NOT NULL, body VARCHAR, fetched_at TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS site_facts (domain VARCHAR PRIMARY KEY, facts JSON NOT NULL);
CREATE TABLE IF NOT EXISTS leads (lead_id VARCHAR PRIMARY KEY, payload JSON NOT NULL);
CREATE TABLE IF NOT EXISTS clusters (uid VARCHAR PRIMARY KEY, cluster_id VARCHAR NOT NULL);
"""

CONTROL_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY, name TEXT NOT NULL, state TEXT NOT NULL, step TEXT,
  counts TEXT NOT NULL DEFAULT '{}', error TEXT, config TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS suppression (value TEXT PRIMARY KEY, reason TEXT NOT NULL, added_at TEXT NOT NULL);
"""


def now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class DataStore:
    def __init__(self, path: Path | str) -> None:
        self.con = duckdb.connect(str(path))
        self.con.execute(DATA_SCHEMA)

    def close(self) -> None:
        self.con.close()

    # ---- raw records: upsert by (source, source_id), so re-collecting never duplicates
    def upsert_raw(self, records: Iterable[RawCompany]) -> int:
        rows = [
            (f"{r.source}:{r.source_id}", r.source, r.source_id, r.model_dump_json(), r.license, now()) for r in records
        ]
        if rows:
            self.con.executemany(
                "INSERT OR REPLACE INTO raw_companies VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )
        return len(rows)

    def raw(self) -> list[RawCompany]:
        return [
            RawCompany.model_validate_json(p)
            for (p,) in self.con.execute("SELECT payload FROM raw_companies ORDER BY uid").fetchall()
        ]

    # ---- crawl queue (durable: survives restarts, dead letters kept with the error)
    def enqueue_sites(self, sites: dict[str, str]) -> int:
        if not sites:
            return 0
        before = self.count("crawl_tasks")
        self.con.executemany(
            "INSERT OR IGNORE INTO crawl_tasks (domain, url, updated_at) VALUES (?, ?, ?)",
            [(d, u, now()) for d, u in sites.items()],
        )
        return self.count("crawl_tasks") - before

    def pending_sites(self, max_attempts: int) -> list[tuple[str, str, int]]:
        return [
            (d, u, a)
            for d, u, a in self.con.execute(
                "SELECT domain, url, attempts FROM crawl_tasks WHERE status = 'pending' AND attempts < ? ORDER BY domain",
                [max_attempts],
            ).fetchall()
        ]

    def finish_site(self, domain: str, facts: PageFacts) -> None:
        self.con.execute("INSERT OR REPLACE INTO site_facts VALUES (?, ?)", [domain, facts.model_dump_json()])
        self.con.execute("UPDATE crawl_tasks SET status = 'done', updated_at = ? WHERE domain = ?", [now(), domain])

    def fail_site(self, domain: str, error: str, max_attempts: int) -> str:
        self.con.execute(
            "UPDATE crawl_tasks SET attempts = attempts + 1, last_error = ?, updated_at = ?, "
            "status = CASE WHEN attempts + 1 >= ? THEN 'dead' ELSE 'pending' END WHERE domain = ?",
            [error[:500], now(), max_attempts, domain],
        )
        row = self.con.execute("SELECT status FROM crawl_tasks WHERE domain = ?", [domain]).fetchone()
        return str(row[0]) if row else "missing"

    def dead_letters(self) -> list[tuple[str, str, int, str]]:
        return [
            tuple(r)
            for r in self.con.execute(
                "SELECT domain, url, attempts, last_error FROM crawl_tasks WHERE status = 'dead' ORDER BY domain"
            ).fetchall()
        ]

    def requeue_dead(self) -> int:
        n = len(self.dead_letters())
        self.con.execute("UPDATE crawl_tasks SET status = 'pending', attempts = 0 WHERE status = 'dead'")
        return n

    def site_facts(self) -> dict[str, PageFacts]:
        return {
            d: PageFacts.model_validate_json(f)
            for d, f in self.con.execute("SELECT domain, facts FROM site_facts").fetchall()
        }

    # ---- page cache (cache-aside, TTL)
    def cached_page(self, url: str, ttl: timedelta) -> tuple[int, str | None] | None:
        row = self.con.execute("SELECT status, body, fetched_at FROM page_cache WHERE url = ?", [url]).fetchone()
        if not row or row[2] < now() - ttl:
            return None
        return int(row[0]), row[1]

    def cache_page(self, url: str, status: int, body: str | None) -> None:
        self.con.execute("INSERT OR REPLACE INTO page_cache VALUES (?, ?, ?, ?)", [url, status, body, now()])

    # ---- clusters and leads
    def save_clusters(self, clusters: dict[str, str]) -> None:
        self.con.execute("DELETE FROM clusters")
        if clusters:
            self.con.executemany("INSERT INTO clusters VALUES (?, ?)", list(clusters.items()))

    def save_leads(self, leads: list[Lead]) -> None:
        self.con.execute("DELETE FROM leads")
        if leads:
            self.con.executemany(
                "INSERT INTO leads VALUES (?, ?)", [(lead.lead_id, lead.model_dump_json()) for lead in leads]
            )

    def leads(self) -> list[Lead]:
        return [
            Lead.model_validate_json(p)
            for (p,) in self.con.execute("SELECT payload FROM leads ORDER BY lead_id").fetchall()
        ]

    def count(self, table: str) -> int:
        if table not in {"raw_companies", "crawl_tasks", "page_cache", "site_facts", "leads", "clusters"}:
            raise ValueError(table)
        row = self.con.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608 (table name is allow-listed)
        return int(row[0]) if row else 0


class ControlStore:
    def __init__(self, path: Path | str) -> None:
        self.path = str(path)
        with self._con() as con:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript(CONTROL_SCHEMA)

    @contextmanager
    def _con(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self.path, timeout=10)
        try:
            yield con
            con.commit()
        finally:
            con.close()

    def create_run(self, run_id: str, name: str, config_json: str) -> bool:
        """True when the run is new. The same config gives the same run id (idempotent submit)."""
        with self._con() as con:
            cur = con.execute(
                "INSERT OR IGNORE INTO runs (run_id, name, state, config, updated_at) VALUES (?, ?, ?, ?, ?)",
                (run_id, name, RunState.QUEUED, config_json, now().isoformat()),
            )
            return cur.rowcount == 1

    def update_run(self, run_id: str, **fields: Any) -> None:
        if "counts" in fields:
            fields["counts"] = json.dumps(fields["counts"])
        fields["updated_at"] = now().isoformat()
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self._con() as con:
            con.execute(f"UPDATE runs SET {cols} WHERE run_id = ?", (*fields.values(), run_id))  # noqa: S608 (keys are code-defined)

    def get_run(self, run_id: str) -> RunStatus | None:
        with self._con() as con:
            row = con.execute(
                "SELECT run_id, name, state, step, counts, error FROM runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        if not row:
            return None
        return RunStatus(
            run_id=row[0], name=row[1], state=RunState(row[2]), step=row[3], counts=json.loads(row[4]), error=row[5]
        )

    def run_config(self, run_id: str) -> str | None:
        with self._con() as con:
            row = con.execute("SELECT config FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        return str(row[0]) if row else None

    def add_suppression(self, value: str, reason: str) -> None:
        with self._con() as con:
            con.execute(
                "INSERT OR REPLACE INTO suppression VALUES (?, ?, ?)",
                (value.strip().lower(), reason, now().isoformat()),
            )

    def suppressed(self) -> set[str]:
        with self._con() as con:
            return {r[0] for r in con.execute("SELECT value FROM suppression").fetchall()}
