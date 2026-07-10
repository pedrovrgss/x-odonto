import pytest

from x_odonto.core.naming import normalize_patient_name, slugify_patient_name


def test_normalize_patient_name_collapses_spaces() -> None:
    assert normalize_patient_name("  Ari   Andrade  do Nascimento ") == "Ari Andrade do Nascimento"


def test_slugify_patient_name_removes_accents_and_symbols() -> None:
    assert slugify_patient_name("Cárlos José Pereira Antunes") == "carlos_jose_pereira_antunes"


def test_slugify_patient_name_rejects_empty_result() -> None:
    with pytest.raises(ValueError):
        slugify_patient_name("  !!!  ")
