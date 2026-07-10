from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from x_odonto.core.config import AppConfig
from x_odonto.core.naming import slugify_text
from x_odonto.storage.models import ImageRecord, Patient
from x_odonto.storage.repositories import register_image

_VALID_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DEFAULT_EXTENSION = ".jpg"
DEFAULT_DETAIL = "geral"

EXAM_TYPES = [
    "RX Periapical",
    "RX Panoramico",
    "Tomografia",
    "Foto",
    "Laudo",
]

EXAM_TYPE_LABELS = {slugify_text(exam_type): exam_type for exam_type in EXAM_TYPES}
RX_PERIAPICAL_SLUG = "rx_periapical"


@dataclass(frozen=True)
class ImageClassification:
    exam_type: str
    exam_date: str | None = None
    local: str | None = None

    @property
    def category_slug(self) -> str:
        return slugify_text(self.exam_type, error_message="O tipo e obrigatorio.")

    @property
    def normalized_local(self) -> str | None:
        local = self.local.strip() if self.local else ""
        return local or None

    @property
    def modality_slug(self) -> str:
        return DEFAULT_DETAIL

    @property
    def region_slug(self) -> str:
        return DEFAULT_DETAIL

    @property
    def date_part(self) -> str:
        if self.exam_date is None:
            return "sem_data"
        if not _VALID_DATE_RE.match(self.exam_date):
            raise ValueError("A data do exame deve usar o formato YYYY-MM-DD.")
        return self.exam_date

    def validate(self) -> None:
        _ = self.category_slug
        _ = self.date_part
        if self.category_slug == RX_PERIAPICAL_SLUG and self.normalized_local is None:
            raise ValueError("Local e obrigatorio para RX Periapical.")


def store_patient_image(
    config: AppConfig,
    *,
    patient: Patient,
    source_path: Path,
    classification: ImageClassification,
) -> ImageRecord:
    if not source_path.is_file():
        raise FileNotFoundError(f"Arquivo de origem nao encontrado: {source_path}")
    classification.validate()

    destination_dir = build_destination_dir(config, patient, classification)
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination_path = next_available_path(
        destination_dir / build_destination_filename(source_path, classification)
    )

    shutil.copy2(source_path, destination_path)

    try:
        return register_image(
            config.database_path,
            patient_id=patient.id,
            category=classification.category_slug,
            modality=classification.modality_slug,
            region=classification.region_slug,
            exam_date=classification.exam_date,
            local=classification.normalized_local,
            file_path=destination_path,
            original_path=source_path,
        )
    except Exception:
        destination_path.unlink(missing_ok=True)
        raise


def build_destination_dir(
    config: AppConfig,
    patient: Patient,
    classification: ImageClassification,
) -> Path:
    return config.patients_dir / patient.slug / classification.category_slug


def build_destination_filename(
    source_path: Path,
    classification: ImageClassification,
) -> str:
    extension = source_path.suffix.lower() or _DEFAULT_EXTENSION
    return f"{classification.date_part}{extension}"


def next_available_path(path: Path) -> Path:
    if not path.exists():
        return path

    for index in range(2, 10_000):
        candidate = path.with_name(f"{path.stem}_{index}{path.suffix}")
        if not candidate.exists():
            return candidate

    raise RuntimeError(f"Nao foi possivel gerar um nome livre para {path}.")


def exam_type_label(exam_type_slug: str) -> str:
    return EXAM_TYPE_LABELS.get(exam_type_slug, exam_type_slug.replace("_", " ").title())
