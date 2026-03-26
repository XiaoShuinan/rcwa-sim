from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout, QWidget

from ..localization import LanguageCode, t


class AboutDialog(QDialog):
    def __init__(self, language: LanguageCode, dark_mode: bool, parent=None) -> None:
        super().__init__(parent)
        self.language = language
        self.dark_mode = dark_mode
        self.setWindowTitle(t(language, "about_title"))
        self.setModal(True)
        self.resize(620, 440)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(16)

        title = QLabel(t(self.language, "about_name"))
        title.setObjectName("aboutTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle = QLabel(t(self.language, "about_copyright"))
        subtitle.setObjectName("aboutSubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        link_color = "#7DC9FF" if self.dark_mode else "#1D5B79"
        body = QLabel(t(self.language, "about_body", link_color=link_color))
        body.setWordWrap(True)
        body.setTextFormat(Qt.TextFormat.RichText)
        body.setOpenExternalLinks(True)
        body.setObjectName("aboutBody")

        ok_button = QPushButton(t(self.language, "ok"))
        ok_button.clicked.connect(self.accept)
        ok_button.setDefault(True)

        button_wrap = QWidget()
        button_layout = QVBoxLayout(button_wrap)
        button_layout.setContentsMargins(0, 0, 0, 0)
        button_layout.addWidget(ok_button, alignment=Qt.AlignmentFlag.AlignHCenter)

        root.addWidget(title)
        root.addWidget(subtitle)
        root.addWidget(body, 1)
        root.addWidget(button_wrap)

        if self.dark_mode:
            self.setStyleSheet(
                """
                QDialog { background: #111827; color: #E5E7EB; }
                QLabel#aboutTitle { font-size: 22px; font-weight: 700; color: #F9FAFB; }
                QLabel#aboutSubtitle { font-size: 12px; color: #9CA3AF; }
                QLabel#aboutBody { font-size: 13px; color: #E5E7EB; }
                QPushButton {
                    min-width: 110px; padding: 10px 16px; border-radius: 14px;
                    background: #1F2937; color: #F9FAFB; border: 1px solid #374151;
                }
                QPushButton:hover { background: #273449; }
                """
            )
        else:
            self.setStyleSheet(
                """
                QDialog { background: #FFFFFF; color: #182230; }
                QLabel#aboutTitle { font-size: 22px; font-weight: 700; color: #182230; }
                QLabel#aboutSubtitle { font-size: 12px; color: #667085; }
                QLabel#aboutBody { font-size: 13px; color: #344054; }
                QPushButton {
                    min-width: 110px; padding: 10px 16px; border-radius: 14px;
                    background: #EAF0FF; color: #3557D4; border: none;
                }
                QPushButton:hover { background: #DCE7FF; }
                """
            )
