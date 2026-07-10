import sqlite3
from pathlib import Path

from x_odonto.storage.database import initialize_database


def test_initialize_database_migrates_v1_to_v2_with_local_column(tmp_path: Path) -> None:
    database_path = tmp_path / "x_odonto.sqlite"
    connection = sqlite3.connect(database_path)
    connection.executescript(
        """
        CREATE TABLE patients (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            slug TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE images (
            id INTEGER PRIMARY KEY,
            patient_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            modality TEXT NOT NULL,
            region TEXT NOT NULL,
            exam_date TEXT,
            file_path TEXT NOT NULL UNIQUE,
            original_path TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
        );

        INSERT INTO patients (id, name, slug)
        VALUES (1, 'Ari Andrade', 'ari_andrade');

        INSERT INTO images (patient_id, category, modality, region, file_path)
        VALUES (1, 'rx_periapical', 'geral', 'geral', '/tmp/rx.jpg');

        PRAGMA user_version = 1;
        """
    )
    connection.commit()
    connection.close()

    initialize_database(database_path)

    connection = sqlite3.connect(database_path)
    columns = {row[1] for row in connection.execute("PRAGMA table_info(images)").fetchall()}
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    local = connection.execute("SELECT local FROM images").fetchone()[0]
    connection.close()

    assert "local" in columns
    assert version == 2
    assert local is None
