from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA_VERSION = 2


def connect_database(database_path: Path) -> sqlite3.Connection:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(database_path: Path) -> None:
    with managed_connection(database_path) as connection:
        current_version = get_schema_version(connection)
        if current_version == 0:
            apply_schema_v1(connection)
            apply_schema_v2(connection)
            set_schema_version(connection, SCHEMA_VERSION)
        elif current_version == 1:
            apply_schema_v2(connection)
            set_schema_version(connection, SCHEMA_VERSION)
        elif current_version > SCHEMA_VERSION:
            raise RuntimeError(
                "O banco de dados foi criado por uma versao mais nova do X-Odonto."
            )


def get_schema_version(connection: sqlite3.Connection) -> int:
    row = connection.execute("PRAGMA user_version").fetchone()
    return int(row[0])


def set_schema_version(connection: sqlite3.Connection, version: int) -> None:
    connection.execute(f"PRAGMA user_version = {version}")


@contextmanager
def managed_connection(database_path: Path) -> Iterator[sqlite3.Connection]:
    connection = connect_database(database_path)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def apply_schema_v1(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE patients (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            slug TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX idx_patients_name ON patients(name);

        CREATE TABLE images (
            id INTEGER PRIMARY KEY,
            patient_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            modality TEXT NOT NULL,
            region TEXT NOT NULL,
            local TEXT,
            exam_date TEXT,
            file_path TEXT NOT NULL UNIQUE,
            original_path TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
        );

        CREATE INDEX idx_images_patient_id ON images(patient_id);
        CREATE INDEX idx_images_exam_date ON images(exam_date);
        """
    )


def apply_schema_v2(connection: sqlite3.Connection) -> None:
    columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(images)").fetchall()
    }
    if "local" not in columns:
        connection.execute("ALTER TABLE images ADD COLUMN local TEXT")
