"""SQLite-backed checkpoint store.

The store knows nothing about HTTP. Callers persist opaque JSON values.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path
from typing import Any


class SqliteCheckpointStore:
    """Persist checkpoint values in a local SQLite file."""

    def __init__(self, path: str | Path) -> None:
        self._path = str(path)

    async def get(self, integration_id: str, key: str) -> Any | None:
        return await asyncio.to_thread(self._get_sync, integration_id, key)

    async def set(self, integration_id: str, key: str, value: Any) -> None:
        await asyncio.to_thread(self._set_sync, integration_id, key, value)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._path)
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS checkpoints (
                integration_id TEXT NOT NULL,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                PRIMARY KEY (integration_id, key)
            )
            """
        )
        return connection

    def _get_sync(self, integration_id: str, key: str) -> Any | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT value FROM checkpoints
                WHERE integration_id = ? AND key = ?
                """,
                (integration_id, key),
            ).fetchone()
        if row is None:
            return None
        loaded: Any = json.loads(row[0])
        return loaded

    def _set_sync(self, integration_id: str, key: str, value: Any) -> None:
        encoded = json.dumps(value)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO checkpoints (integration_id, key, value)
                VALUES (?, ?, ?)
                ON CONFLICT (integration_id, key) DO UPDATE SET value = excluded.value
                """,
                (integration_id, key, encoded),
            )
