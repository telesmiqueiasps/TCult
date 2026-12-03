"""Diálogo de estatísticas de músicas mais tocadas por mês e por ano."""
from __future__ import annotations

import datetime
from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.models.song import SongPlayStat
from app.services.song_service import SongService

MONTH_NAMES_PT = [
    (1, "Janeiro"),
    (2, "Fevereiro"),
    (3, "Março"),
    (4, "Abril"),
    (5, "Maio"),
    (6, "Junho"),
    (7, "Julho"),
    (8, "Agosto"),
    (9, "Setembro"),
    (10, "Outubro"),
    (11, "Novembro"),
    (12, "Dezembro"),
]


class SongStatsDialog(QDialog):
    """Exibe ranking de músicas mais tocadas por Mês e por Ano."""

    def __init__(self, song_service: SongService, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.song_service = song_service
        self.setWindowTitle("TeleLy - Estatísticas de Músicas Tocadas")
        self.resize(680, 480)

        self._init_ui()
        self._populate_periods()
        self.refresh_stats()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        title = QLabel("Ranking de Músicas Mais Tocadas")
        title.setStyleSheet("font-size: 15px; font-weight: bold;")
        layout.addWidget(title)

        # Barra de filtro de período (Por Mês vs Por Ano)
        filter_box = QFrame()
        filter_box.setStyleSheet(
            "QFrame { border: 1px solid rgba(140, 150, 170, 0.3); border-radius: 6px; }"
        )
        f_layout = QHBoxLayout(filter_box)
        f_layout.setContentsMargins(10, 8, 10, 8)
        f_layout.setSpacing(12)

        self.rb_month = QRadioButton("Por Mês")
        self.rb_year = QRadioButton("Por Ano")
        self.rb_month.setChecked(True)
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.rb_month)
        self.mode_group.addButton(self.rb_year)
        self.rb_month.toggled.connect(self._on_mode_changed)

        f_layout.addWidget(self.rb_month)
        f_layout.addWidget(self.rb_year)
        f_layout.addSpacing(8)

        self.lbl_month = QLabel("Mês:")
        self.lbl_month.setStyleSheet("border: none;")
        f_layout.addWidget(self.lbl_month)

        self.combo_month = QComboBox()
        self.combo_month.setMinimumWidth(120)
        for num, name in MONTH_NAMES_PT:
            self.combo_month.addItem(name, num)
        self.combo_month.currentIndexChanged.connect(self.refresh_stats)
        f_layout.addWidget(self.combo_month)

        lbl_year = QLabel("Ano:")
        lbl_year.setStyleSheet("border: none;")
        f_layout.addWidget(lbl_year)

        self.combo_year = QComboBox()
        self.combo_year.setMinimumWidth(85)
        self.combo_year.currentIndexChanged.connect(self.refresh_stats)
        f_layout.addWidget(self.combo_year)

        f_layout.addStretch(1)
        layout.addWidget(filter_box)

        # Resumo do período
        self.lbl_summary = QLabel("")
        self.lbl_summary.setStyleSheet("font-weight: 600; font-size: 12px; color: #2563eb;")
        layout.addWidget(self.lbl_summary)

        # Tabela de ranking
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["#", "Música", "Artista", "Vezes Tocada", "Última Vez"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        layout.addWidget(self.table, stretch=1)

        # Mensagem de estado vazio
        self.lbl_empty = QLabel(
            "Nenhuma música marcada como tocada neste período.\n"
            "Marque músicas como tocadas no repertório do dia para acompanhar as estatísticas."
        )
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.setStyleSheet("color: #888899; font-size: 12px; padding: 24px;")
        self.lbl_empty.setVisible(False)
        layout.addWidget(self.lbl_empty)

        # Rodapé
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_close = QPushButton("Fechar")
        btn_close.setProperty("class", "btn-primary")
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

    def _populate_periods(self) -> None:
        today = datetime.date.today()

        self.combo_month.blockSignals(True)
        self.combo_year.blockSignals(True)
        try:
            month_idx = self.combo_month.findData(today.month)
            if month_idx >= 0:
                self.combo_month.setCurrentIndex(month_idx)

            years = self.song_service.list_played_years()
            if today.year not in years:
                years.append(today.year)
            years = sorted(set(years), reverse=True)

            self.combo_year.clear()
            for y in years:
                self.combo_year.addItem(str(y), y)
            year_idx = self.combo_year.findData(today.year)
            if year_idx >= 0:
                self.combo_year.setCurrentIndex(year_idx)
        finally:
            self.combo_month.blockSignals(False)
            self.combo_year.blockSignals(False)

    def _on_mode_changed(self) -> None:
        is_month = self.rb_month.isChecked()
        self.lbl_month.setVisible(is_month)
        self.combo_month.setVisible(is_month)
        self.refresh_stats()

    @staticmethod
    def _format_date_br(iso_date: str) -> str:
        try:
            parts = iso_date.split("-")
            if len(parts) == 3:
                return f"{parts[2]}/{parts[1]}/{parts[0]}"
        except Exception:
            pass
        return iso_date

    def refresh_stats(self) -> None:
        year = self.combo_year.currentData()
        if year is None:
            year = datetime.date.today().year
        month = self.combo_month.currentData() if self.rb_month.isChecked() else None

        stats: List[SongPlayStat] = self.song_service.get_played_stats(int(year), month=month)
        total_plays = sum(s.vezes_tocada for s in stats)
        distinct_songs = len(stats)

        if month is not None:
            month_name = self.combo_month.currentText()
            period_label = f"{month_name} de {year}"
        else:
            period_label = f"Ano de {year}"

        self.lbl_summary.setText(
            f"{period_label}  —  Total de execuções: {total_plays}  •  Músicas distintas: {distinct_songs}"
        )

        has_data = len(stats) > 0
        self.table.setVisible(has_data)
        self.lbl_empty.setVisible(not has_data)
        self.table.setRowCount(len(stats))

        for row, st in enumerate(stats):
            pos_item = QTableWidgetItem(f"{row + 1}º")
            pos_item.setTextAlignment(Qt.AlignCenter)

            title_item = QTableWidgetItem(st.titulo)
            author_item = QTableWidgetItem(st.autor or "—")

            count_item = QTableWidgetItem(str(st.vezes_tocada))
            count_item.setTextAlignment(Qt.AlignCenter)

            last_item = QTableWidgetItem(self._format_date_br(st.ultima_data))
            last_item.setTextAlignment(Qt.AlignCenter)

            self.table.setItem(row, 0, pos_item)
            self.table.setItem(row, 1, title_item)
            self.table.setItem(row, 2, author_item)
            self.table.setItem(row, 3, count_item)
            self.table.setItem(row, 4, last_item)
