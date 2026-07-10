from __future__ import annotations

import sqlite3
from pathlib import Path

from x_odonto.core.naming import normalize_patient_name, slugify_patient_name
from x_odonto.storage.database import managed_connection
from x_odonto.storage.models import ImageRecord, Patient


class DuplicatePatientError(ValueError):
    def __init__(self, slug: str) -> None:
        super().__init__(f"Ja existe um paciente com o identificador '{slug}'.")
        self.slug = slug


def create_patient(database_path: Path, name: str) -> Patient:
    patient_name = normalize_patient_name(name)
    if not patient_name:
        raise ValueError("O nome do paciente e obrigatorio.")

    slug = slugify_patient_name(patient_name)
    with managed_connection(database_path) as connection:
        try:
            row = connection.execute(
                """
                INSERT INTO patients (name, slug)
                VALUES (?, ?)
                RETURNING *
                """,
                (patient_name, slug),
            ).fetchone()
        except sqlite3.IntegrityError as exc:
            if "UNIQUE constraint failed: patients.slug" in str(exc):
                raise DuplicatePatientError(slug) from exc
            raise

    return _patient_from_row(row)


def get_patient(database_path: Path, patient_id: int) -> Patient | None:
    with managed_connection(database_path) as connection:
        row = connection.execute(
            "SELECT * FROM patients WHERE id = ?",
            (patient_id,),
        ).fetchone()
    return _patient_from_row(row) if row else None


def find_patient_by_slug(database_path: Path, slug: str) -> Patient | None:
    with managed_connection(database_path) as connection:
        row = connection.execute(
            "SELECT * FROM patients WHERE slug = ?",
            (slug,),
        ).fetchone()
    return _patient_from_row(row) if row else None


def list_patients(database_path: Path, search: str | None = None) -> list[Patient]:
    query = "SELECT * FROM patients"
    params: tuple[str, ...] = ()

    if search:
        query += " WHERE name LIKE ? OR slug LIKE ?"
        like = f"%{normalize_patient_name(search)}%"
        try:
            slug_search = slugify_patient_name(search)
        except ValueError:
            slug_search = ""
        slug_like = f"%{slug_search}%"
        params = (like, slug_like)

    query += " ORDER BY name COLLATE NOCASE"

    with managed_connection(database_path) as connection:
        rows = connection.execute(query, params).fetchall()
    return [_patient_from_row(row) for row in rows]


def register_image(
    database_path: Path,
    *,
    patient_id: int,
    category: str,
    modality: str,
    region: str,
    file_path: Path,
    exam_date: str | None = None,
    local: str | None = None,
    original_path: Path | None = None,
) -> ImageRecord:
    category = category.strip()
    modality = modality.strip()
    region = region.strip()
    if not category or not modality or not region:
        raise ValueError("Tipo e obrigatorio.")

    with managed_connection(database_path) as connection:
        row = connection.execute(
            """
            INSERT INTO images (
                patient_id,
                category,
                modality,
                region,
                local,
                exam_date,
                file_path,
                original_path
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING *
            """,
            (
                patient_id,
                category.strip(),
                modality.strip(),
                region.strip(),
                local.strip() if local else None,
                exam_date,
                str(file_path),
                str(original_path) if original_path else None,
            ),
        ).fetchone()
    return _image_from_row(row)


def list_images_for_patient(database_path: Path, patient_id: int) -> list[ImageRecord]:
    with managed_connection(database_path) as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM images
            WHERE patient_id = ?
            ORDER BY exam_date IS NULL, exam_date DESC, created_at DESC
            """,
            (patient_id,),
        ).fetchall()
    return [_image_from_row(row) for row in rows]


def update_image(
    database_path: Path,
    *,
    image_id: int,
    category: str,
    modality: str,
    region: str,
    file_path: Path,
    exam_date: str | None = None,
    local: str | None = None,
    original_path: Path | None = None,
) -> ImageRecord:
    category = category.strip()
    modality = modality.strip()
    region = region.strip()
    if not category or not modality or not region:
        raise ValueError("Tipo e obrigatorio.")

    with managed_connection(database_path) as connection:
        row = connection.execute(
            """
            UPDATE images
            SET
                category = ?,
                modality = ?,
                region = ?,
                local = ?,
                exam_date = ?,
                file_path = ?,
                original_path = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            RETURNING *
            """,
            (
                category,
                modality,
                region,
                local.strip() if local else None,
                exam_date,
                str(file_path),
                str(original_path) if original_path else None,
                image_id,
            ),
        ).fetchone()

    if row is None:
        raise ValueError("Imagem nao encontrada.")
    return _image_from_row(row)


def delete_image(database_path: Path, image_id: int) -> ImageRecord | None:
    with managed_connection(database_path) as connection:
        row = connection.execute(
            "SELECT * FROM images WHERE id = ?",
            (image_id,),
        ).fetchone()
        if row is None:
            return None

        connection.execute(
            "DELETE FROM images WHERE id = ?",
            (image_id,),
        )
    return _image_from_row(row)


def _patient_from_row(row) -> Patient:
    return Patient(
        id=row["id"],
        name=row["name"],
        slug=row["slug"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _image_from_row(row) -> ImageRecord:
    return ImageRecord(
        id=row["id"],
        patient_id=row["patient_id"],
        category=row["category"],
        modality=row["modality"],
        region=row["region"],
        local=row["local"],
        exam_date=row["exam_date"],
        file_path=row["file_path"],
        original_path=row["original_path"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
