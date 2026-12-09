"""SQLite lưu trữ cục bộ, WAL và giao dịch ngắn."""

from __future__ import annotations

import sqlite3
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
    ip TEXT PRIMARY KEY,
    hostname TEXT,
    mac TEXT,
    state TEXT NOT NULL DEFAULT 'unknown',
    last_seen TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY,
    ip TEXT NOT NULL,
    observed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    state TEXT NOT NULL,
    latency_ms REAL,
    detail TEXT,
    FOREIGN KEY(ip) REFERENCES devices(ip)
);
CREATE INDEX IF NOT EXISTS ix_observations_ip_time ON observations(ip, observed_at);
"""


class Database:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, timeout=5)
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.executescript(SCHEMA)
        self.connection.commit()

    def record(self, ip: str, state: str, latency_ms: float | None = None, detail: str | None = None,
               hostname: str | None = None, mac: str | None = None) -> None:
        with self.connection:
            self.connection.execute(
                "INSERT INTO devices(ip,state,last_seen,hostname,mac) VALUES(?,?,CASE WHEN ?='online' THEN CURRENT_TIMESTAMP END,?,?) "
                "ON CONFLICT(ip) DO UPDATE SET state=excluded.state, "
                "last_seen=CASE WHEN excluded.state='online' THEN CURRENT_TIMESTAMP ELSE devices.last_seen END, "
                "hostname=COALESCE(excluded.hostname,devices.hostname), mac=COALESCE(excluded.mac,devices.mac), "
                "updated_at=CURRENT_TIMESTAMP",
                (ip, state, state, hostname, mac),
            )
            self.connection.execute(
                "INSERT INTO observations(ip,state,latency_ms,detail) VALUES(?,?,?,?)",
                (ip, state, latency_ms, detail),
            )

    def close(self) -> None:
        self.connection.close()

    def devices(self) -> list[tuple]:
        return self.connection.execute(
            "SELECT ip,hostname,mac,state,last_seen,updated_at FROM devices ORDER BY ip"
        ).fetchall()

    def history(self, ip: str) -> list[tuple]:
        return self.connection.execute(
            "SELECT observed_at,state,latency_ms,detail FROM observations "
            "WHERE ip=? ORDER BY id DESC LIMIT 100", (ip,)
        ).fetchall()

    def prune(self, days: int = 30) -> None:
        if days < 1:
            raise ValueError("Retention must be positive")
        with self.connection:
            self.connection.execute(
                "DELETE FROM observations WHERE observed_at < datetime('now', ?)",
                (f"-{days} days",),
            )
