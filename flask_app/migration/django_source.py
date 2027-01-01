"""Read-only SQLite access to a legacy Django database."""

import sqlite3
from urllib.parse import quote


class DjangoSource:
    def __init__(self, path):
        self.path = str(path)
        uri = f"file:{quote(self.path.replace(chr(92), '/'), safe='/:')}?mode=ro"
        self.connection = sqlite3.connect(uri, uri=True)
        self.connection.row_factory = sqlite3.Row

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def has_table(self, name: str) -> bool:
        row = self.connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
        return row is not None

    def tables(self):
        rows = self.connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        return [row["name"] for row in rows]

    def columns(self, table: str):
        if not self.has_table(table):
            return []
        rows = self.connection.execute(f'PRAGMA table_info("{table}")').fetchall()
        return [row["name"] for row in rows]

    def rows(self, table: str):
        if not self.has_table(table):
            return []
        cursor = self.connection.execute(f'SELECT * FROM "{table}"')
        return [dict(row) for row in cursor.fetchall()]

    def count(self, table: str) -> int:
        if not self.has_table(table):
            return 0
        return int(
            self.connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        )
