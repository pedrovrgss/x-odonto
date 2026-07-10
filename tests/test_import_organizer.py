from pathlib import Path

from x_odonto.storage.import_organizer import scan_import_files, suggest_import


def test_scan_import_files_is_recursive(tmp_path: Path) -> None:
    image = tmp_path / "a" / "b" / "rx.jpg"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"img")
    ignored = tmp_path / "nota.txt"
    ignored.write_text("x", encoding="utf-8")

    assert scan_import_files(tmp_path) == [image]


def test_suggest_import_detects_periapical_teeth_and_date() -> None:
    suggestion = suggest_import(
        Path("Bruno_Jacob_Gomes_Neto_dente45_e_46_Inicial_28-05-2026.jpg")
    )

    assert suggestion.patient_name == "Bruno Jacob Gomes Neto"
    assert suggestion.exam_type == "RX Periapical"
    assert suggestion.local == "45, 46"
    assert suggestion.exam_date == "2026-05-28"
    assert suggestion.confidence == "alta"


def test_suggest_import_marks_unknown_type_for_review() -> None:
    suggestion = suggest_import(Path("Delmaria Hummel Aguiar Paes.jpg"))

    assert suggestion.patient_name == "Delmaria Hummel Aguiar Paes"
    assert suggestion.exam_type == "Revisar"
    assert suggestion.selected is False
