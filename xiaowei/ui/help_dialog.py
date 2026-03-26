from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from ..localization import LanguageCode, t


class HelpDialog(QDialog):
    def __init__(self, language: LanguageCode, dark_mode: bool, parent=None) -> None:
        super().__init__(parent)
        self.language = language
        self.dark_mode = dark_mode
        self.setWindowTitle(t(language, "help_title"))
        self.resize(860, 700)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setHtml(t(self.language, "help_html"))

        ok_button = QPushButton(t(self.language, "ok"))
        ok_button.clicked.connect(self.accept)

        button_wrap = QWidget()
        button_layout = QVBoxLayout(button_wrap)
        button_layout.setContentsMargins(0, 0, 0, 0)
        button_layout.addWidget(ok_button, alignment=Qt.AlignmentFlag.AlignHCenter)

        root.addWidget(browser, 1)
        root.addWidget(button_wrap)

        if self.dark_mode:
            self.setStyleSheet(
                """
                QDialog, QTextBrowser { background: #111827; color: #E5E7EB; }
                QTextBrowser { border: 1px solid #374151; border-radius: 14px; padding: 10px; }
                QPushButton {
                    min-width: 110px; padding: 10px 16px; border-radius: 14px;
                    background: #1F2937; color: #F9FAFB; border: 1px solid #374151;
                }
                """
            )
        else:
            self.setStyleSheet(
                """
                QDialog, QTextBrowser { background: #FFFFFF; color: #182230; }
                QTextBrowser { border: 1px solid #D7E0EE; border-radius: 14px; padding: 10px; }
                QPushButton {
                    min-width: 110px; padding: 10px 16px; border-radius: 14px;
                    background: #EAF0FF; color: #3557D4; border: none;
                }
                """
            )
