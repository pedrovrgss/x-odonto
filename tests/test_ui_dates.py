from x_odonto.ui.main_window import format_exam_date


def test_format_exam_date_displays_brazilian_date() -> None:
    assert format_exam_date("2025-03-10") == "10/03/2025"


def test_format_exam_date_keeps_sem_data() -> None:
    assert format_exam_date(None) == "sem_data"
