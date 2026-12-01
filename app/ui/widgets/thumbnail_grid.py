"""Grade de miniaturas de slides com reordenação e ações de contexto."""
from __future__ import annotations

from typing import List, Optional, Tuple
from pathlib import Path
import threading

from PySide6.QtCore import Qt, Signal, QSize, QRectF
from PySide6.QtGui import QBrush, QColor, QIcon, QImage, QImageReader, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QStyle,
    QStyledItemDelegate,
)

from app.models.presentation import Slide

# Cor suave translúcida (verde-menta sutil) que harmoniza tanto no tema claro quanto no escuro
PRESENTED_SLIDE_BG_COLOR = QColor(34, 197, 94, 58)
PRESENTED_SLIDE_BORDER_COLOR = QColor(34, 197, 94, 145)
THUMB_ICON_SIZE = QSize(180, 101)


def _load_single_thumb(image_path: str, thumb_size: QSize = THUMB_ICON_SIZE) -> Optional[QImage]:
    """Decodifica miniatura em tamanho reduzido usando QImageReader e salva cache .thumb_*.jpg."""
    p = Path(image_path)
    if not p.is_file():
        return None

    thumb_cache = p.parent / f".thumb_{p.stem}.jpg"
    if thumb_cache.is_file():
        img = QImage(str(thumb_cache))
        if not img.isNull():
            return img

    reader = QImageReader(str(p))
    reader.setAutoTransform(True)
    orig_size = reader.size()
    if orig_size.isValid() and orig_size.width() > 0 and orig_size.height() > 0:
        scaled = orig_size.scaled(thumb_size, Qt.KeepAspectRatio)
        reader.setScaledSize(scaled)
    img = reader.read()
    if img.isNull():
        return None

    # Salva miniatura em cache no disco para aberturas futuras instantâneas
    try:
        img.save(str(thumb_cache), "JPG", 82)
    except Exception:
        pass
    return img


class PresentedSlideDelegate(QStyledItemDelegate):
    """Pinta fundo e borda suave em miniaturas marcadas como apresentadas (independente do QSS)."""

    def paint(self, painter: QPainter, option, index) -> None:
        slide = index.data(Qt.UserRole)
        is_presented = bool(slide and getattr(slide, "apresentado", False))
        is_selected = bool(option.state & QStyle.State_Selected)

        if is_presented and not is_selected:
            painter.save()
            painter.setRenderHint(QPainter.Antialiasing)
            rect = QRectF(option.rect).adjusted(1.5, 1.5, -1.5, -1.5)
            painter.setBrush(QBrush(PRESENTED_SLIDE_BG_COLOR))
            painter.setPen(QPen(PRESENTED_SLIDE_BORDER_COLOR, 1.2))
            painter.drawRoundedRect(rect, 6.0, 6.0)
            painter.restore()

        super().paint(painter, option, index)

        if is_presented and is_selected:
            painter.save()
            painter.setRenderHint(QPainter.Antialiasing)
            rect = QRectF(option.rect).adjusted(1.5, 1.5, -1.5, -1.5)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(74, 222, 128), 2.0))
            painter.drawRoundedRect(rect, 6.0, 6.0)
            painter.restore()


