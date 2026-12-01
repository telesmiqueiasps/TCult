"""Modal de escolha 'Nova Música' com três caminhos em cartões grandes e claros."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)

from app.core.paths import get_icon_path


class NewSongChoiceDialog(QDialog):
    """Modal inicial ao clicar em 'Nova Música': Digitar manualmente, Pesquisar na web ou Importar .txt."""

    CHOICE_MANUAL = "manual"
    CHOICE_WEB = "web"
    CHOICE_TXT = "txt"

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.selected_choice: Optional[str] = None

        self.setWindowTitle("Nova Música — TeleLy")
        self.setMinimumWidth(520)
        ico_path = get_icon_path("logo.ico")
        if ico_path and ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        lbl_title = QLabel("Como deseja adicionar a nova música?")
        lbl_title.setStyleSheet("font-size: 16px; font-weight: bold;")
        layout.addWidget(lbl_title)

        lbl_sub = QLabel("Escolha uma das três opções abaixo:")
        lbl_sub.setStyleSheet("color: #888899; font-size: 12px;")
        layout.addWidget(lbl_sub)

        # Cartão 1: Digitar manualmente
        self.btn_manual = self._create_option_card(
            title="Digitar manualmente",
            description="Abre o formulário de cadastro para informar título, autor, tom e estrofes.",
            choice=self.CHOICE_MANUAL,
        )
        layout.addWidget(self.btn_manual)

        # Cartão 2: Pesquisar na web
        self.btn_web = self._create_option_card(
            title="Pesquisar na web",
            description="Busca a letra no navegador embutido e permite selecionar o texto para cadastrar.",
            choice=self.CHOICE_WEB,
        )
        layout.addWidget(self.btn_web)

        # Cartão 3: Importar arquivos .txt
        self.btn_txt = self._create_option_card(
            title="Importar arquivos .txt",
            description="Importa uma ou várias músicas formatadas em arquivos de texto (.txt) de uma só vez.",
            choice=self.CHOICE_TXT,
        )
        layout.addWidget(self.btn_txt)

        # Botão Cancelar
        footer = QHBoxLayout()
        footer.addStretch(1)
        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.setFixedWidth(110)
        self.btn_cancel.clicked.connect(self.reject)
        footer.addWidget(self.btn_cancel)
        layout.addLayout(footer)

    def _create_option_card(self, title: str, description: str, choice: str) -> QPushButton:
        btn = QPushButton(f"{title}\n{description}")
        btn.setMinimumHeight(74)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet("""
            QPushButton {
                text-align: left;
                padding: 12px 16px;
                font-size: 13px;
                font-weight: 600;
                border-radius: 8px;
                border: 1px solid rgba(140, 150, 170, 0.45);
            }
            QPushButton:hover {
                border: 2px solid #2563eb;
            }
        """)
        btn.clicked.connect(lambda: self._select(choice))
        return btn

    def _select(self, choice: str) -> None:
        self.selected_choice = choice
        self.accept()
