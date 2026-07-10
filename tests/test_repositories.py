from pathlib import Path

import pytest

from x_odonto.storage.database import initialize_database
from x_odonto.storage.repositories import (
    DuplicatePatientError,
    create_patient,
    delete_image,
    find_patient_by_slug,
    list_images_for_patient,
    list_patients,
    register_image,
    update_image,
)


def test_create_and_find_patient(tmp_path: Path) -> None:
    database_path = tmp_path / "x_odonto.sqlite"
    initialize_database(database_path)

    patient = create_patient(database_path, "  Ari   Andrade do Nascimento ")

    assert patient.name == "Ari Andrade do Nascimento"
    assert patient.slug == "ari_andrade_do_nascimento"
    assert find_patient_by_slug(database_path, patient.slug) == patient


def test_create_patient_rejects_duplicate_slug(tmp_path: Path) -> None:
    database_path = tmp_path / "x_odonto.sqlite"
    initialize_database(database_path)
    create_patient(database_path, "Carlos Jose")

    with pytest.raises(DuplicatePatientError):
        create_patient(database_path, "Cárlos José")


def test_list_patients_supports_name_and_slug_search(tmp_path: Path) -> None:
    database_path = tmp_path / "x_odonto.sqlite"
    initialize_database(database_path)
    create_patient(database_path, "Ari Andrade do Nascimento")
    create_patient(database_path, "Bruno Jacob Gomes Neto")

    results = list_patients(database_path, "jacob")

    assert [patient.name for patient in results] == ["Bruno Jacob Gomes Neto"]


def test_register_image_for_patient(tmp_path: Path) -> None:
    database_path = tmp_path / "x_odonto.sqlite"
    initialize_database(database_path)
    patient = create_patient(database_path, "Daiane Xavier")

    image = register_image(
        database_path,
        patient_id=patient.id,
        category="tomografia",
        modality="cbct",
        region="total",
        local="mandibula",
        exam_date="2024-11-15",
        file_path=(
            tmp_path
            / "pacientes"
            / patient.slug
            / "tomografia"
            / "cbct"
            / "total"
            / "2024-11-15.jpg"
        ),
        original_path=tmp_path / "entrada" / "daiane.pdf",
    )

    assert image.patient_id == patient.id
    assert image.category == "tomografia"
    assert image.local == "mandibula"
    assert list_images_for_patient(database_path, patient.id) == [image]


def test_delete_image_returns_removed_record(tmp_path: Path) -> None:
    database_path = tmp_path / "x_odonto.sqlite"
    initialize_database(database_path)
    patient = create_patient(database_path, "Daiane Xavier")
    image = register_image(
        database_path,
        patient_id=patient.id,
        category="tomografia",
        modality="cbct",
        region="total",
        file_path=tmp_path / "2024-11-15.jpg",
    )

    removed = delete_image(database_path, image.id)

    assert removed == image
    assert list_images_for_patient(database_path, patient.id) == []


def test_update_image_changes_existing_record(tmp_path: Path) -> None:
    database_path = tmp_path / "x_odonto.sqlite"
    initialize_database(database_path)
    patient = create_patient(database_path, "Ari Andrade")
    image = register_image(
        database_path,
        patient_id=patient.id,
        category="foto",
        modality="geral",
        region="geral",
        file_path=tmp_path / "foto.jpg",
    )

    updated = update_image(
        database_path,
        image_id=image.id,
        category="rx_periapical",
        modality="geral",
        region="geral",
        local="11",
        exam_date="2025-03-10",
        file_path=tmp_path / "rx_periapical" / "2025-03-10.jpeg",
        original_path=tmp_path / "foto.jpg",
    )

    assert updated.id == image.id
    assert updated.category == "rx_periapical"
    assert updated.local == "11"
    assert updated.original_path == str(tmp_path / "foto.jpg")
