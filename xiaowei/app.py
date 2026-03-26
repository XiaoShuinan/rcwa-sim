from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .font_utils import configure_application_fonts
from .ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("晓微（KnowpticsMeta）")
    font_family = configure_application_fonts(app)
    app.setProperty("preferred_font_family", font_family)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
