"""Página de gerenciamento e projeção de Imagens (PNG, JPG, JPEG)."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, QSize, QEvent
from PySide6.QtGui import QGuiApplication, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QFileDialog,
    QMessageBox,
    QProgressBar,
    QMenu,
)

from app.core.constants import (
    CONFIG_KEY_IMAGE_FIT_MODE,
    CONFIG_KEY_PROJECTOR_SCREEN,
    CONFIG_KEY_THEME_MODE,
    DEFAULT_PROJECTION_HEIGHT,
    DEFAULT_PROJECTION_WIDTH,
    DEFAULT_THEME_MODE,
    MEDIA_FIT_MODE_CONTAIN,
    MEDIA_FIT_MODE_COVER,
)
from app.ui.icons_lucide import lucide_icon
from app.core.paths import get_icon_path
from app.db.repositories.settings_repo import SettingsRepository
from app.models.media import ImageItem
from app.models.projection import OverlayContent, OverlayType
from app.services.image_service import (
    ImageImportWorker,
    ImageLoadWorker,
    ImageService,
    SUPPORTED_IMAGE_EXTENSIONS,
)
from app.services.projection_service import ProjectionService
from app.ui.widgets.flow_layout import FlowLayout

logger = logging.getLogger("telely.images_page")


class ImagesPage(QWidget):
    """Biblioteca de imagens em grade com importação (botão/drag-and-drop) e projeção em tela cheia."""

    def __init__(
        self,
        image_service: ImageService,
        projection_service: ProjectionService,
        settings_repo: Optional[SettingsRepository] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.image_service = image_service
        self.projection_service = projection_service
        self.settings_repo = settings_repo or SettingsRepository()

        self._fit_mode: str = self.settings_repo.get(CONFIG_KEY_IMAGE_FIT_MODE, MEDIA_FIT_MODE_CONTAIN)
        if self._fit_mode not in (MEDIA_FIT_MODE_CONTAIN, MEDIA_FIT_MODE_COVER):
            self._fit_mode = MEDIA_FIT_MODE_CONTAIN

        self._projected_image_id: Optional[int] = None
        self._import_workers: List[ImageImportWorker] = []
        self._load_workers: List[ImageLoadWorker] = []
        self._pending_request_id: int = 0

        self.setAcceptDrops(True)

        self._init_ui()
        self._connect_signals()
        self.refresh_images()

    def update_theme_icons(self, theme_mode: str) -> None:
        """Atualiza os ícones Lucide SVG da aba Imagens conforme o tema ativo."""
        icon_color = "#e4e4e7" if theme_mode == "dark" else "#334155"
        muted_color = "#a1a1aa" if theme_mode == "dark" else "#475569"
        sz = QSize(15, 15)

        self.btn_import.setIcon(lucide_icon("upload", color="#ffffff", size=15))
        self.btn_import.setIconSize(sz)
        self.btn_fit_mode.setIcon(lucide_icon("maximize-2", color=icon_color, size=15))
        self.btn_fit_mode.setIconSize(sz)
        self.btn_delete.setIcon(lucide_icon("trash", color=muted_color, size=15))
        self.btn_delete.setIconSize(sz)

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        # 1. Barra Superior de Ações (responsiva)
        top_bar = FlowLayout(h_spacing=8, v_spacing=6)

        self.btn_import = QPushButton("Importar imagens")
        self.btn_import.setProperty("tipo", "primario")
        self.btn_import.setToolTip("Importa uma ou mais imagens (PNG, JPG, JPEG) para a biblioteca")
        self.btn_import.clicked.connect(self._on_import_clicked)
        top_bar.addWidget(self.btn_import)

        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Buscar imagem por nome...")
        self.txt_search.setMinimumWidth(180)
        self.txt_search.setMaximumWidth(280)
        self.txt_search.textChanged.connect(lambda _: self.refresh_images())
        top_bar.addWidget(self.txt_search)

        self.btn_fit_mode = QPushButton()
        self.btn_fit_mode.setProperty("tipo", "neutro")
        self.btn_fit_mode.setToolTip(
            "Alterna entre Ajustar (imagem inteira com faixas pretas) e Preencher (cobre 100% da tela)"
        )
        self.btn_fit_mode.clicked.connect(self._on_toggle_fit_mode)
        self._update_fit_button_text()
        top_bar.addWidget(self.btn_fit_mode)

        self.btn_delete = QPushButton("Remover")
        self.btn_delete.setProperty("tipo", "perigo")
        self.btn_delete.setToolTip("Remove a imagem selecionada da biblioteca (Delete)")
        self.btn_delete.clicked.connect(self._on_delete_clicked)
        top_bar.addWidget(self.btn_delete)

        current_theme = self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE)
        self.update_theme_icons(current_theme)

        self.btn_hide_overlay = QPushButton("Voltar ao Slide (Esc)")
        self.btn_hide_overlay.setStyleSheet(
            "background-color: #f59e0b; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 6px 12px;"
        )
        self.btn_hide_overlay.clicked.connect(self.projection_service.hide_overlay)
        self.btn_hide_overlay.setVisible(False)
        top_bar.addWidget(self.btn_hide_overlay)

        main_layout.addLayout(top_bar)

        # Barra de progresso para importação em lote
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        main_layout.addWidget(self.progress_bar)

        # 2. Grade de Miniaturas
        self.list_images = QListWidget()
        self.list_images.setViewMode(QListWidget.IconMode)
        self.list_images.setIconSize(QSize(200, 125))
        self.list_images.setGridSize(QSize(224, 165))
        self.list_images.setResizeMode(QListWidget.Adjust)
        self.list_images.setMovement(QListWidget.Static)
        self.list_images.setSpacing(10)
        self.list_images.setWordWrap(True)
        self.list_images.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_images.customContextMenuRequested.connect(self._show_context_menu)
        self.list_images.itemDoubleClicked.connect(self._on_item_double_clicked)
        self.list_images.itemSelectionChanged.connect(self._update_buttons_state)
        self.list_images.installEventFilter(self)
        main_layout.addWidget(self.list_images, stretch=1)

        # 3. Rodapé discreto de status (1 linha)
        self.lbl_footer_status = QLabel(
            "Duplo clique ou Enter para projetar | Arraste arquivos PNG, JPG ou JPEG para importar."
        )
        self.lbl_footer_status.setStyleSheet("color: #888899; font-size: 11px; padding: 2px;")
        main_layout.addWidget(self.lbl_footer_status)

    def _connect_signals(self) -> None:
        self.projection_service.state_changed.connect(self._on_projection_state_changed)

    def _update_fit_button_text(self) -> None:
        if self._fit_mode == MEDIA_FIT_MODE_COVER:
            self.btn_fit_mode.setText("Modo: Preencher")
        else:
            self.btn_fit_mode.setText("Modo: Ajustar")

    def _update_buttons_state(self) -> None:
        self.btn_delete.setEnabled(self.list_images.currentItem() is not None)

    def _get_projection_target_size(self) -> QSize:
        """Retorna a resolução do monitor de projeção configurado (ou Full HD padrão)."""
        screens = QGuiApplication.screens()
        saved_name = self.settings_repo.get(CONFIG_KEY_PROJECTOR_SCREEN, "")
        target = None
        if len(screens) > 1:
            for s in screens:
                if s.name() == saved_name:
                    target = s
                    break
            if target is None:
                for s in screens:
                    if s != QGuiApplication.primaryScreen():
                        target = s
                        break
        elif screens:
            target = screens[0]

        if target:
            geom = target.geometry()
            if geom.width() > 0 and geom.height() > 0:
                return QSize(geom.width(), geom.height())
        return QSize(DEFAULT_PROJECTION_WIDTH, DEFAULT_PROJECTION_HEIGHT)

    # ---------------- DRAG & DROP ----------------
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS:
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event) -> None:
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
        ]
        if paths:
            event.acceptProposedAction()
            self._start_import(paths)

    # ---------------- EVENT FILTER (ENTER / DELETE) ----------------
    def eventFilter(self, obj, event):
        if obj == self.list_images and event.type() == QEvent.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                item = self.list_images.currentItem()
                if item:
                    self.project_image_item(item.data(Qt.UserRole))
                    return True
            if event.key() == Qt.Key_Delete:
                self._on_delete_clicked()
                return True
        return super().eventFilter(obj, event)

    # ---------------- BIBLIOTECA ----------------
    def refresh_images(self, select_id: Optional[int] = None) -> None:
        """Recarrega a grade de miniaturas a partir do banco de dados."""
        search = self.txt_search.text()
        images = self.image_service.list_images(search)

        self.list_images.clear()
        target_row = -1

        for idx, img_item in enumerate(images):
            list_item = QListWidgetItem()
            list_item.setText(img_item.nome)
            list_item.setToolTip(f"{img_item.nome} ({img_item.largura}x{img_item.altura})")
            list_item.setData(Qt.UserRole, img_item)
            list_item.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)

            thumb_path = self.image_service.ensure_thumbnail(img_item)
            if thumb_path and thumb_path.is_file():
                pix = QPixmap(str(thumb_path))
                if not pix.isNull():
                    list_item.setIcon(QIcon(pix.scaled(QSize(200, 125), Qt.KeepAspectRatio, Qt.SmoothTransformation)))

            self.list_images.addItem(list_item)
            if select_id is not None and img_item.id == select_id:
                target_row = idx

        if target_row >= 0:
            self.list_images.setCurrentRow(target_row)
        self._update_buttons_state()

    def _on_import_clicked(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Importar Imagens",
            "",
            "Imagens (*.png *.jpg *.jpeg)",
        )
        if files:
            self._start_import(files)

    def _start_import(self, file_paths: List[str]) -> None:
        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(len(file_paths))
        self.progress_bar.setValue(0)
        self.btn_import.setEnabled(False)

        worker = ImageImportWorker(self.image_service, file_paths, parent=self)
        self._import_workers.append(worker)
        worker.progress.connect(self._on_import_progress)
        worker.error.connect(self._on_import_error)
        worker.all_finished.connect(lambda count, w=worker: self._on_import_finished(w, count))
        worker.start()

    def _on_import_progress(self, current: int, total: int, msg: str) -> None:
        self.progress_bar.setMaximum(total)
        self.progress_bar.setValue(current)
        self.lbl_footer_status.setText(msg)

    def _on_import_error(self, error_msg: str) -> None:
        QMessageBox.warning(self, "Aviso na Importação de Imagens", error_msg)

    def _on_import_finished(self, worker: ImageImportWorker, imported_count: int) -> None:
        if worker in self._import_workers:
            self._import_workers.remove(worker)
        self.progress_bar.setVisible(False)
        self.btn_import.setEnabled(True)
        self.refresh_images()
        self.lbl_footer_status.setText(
            f"{imported_count} imagem(ns) importada(s). Duplo clique ou Enter para projetar."
        )

    # ---------------- PROJEÇÃO E NAVEGAÇÃO ----------------
    def _on_toggle_fit_mode(self) -> None:
        if self._fit_mode == MEDIA_FIT_MODE_CONTAIN:
            self._fit_mode = MEDIA_FIT_MODE_COVER
        else:
            self._fit_mode = MEDIA_FIT_MODE_CONTAIN

        self.settings_repo.set(CONFIG_KEY_IMAGE_FIT_MODE, self._fit_mode)
        self._update_fit_button_text()

        # Atualiza na hora se houver imagem sendo projetada
        ov = self.projection_service.overlay
        if ov and ov.tipo == OverlayType.IMAGE:
            updated = OverlayContent(
                tipo=OverlayType.IMAGE,
                titulo=ov.titulo,
                corpo=ov.corpo,
                referencia_opcional=ov.referencia_opcional,
                media_path=ov.media_path,
                fit_mode=self._fit_mode,
                media_pixmap=ov.media_pixmap,
            )
            self.projection_service.show_overlay(updated)

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        img_item: ImageItem = item.data(Qt.UserRole)
        if img_item:
            self.project_image_item(img_item)

    def project_image_item(self, img_item: ImageItem, synchronous: bool = False) -> None:
        """Carrega a imagem redimensionada (EXIF-aware) e projeta como overlay em tela cheia."""
        if not img_item or not img_item.exists:
            QMessageBox.warning(self, "Imagem Indisponível", f"O arquivo da imagem '{img_item.nome}' não foi encontrado.")
            return

        self._projected_image_id = img_item.id
        target_size = self._get_projection_target_size()

        if synchronous:
            from app.ui.render_helper import load_scaled_qimage
            qimg = load_scaled_qimage(img_item.caminho, target_size.width(), target_size.height())
            if qimg.isNull():
                QMessageBox.warning(self, "Erro ao Abrir Imagem", f"Não foi possível carregar '{img_item.nome}'.")
                return
            self._emit_image_overlay(img_item, qimg, self._fit_mode)
            return

        self._pending_request_id += 1
        req_id = self._pending_request_id
        worker = ImageLoadWorker(
            image_id=img_item.id or 0,
            image_path=img_item.caminho,
            max_w=target_size.width(),
            max_h=target_size.height(),
            fit_mode=self._fit_mode,
            parent=self,
        )
        self._load_workers.append(worker)
        worker.loaded.connect(
            lambda _id, qimg, fm, it=img_item, r=req_id, w=worker: self._on_image_loaded(w, r, it, qimg, fm)
        )
        worker.failed.connect(lambda _id, err, w=worker: self._on_image_load_failed(w, err))
        worker.start()

    def _on_image_loaded(
        self,
        worker: ImageLoadWorker,
        req_id: int,
        img_item: ImageItem,
        qimg: QImage,
        fit_mode: str,
    ) -> None:
        if worker in self._load_workers:
            self._load_workers.remove(worker)
        if req_id != self._pending_request_id:
            return
        self._emit_image_overlay(img_item, qimg, fit_mode)

    def _on_image_load_failed(self, worker: ImageLoadWorker, err: str) -> None:
        if worker in self._load_workers:
            self._load_workers.remove(worker)
        QMessageBox.warning(self, "Erro ao Projetar Imagem", err)

    def _emit_image_overlay(self, img_item: ImageItem, qimg: QImage, fit_mode: str) -> None:
        overlay = OverlayContent(
            tipo=OverlayType.IMAGE,
            titulo=img_item.nome,
            corpo="",
            media_path=img_item.caminho,
            fit_mode=fit_mode,
            media_pixmap=QPixmap.fromImage(qimg),
        )
        self.projection_service.show_overlay(overlay)

    def navigate_image(self, delta: int) -> bool:
        """Navega para imagem anterior (-1) ou seguinte (+1) da grade enquanto estiver projetando imagem."""
        count = self.list_images.count()
        if count == 0:
            return False

        row = self.list_images.currentRow()
        if row < 0:
            row = 0
        else:
            new_row = row + delta
            if new_row < 0 or new_row >= count:
                return False
            row = new_row

        self.list_images.setCurrentRow(row)
        item = self.list_images.item(row)
        if item:
            img_item: ImageItem = item.data(Qt.UserRole)
            if img_item:
                self.project_image_item(img_item)
                return True
        return False

    def _on_projection_state_changed(self, state) -> None:
        is_image_overlay = bool(state.has_overlay and state.overlay and state.overlay.tipo == OverlayType.IMAGE)
        self.btn_hide_overlay.setVisible(state.has_overlay)
        if is_image_overlay:
            self.lbl_footer_status.setText(f"Projetando: {state.overlay.titulo} (Esc para sair)")
            self.lbl_footer_status.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 11px; padding: 2px;")
        else:
            self._projected_image_id = None
            self.lbl_footer_status.setText(
                "Duplo clique ou Enter para projetar | Arraste arquivos PNG, JPG ou JPEG para importar."
            )
            self.lbl_footer_status.setStyleSheet("color: #888899; font-size: 11px; padding: 2px;")

    # ---------------- CONTEXTO E REMOÇÃO ----------------
    def _show_context_menu(self, pos) -> None:
        item = self.list_images.itemAt(pos)
        if not item:
            return
        self.list_images.setCurrentItem(item)
        img_item: ImageItem = item.data(Qt.UserRole)

        menu = QMenu(self)
        action_project = menu.addAction("Projetar Imagem")
        menu.addSeparator()
        action_delete = menu.addAction("Remover da Biblioteca")

        chosen = menu.exec(self.list_images.mapToGlobal(pos))
        if chosen == action_project and img_item:
            self.project_image_item(img_item)
        elif chosen == action_delete:
            self._on_delete_clicked()

    def _on_delete_clicked(self) -> None:
        item = self.list_images.currentItem()
        if not item:
            return
        img_item: ImageItem = item.data(Qt.UserRole)
        if not img_item or img_item.id is None:
            return

        reply = QMessageBox.question(
            self,
            "Remover Imagem",
            f"Deseja remover '{img_item.nome}' da biblioteca do TeleLy?\n\n"
            "Apenas a cópia interna do TeleLy será excluída.\n"
            "A imagem original no seu computador NÃO será apagada.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        # Se estiver sendo projetada agora, fecha o overlay
        ov = self.projection_service.overlay
        if ov and ov.tipo == OverlayType.IMAGE and ov.media_path == img_item.caminho:
            self.projection_service.handle_escape()

        self.image_service.delete_image(img_item.id)
        self.refresh_images()
