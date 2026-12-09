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
from app.ui.icons_lucide import lucide_icon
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
        self._clear_open_presentation()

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

        # Botão Importar PDF (ação principal do painel da biblioteca)
        self.btn_import = QPushButton("Importar PDF(s)")
        self.btn_import.setProperty("tipo", "primario")
        self.btn_import.clicked.connect(self._on_import_clicked)
        left_layout.addWidget(self.btn_import)

        # Campo de busca
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Buscar apresentação...")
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
        self.list_pres.itemDoubleClicked.connect(self._on_pres_double_clicked)
        self.list_pres.itemSelectionChanged.connect(self._update_buttons_state)
        self.list_pres.installEventFilter(self)
        left_layout.addWidget(self.list_pres, stretch=1)

        # Botões de Ação da Apresentação: Fechar e Excluir
        btn_box = QHBoxLayout()
        btn_box.setSpacing(6)

        self.btn_close_pres = QPushButton("Limpar")
        self.btn_close_pres.setProperty("tipo", "perigo")
        self.btn_close_pres.setToolTip("Tira as miniaturas da grade e a apresentação da projeção. Ela continua no catálogo.")
        self.btn_close_pres.clicked.connect(self._on_close_presentation_clicked)
        btn_box.addWidget(self.btn_close_pres)

        self.btn_delete_pres = QPushButton("Excluir")
        self.btn_delete_pres.setProperty("tipo", "perigo")
        self.btn_delete_pres.setToolTip("Exclui a apresentação selecionada do catálogo (Delete)")
        self.btn_delete_pres.clicked.connect(self._on_delete_presentation_clicked)
        btn_box.addWidget(self.btn_delete_pres)

        left_layout.addLayout(btn_box)

        splitter.addWidget(left_panel)

        # ----------------- PAINEL DIREITO: SLIDES E PREVIEW -----------------
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        # Previews lado a lado: Em transmissão e Próximo Slide (LivePreviewPanel)
        self.live_preview = LivePreviewPanel(self.projection_service, context_name="slides", parent=self)
        right_layout.addWidget(self.live_preview, stretch=3)

        # Grade de Miniaturas + botão discreto de marcar/desmarcar slide apresentado
        grid_header = QHBoxLayout()
        grid_header.setContentsMargins(0, 0, 0, 0)
        grid_header.setSpacing(8)

        lbl_grid = QLabel("Miniaturas da Apresentação")
        lbl_grid.setStyleSheet("font-weight: 600; color: #a0a0b8; font-size: 12px;")
        grid_header.addWidget(lbl_grid)

        grid_header.addStretch(1)

        self.btn_toggle_presented = QPushButton("Marcar como apresentado")
        self.btn_toggle_presented.setProperty("tipo", "discreto")
        self.btn_toggle_presented.setToolTip(
            "Destaca suavemente a miniatura selecionada como já exibida/lida (salvo automaticamente)"
        )
        self.btn_toggle_presented.clicked.connect(self._on_toggle_current_slide_presented)
        self.btn_toggle_presented.setEnabled(False)
        grid_header.addWidget(self.btn_toggle_presented)

        right_layout.addLayout(grid_header)

        # Barra de progresso discreta durante o carregamento em segundo plano de miniaturas (100+ slides)
        thumb_load_row = QHBoxLayout()
        thumb_load_row.setContentsMargins(0, 0, 0, 0)
        thumb_load_row.setSpacing(8)

        self.lbl_thumb_loading = QLabel("")
        self.lbl_thumb_loading.setStyleSheet("color: #64748b; font-size: 11px;")
        self.lbl_thumb_loading.setVisible(False)
        thumb_load_row.addWidget(self.lbl_thumb_loading)

        self.thumb_loading_bar = QProgressBar()
        self.thumb_loading_bar.setMaximumHeight(8)
        self.thumb_loading_bar.setTextVisible(False)
        self.thumb_loading_bar.setVisible(False)
        thumb_load_row.addWidget(self.thumb_loading_bar, stretch=1)

        right_layout.addLayout(thumb_load_row)

        self.thumbnail_grid = ThumbnailGridWidget()
        self.thumbnail_grid.slide_selected.connect(self._on_thumbnail_selected)
        self.thumbnail_grid.reorder_requested.connect(self._on_slides_reordered)
        self.thumbnail_grid.delete_requested.connect(self._on_slide_deleted)
        self.thumbnail_grid.presented_toggled.connect(self._on_slide_presented_toggled)
        self.thumbnail_grid.clear_presented_requested.connect(self._on_clear_presented_marks)
        self.thumbnail_grid.loading_started.connect(self._on_thumbs_loading_started)
        self.thumbnail_grid.loading_progress.connect(self._on_thumbs_loading_progress)
        self.thumbnail_grid.loading_finished.connect(self._on_thumbs_loading_finished)
        right_layout.addWidget(self.thumbnail_grid, stretch=4)

        # Barra de Controles de Navegação
        self.control_bar = ControlBarWidget()
        right_layout.addWidget(self.control_bar)

        splitter.addWidget(right_panel)

        # Proporções dos painéis: 28% biblioteca, 72% conteúdo
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)

        main_layout.addWidget(splitter)
        self.update_theme_icons("light")

    def update_theme_icons(self, theme_mode: str) -> None:
        """Atualiza os ícones Lucide SVG da aba Apresentações conforme o tema ativo."""
        icon_color = "#e4e4e7" if theme_mode == "dark" else "#334155"
        muted_color = "#a1a1aa" if theme_mode == "dark" else "#475569"
        sz = QSize(15, 15)

        self.btn_import.setIcon(lucide_icon("upload", color="#ffffff", size=15))
        self.btn_import.setIconSize(sz)
        self.btn_close_pres.setIcon(lucide_icon("eraser", color=muted_color, size=15))
        self.btn_close_pres.setIconSize(sz)
        self.btn_delete_pres.setIcon(lucide_icon("trash", color=muted_color, size=15))
        self.btn_delete_pres.setIconSize(sz)
        self.btn_toggle_presented.setIcon(lucide_icon("check", color=icon_color, size=15))
        self.btn_toggle_presented.setIconSize(sz)
        self.control_bar.update_theme_icons(theme_mode)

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
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                item = self.list_pres.currentItem()
                if item:
                    pres: Presentation = item.data(Qt.UserRole)
                    if pres:
                        self._load_presentation_to_view(pres)
                        return True
        return super().eventFilter(obj, event)

    def _update_library_marker(self) -> None:
        """Destaca discretamente na biblioteca qual apresentação está aberta no momento."""
        current_pres = self.projection_service.current_presentation
        current_id = current_pres.id if current_pres else None

        for i in range(self.list_pres.count()):
            item = self.list_pres.item(i)
            pres: Presentation = item.data(Qt.UserRole)
            if not pres:
                continue
            is_open = (current_id is not None and pres.id == current_id)
            prefix = "▶ " if is_open else ""
            item.setText(f"{prefix}{pres.nome}\n({pres.total_slides} slides)")
            font = item.font()
            font.setBold(is_open)
            item.setFont(font)
            if is_open:
                item.setToolTip(f"{pres.nome} (Aberta no momento)")
            else:
                item.setToolTip(pres.nome)

    def _update_buttons_state(self) -> None:
        """Atualiza a ativação dos botões Fechar e Excluir."""
        has_open = self.projection_service.current_presentation is not None
        if hasattr(self, "btn_close_pres"):
            self.btn_close_pres.setEnabled(has_open)

        has_selected = self.list_pres.currentItem() is not None
        if hasattr(self, "btn_delete_pres"):
            self.btn_delete_pres.setEnabled(has_selected)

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

        current_pres_id = (
            self.projection_service.current_presentation.id
            if self.projection_service.current_presentation
            else None
        )

        for idx, pres in enumerate(presentations):
            item = QListWidgetItem()
            is_open = (current_pres_id is not None and pres.id == current_pres_id)
            prefix = "▶ " if is_open else ""
            item.setText(f"{prefix}{pres.nome}\n({pres.total_slides} slides)")
            font = item.font()
            font.setBold(is_open)
            item.setFont(font)
            if is_open:
                item.setToolTip(f"{pres.nome} (Aberta no momento)")
            else:
                item.setToolTip(pres.nome)
            item.setData(Qt.UserRole, pres)
            self.list_pres.addItem(item)

            if select_id and pres.id == select_id:
                target_row = idx
            elif select_id is None and is_open:
                target_row = idx

        if target_row >= 0:
            self.list_pres.setCurrentRow(target_row)
            if select_id:
                self._load_presentation_to_view(presentations[target_row])
        elif prefer_row is not None:
            if self.list_pres.count() > 0:
                row = max(0, min(prefer_row, self.list_pres.count() - 1))
                self.list_pres.setCurrentRow(row)
            else:
                self._clear_open_presentation()
        else:
            self.list_pres.blockSignals(True)
            self.list_pres.setCurrentRow(-1)
            self.list_pres.clearSelection()
            self.list_pres.blockSignals(False)
            if self.list_pres.count() == 0 and current_pres_id is not None and not search:
                self._clear_open_presentation()

        self._update_library_marker()
        self._update_buttons_state()

    def _clear_open_presentation(self) -> None:
        """Limpa a interface quando nenhuma apresentação estiver carregada."""
        self.projection_service.unload_presentation()
        self.thumbnail_grid.set_slides([], -1)
        self.control_bar.update_slide_state(-1, 0)
        if hasattr(self, "live_preview"):
            self.live_preview.canvas_live.set_live_state(self.projection_service.get_state(), None)
            self.live_preview.canvas_next.clear_next("Nenhum próximo item")
            if self.projection_service.has_overlay:
                self.live_preview.lbl_live_info.setText("Overlay ativo (sem slide base)")
            else:
                self.live_preview.lbl_live_info.setText("Nenhum slide / Fundo preto")
            self.live_preview.lbl_next_info.setText("—")

        # Tira a seleção da lista da biblioteca para que clicar nela de novo a abra novamente
        self.list_pres.blockSignals(True)
        self.list_pres.setCurrentRow(-1)
        self.list_pres.clearSelection()
        self.list_pres.blockSignals(False)

        self._update_library_marker()
        self._update_buttons_state()
        self._update_presented_button()

    def _on_search_changed(self, text: str) -> None:
        self.refresh_presentations()

    def _on_pres_selected(self, item: QListWidgetItem) -> None:
        if not item:
            return
        pres: Presentation = item.data(Qt.UserRole)
        if not pres:
            return
        if (
            self.projection_service.current_presentation
            and self.projection_service.current_presentation.id == pres.id
        ):
            self._update_buttons_state()
            return
        self._load_presentation_to_view(pres)

    def _on_pres_double_clicked(self, item: QListWidgetItem) -> None:
        if not item:
            return
        pres: Presentation = item.data(Qt.UserRole)
        if pres:
            self._load_presentation_to_view(pres)

    def _load_presentation_to_view(self, pres: Presentation) -> None:
        """Carrega a apresentação no projection_service e atualiza as miniaturas."""
        full_pres = self.pres_service.get_presentation(pres.id)
        if not full_pres:
            return

        self.projection_service.load_presentation(full_pres, start_index=0)
        self.thumbnail_grid.set_slides(full_pres.slides or [], current_index=0)
        self._update_library_marker()
        self._update_buttons_state()
        self._update_presented_button()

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

    def _update_presented_button(self) -> None:
        if not hasattr(self, "btn_toggle_presented"):
            return
        slide = self.thumbnail_grid.get_current_slide()
        if slide is None:
            self.btn_toggle_presented.setEnabled(False)
            self.btn_toggle_presented.setText("✓ Marcar como apresentado")
        else:
            self.btn_toggle_presented.setEnabled(True)
            if slide.apresentado:
                self.btn_toggle_presented.setText("Desmarcar apresentado")
            else:
                self.btn_toggle_presented.setText("✓ Marcar como apresentado")

    def _on_toggle_current_slide_presented(self) -> None:
        row = self.thumbnail_grid.list_widget.currentRow()
        if row >= 0:
            self.thumbnail_grid.toggle_slide_presented(row)
            self._update_presented_button()

    def _on_slide_presented_toggled(self, slide_id: int, presented: bool) -> None:
        self.pres_service.set_slide_presented(slide_id, presented)
        self._update_presented_button()

    def _on_clear_presented_marks(self) -> None:
        pres = self.projection_service.current_presentation
        if pres and pres.id:
            self.pres_service.clear_presentation_presented(pres.id)
        self._update_presented_button()

    def _on_thumbs_loading_started(self, total: int) -> None:
        self.thumb_loading_bar.setMaximum(max(1, total))
        self.thumb_loading_bar.setValue(0)
        self.lbl_thumb_loading.setText(f"Carregando miniaturas (0/{total})...")
        self.lbl_thumb_loading.setVisible(True)
        self.thumb_loading_bar.setVisible(True)

    def _on_thumbs_loading_progress(self, loaded: int, total: int) -> None:
        self.thumb_loading_bar.setMaximum(max(1, total))
        self.thumb_loading_bar.setValue(loaded)
        self.lbl_thumb_loading.setText(f"Carregando miniaturas ({loaded}/{total})...")

    def _on_thumbs_loading_finished(self) -> None:
        self.lbl_thumb_loading.setVisible(False)
        self.thumb_loading_bar.setVisible(False)

    def shutdown(self) -> None:
        """Encerra workers de miniaturas ao fechar o aplicativo."""
        self.thumbnail_grid.shutdown()

    def _on_service_slide_changed(self, current, nxt, index: int, total: int) -> None:
        """Atualiza miniaturas e barra de controle quando o slide muda no serviço."""
        self.thumbnail_grid.set_current_index(index)
        self.control_bar.update_slide_state(index, total)
        self._update_presented_button()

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

    # ---------------- MENU DE CONTEXTO, FECHAMENTO E EXCLUSÃO ----------------
    def _show_pres_context_menu(self, pos) -> None:
        item = self.list_pres.itemAt(pos)
        if not item:
            return

        pres: Presentation = item.data(Qt.UserRole)
        is_open = (
            self.projection_service.current_presentation is not None
            and self.projection_service.current_presentation.id == pres.id
        )

        menu = QMenu(self)
        action_open = menu.addAction("📂 Abrir")
        action_close = menu.addAction("⏹️ Fechar Apresentação")
        action_close.setEnabled(is_open)
        action_rename = menu.addAction("✏️ Renomear")
        menu.addSeparator()
        action_delete = menu.addAction("🗑️ Excluir do Catálogo")

        selected = menu.exec(self.list_pres.mapToGlobal(pos))
        if selected == action_open:
            self.list_pres.setCurrentItem(item)
            self._load_presentation_to_view(pres)
        elif selected == action_close:
            self._on_close_presentation_clicked()
        elif selected == action_rename:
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
            self.list_pres.setCurrentItem(item)
            self._on_delete_presentation_clicked()

    def _on_close_presentation_clicked(self) -> bool:
        """Fecha a apresentação aberta atualmente sem apagá-la do catálogo.
        
        Regras de projeção:
        - Se a apresentação estiver ao vivo e NÃO houver overlay: pergunta antes se deseja
          fechar e encerrar a projeção. Se confirmado, encerra a projeção por completo.
        - Se houver overlay ativo: mantém o overlay no telão, descarrega apenas o slide de
          base e altera a origem para 'overlay' (permitindo que o próximo ESC encerre a projeção).
        Retorna True se foi fechada com sucesso, ou False se o usuário cancelou.
        """
        pres = self.projection_service.current_presentation
        if not pres:
            return True

        # Se estiver ao vivo no telão e sem overlay ativo, pede confirmação
        if self.projection_service.is_live and not self.projection_service.has_overlay:
            reply = QMessageBox.question(
                self,
                "Fechar Apresentação",
                "Esta apresentação está sendo projetada. Fechar e encerrar a projeção?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return False

        self._clear_open_presentation()
        return True

    def _on_delete_presentation_clicked(self) -> None:
        """Exclui a apresentação selecionada do catálogo, banco e disco (mantendo o PDF original)."""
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

        # Se a apresentação a excluir estiver aberta ou sendo projetada, executar antes o fluxo de fechar
        if is_current:
            closed = self._on_close_presentation_clicked()
            if not closed:
                return

        # Confirmação de exclusão do catálogo
        reply = QMessageBox.question(
            self,
            "Excluir do Catálogo",
            f"Deseja realmente excluir '{pres.nome}' do catálogo?\n\n"
            "Todos os slides e imagens em cache no TeleLy serão excluídos.\n"
            "O arquivo PDF original no seu computador NÃO será apagado.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        current_row = self.list_pres.currentRow()

        # Exclui registro no banco e cache em disco
        self.pres_service.delete_presentation(pres.id)

        # Atualiza biblioteca
        self.refresh_presentations(prefer_row=current_row)
