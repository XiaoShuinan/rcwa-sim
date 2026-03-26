from __future__ import annotations

from matplotlib import font_manager, rcParams
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication


PREFERRED_FONT_FAMILIES = [
    "Source Han Sans SC",
    "Source Han Sans CN",
    "思源黑体 CN",
    "Source Han Sans",
    "Noto Sans SC",
    "Noto Sans CJK SC",
]


def configure_application_fonts(app: QApplication) -> str:
    font_family = ensure_qt_font_registered()
    app.setFont(QFont(font_family, 10))
    configure_matplotlib_fonts(font_family)
    return font_family


def ensure_qt_font_registered() -> str:
    for family in PREFERRED_FONT_FAMILIES:
        path = find_font_path(family)
        if not path:
            continue
        font_id = QFontDatabase.addApplicationFont(path)
        if font_id != -1:
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                return families[0]
    return "Sans Serif"


def configure_matplotlib_fonts(font_family: str) -> None:
    font_candidates = [font_family, *PREFERRED_FONT_FAMILIES, "DejaVu Sans"]
    rcParams["font.family"] = "sans-serif"
    rcParams["font.sans-serif"] = font_candidates
    rcParams["axes.unicode_minus"] = False


def find_font_path(font_family: str) -> str | None:
    try:
        path = font_manager.findfont(
            font_manager.FontProperties(family=font_family),
            fallback_to_default=False,
        )
    except Exception:
        return None
    return path if path else None
