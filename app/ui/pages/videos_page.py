"""Página de gerenciamento e reprodução de Vídeos (MP4, MOV) com Qt Multimedia."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, QSize, QEvent
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QSplitter,
    QLabel,
    QLineEdit,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QFileDialog,
    QMessageBox,
    QSlider,
    QComboBox,
    QFrame,
    QMenu,
)

from app.core.constants import (
    CONFIG_KEY_THEME_MODE,
    DEFAULT_THEME_MODE,
    MEDIA_FIT_MODE_CONTAIN,
    MEDIA_FIT_MODE_COVER,
    VIDEO_ON_END_CLOSE,
    VIDEO_ON_END_HOLD,
    VIDEO_ON_END_LOOP,
)
from app.ui.icons_lucide import lucide_icon
from app.core.paths import get_icon_path
from app.db.repositories.settings_repo import SettingsRepository
from app.models.media import VideoItem
from app.models.projection import OverlayType
from app.services.projection_service import ProjectionService
from app.services.video_player_controller import VideoPlaybackController
from app.services.video_service import (
    SUPPORTED_VIDEO_EXTENSIONS,
    VideoService,
    VideoThumbnailExtractor,
)
from app.ui.render_helper import compute_media_rects
from app.ui.widgets.flow_layout import FlowLayout

logger = logging.getLogger("telely.videos_page")


def _format_ms(ms: int) -> str:
    if ms <= 0:
        return "00:00"
    total_sec = int(ms // 1000)
    hours = total_sec // 3600
    minutes = (total_sec % 3600) // 60
    seconds = total_sec % 60
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


class VideoPreviewCanvas(QWidget):
    """Pré-visualização compacta do operador que recebe os mesmos quadros do QVideoSink único."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumSize(280, 158)
        self._frame: Optional[QImage] = None
        self._fit_mode: str = MEDIA_FIT_MODE_CONTAIN
        self.setStyleSheet("background-color: #0d0d11; border-radius: 6px;")

    def set_frame(self, frame: Optional[QImage]) -> None:
        self._frame = frame
        self.update()

    def set_fit_mode(self, fit_mode: str) -> None:
        self._fit_mode = fit_mode
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        painter.fillRect(0, 0, w, h, QColor(10, 10, 14))

        if isinstance(self._frame, QImage) and not self._frame.isNull():
            src_rect, dst_rect = compute_media_rects(
                self._frame.width(), self._frame.height(), w, h, self._fit_mode
            )
            if not src_rect.isEmpty() and not dst_rect.isEmpty():
                painter.drawImage(dst_rect, self._frame, src_rect)
        else:
            painter.setPen(QColor(110, 110, 130))
            painter.setFont(QFont("Segoe UI", 11))
            painter.drawText(0, 0, w, h, Qt.AlignCenter, "Nenhum vídeo em reprodução")


