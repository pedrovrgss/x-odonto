from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TypeAlias

from PIL import Image, ImageDraw, ImageFont

try:
    import fitz
except Exception:  # pragma: no cover - exercised only when PyMuPDF is missing.
    fitz = None

SUPPORTED_IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".jfif",
    ".tif",
    ".tiff",
    ".bmp",
    ".webp",
}

CropBox: TypeAlias = tuple[int, int, int, int]


@dataclass(frozen=True)
class RxHeader:
    patient_name: str
    exam_date: str
    teeth: str
    record_type: str

    def validate(self) -> None:
        if not self.patient_name.strip():
            raise ValueError("O nome do paciente e obrigatorio.")
        if not self.exam_date.strip():
            raise ValueError("A data e obrigatoria.")
        if not self.record_type.strip():
            raise ValueError("Informe o tipo do registro.")

    @property
    def compact_text(self) -> str:
        parts = [
            f"Paciente: {self.patient_name.strip()}",
            f"Data: {self.exam_date.strip()}",
        ]
        if self.teeth.strip():
            parts.append(f"Local: {self.teeth.strip()}")
        parts.append(f"Tipo: {self.record_type.strip()}")
        return "    ".join(parts)

    @property
    def stacked_text(self) -> str:
        lines = [
            f"Paciente: {self.patient_name.strip()}",
            f"Data: {self.exam_date.strip()}",
        ]
        if self.teeth.strip():
            lines.append(f"Local: {self.teeth.strip()}")
        lines.append(f"Tipo: {self.record_type.strip()}")
        return "\n".join(lines)


def load_source_image(path: Path) -> Image.Image:
    extension = path.suffix.lower()
    if extension == ".pdf":
        return load_first_pdf_page(path)

    if extension not in SUPPORTED_IMAGE_EXTENSIONS:
        raise ValueError(f"Formato nao suportado: {extension or 'sem extensao'}")

    image = Image.open(path)
    image.load()
    return image.convert("RGB")


def load_first_pdf_page(path: Path) -> Image.Image:
    if fitz is None:
        raise RuntimeError("Para abrir PDF, instale PyMuPDF.")

    document = fitz.open(path)
    if document.page_count == 0:
        raise RuntimeError("PDF sem paginas.")

    page = document.load_page(0)
    pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
    return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)


def process_rx_image(
    image: Image.Image,
    header: RxHeader,
    crop_box: CropBox | None = None,
) -> Image.Image:
    header.validate()
    processed = image.convert("RGB")

    if crop_box is not None:
        processed = processed.crop(normalize_crop_box(crop_box, processed.size))

    return annotate_top_left(processed, header.compact_text, header.stacked_text).convert("RGB")


def save_processed_rx(
    source_path: Path,
    destination_path: Path,
    header: RxHeader,
    crop_box: CropBox | None = None,
) -> Path:
    image = process_rx_image(load_source_image(source_path), header, crop_box)
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination_path, format="JPEG", quality=95)
    return destination_path


def normalize_crop_box(crop_box: CropBox, image_size: tuple[int, int]) -> CropBox:
    width, height = image_size
    x1, y1, x2, y2 = crop_box
    left, right = sorted((x1, x2))
    top, bottom = sorted((y1, y2))
    left = max(0, min(width, left))
    right = max(0, min(width, right))
    top = max(0, min(height, top))
    bottom = max(0, min(height, bottom))

    if right - left < 5 or bottom - top < 5:
        raise ValueError("A area de corte e muito pequena.")

    return left, top, right, bottom


def load_font(size: int) -> ImageFont.ImageFont:
    candidates = ["arial.ttf", "Arial.ttf", "DejaVuSans.ttf"]
    for name in candidates:
        try:
            return ImageFont.truetype(name, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def annotate_top_left(
    image: Image.Image,
    compact_header: str,
    stacked_header: str,
) -> Image.Image:
    base = image.convert("RGBA")
    pad_x, pad_y = 18, 12
    max_text_width = max(80, base.width - pad_x * 2)
    font_size = max(14, base.width // 45)
    font = load_font(font_size)
    spacing = 6

    scratch = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    draw = ImageDraw.Draw(scratch)
    text = (
        compact_header
        if text_width(draw, compact_header, font) <= max_text_width
        else stacked_header
    )

    if text == stacked_header:
        text = wrap_stacked_header(draw, stacked_header, font, max_text_width)

    for _ in range(30):
        bbox = draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing)
        if bbox[2] - bbox[0] <= max_text_width or font_size <= 10:
            break
        font_size -= 1
        font = load_font(font_size)

    bbox = draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing)
    text_height = bbox[3] - bbox[1]
    bar_height = text_height + pad_y * 2

    output = Image.new("RGBA", (base.width, base.height + bar_height), (255, 255, 255, 0))
    output.paste(Image.new("RGBA", (base.width, bar_height), (0, 0, 0, 160)), (0, 0))
    output.paste(base, (0, bar_height))

    output_draw = ImageDraw.Draw(output)
    output_draw.multiline_text(
        (pad_x, pad_y),
        text,
        font=font,
        fill=(255, 255, 255, 255),
        spacing=spacing,
    )
    return output


def wrap_stacked_header(
    draw: ImageDraw.ImageDraw,
    stacked_header: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> str:
    wrapped_lines: list[str] = []
    for line in stacked_header.splitlines():
        if ":" not in line:
            wrapped_lines.append(line.strip())
            continue

        label, value = line.split(":", 1)
        wrapped_lines.append(wrap_field(draw, label.strip(), value.strip(), font, max_width))

    return "\n".join(wrapped_lines)


def wrap_field(
    draw: ImageDraw.ImageDraw,
    label: str,
    value: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> str:
    prefix = f"{label}: "
    full_text = prefix + value
    if text_width(draw, full_text, font) <= max_width:
        return full_text

    lines: list[str] = []
    current = ""
    for word in value.split():
        candidate = f"{current} {word}".strip()
        if text_width(draw, prefix + candidate, font) <= max_width:
            current = candidate
            continue

        if current:
            lines.append(prefix + current)
            current = word
        else:
            lines.append(prefix + candidate)
            current = ""

    if current:
        lines.append(prefix + current)

    if not lines:
        return prefix

    indent = " " * len(prefix)
    return "\n".join([lines[0], *[indent + line[len(prefix) :] for line in lines[1:]]])


def text_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
) -> int:
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0]
