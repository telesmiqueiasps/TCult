"""Grade de miniaturas de slides com reordenação e ações de contexto."""
from __future__ import annotations

from typing import List, Optional
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
)

from app.models.presentation import Slide


class ThumbnailGridWidget(QWidget):
    """Exibe miniaturas dos slides em grade com suporte a seleção e reordenação."""

    slide_selected = Signal(int)   # index do slide selecionado
    reorder_requested = Signal(list) # lista de IDs na nova ordem
    delete_requested = Signal(int, str) # (slide_id, image_path)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)

        self._slides: List[Slide] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.list_widget = QListWidget(self)
        self.list_widget.setViewMode(QListWidget.IconMode)
        self.list_widget.setIconSize(QSize(180, 101))  # Aspecto 16:9
        self.list_widget.setResizeMode(QListWidget.Adjust)
        self.list_widget.setSpacing(10)
        self.list_widget.setMovement(QListWidget.Static)
        self.list_widget.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._show_context_menu)
        self.list_widget.itemClicked.connect(self._on_item_clicked)
        self.list_widget.itemDoubleClicked.connect(self._on_item_double_clicked)

        layout.addWidget(self.list_widget)

    def set_slides(self, slides: List[Slide], current_index: int = 0) -> None:
        """Carrega e renderiza a lista de miniaturas de slides."""
        self._slides = slides
        self.list_widget.clear()

        for idx, slide in enumerate(slides):
            item = QListWidgetItem()
            item.setText(f"Slide {slide.ordem}")
            item.setData(Qt.UserRole, slide)

            if slide.imagem_path and Path(slide.imagem_path).exists():
                pix = QPixmap(slide.imagem_path)
                scaled_pix = pix.scaled(
                    QSize(180, 101),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
                item.setIcon(QIcon(scaled_pix))

            self.list_widget.addItem(item)

        if 0 <= current_index < len(slides):
            self.list_widget.setCurrentRow(current_index)

    def set_current_index(self, index: int) -> None:
        """Sincroniza visualmente a seleção da miniatura ativa."""
        if 0 <= index < self.list_widget.count():
            self.list_widget.setCurrentRow(index)
            self.list_widget.scrollToItem(self.list_widget.item(index))

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        row = self.list_widget.row(item)
        self.slide_selected.emit(row)

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        row = self.list_widget.row(item)
        self.slide_selected.emit(row)

    def _show_context_menu(self, pos) -> None:
        item = self.list_widget.itemAt(pos)
        if not item:
            return

        row = self.list_widget.row(item)
        slide: Slide = item.data(Qt.UserRole)

        menu = QMenu(self)
        action_up = menu.addAction("▲ Mover para Cima")
        action_down = menu.addAction("▼ Mover para Baixo")
        menu.addSeparator()
        action_delete = menu.addAction("🗑️ Excluir Slide")

        action_up.setEnabled(row > 0)
        action_down.setEnabled(row < len(self._slides) - 1)

        selected_action = menu.exec(self.list_widget.mapToGlobal(pos))
        if selected_action == action_up and row > 0:
            self._move_slide(row, row - 1)
        elif selected_action == action_down and row < len(self._slides) - 1:
            self._move_slide(row, row + 1)
        elif selected_action == action_delete:
            self._confirm_delete(slide)

    def _move_slide(self, from_idx: int, to_idx: int) -> None:
        """Troca a ordem de dois slides."""
        self._slides[from_idx], self._slides[to_idx] = self._slides[to_idx], self._slides[from_idx]
        new_id_order = [s.id for s in self._slides if s.id is not None]
        self.reorder_requested.emit(new_id_order)

    def _confirm_delete(self, slide: Slide) -> None:
        """Confirma a exclusão de um slide."""
        reply = QMessageBox.question(
            self,
            "Excluir Slide",
            f"Deseja realmente excluir o Slide {slide.ordem}?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes and slide.id is not None:
            self.delete_requested.emit(slide.id, slide.imagem_path)
