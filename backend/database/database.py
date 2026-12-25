"""A small, thread-safe layer over SQLite. The monitor threads and the API share it."""

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .models import SCHEMA


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _decode(row: sqlite3.Row) -> dict:
    """Turns a column such as files_json into a value under the name files."""
    result = {}
    for key in row.keys():
        if key.endswith("_json"):
            result[key.removesuffix("_json")] = json.loads(row[key]) if row[key] is not None else None
        else:
            result[key] = row[key]
    return result


def _encode(values: dict) -> dict:
    return {k: json.dumps(v, ensure_ascii=False) if k.endswith("_json") and v is not None else v for k, v in values.items()}


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._depth = 0
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Either everything inside is saved, or nothing."""
        with self._lock:
            if self._depth == 0:
                self._db.execute("BEGIN IMMEDIATE")
            self._depth += 1
            try:
                yield
            except BaseException:
                self._depth -= 1
                if self._depth == 0:
                    self._db.execute("ROLLBACK")
                raise
            self._depth -= 1
            if self._depth == 0:
                self._db.execute("COMMIT")

    def all(self, sql: str, *args: Any) -> list[dict]:
        with self._lock:
            return [_decode(row) for row in self._db.execute(sql, args).fetchall()]

    def one(self, sql: str, *args: Any) -> dict | None:
        with self._lock:
            row = self._db.execute(sql, args).fetchone()
        return _decode(row) if row else None

    def value(self, sql: str, *args: Any) -> Any:
        with self._lock:
            row = self._db.execute(sql, args).fetchone()
        return row[0] if row else None

    def insert(self, table: str, **values: Any) -> int:
        values = _encode(values)
        sql = f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})"
        with self._lock:
            return int(self._db.execute(sql, tuple(values.values())).lastrowid or 0)

    def update(self, table: str, row_id: int, **values: Any) -> None:
        values = _encode(values)
        with self._lock:
            self._db.execute(f"UPDATE {table} SET {', '.join(f'{k} = ?' for k in values)} WHERE id = ?", (*values.values(), row_id))

    def run(self, sql: str, *args: Any) -> None:
        with self._lock:
            self._db.execute(sql, args)
