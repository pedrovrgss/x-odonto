from __future__ import annotations

import re
import unicodedata

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_UNDERSCORE_RE = re.compile(r"_+")


def normalize_patient_name(name: str) -> str:
    return " ".join(name.strip().split())


def slugify_patient_name(name: str) -> str:
    normalized = normalize_patient_name(name)
    return slugify_text(
        normalized,
        error_message="O nome do paciente precisa conter letras ou numeros.",
    )


def slugify_text(
    text: str,
    *,
    error_message: str = "O texto precisa conter letras ou numeros.",
) -> str:
    ascii_name = (
        unicodedata.normalize("NFKD", text.strip())
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )
    slug = _NON_ALNUM_RE.sub("_", ascii_name)
    slug = _UNDERSCORE_RE.sub("_", slug).strip("_")
    if not slug:
        raise ValueError(error_message)
    return slug
