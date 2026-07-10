from __future__ import annotations

import sys

from x_odonto.core.config import ensure_app_config


def main() -> int:
    """Start the desktop app."""
    config = ensure_app_config()

    try:
        from PySide6.QtWidgets import QApplication
    except ImportError as exc:
        message = (
            "PySide6 nao esta instalado. Rode `python -m pip install -e \".[dev]\"` "
            "no ambiente virtual do projeto."
        )
        print(message, file=sys.stderr)
        raise SystemExit(1) from exc

    from x_odonto.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    window = MainWindow(config)
    window.show()
    return app.exec()
