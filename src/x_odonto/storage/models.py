from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Patient:
    id: int
    name: str
    slug: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class ImageRecord:
    id: int
    patient_id: int
    category: str
    modality: str
    region: str
    local: str | None
    exam_date: str | None
    file_path: str
    original_path: str | None
    created_at: str
    updated_at: str
