from pathlib import Path

import pytest
from PIL import Image

from x_odonto.integrations.odonto_rx import (
    RxHeader,
    load_source_image,
    normalize_crop_box,
    process_rx_image,
    save_processed_rx,
)


def test_process_rx_image_adds_header_and_applies_crop() -> None:
    source = Image.new("RGB", (200, 120), "white")
    header = RxHeader("Ari Andrade", "2025-03-10", "11", "Inicial")

    result = process_rx_image(source, header, crop_box=(10, 10, 110, 90))

    assert result.width == 100
    assert result.height > 80


def test_normalize_crop_box_rejects_tiny_selection() -> None:
    with pytest.raises(ValueError):
        normalize_crop_box((1, 1, 2, 2), (100, 100))


def test_save_processed_rx_creates_jpeg(tmp_path: Path) -> None:
    source_path = tmp_path / "source.png"
    destination_path = tmp_path / "out.jpeg"
    Image.new("RGB", (120, 80), "white").save(source_path)

    save_processed_rx(
        source_path,
        destination_path,
        RxHeader("Bruno Jacob", "2026-05-28", "45", "Final"),
    )

    assert destination_path.is_file()
    assert load_source_image(destination_path).format is None
