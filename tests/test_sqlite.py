from __future__ import annotations

import sqlite3

import pytest

from news_from_ai.storage.sqlite import connect


def test_connect_enables_foreign_keys(tmp_path) -> None:
    with connect(tmp_path / "fk.db") as conn:
        conn.executescript(
            """
            CREATE TABLE parent (id INTEGER PRIMARY KEY);
            CREATE TABLE child (
                id INTEGER PRIMARY KEY,
                parent_id INTEGER NOT NULL,
                FOREIGN KEY (parent_id) REFERENCES parent(id)
            );
            """
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO child (parent_id) VALUES (42)")
