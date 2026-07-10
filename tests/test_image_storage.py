import sqlite3
from pathlib import Path

import pytest

from x_odonto.core.config import ensure_app_config
from x_odonto.storage.image_storage import (
    ImageClassification,
    build_destination_dir,
    build_destination_filename,
    next_available_path,
    store_patient_image,
)
from x_odonto.storage.repositories import create_patient, register_image


def test_build_destination_dir_uses_patient_and_classification_slugs(tmp_path: Path) -> None:
    config = ensure_app_config(tmp_path / "dados")
    patient = create_patient(config.database_path, "Ari Andrade do Nascimento")
    classification = ImageClassification("RX Periapical")

    destination_dir = build_destination_dir(config, patient, classification)

    assert destination_dir == (
        config.patients_dir / "ari_andrade_do_nascimento" / "rx_periapical"
    )


def test_build_destination_filename_uses_exam_date_and_extension() -> None:
    classification = ImageClassification("RX Panoramico", "2025-06-01")

    assert build_destination_filename(Path("origem.PNG"), classification) == "2025-06-01.png"


def test_build_destination_filename_uses_sem_data_when_date_is_missing() -> None:
    classification = ImageClassification("Foto")

    assert build_destination_filename(Path("origem"), classification) == "sem_data.jpg"


def test_build_destination_filename_rejects_invalid_date() -> None:
    classification = ImageClassification("RX Periapical", "01-06-2025")

    with pytest.raises(ValueError):
        build_destination_filename(Path("origem.jpg"), classification)


def test_next_available_path_adds_numeric_suffix(tmp_path: Path) -> None:
    existing = tmp_path / "2025-03-10.jpg"
    existing.write_text("primeiro", encoding="utf-8")

    assert next_available_path(existing) == tmp_path / "2025-03-10_2.jpg"


def test_store_patient_image_copies_file_and_registers_record(tmp_path: Path) -> None:
    config = ensure_app_config(tmp_path / "dados")
    patient = create_patient(config.database_path, "Bruno Jacob Gomes Neto")
    source = tmp_path / "entrada" / "bruno.JPG"
    source.parent.mkdir()
    source.write_bytes(b"imagem")

    image = store_patient_image(
        config,
        patient=patient,
        source_path=source,
        classification=ImageClassification("RX Periapical", "2026-05-28", "45"),
    )

    destination = (
        config.patients_dir
        / "bruno_jacob_gomes_neto"
        / "rx_periapical"
        / "2026-05-28.jpg"
    )
    assert destination.read_bytes() == b"imagem"
    assert image.file_path == str(destination)
    assert image.original_path == str(source)
    assert image.local == "45"


def test_store_patient_image_does_not_overwrite_existing_file(tmp_path: Path) -> None:
    config = ensure_app_config(tmp_path / "dados")
    patient = create_patient(config.database_path, "Daiane Xavier")
    source_1 = tmp_path / "entrada" / "primeira.jpg"
    source_2 = tmp_path / "entrada" / "segunda.jpg"
    source_1.parent.mkdir()
    source_1.write_bytes(b"primeira")
    source_2.write_bytes(b"segunda")
    classification = ImageClassification("Tomografia", "2024-11-15")

    first = store_patient_image(
        config,
        patient=patient,
        source_path=source_1,
        classification=classification,
    )
    second = store_patient_image(
        config,
        patient=patient,
        source_path=source_2,
        classification=classification,
    )

    assert Path(first.file_path).name == "2024-11-15.jpg"
    assert Path(second.file_path).name == "2024-11-15_2.jpg"


def test_store_patient_image_removes_copied_file_if_database_registration_fails(
    tmp_path: Path,
) -> None:
    config = ensure_app_config(tmp_path / "dados")
    patient = create_patient(config.database_path, "Carlos Jose")
    source = tmp_path / "entrada" / "imagem.jpg"
    source.parent.mkdir()
    source.write_bytes(b"imagem")
    classification = ImageClassification("RX Panoramico", "2025-06-01")
    destination = (
        config.patients_dir
        / patient.slug
        / "rx_panoramico"
        / "2025-06-01.jpg"
    )
    register_image(
        config.database_path,
        patient_id=patient.id,
        category="rx_panoramico",
        modality="geral",
        region="geral",
        exam_date="2025-06-01",
        file_path=destination,
    )

    with pytest.raises(sqlite3.IntegrityError):
        store_patient_image(
            config,
            patient=patient,
            source_path=source,
            classification=classification,
        )

    assert not destination.exists()


def test_rx_periapical_requires_local(tmp_path: Path) -> None:
    config = ensure_app_config(tmp_path / "dados")
    patient = create_patient(config.database_path, "Ari Andrade")
    source = tmp_path / "rx.jpg"
    source.write_bytes(b"imagem")

    with pytest.raises(ValueError, match="Local"):
        store_patient_image(
            config,
            patient=patient,
            source_path=source,
            classification=ImageClassification("RX Periapical", "2025-03-10"),
        )


def test_tomografia_allows_empty_local(tmp_path: Path) -> None:
    config = ensure_app_config(tmp_path / "dados")
    patient = create_patient(config.database_path, "Daiane Xavier")
    source = tmp_path / "tomo.jpg"
    source.write_bytes(b"imagem")

    image = store_patient_image(
        config,
        patient=patient,
        source_path=source,
        classification=ImageClassification("Tomografia", "2025-03-10"),
    )

    assert image.local is None


def test_local_is_not_used_in_destination_path(tmp_path: Path) -> None:
    config = ensure_app_config(tmp_path / "dados")
    patient = create_patient(config.database_path, "Bruno Jacob")
    source = tmp_path / "rx.jpg"
    source.write_bytes(b"imagem")

    image = store_patient_image(
        config,
        patient=patient,
        source_path=source,
        classification=ImageClassification("RX Periapical", "2025-03-10", "11 12"),
    )

    assert Path(image.file_path).parent == config.patients_dir / patient.slug / "rx_periapical"
