from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from x_odonto.core.naming import normalize_patient_name
from x_odonto.storage.image_storage import EXAM_TYPES

SUPPORTED_IMPORT_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".tif",
    ".tiff",
    ".webp",
    ".pdf",
}

_DATE_PATTERNS = [
    (re.compile(r"\b(\d{1,2})[-_. ](\d{1,2})[-_. ](\d{4})\b"), "dmy"),
    (re.compile(r"\b(\d{4})[-_. ](\d{1,2})[-_. ](\d{1,2})\b"), "ymd"),
]
_TOOTH_RE = re.compile(r"\b(?:dente|dentes)?\s*([1-4][1-8])(?:\s*(?:e|,|-)\s*([1-4][1-8]))?", re.I)


@dataclass(frozen=True)
class ImportSuggestion:
    source_path: Path
    patient_name: str
    exam_type: str
    local: str | None
    exam_date: str | None
    confidence: str
    selected: bool = True


def scan_import_files(root: Path) -> list[Path]:
    return sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_IMPORT_EXTENSIONS
    )


def suggest_import(source_path: Path) -> ImportSuggestion:
    text = normalize_source_text(source_path)
    exam_type = infer_exam_type(text)
    exam_date = infer_date(text)
    local = infer_local(text, exam_type)
    patient_name = infer_patient_name(source_path, text)
    confidence = infer_confidence(patient_name, exam_type)
    return ImportSuggestion(
        source_path=source_path,
        patient_name=patient_name,
        exam_type=exam_type,
        local=local,
        exam_date=exam_date,
        confidence=confidence,
        selected=confidence != "baixa",
    )


def normalize_source_text(source_path: Path) -> str:
    parts = [source_path.stem, *[parent.name for parent in source_path.parents[:3]]]
    return " ".join(parts).replace("_", " ").replace("-", " ")


def infer_exam_type(text: str) -> str:
    normalized = text.lower()
    if any(token in normalized for token in ["pan", "panoramica", "panoramico", "panorâmica"]):
        return "RX Panoramico"
    if any(token in normalized for token in ["tc", "cbct", "tomografia", "tomo"]):
        return "Tomografia"
    if any(token in normalized for token in ["laudo", "relatorio", "relatório"]):
        return "Laudo"
    if any(token in normalized for token in ["pc", "periapical", "dente"]):
        return "RX Periapical"
    if any(
        token in normalized
        for token in ["foto", "impressao", "impressão", "intraoral", "extraoral"]
    ):
        return "Foto"
    if _TOOTH_RE.search(normalized):
        return "RX Periapical"
    return "Revisar"


def infer_local(text: str, exam_type: str) -> str | None:
    normalized = remove_dates(text.lower())
    teeth = []
    for match in _TOOTH_RE.finditer(normalized):
        teeth.extend(value for value in match.groups() if value)
    if teeth:
        return ", ".join(dict.fromkeys(teeth))
    if exam_type == "RX Periapical" and ("pc" in normalized or "periapical completa" in normalized):
        return "periapical completa"
    if "mandibula" in normalized or "mandíbula" in normalized:
        return "mandíbula"
    if "maxila" in normalized:
        return "maxila"
    if "impressao" in normalized or "impressão" in normalized:
        return "impressão"
    return None


def infer_date(text: str) -> str | None:
    for pattern, order in _DATE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        values = [int(value) for value in match.groups()]
        try:
            if order == "dmy":
                date = datetime(values[2], values[1], values[0])
            else:
                date = datetime(values[0], values[1], values[2])
        except ValueError:
            continue
        return date.strftime("%Y-%m-%d")
    return None


def remove_dates(text: str) -> str:
    cleaned = text
    for pattern, _order in _DATE_PATTERNS:
        cleaned = pattern.sub(" ", cleaned)
    return cleaned


def infer_patient_name(source_path: Path, text: str) -> str:
    stem = source_path.stem.replace("_", " ").replace("-", " ")
    stem = re.sub(r"\bdentes?\s*[1-4][1-8](?:\s*(?:e|,|-)\s*[1-4][1-8])*", " ", stem, flags=re.I)
    stem = re.sub(r"\b[1-4][1-8](?:\s*(?:e|,|-)\s*[1-4][1-8])+\b", " ", stem, flags=re.I)
    cleaned = re.sub(r"\b\d{1,4}([-/_. ]\d{1,2}){0,2}\b", " ", stem)
    cleaned = re.sub(
        r"\b(pc|pan|panoramica|panoramico|periapical|completa|tc|cbct|tomografia|"
        r"tomo|foto|impressao|impressão|inicial|final|controle|dente|dentes|laudo)\b",
        " ",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(r"\([^)]*\)", " ", cleaned)
    cleaned = normalize_patient_name(cleaned)
    if len(cleaned.split()) >= 2:
        return cleaned.title()
    parent_name = source_path.parent.name.replace("_", " ").replace("-", " ")
    parent_name = normalize_patient_name(parent_name)
    return parent_name.title() if len(parent_name.split()) >= 2 else ""


def infer_confidence(patient_name: str, exam_type: str) -> str:
    if not patient_name or exam_type not in EXAM_TYPES:
        return "baixa"
    return "alta"


def update_suggestion(
    suggestion: ImportSuggestion,
    *,
    patient_name: str,
    exam_type: str,
    local: str | None,
    exam_date: str | None,
    selected: bool,
) -> ImportSuggestion:
    return replace(
        suggestion,
        patient_name=normalize_patient_name(patient_name).title(),
        exam_type=exam_type,
        local=normalize_patient_name(local) if local else None,
        exam_date=exam_date or None,
        selected=selected,
    )