class VideosPage(QWidget):
    """Biblioteca de vídeos em grade, preview compacto do operador e controles completos de reprodução."""

    def __init__(
        self,
        video_service: VideoService,
        video_controller: VideoPlaybackController,
        projection_service: ProjectionService,
        settings_repo: Optional[SettingsRepository] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.video_service = video_service
        self.video_controller = video_controller
        self.projection_service = projection_service
        self.settings_repo = settings_repo or SettingsRepository()

        self._thumb_extractor = VideoThumbnailExtractor(self.video_service, parent=self)
        self._slider_pressed: bool = False
        self._duration_ms: int = 0

        self.setAcceptDrops(True)

        self._init_ui()
        self._connect_signals()
        self.refresh_videos()
        current_theme = self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE)
        self.update_theme_icons(current_theme)

    def update_theme_icons(self, theme_mode: str) -> None:
        """Atualiza os ícones Lucide SVG da aba Vídeos conforme o tema ativo."""
        icon_color = "#e4e4e7" if theme_mode == "dark" else "#334155"
        muted_color = "#a1a1aa" if theme_mode == "dark" else "#475569"
        sz = QSize(15, 15)

        self.btn_import.setIcon(lucide_icon("upload", color="#ffffff", size=15))
        self.btn_import.setIconSize(sz)
        self.btn_fit_mode.setIcon(lucide_icon("maximize-2", color=icon_color, size=15))
        self.btn_fit_mode.setIconSize(sz)
        self.btn_delete.setIcon(lucide_icon("trash", color=muted_color, size=15))
        self.btn_delete.setIconSize(sz)
        play_icon = "pause" if "Pausar" in self.btn_play_pause.text() else "play"
        self.btn_play_pause.setIcon(lucide_icon(play_icon, color="#ffffff", size=15))
        self.btn_play_pause.setIconSize(sz)
        self.btn_stop.setIcon(lucide_icon("square", color=icon_color, size=15))
        self.btn_stop.setIconSize(sz)
        self.btn_repeat.setIcon(lucide_icon("repeat", color=icon_color, size=15))
        self.btn_repeat.setIconSize(sz)
        mute_icon = "volume-x" if self.btn_mute.isChecked() else "volume-2"
        self.btn_mute.setIcon(lucide_icon(mute_icon, color=icon_color, size=15))
        self.btn_mute.setIconSize(sz)

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        # 1. Barra Superior (responsiva)
        top_bar = FlowLayout(h_spacing=8, v_spacing=6)

        self.btn_import = QPushButton("Importar vídeos")
        self.btn_import.setProperty("tipo", "primario")
        self.btn_import.setToolTip("Importa vídeos MP4 ou MOV para a biblioteca")
        self.btn_import.clicked.connect(self._on_import_clicked)
        top_bar.addWidget(self.btn_import)

        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Buscar vídeo por nome...")
        self.txt_search.setMinimumWidth(180)
        self.txt_search.setMaximumWidth(280)
        self.txt_search.textChanged.connect(lambda _: self.refresh_videos())
        top_bar.addWidget(self.txt_search)

        self.btn_fit_mode = QPushButton()
        self.btn_fit_mode.setProperty("tipo", "neutro")
        self.btn_fit_mode.setToolTip(
            "Alterna entre Ajustar (vídeo inteiro com faixas pretas) e Preencher (cobre 100% da tela)"
        )
        self.btn_fit_mode.clicked.connect(self._on_toggle_fit_mode)
        self._update_fit_button_text()
        top_bar.addWidget(self.btn_fit_mode)

        self.btn_delete = QPushButton("Remover")
        self.btn_delete.setProperty("tipo", "perigo")
        self.btn_delete.setToolTip("Remove o vídeo selecionado da biblioteca (Delete)")
        self.btn_delete.clicked.connect(self._on_delete_clicked)
        top_bar.addWidget(self.btn_delete)

        self.btn_hide_overlay = QPushButton("Voltar ao Slide (Esc)")
        self.btn_hide_overlay.setStyleSheet(
            "background-color: #f59e0b; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 6px 12px;"
        )
        self.btn_hide_overlay.clicked.connect(self.projection_service.handle_escape)
        self.btn_hide_overlay.setVisible(False)
        top_bar.addWidget(self.btn_hide_overlay)

        main_layout.addLayout(top_bar)

        # 2. Área Central: Biblioteca (esq) + Preview & Controles (dir)
        splitter = QSplitter(Qt.Horizontal, self)

        # Biblioteca em Grade
        self.list_videos = QListWidget()
        self.list_videos.setViewMode(QListWidget.IconMode)
        self.list_videos.setIconSize(QSize(200, 125))
        self.list_videos.setGridSize(QSize(228, 178))
        self.list_videos.setResizeMode(QListWidget.Adjust)
        self.list_videos.setMovement(QListWidget.Static)
        self.list_videos.setSpacing(10)
        self.list_videos.setWordWrap(True)
        self.list_videos.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_videos.customContextMenuRequested.connect(self._show_context_menu)
        self.list_videos.itemDoubleClicked.connect(self._on_item_double_clicked)
        self.list_videos.itemSelectionChanged.connect(self._update_buttons_state)
        self.list_videos.installEventFilter(self)
        splitter.addWidget(self.list_videos)

        # Painel Direito: Preview compacto + Controles de Reprodução
        right_panel = QFrame()
        right_panel.setProperty("class", "preview-card")
        r_layout = QVBoxLayout(right_panel)
        r_layout.setContentsMargins(10, 10, 10, 10)
        r_layout.setSpacing(10)

        lbl_prev = QLabel("Pré-visualização do Vídeo")
        lbl_prev.setStyleSheet("font-weight: bold; font-size: 12px;")
        r_layout.addWidget(lbl_prev)

        self.preview_canvas = VideoPreviewCanvas(parent=right_panel)
        self.preview_canvas.set_fit_mode(self.video_controller.fit_mode)
        r_layout.addWidget(self.preview_canvas, stretch=1)

        # Barra de progresso com tempo atual e total
        progress_row = QHBoxLayout()
        progress_row.setSpacing(8)
        self.lbl_time_current = QLabel("00:00")
        self.lbl_time_current.setStyleSheet("font-family: monospace; font-size: 11px;")
        progress_row.addWidget(self.lbl_time_current)

        self.slider_progress = QSlider(Qt.Horizontal)
        self.slider_progress.setRange(0, 0)
        self.slider_progress.sliderPressed.connect(self._on_slider_pressed)
        self.slider_progress.sliderReleased.connect(self._on_slider_released)
        self.slider_progress.sliderMoved.connect(self._on_slider_moved)
        progress_row.addWidget(self.slider_progress, stretch=1)

        self.lbl_time_total = QLabel("00:00")
        self.lbl_time_total.setStyleSheet("font-family: monospace; font-size: 11px;")
        progress_row.addWidget(self.lbl_time_total)
        r_layout.addLayout(progress_row)

        # Botões Play/Pause, Parar, Repetir
        transport_row = QHBoxLayout()
        transport_row.setSpacing(8)

        self.btn_play_pause = QPushButton("Reproduzir (Espaço)")
        self.btn_play_pause.setProperty("tipo", "navegacao-primario")
        self.btn_play_pause.clicked.connect(self._on_play_pause_clicked)
        transport_row.addWidget(self.btn_play_pause, stretch=2)

        self.btn_stop = QPushButton("Parar")
        self.btn_stop.setProperty("tipo", "neutro")
        self.btn_stop.clicked.connect(self._on_stop_clicked)
        transport_row.addWidget(self.btn_stop, stretch=1)

        self.btn_repeat = QPushButton("Repetir")
        self.btn_repeat.setProperty("tipo", "neutro")
        self.btn_repeat.setCheckable(True)
        self.btn_repeat.setChecked(self.video_controller.is_repeat)
        self.btn_repeat.toggled.connect(self._on_repeat_toggled)
        transport_row.addWidget(self.btn_repeat)
        r_layout.addLayout(transport_row)

        # Volume e Mudo
        vol_row = QHBoxLayout()
        vol_row.setSpacing(8)
        self.btn_mute = QPushButton("Som")
        self.btn_mute.setProperty("tipo", "neutro")
        self.btn_mute.setCheckable(True)
        self.btn_mute.setMinimumWidth(82)
        self.btn_mute.toggled.connect(self._on_mute_toggled)
        vol_row.addWidget(self.btn_mute)

        self.slider_volume = QSlider(Qt.Horizontal)
        self.slider_volume.setRange(0, 100)
        self.slider_volume.setValue(self.video_controller.volume)
        self.slider_volume.valueChanged.connect(self._on_volume_changed)
        vol_row.addWidget(self.slider_volume, stretch=1)

        self.lbl_volume = QLabel(f"{self.video_controller.volume}%")
        self.lbl_volume.setFixedWidth(38)
        vol_row.addWidget(self.lbl_volume)
        r_layout.addLayout(vol_row)

        # Comportamento "Ao terminar"
        end_row = QHBoxLayout()
        end_row.setSpacing(8)
        end_row.addWidget(QLabel("Ao terminar:"))
        self.combo_on_end = QComboBox()
        self.combo_on_end.addItem("Manter último quadro", VIDEO_ON_END_HOLD)
        self.combo_on_end.addItem("Fechar", VIDEO_ON_END_CLOSE)
        self.combo_on_end.addItem("Repetir", VIDEO_ON_END_LOOP)
        idx_end = self.combo_on_end.findData(self.video_controller.on_end_action)
        if idx_end >= 0:
            self.combo_on_end.setCurrentIndex(idx_end)
        self.combo_on_end.currentIndexChanged.connect(self._on_end_combo_changed)
        end_row.addWidget(self.combo_on_end, stretch=1)
        r_layout.addLayout(end_row)

        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        main_layout.addWidget(splitter, stretch=1)

        # 3. Rodapé discreto de status (1 linha)
        self.lbl_footer_status = QLabel(
            "Duplo clique ou Enter para projetar | Espaço para Play/Pause | Arraste MP4 ou MOV para importar."
        )
        self.lbl_footer_status.setStyleSheet("color: #888899; font-size: 11px; padding: 2px;")
        main_layout.addWidget(self.lbl_footer_status)

    def _connect_signals(self) -> None:
        self.video_controller.position_changed.connect(self._on_position_changed)
        self.video_controller.duration_changed.connect(self._on_duration_changed)
        self.video_controller.playback_state_changed.connect(self._on_playback_state_changed)
        self.video_controller.error_occurred.connect(self._on_playback_error)
        self.projection_service.video_frame_updated.connect(self.preview_canvas.set_frame)
        self.projection_service.state_changed.connect(self._on_projection_state_changed)
        self._thumb_extractor.thumbnail_ready.connect(self._on_thumbnail_ready)

    def _update_fit_button_text(self) -> None:
        if self.video_controller.fit_mode == MEDIA_FIT_MODE_COVER:
            self.btn_fit_mode.setText("Modo: Preencher")
        else:
            self.btn_fit_mode.setText("Modo: Ajustar")

    def _update_buttons_state(self) -> None:
        self.btn_delete.setEnabled(self.list_videos.currentItem() is not None)

    # ---------------- DRAG & DROP ----------------
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS:
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event) -> None:
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS
        ]
        if paths:
            event.acceptProposedAction()
            self._import_files(paths)

    # ---------------- EVENT FILTER (ENTER / DELETE) ----------------
    def eventFilter(self, obj, event):
        if obj == self.list_videos and event.type() == QEvent.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                item = self.list_videos.currentItem()
                if item:
                    self._activate_video_item(item.data(Qt.UserRole))
                    return True
            if event.key() == Qt.Key_Delete:
                self._on_delete_clicked()
                return True
        return super().eventFilter(obj, event)

    # ---------------- BIBLIOTECA ----------------
    def refresh_videos(self, select_id: Optional[int] = None) -> None:
        search = self.txt_search.text()
        videos = self.video_service.list_videos(search)

        self.list_videos.clear()
        target_row = -1

        for idx, vid in enumerate(videos):
            list_item = QListWidgetItem()
            if not vid.exists:
                list_item.setText(f"{vid.nome}\n[Arquivo não encontrado]")
                list_item.setToolTip(f"Arquivo ausente: {vid.caminho}\nClique com o botão direito para 'Localizar...'")
                list_item.setForeground(QColor("#dc2626"))
            else:
                list_item.setText(f"{vid.nome}\n({vid.duration_formatted})")
                list_item.setToolTip(f"{vid.nome} — {vid.duration_formatted}\n{vid.caminho}")

            list_item.setData(Qt.UserRole, vid)
            list_item.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)

            thumb_loaded = False
            if vid.thumb_path and Path(vid.thumb_path).is_file():
                pix = QPixmap(vid.thumb_path)
                if not pix.isNull():
                    list_item.setIcon(QIcon(pix.scaled(QSize(200, 125), Qt.KeepAspectRatio, Qt.SmoothTransformation)))
                    thumb_loaded = True

            if not thumb_loaded:
                # Placeholder escuro limpo até a extração terminar
                placeholder = QPixmap(200, 125)
                placeholder.fill(QColor("#1e293b") if vid.exists else QColor("#451a1a"))
                list_item.setIcon(QIcon(placeholder))
                if vid.exists and not vid.thumb_path:
                    self._thumb_extractor.enqueue(vid)

            self.list_videos.addItem(list_item)
            if select_id is not None and vid.id == select_id:
                target_row = idx

        if target_row >= 0:
            self.list_videos.setCurrentRow(target_row)
        self._update_buttons_state()

    def _on_thumbnail_ready(self, video_id: int, duration_ms: int, thumb_path: str) -> None:
        for i in range(self.list_videos.count()):
            item = self.list_videos.item(i)
            vid: VideoItem = item.data(Qt.UserRole)
            if vid and vid.id == video_id:
                vid.duracao_ms = duration_ms
                if thumb_path:
                    vid.thumb_path = thumb_path
                item.setText(f"{vid.nome}\n({vid.duration_formatted})")
                if thumb_path and Path(thumb_path).is_file():
                    pix = QPixmap(thumb_path)
                    if not pix.isNull():
                        item.setIcon(QIcon(pix.scaled(QSize(200, 125), Qt.KeepAspectRatio, Qt.SmoothTransformation)))
                break

    def _on_import_clicked(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Importar Vídeos",
            "",
            "Vídeos (*.mp4 *.mov)",
        )
        if files:
            self._import_files(files)

    def _import_files(self, file_paths: List[str]) -> None:
        errors: List[str] = []
        last_id: Optional[int] = None
        for p in file_paths:
            try:
                item = self.video_service.import_video(p)
                last_id = item.id
            except Exception as e:
                errors.append(f"{Path(p).name}: {e}")

        if errors:
            QMessageBox.warning(
                self,
                "Aviso na Importação de Vídeos",
                "Alguns vídeos não puderam ser importados:\n\n" + "\n".join(errors[:5]),
            )
        self.refresh_videos(select_id=last_id)

    # ---------------- PROJEÇÃO E CONTROLES ----------------
    def _on_toggle_fit_mode(self) -> None:
        new_mode = (
            MEDIA_FIT_MODE_COVER
            if self.video_controller.fit_mode == MEDIA_FIT_MODE_CONTAIN
            else MEDIA_FIT_MODE_CONTAIN
        )
        self.video_controller.set_fit_mode(new_mode)
        self.preview_canvas.set_fit_mode(new_mode)
        self._update_fit_button_text()

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        vid: VideoItem = item.data(Qt.UserRole)
        if vid:
            self._activate_video_item(vid)

    def _activate_video_item(self, vid: VideoItem) -> None:
        if not vid.exists:
            reply = QMessageBox.question(
                self,
                "Arquivo Não Encontrado",
                f"O vídeo '{vid.nome}' não foi encontrado no caminho original:\n{vid.caminho}\n\n"
                "Deseja localizar o arquivo agora?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if reply == QMessageBox.Yes:
                self._relocate_video(vid)
            return

        self.video_controller.play_video(vid)

    def _relocate_video(self, vid: VideoItem) -> None:
        if vid.id is None:
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            f"Localizar vídeo '{vid.nome}'",
            "",
            "Vídeos (*.mp4 *.mov)",
        )
        if not file_path:
            return
        try:
            self.video_service.relocate_video(vid.id, file_path)
            self.refresh_videos(select_id=vid.id)
        except Exception as e:
            QMessageBox.warning(self, "Erro ao Localizar Vídeo", str(e))

    def _on_play_pause_clicked(self) -> None:
        if self.video_controller.current_video is None:
            item = self.list_videos.currentItem()
            if item:
                self._activate_video_item(item.data(Qt.UserRole))
                return
        self.video_controller.toggle_play_pause()

    def toggle_play_pause_shortcut(self) -> None:
        """Acionado pela tecla Espaço na aba Vídeos."""
        self._on_play_pause_clicked()

    def _on_stop_clicked(self) -> None:
        self.video_controller.stop()
        if self.projection_service.overlay and self.projection_service.overlay.tipo == OverlayType.VIDEO:
            self.projection_service.handle_escape()

    def _on_repeat_toggled(self, checked: bool) -> None:
        self.video_controller.set_repeat(checked)
        idx = self.combo_on_end.findData(self.video_controller.on_end_action)
        if idx >= 0:
            self.combo_on_end.blockSignals(True)
            self.combo_on_end.setCurrentIndex(idx)
            self.combo_on_end.blockSignals(False)

    def _on_end_combo_changed(self, _index: int) -> None:
        action = self.combo_on_end.currentData()
        if action:
            self.video_controller.set_on_end_action(action)
            self.btn_repeat.blockSignals(True)
            self.btn_repeat.setChecked(self.video_controller.is_repeat)
            self.btn_repeat.blockSignals(False)

    def _on_mute_toggled(self, checked: bool) -> None:
        self.btn_mute.setText("Mudo" if checked else "Som")
        self.video_controller.set_muted(checked)

    def _on_volume_changed(self, val: int) -> None:
        self.lbl_volume.setText(f"{val}%")
        self.video_controller.set_volume(val)

    def _on_slider_pressed(self) -> None:
        self._slider_pressed = True

    def _on_slider_moved(self, val: int) -> None:
        self.lbl_time_current.setText(_format_ms(val))

    def _on_slider_released(self) -> None:
        self._slider_pressed = False
        self.video_controller.seek(self.slider_progress.value())

    def _on_position_changed(self, pos_ms: int) -> None:
        if not self._slider_pressed:
            self.slider_progress.setValue(pos_ms)
            self.lbl_time_current.setText(_format_ms(pos_ms))

    def _on_duration_changed(self, dur_ms: int) -> None:
        self._duration_ms = dur_ms
        self.slider_progress.setRange(0, max(0, dur_ms))
        self.lbl_time_total.setText(_format_ms(dur_ms))

    def _on_playback_state_changed(self, state: str) -> None:
        if state == "playing":
            self.btn_play_pause.setText("❚❚ Pausar (Espaço)")
        else:
            self.btn_play_pause.setText("▶ Reproduzir (Espaço)")

    def _on_playback_error(self, msg: str) -> None:
        QMessageBox.warning(self, "Erro de Reprodução de Vídeo", msg)

    def _on_projection_state_changed(self, state) -> None:
        is_video_overlay = bool(state.has_overlay and state.overlay and state.overlay.tipo == OverlayType.VIDEO)
        self.btn_hide_overlay.setVisible(state.has_overlay)
        if is_video_overlay:
            self.lbl_footer_status.setText(f"Projetando: {state.overlay.titulo} (Esc para sair)")
            self.lbl_footer_status.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 11px; padding: 2px;")
        else:
            self.lbl_footer_status.setText(
                "Duplo clique ou Enter para projetar | Espaço para Play/Pause | Arraste MP4 ou MOV para importar."
            )
            self.lbl_footer_status.setStyleSheet("color: #888899; font-size: 11px; padding: 2px;")

    # ---------------- CONTEXTO E REMOÇÃO ----------------
    def _show_context_menu(self, pos) -> None:
        item = self.list_videos.itemAt(pos)
        if not item:
            return
        self.list_videos.setCurrentItem(item)
        vid: VideoItem = item.data(Qt.UserRole)

        menu = QMenu(self)
        action_play = menu.addAction("Projetar Vídeo")
        action_play.setEnabled(bool(vid and vid.exists))
        action_locate = menu.addAction("Localizar...")
        menu.addSeparator()
        action_delete = menu.addAction("Remover da Biblioteca")

        chosen = menu.exec(self.list_videos.mapToGlobal(pos))
        if chosen == action_play and vid:
            self._activate_video_item(vid)
        elif chosen == action_locate and vid:
            self._relocate_video(vid)
        elif chosen == action_delete:
            self._on_delete_clicked()

    def _on_delete_clicked(self) -> None:
        item = self.list_videos.currentItem()
        if not item:
            return
        vid: VideoItem = item.data(Qt.UserRole)
        if not vid or vid.id is None:
            return

        reply = QMessageBox.question(
            self,
            "Remover Vídeo",
            f"Deseja remover '{vid.nome}' da biblioteca do TeleLy?\n\n"
            "O arquivo original no seu computador NÃO será apagado.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        if self.video_controller.current_video and self.video_controller.current_video.id == vid.id:
            self.video_controller.stop()
            if self.projection_service.overlay and self.projection_service.overlay.tipo == OverlayType.VIDEO:
                self.projection_service.handle_escape()

        self.video_service.delete_video(vid.id)
        self.refresh_videos()

    def shutdown(self) -> None:
        """Para extração de miniaturas e reprodução ao fechar a aplicação."""
        self._thumb_extractor.stop()
        self.video_controller.stop()
