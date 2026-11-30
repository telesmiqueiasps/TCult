"""Página principal de apresentações e slides do operador."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, QSize, QEvent
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QSplitter,
    QLabel,
    QLineEdit,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QFileDialog,
    QMessageBox,
    QProgressBar,
    QInputDialog,
    QMenu,
)

from app.core.paths import get_icon_path
from app.models.presentation import Presentation
from app.services.presentation_service import PresentationService
from app.services.pdf_service import PdfImportWorker
from app.services.projection_service import ProjectionService
from app.ui.widgets.live_preview_panel import LivePreviewPanel
from app.ui.widgets.thumbnail_grid import ThumbnailGridWidget
from app.ui.widgets.control_bar import ControlBarWidget

logger = logging.getLogger("tcult.slides_page")


class SlidesPage(QWidget):
    """Página de gerenciamento de apresentações, navegação de slides e controle."""

    def __init__(
        self,
        pres_service: PresentationService,
        projection_service: ProjectionService,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.pres_service = pres_service
        self.projection_service = projection_service
        self._import_workers: List[PdfImportWorker] = []

        self._init_ui()
        self._connect_signals()
        self.refresh_presentations()

    def _init_ui(self) -> None:
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(8)

        splitter = QSplitter(Qt.Horizontal, self)

        # ----------------- PAINEL ESQUERDO: BIBLIOTECA -----------------
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)

        lbl_lib = QLabel("Apresentações")
        lbl_lib.setStyleSheet("font-weight: bold; font-size: 14px;")
        left_layout.addWidget(lbl_lib)

        # Botão Importar PDF
        self.btn_import = QPushButton("Importar PDF(s)")
        import_icon = get_icon_path("importar.png")
        if import_icon and import_icon.exists():
            self.btn_import.setIcon(QIcon(str(import_icon)))
            self.btn_import.setIconSize(QSize(18, 18))
        self.btn_import.setProperty("class", "btn-primary")
        self.btn_import.clicked.connect(self._on_import_clicked)
        left_layout.addWidget(self.btn_import)

        # Campo de busca
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("🔍 Buscar apresentação...")
        self.txt_search.textChanged.connect(self._on_search_changed)
        left_layout.addWidget(self.txt_search)

        # Barra de progresso de importação
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        left_layout.addWidget(self.progress_bar)

        self.lbl_import_status = QLabel("")
        self.lbl_import_status.setStyleSheet("color: #a0a0b8; font-size: 11px;")
        self.lbl_import_status.setVisible(False)
        left_layout.addWidget(self.lbl_import_status)

        # Lista de apresentações
        self.list_pres = QListWidget()
        self.list_pres.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_pres.customContextMenuRequested.connect(self._show_pres_context_menu)
        self.list_pres.itemClicked.connect(self._on_pres_selected)
        self.list_pres.installEventFilter(self)
        left_layout.addWidget(self.list_pres, stretch=1)

        # Botão Remover Apresentação (Vermelho/Perigo)
        self.btn_delete_pres = QPushButton("Remover Apresentação")
        self.btn_delete_pres.setProperty("class", "btn-danger")
        self.btn_delete_pres.setToolTip("Exclui a apresentação selecionada da biblioteca (Delete)")
        self.btn_delete_pres.clicked.connect(self._on_delete_presentation_clicked)
        left_layout.addWidget(self.btn_delete_pres)

        splitter.addWidget(left_panel)

        # ----------------- PAINEL DIREITO: SLIDES E PREVIEW -----------------
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        # Previews lado a lado: Em transmissão e Próximo Slide (LivePreviewPanel)
        self.live_preview = LivePreviewPanel(self.projection_service, context_name="slides", parent=self)
        right_layout.addWidget(self.live_preview, stretch=3)

        # Grade de Miniaturas
        lbl_grid = QLabel("Miniaturas da Apresentação")
        lbl_grid.setStyleSheet("font-weight: 600; color: #a0a0b8; font-size: 12px;")
        right_layout.addWidget(lbl_grid)

        self.thumbnail_grid = ThumbnailGridWidget()
        self.thumbnail_grid.slide_selected.connect(self._on_thumbnail_selected)
        self.thumbnail_grid.reorder_requested.connect(self._on_slides_reordered)
        self.thumbnail_grid.delete_requested.connect(self._on_slide_deleted)
        right_layout.addWidget(self.thumbnail_grid, stretch=4)

        # Barra de Controles de Navegação
        self.control_bar = ControlBarWidget()
        right_layout.addWidget(self.control_bar)

        splitter.addWidget(right_panel)

        # Proporções dos painéis: 28% biblioteca, 72% conteúdo
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)

        main_layout.addWidget(splitter)

    def _connect_signals(self) -> None:
        """Conecta sinais entre a UI e o ProjectionService."""
        # Controles
        self.control_bar.prev_clicked.connect(self.projection_service.previous_slide)
        self.control_bar.next_clicked.connect(self.projection_service.next_slide)
        self.control_bar.goto_clicked.connect(self.projection_service.goto_slide)
        self.control_bar.blackout_clicked.connect(self.projection_service.toggle_blackout)
        self.control_bar.whiteout_clicked.connect(self.projection_service.toggle_whiteout)
        self.control_bar.close_overlay_clicked.connect(self.projection_service.hide_overlay)

        # Serviço atualizando a UI
        self.projection_service.slide_changed.connect(self._on_service_slide_changed)
        self.projection_service.state_changed.connect(self._on_service_state_changed)

    def eventFilter(self, obj, event):
        if obj == self.list_pres and event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Delete:
                self._on_delete_presentation_clicked()
                return True
        return super().eventFilter(obj, event)

    def refresh_presentations(
        self,
        select_id: Optional[int] = None,
        prefer_row: Optional[int] = None,
    ) -> None:
        """Recarrega a lista de apresentações com base no filtro de busca."""
        search = self.txt_search.text()
        presentations = self.pres_service.list_presentations(search)

        self.list_pres.clear()
        target_row = -1

        for idx, pres in enumerate(presentations):
            item = QListWidgetItem()
            item.setText(f"{pres.nome}\n({pres.total_slides} slides)")
            item.setData(Qt.UserRole, pres)
            self.list_pres.addItem(item)

            if select_id and pres.id == select_id:
                target_row = idx

        if target_row >= 0:
            self.list_pres.setCurrentRow(target_row)
            self._load_presentation_to_view(presentations[target_row])
        elif prefer_row is not None:
            if self.list_pres.count() > 0:
                row = max(0, min(prefer_row, self.list_pres.count() - 1))
                self.list_pres.setCurrentRow(row)
                self._load_presentation_to_view(presentations[row])
            else:
                self._clear_open_presentation()
        elif self.list_pres.count() > 0 and self.list_pres.currentRow() == -1:
            self.list_pres.setCurrentRow(0)
            self._load_presentation_to_view(presentations[0])
        elif self.list_pres.count() == 0:
            self._clear_open_presentation()

    def _clear_open_presentation(self) -> None:
        """Limpa a interface quando nenhuma apresentação estiver carregada."""
        self.projection_service.unload_presentation()
        self.thumbnail_grid.set_slides([], -1)
        self.control_bar.update_slide_state(-1, 0)
        if hasattr(self, "live_preview"):
            self.live_preview.canvas_live.set_live_state(self.projection_service.get_state(), None)
            self.live_preview.canvas_next.clear_next("Nenhum próximo item")
            self.live_preview.lbl_live_info.setText("Nenhum slide / Fundo preto")
            self.live_preview.lbl_next_info.setText("—")

    def _on_search_changed(self, text: str) -> None:
        self.refresh_presentations()

    def _on_pres_selected(self, item: QListWidgetItem) -> None:
        pres: Presentation = item.data(Qt.UserRole)
        self._load_presentation_to_view(pres)

    def _load_presentation_to_view(self, pres: Presentation) -> None:
        """Carrega a apresentação no projection_service e atualiza as miniaturas."""
        full_pres = self.pres_service.get_presentation(pres.id)
        if not full_pres:
            return

        self.projection_service.load_presentation(full_pres, start_index=0)
        self.thumbnail_grid.set_slides(full_pres.slides or [], current_index=0)

    def _on_thumbnail_selected(self, index: int) -> None:
        self.projection_service.goto_slide(index)

    def _on_slides_reordered(self, new_id_order: List[int]) -> None:
        pres = self.projection_service.current_presentation
        if pres and pres.id:
            self.pres_service.reorder_slides(pres.id, new_id_order)
            self._load_presentation_to_view(pres)

    def _on_slide_deleted(self, slide_id: int, image_path: str) -> None:
        pres = self.projection_service.current_presentation
        if pres and pres.id:
            self.pres_service.delete_slide(slide_id, image_path)
            self.refresh_presentations(select_id=pres.id)

    def _on_service_slide_changed(self, current, nxt, index: int, total: int) -> None:
        """Atualiza miniaturas e barra de controle quando o slide muda no serviço."""
        self.thumbnail_grid.set_current_index(index)
        self.control_bar.update_slide_state(index, total)

    def _on_service_state_changed(self, state) -> None:
        """Atualiza overlay, efeitos de tela e botão live."""
        self.control_bar.update_effects(state.is_blackout, state.is_whiteout)
        self.control_bar.update_overlay_state(state.has_overlay)
        self.control_bar.update_live_state(state.is_live)

    # ---------------- IMPORTAÇÃO DE PDF ----------------
    def _on_import_clicked(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Selecionar Apresentação em PDF",
            "",
            "Arquivos PDF (*.pdf)",
        )
        if not files:
            return

        self._start_import_files(files)

    def _start_import_files(self, file_paths: List[str]) -> None:
        """Inicia importação de arquivos PDF em fila sem travar a interface."""
        self.progress_bar.setVisible(True)
        self.lbl_import_status.setVisible(True)
        self.btn_import.setEnabled(False)

        # Importa um por um
        self._import_queue = list(file_paths)
        self._process_next_in_queue()

    def _process_next_in_queue(self) -> None:
        if not self._import_queue:
            self.progress_bar.setVisible(False)
            self.lbl_import_status.setVisible(False)
            self.btn_import.setEnabled(True)
            return

        current_file = self._import_queue.pop(0)
        worker = PdfImportWorker(current_file, parent=self)
        self._import_workers.append(worker)

        worker.progress.connect(self._on_import_progress)
        worker.finished.connect(lambda pid: self._on_import_finished(worker, pid))
        worker.error.connect(lambda err: self._on_import_error(worker, err))
        worker.start()

    def _on_import_progress(self, current: int, total: int, status_msg: str) -> None:
        self.progress_bar.setMaximum(total)
        self.progress_bar.setValue(current)
        self.lbl_import_status.setText(status_msg)

    def _on_import_finished(self, worker: PdfImportWorker, presentation_id: int) -> None:
        if worker in self._import_workers:
            self._import_workers.remove(worker)

        self.refresh_presentations(select_id=presentation_id)
        self._process_next_in_queue()

    def _on_import_error(self, worker: PdfImportWorker, error_message: str) -> None:
        if worker in self._import_workers:
            self._import_workers.remove(worker)

        QMessageBox.critical(self, "Erro ao Importar PDF", error_message)
        self._process_next_in_queue()

    # ---------------- MENU DE CONTEXTO E EXCLUSÃO DA APRESENTAÇÃO ----------------
    def _show_pres_context_menu(self, pos) -> None:
        item = self.list_pres.itemAt(pos)
        if not item:
            return

        pres: Presentation = item.data(Qt.UserRole)
        menu = QMenu(self)
        action_rename = menu.addAction("✏️ Renomear")
        action_delete = menu.addAction("🗑️ Remover Apresentação")

        selected = menu.exec(self.list_pres.mapToGlobal(pos))
        if selected == action_rename:
            new_name, ok = QInputDialog.getText(
                self,
                "Renomear Apresentação",
                "Novo nome da apresentação:",
                text=pres.nome,
            )
            if ok and new_name.strip():
                self.pres_service.rename_presentation(pres.id, new_name.strip())
                self.refresh_presentations(select_id=pres.id)
        elif selected == action_delete:
            self._on_delete_presentation_clicked()

    def _on_delete_presentation_clicked(self) -> None:
        """Remove a apresentação selecionada da biblioteca e do disco."""
        item = self.list_pres.currentItem()
        if not item:
            return

        pres: Presentation = item.data(Qt.UserRole)
        if not pres:
            return

        is_current = (
            self.projection_service.current_presentation is not None
            and self.projection_service.current_presentation.id == pres.id
        )

        # 1. Se estiver sendo projetada ao vivo no telão, avisa/pergunta se para a projeção
        if is_current and self.projection_service.is_live:
            reply_proj = QMessageBox.question(
                self,
                "Apresentação em Projeção",
                f"A apresentação '{pres.nome}' está em exibição no telão agora.\n\n"
                "Deseja parar a projeção e remover a apresentação?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply_proj != QMessageBox.Yes:
                return
            self.projection_service.set_live(False, source="none")

        # 2. Confirmação do usuário deixando claro que o PDF original não é apagado
        reply = QMessageBox.question(
            self,
            "Remover Apresentação",
            f"Deseja realmente remover '{pres.nome}' e todos os seus slides?\n\n"
            "Todos os slides e imagens em cache no TeleLy serão excluídos.\n"
            "O arquivo PDF original no seu computador NÃO será apagado.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        current_row = self.list_pres.currentRow()

        # 3. Exclui no serviço (banco de dados e cache em disco)
        self.pres_service.delete_presentation(pres.id)

        # 4. Se era a apresentação aberta, limpa estado na tela
        if is_current:
            self._clear_open_presentation()

        # 5. Atualiza biblioteca e seleciona apresentação vizinha se houver
        self.refresh_presentations(prefer_row=current_row)
