"""SQLite storage for validated canonical records.

This store does not know how a record was fetched or mapped. Each field on a
validated record becomes its own column.
"""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Sequence
from pathlib import Path
from typing import Any


class SqliteRecordStore:
    """Append validated records to a local SQLite table."""

    def __init__(self, path: str | Path) -> None:
        self._path = str(path)

    async def put(
        self,
        integration_id: str,
        execution_id: str,
        records: Sequence[dict[str, Any]],
    ) -> None:
        await asyncio.to_thread(self._put_sync, integration_id, execution_id, records)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._path)
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS canonical_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                integration_id TEXT NOT NULL,
                execution_id TEXT NOT NULL,
                position INTEGER NOT NULL
            )
            """
        )
        return connection

    def _put_sync(
        self,
        integration_id: str,
        execution_id: str,
        records: Sequence[dict[str, Any]],
    ) -> None:
        if not records:
            return
        field_names = list(dict.fromkeys(key for record in records for key in record))
        columns = ["integration_id", "execution_id", "position", *field_names]
        placeholders = ", ".join("?" for _ in columns)
        quoted_columns = ", ".join(_quote(name) for name in columns)
        with self._connect() as connection:
            _ensure_columns(connection, field_names)
            connection.executemany(
                f"INSERT INTO canonical_records ({quoted_columns}) VALUES ({placeholders})",
                [
                    (integration_id, execution_id, position, *(record.get(name) for name in field_names))
                    for position, record in enumerate(records)
                ],
            )


def _ensure_columns(connection: sqlite3.Connection, field_names: list[str]) -> None:
    existing = {
        row[1]
        for row in connection.execute("PRAGMA table_info(canonical_records)")
    }
    for name in field_names:
        if name not in existing:
            connection.execute(
                f"ALTER TABLE canonical_records ADD COLUMN {_quote(name)} TEXT"
            )


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'
