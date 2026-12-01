"""Diálogos do fluxo de importação de músicas em arquivos .txt (Instruções, Pré-visualização e Duplicatas)."""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QFileDialog,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QCheckBox,
    QWidget,
)

from app.core.paths import get_icon_path
from app.models.song import Song
from app.services.song_txt_parser import ParsedSongResult, SAMPLE_SONG_TXT_TEMPLATE


class TxtImportInstructionsDialog(QDialog):
    """Passo 1: instruções claras sobre o formato dos arquivos .txt e botão de salvar modelo."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("Importar Músicas (.txt) — Instruções")
        self.resize(560, 480)
        ico_path = get_icon_path("logo.ico")
        if ico_path and ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        lbl_header = QLabel("Como preparar os arquivos .txt")
        lbl_header.setStyleSheet("font-size: 16px; font-weight: bold;")
        layout.addWidget(lbl_header)

        lbl_intro = QLabel("Cada arquivo .txt deve conter uma música, neste formato:")
        lbl_intro.setWordWrap(True)
        layout.addWidget(lbl_intro)

        # Bloco de exemplo em fonte monoespaçada
        self.txt_example = QTextEdit()
        self.txt_example.setReadOnly(True)
        self.txt_example.setPlainText(SAMPLE_SONG_TXT_TEMPLATE.strip())
        self.txt_example.setFixedHeight(165)
        self.txt_example.setStyleSheet("font-family: 'Consolas', 'Courier New', monospace; font-size: 12px;")
        layout.addWidget(self.txt_example)

        lbl_rules = QLabel(
            "<b>Regras:</b><br><br>"
            "• O título fica entre colchetes [ ].<br>"
            "• O autor fica entre parênteses ( ).<br>"
            "• A letra fica entre aspas \" \", com as estrofes separadas por uma linha em branco.<br>"
            "• Salve o arquivo em formato UTF-8 (para os acentos aparecerem certo).<br>"
            "• Você pode selecionar vários arquivos de uma vez, desde que cada um siga esse padrão."
        )
        lbl_rules.setWordWrap(True)
        layout.addWidget(lbl_rules)

        layout.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.btn_save_sample = QPushButton("Salvar arquivo de modelo (.txt)")
        self.btn_save_sample.clicked.connect(self._on_save_sample)
        btn_row.addWidget(self.btn_save_sample)

        btn_row.addStretch(1)

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_cancel)

        self.btn_continue = QPushButton("Continuar")
        self.btn_continue.setProperty("class", "btn-primary")
        self.btn_continue.clicked.connect(self.accept)
        btn_row.addWidget(self.btn_continue)

        layout.addLayout(btn_row)

    def _on_save_sample(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(
            self,
            "Salvar Arquivo de Modelo",
            "modelo_musica.txt",
            "Arquivos de Texto (*.txt)",
        )
        if not dest:
            return
        try:
            Path(dest).write_text(SAMPLE_SONG_TXT_TEMPLATE, encoding="utf-8")
            QMessageBox.information(self, "Modelo Salvo", f"Arquivo de modelo salvo em:\n{dest}")
        except Exception as e:
            QMessageBox.critical(self, "Erro ao Salvar", f"Não foi possível salvar o arquivo:\n{e}")


class TxtImportPreviewDialog(QDialog):
    """Passo 3: tabela de verificação antes da gravação no catálogo."""

    def __init__(self, parsed_items: List[ParsedSongResult], parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.parsed_items = parsed_items
        self.setWindowTitle("Verificar Músicas para Importação (.txt)")
        self.resize(820, 480)
        ico_path = get_icon_path("logo.ico")
        if ico_path and ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        lbl_info = QLabel("Revise os arquivos analisados abaixo. Desmarque os itens que não deseja importar.")
        lbl_info.setWordWrap(True)
        layout.addWidget(lbl_info)

        self.table = QTableWidget(len(parsed_items), 6, self)
        self.table.setHorizontalHeaderLabels(["Importar", "Arquivo", "Título", "Autor", "Estrofes", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)

        self._checkboxes: List[QCheckBox] = []
        for row, item in enumerate(parsed_items):
            chk = QCheckBox()
            chk.setChecked(item.selected and item.is_valid)
            chk.setEnabled(item.is_valid)
            self._checkboxes.append(chk)
            self.table.setCellWidget(row, 0, chk)

            self.table.setItem(row, 1, QTableWidgetItem(item.file_name))
            self.table.setItem(row, 2, QTableWidgetItem(item.title or "—"))
            self.table.setItem(row, 3, QTableWidgetItem(item.author or "—"))
            self.table.setItem(row, 4, QTableWidgetItem(str(len(item.stanzas))))

            status_txt = f"{item.status_label}: {item.summary_message}" if item.messages else item.status_label
            status_item = QTableWidgetItem(status_txt)
            if item.status == "error":
                status_item.setForeground(QColor("#dc2626"))
            elif item.status == "warning":
                status_item.setForeground(QColor("#d97706"))
            else:
                status_item.setForeground(QColor("#16a34a"))
            self.table.setItem(row, 5, status_item)

        layout.addWidget(self.table, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_cancel)

        self.btn_import = QPushButton("Importar selecionadas")
        self.btn_import.setProperty("class", "btn-primary")
        self.btn_import.clicked.connect(self._on_import_clicked)
        btn_row.addWidget(self.btn_import)

        layout.addLayout(btn_row)

    def _on_import_clicked(self) -> None:
        for item, chk in zip(self.parsed_items, self._checkboxes):
            item.selected = chk.isChecked() and item.is_valid
        self.accept()


class DuplicateSongDialog(QDialog):
    """Pergunta ao usuário como tratar uma música duplicada (Pular, Substituir ou Manter as duas)."""

    def __init__(self, incoming: ParsedSongResult, existing: Song, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("Música Duplicada Encontrada")
        self.setMinimumWidth(460)
        self.chosen_action: str = "skip"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        autor_txt = incoming.author or "sem autor"
        lbl = QLabel(
            f"Já existe uma música no catálogo com o mesmo título e autor:\n\n"
            f"<b>{incoming.title}</b> ({autor_txt})\n"
            f"Arquivo: {incoming.file_name}\n\n"
            "O que deseja fazer?"
        )
        lbl.setWordWrap(True)
        layout.addWidget(lbl)

        self.chk_apply_all = QCheckBox("Aplicar esta escolha para todas as duplicadas restantes")
        layout.addWidget(self.chk_apply_all)

        btn_row = QHBoxLayout()
        btn_skip = QPushButton("Pular")
        btn_skip.clicked.connect(lambda: self._choose("skip"))
        btn_row.addWidget(btn_skip)

        btn_replace = QPushButton("Substituir")
        btn_replace.setProperty("class", "btn-warning")
        btn_replace.clicked.connect(lambda: self._choose("replace"))
        btn_row.addWidget(btn_replace)

        btn_keep = QPushButton("Manter as duas")
        btn_keep.setProperty("class", "btn-primary")
        btn_keep.clicked.connect(lambda: self._choose("keep_both"))
        btn_row.addWidget(btn_keep)

        layout.addLayout(btn_row)

    def _choose(self, action: str) -> None:
        self.chosen_action = action
        self.accept()

    def get_result(self) -> Tuple[str, bool]:
        return self.chosen_action, self.chk_apply_all.isChecked()