class ThumbnailGridWidget(QWidget):
    """Exibe miniaturas dos slides em grade com suporte a seleção, marcação e reordenação."""

    slide_selected = Signal(int)         # index do slide selecionado
    reorder_requested = Signal(list)     # lista de IDs na nova ordem
    delete_requested = Signal(int, str)  # (slide_id, image_path)
    presented_toggled = Signal(int, bool)  # (slide_id, apresentado)
    clear_presented_requested = Signal()
    loading_started = Signal(int)          # total de miniaturas a carregar
    loading_progress = Signal(int, int)    # (carregadas, total)
    loading_finished = Signal()
    _thumb_batch_ready = Signal(int, list, int, int)
    _thumb_load_finished = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)

        self._slides: List[Slide] = []
        self._load_token: int = 0
        self._cancel_event: Optional[threading.Event] = None
        self._worker_thread: Optional[threading.Thread] = None
        self._thumb_batch_ready.connect(self._on_thumb_batch_ready, Qt.QueuedConnection)
        self._thumb_load_finished.connect(self._on_thumb_load_finished, Qt.QueuedConnection)

        # Placeholder leve 16:9 exibido imediatamente enquanto miniaturas carregam em segundo plano
        placeholder_pix = QPixmap(THUMB_ICON_SIZE)
        placeholder_pix.fill(QColor(30, 32, 42))
        self._placeholder_icon = QIcon(placeholder_pix)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.list_widget = QListWidget(self)
        self.list_widget.setViewMode(QListWidget.IconMode)
        self.list_widget.setIconSize(THUMB_ICON_SIZE)  # Aspecto 16:9
        self.list_widget.setUniformItemSizes(True)
        self.list_widget.setResizeMode(QListWidget.Adjust)
        self.list_widget.setSpacing(10)
        self.list_widget.setMovement(QListWidget.Static)
        self.list_widget.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._show_context_menu)
        self.list_widget.itemClicked.connect(self._on_item_clicked)
        self.list_widget.itemDoubleClicked.connect(self._on_item_double_clicked)
        self.list_widget.setItemDelegate(PresentedSlideDelegate(self.list_widget))

        layout.addWidget(self.list_widget)

    def _apply_item_visual(self, item: QListWidgetItem, slide: Slide) -> None:
        """Aplica destaque suave (compatível com tema claro e escuro) se o slide foi apresentado."""
        if slide.apresentado:
            item.setText(f"✓ Slide {slide.ordem}")
            item.setBackground(QBrush(PRESENTED_SLIDE_BG_COLOR))
            item.setToolTip(f"Slide {slide.ordem} (Marcado como apresentado)")
        else:
            item.setText(f"Slide {slide.ordem}")
            item.setBackground(QBrush(Qt.NoBrush))
            item.setToolTip(f"Slide {slide.ordem}")

    def _cancel_active_workers(self) -> None:
        self._load_token += 1
        if self._cancel_event is not None:
            self._cancel_event.set()
            self._cancel_event = None

    def shutdown(self) -> None:
        """Cancela e aguarda a thread de miniaturas ao fechar o aplicativo."""
        self._cancel_active_workers()
        if self._worker_thread is not None and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=2.0)
        self._worker_thread = None

    def wait_for_loading(self, timeout: float = 5.0) -> bool:
        """Aguarda a thread atual de carregamento de miniaturas finalizar (útil em testes)."""
        if self._worker_thread is not None and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=timeout)
            return not self._worker_thread.is_alive()
        return True

    def set_slides(self, slides: List[Slide], current_index: int = 0) -> None:
        """Popula a grade instantaneamente com placeholders e carrega miniaturas em segundo plano."""
        self._cancel_active_workers()
        self._slides = slides
        self.list_widget.clear()

        if not slides:
            self.loading_finished.emit()
            return

        tasks: List[Tuple[int, str]] = []
        self.list_widget.setUpdatesEnabled(False)
        try:
            for idx, slide in enumerate(slides):
                item = QListWidgetItem()
                item.setData(Qt.UserRole, slide)
                self._apply_item_visual(item, slide)
                item.setIcon(self._placeholder_icon)
                self.list_widget.addItem(item)

                if slide.imagem_path:
                    tasks.append((idx, slide.imagem_path))

            if 0 <= current_index < len(slides):
                self.list_widget.setCurrentRow(current_index)
        finally:
            self.list_widget.setUpdatesEnabled(True)

        if not tasks:
            self.loading_finished.emit()
            return

        token = self._load_token
        self.loading_started.emit(len(tasks))

        cancel_event = threading.Event()
        self._cancel_event = cancel_event
        self.destroyed.connect(cancel_event.set)

        def _worker_run() -> None:
            total = len(tasks)
            batch: List[Tuple[int, QImage]] = []
            batch_size = 6

            for count, (row, image_path) in enumerate(tasks, start=1):
                if cancel_event.is_set():
                    return
                img = _load_single_thumb(image_path, THUMB_ICON_SIZE)
                if cancel_event.is_set():
                    return
                if img is not None and not img.isNull():
                    batch.append((row, img))
                if len(batch) >= batch_size or count == total:
                    try:
                        self._thumb_batch_ready.emit(token, batch, count, total)
                    except RuntimeError:
                        return
                    batch = []

            if not cancel_event.is_set():
                try:
                    self._thumb_load_finished.emit(token)
                except RuntimeError:
                    pass

        thread = threading.Thread(target=_worker_run, name=f"thumb-loader-{token}", daemon=True)
        self._worker_thread = thread
        thread.start()

    def _on_thumb_batch_ready(self, token: int, batch: list, loaded: int, total: int) -> None:
        if token != self._load_token:
            return
        for row, qimg in batch:
            if 0 <= row < self.list_widget.count():
                item = self.list_widget.item(row)
                if item is not None:
                    item.setIcon(QIcon(QPixmap.fromImage(qimg)))
        self.loading_progress.emit(loaded, total)

    def _on_thumb_load_finished(self, token: int) -> None:
        if token == self._load_token:
            self.loading_finished.emit()

    def toggle_slide_presented(self, row: int) -> Optional[bool]:
        """Alterna o estado 'apresentado' do slide na linha informada e emite sinal para persistência."""
        if not (0 <= row < self.list_widget.count()):
            return None
        item = self.list_widget.item(row)
        slide: Slide = item.data(Qt.UserRole)
        if not slide or slide.id is None:
            return None

        new_state = not bool(slide.apresentado)
        slide.apresentado = new_state
        self._apply_item_visual(item, slide)
        self.list_widget.viewport().update()
        self.presented_toggled.emit(slide.id, new_state)
        return new_state

    def clear_all_presented_marks(self) -> None:
        """Limpa visualmente todas as marcações da grade atual."""
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            slide: Slide = item.data(Qt.UserRole)
            if slide and slide.apresentado:
                slide.apresentado = False
                self._apply_item_visual(item, slide)
        self.list_widget.viewport().update()

    def get_current_slide(self) -> Optional[Slide]:
        row = self.list_widget.currentRow()
        if 0 <= row < self.list_widget.count():
            return self.list_widget.item(row).data(Qt.UserRole)
        return None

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
        mark_label = "Desmarcar como apresentado" if slide.apresentado else "✓ Marcar como apresentado"
        action_toggle_mark = menu.addAction(mark_label)
        has_any_marked = any(s.apresentado for s in self._slides)
        action_clear_marks = menu.addAction("Limpar todas as marcações")
        action_clear_marks.setEnabled(has_any_marked)
        menu.addSeparator()
        action_up = menu.addAction("▲ Mover para Cima")
        action_down = menu.addAction("▼ Mover para Baixo")
        menu.addSeparator()
        action_delete = menu.addAction("🗑️ Excluir Slide")

        action_up.setEnabled(row > 0)
        action_down.setEnabled(row < len(self._slides) - 1)

        selected_action = menu.exec(self.list_widget.mapToGlobal(pos))
        if selected_action == action_toggle_mark:
            self.toggle_slide_presented(row)
        elif selected_action == action_clear_marks:
            self.clear_all_presented_marks()
            self.clear_presented_requested.emit()
        elif selected_action == action_up and row > 0:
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
