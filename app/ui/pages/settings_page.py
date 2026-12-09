"""Página de configurações do sistema (Monitores, Resolução, Pastas, Estilos e Licenças)."""
from __future__ import annotations

import logging
from typing import Optional
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QUrl, Signal, QEvent, QObject
from PySide6.QtGui import QGuiApplication, QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGroupBox,
    QLabel,
    QComboBox,
    QPushButton,
    QMessageBox,
    QCheckBox,
    QScrollArea,
    QFrame,
)

from app.core.constants import (
    APP_VERSION,
    APP_AUTHOR,
    APP_YEAR,
    CONFIG_KEY_PROJECTOR_SCREEN,
    CONFIG_KEY_DEFAULT_DPI,
    CONFIG_KEY_ALWAYS_OPEN_TEST_WINDOW,
    CONFIG_KEY_THEME_MODE,
    CONFIG_KEY_COPY_VIDEOS_ON_IMPORT,
    CONFIG_KEY_AUDIO_OUTPUT_DEVICE,
    THEME_LIGHT,
    THEME_DARK,
    DEFAULT_THEME_MODE,
)
from app.core.paths import get_base_data_dir, get_icon_path
from app.db.repositories.settings_repo import SettingsRepository
from app.db.repositories.bible_repo import BibleRepository
from app.ui.icons_lucide import lucide_icon

logger = logging.getLogger("telely.settings_page")


class UnfocusedWheelBlocker(QObject):
    """Filtro de evento que bloqueia o wheelEvent caso o controle não tenha foco."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Wheel:
            if not obj.hasFocus():
                event.ignore()
                return True
        return super().eventFilter(obj, event)


class SettingsPage(QWidget):
    """Configuração de monitores, resolução, armazenamento, temas e licenças com layout rolável."""

    theme_changed = Signal(str)
    audio_device_changed = Signal(str)

    def __init__(
        self,
        settings_repo: SettingsRepository,
        bible_repo: Optional[BibleRepository] = None,
        projection_service: Optional[object] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.settings_repo = settings_repo
        self.bible_repo = bible_repo or BibleRepository()
        self.projection_service = projection_service

        self._is_editing: bool = False
        self._snapshot_theme: str = DEFAULT_THEME_MODE
        self._snapshot_screen: str = ""
        self._snapshot_dpi: str = "150"
        self._snapshot_always_test: bool = False
        self._snapshot_copy_videos: bool = False
        self._snapshot_audio_device: str = ""

        self._wheel_blocker = UnfocusedWheelBlocker(self)

        self._init_ui()
        self.load_saved_settings()
        self._take_snapshot()
        self.set_locked(True)

    def _init_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Área Rolável Principal (Requisito 5)
        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        content_widget = QWidget()
        layout = QVBoxLayout(content_widget)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(16)

        lbl_title = QLabel("Configurações do TeleLy")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout.addWidget(lbl_title)

        # 0. Seção de Tema e Aparência
        group_theme = QGroupBox("Aparência do Sistema (Tema)")
        t_layout = QVBoxLayout(group_theme)
        t_layout.setContentsMargins(16, 16, 16, 16)
        t_layout.setSpacing(10)

        lbl_theme_desc = QLabel("Escolha o tema visual do console de controle. O Modo Claro é o padrão do sistema.")
        lbl_theme_desc.setWordWrap(True)
        lbl_theme_desc.setStyleSheet("font-size: 12px; opacity: 0.8;")
        t_layout.addWidget(lbl_theme_desc)

        theme_row = QHBoxLayout()
        theme_row.setSpacing(10)
        self.combo_theme = QComboBox()
        self.combo_theme.setMinimumHeight(34)
        self.combo_theme.addItem("Modo Claro (Padrão)", THEME_LIGHT)
        self.combo_theme.addItem("Modo Escuro", THEME_DARK)
        self.combo_theme.setFocusPolicy(Qt.StrongFocus)
        self.combo_theme.installEventFilter(self._wheel_blocker)
        self.combo_theme.currentIndexChanged.connect(self._on_theme_combo_changed)
        theme_row.addWidget(self.combo_theme, stretch=1)
        t_layout.addLayout(theme_row)

        layout.addWidget(group_theme)

        # 1. Seção de Telas / Monitores
        group_screens = QGroupBox("Monitor de Projeção (Data Show / Telão)")
        g_layout = QVBoxLayout(group_screens)
        g_layout.setContentsMargins(16, 16, 16, 16)
        g_layout.setSpacing(10)

        lbl_desc = QLabel(
            "Selecione em qual monitor a projeção em tela cheia deve ser aberta. "
            "Se apenas um monitor estiver disponível, a projeção abrirá em modo janela de teste."
        )
        lbl_desc.setWordWrap(True)
        lbl_desc.setStyleSheet("color: #a0a0b8; font-size: 12px;")
        g_layout.addWidget(lbl_desc)

        screen_row = QHBoxLayout()
        screen_row.setSpacing(10)
        self.combo_screens = QComboBox()
        self.combo_screens.setMinimumHeight(34)
        self.combo_screens.setFocusPolicy(Qt.StrongFocus)
        self.combo_screens.installEventFilter(self._wheel_blocker)
        screen_row.addWidget(self.combo_screens, stretch=1)

        self.btn_refresh_screens = QPushButton("Atualizar Monitores")
        self.btn_refresh_screens.setProperty("tipo", "neutro")
        self.btn_refresh_screens.setMinimumHeight(34)
        self.btn_refresh_screens.clicked.connect(self.detect_screens)
        screen_row.addWidget(self.btn_refresh_screens)
        g_layout.addLayout(screen_row)

        self.chk_always_test_window = QCheckBox("Sempre abrir janela de teste (espelho 16:9) junto com a projeção")
        self.chk_always_test_window.setStyleSheet("color: #d0d0e0; font-weight: normal; margin-top: 6px;")
        g_layout.addWidget(self.chk_always_test_window)

        layout.addWidget(group_screens)

        # 2. Seção de Renderização de Slides
        group_render = QGroupBox("Qualidade de Importação dos Slides (DPI)")
        r_layout = QVBoxLayout(group_render)
        r_layout.setContentsMargins(16, 16, 16, 16)
        r_layout.setSpacing(10)

        lbl_dpi_desc = QLabel("Densidade de renderização das páginas PDF para imagens. Recomendado: 150 DPI para Full HD.")
        lbl_dpi_desc.setWordWrap(True)
        lbl_dpi_desc.setStyleSheet("color: #a0a0b8; font-size: 12px;")
        r_layout.addWidget(lbl_dpi_desc)

        self.combo_dpi = QComboBox()
        self.combo_dpi.setMinimumHeight(34)
        self.combo_dpi.addItem("100 DPI (Mais leve)", "100")
        self.combo_dpi.addItem("150 DPI (Recomendado - 1080p)", "150")
        self.combo_dpi.addItem("200 DPI (Alta nitidez - 1440p)", "200")
        self.combo_dpi.addItem("300 DPI (Ultra - 4K)", "300")
        self.combo_dpi.setFocusPolicy(Qt.StrongFocus)
        self.combo_dpi.installEventFilter(self._wheel_blocker)
        r_layout.addWidget(self.combo_dpi)

        layout.addWidget(group_render)

        # 3. Planos de Fundo e Texto (Bíblia e Músicas)
        group_bg = QGroupBox("Planos de Fundo e Estilos de Texto")
        bg_layout = QVBoxLayout(group_bg)
        bg_layout.setContentsMargins(16, 16, 16, 16)
        bg_layout.setSpacing(10)

        lbl_bg_desc = QLabel("Configure cores sólidas, templates de imagem, escurecimento e cores de texto dos overlays.")
        lbl_bg_desc.setWordWrap(True)
        lbl_bg_desc.setStyleSheet("color: #a0a0b8; font-size: 12px;")
        bg_layout.addWidget(lbl_bg_desc)

        bg_btn_row = QHBoxLayout()
        bg_btn_row.setSpacing(12)
        self.btn_cfg_bible_bg = QPushButton("Fundo da Bíblia...")
        self.btn_cfg_bible_bg.setProperty("tipo", "neutro")
        self.btn_cfg_bible_bg.clicked.connect(lambda: self._open_bg_dialog("bible"))
        bg_btn_row.addWidget(self.btn_cfg_bible_bg)

        self.btn_cfg_song_bg = QPushButton("Fundo das Músicas...")
        self.btn_cfg_song_bg.setProperty("tipo", "neutro")
        self.btn_cfg_song_bg.clicked.connect(lambda: self._open_bg_dialog("song"))
        bg_btn_row.addWidget(self.btn_cfg_song_bg)
        bg_layout.addLayout(bg_btn_row)

        layout.addWidget(group_bg)

        # 3.5. Mídia e Áudio (Vídeos)
        group_media = QGroupBox("Mídia e Áudio (Vídeos)")
        m_layout = QVBoxLayout(group_media)
        m_layout.setContentsMargins(16, 16, 16, 16)
        m_layout.setSpacing(10)

        lbl_audio_desc = QLabel(
            "Escolha o dispositivo de saída de áudio usado na reprodução de vídeos (ex.: mesa de som ou padrão do Windows)."
        )
        lbl_audio_desc.setWordWrap(True)
        lbl_audio_desc.setStyleSheet("color: #a0a0b8; font-size: 12px;")
        m_layout.addWidget(lbl_audio_desc)

        audio_row = QHBoxLayout()
        audio_row.setSpacing(10)
        self.combo_audio_output = QComboBox()
        self.combo_audio_output.setMinimumHeight(34)
        self.combo_audio_output.setFocusPolicy(Qt.StrongFocus)
        self.combo_audio_output.installEventFilter(self._wheel_blocker)
        audio_row.addWidget(self.combo_audio_output, stretch=1)

        self.btn_refresh_audio = QPushButton("Atualizar Áudio")
        self.btn_refresh_audio.setProperty("tipo", "neutro")
        self.btn_refresh_audio.setMinimumHeight(34)
        self.btn_refresh_audio.clicked.connect(self.detect_audio_outputs)
        audio_row.addWidget(self.btn_refresh_audio)
        m_layout.addLayout(audio_row)

        self.chk_copy_videos = QCheckBox("Copiar vídeos para a pasta do TeleLy ao importar")
        self.chk_copy_videos.setToolTip(
            "Desligado por padrão para economizar espaço em disco (registra apenas o caminho original do vídeo)."
        )
        m_layout.addWidget(self.chk_copy_videos)

        layout.addWidget(group_media)

        # 4. Armazenamento e Diretórios
        group_storage = QGroupBox("Armazenamento e Cache Offline")
        s_layout = QVBoxLayout(group_storage)
        s_layout.setContentsMargins(16, 16, 16, 16)
        s_layout.setSpacing(10)

        lbl_storage_path = QLabel(f"Pasta local de dados: {get_base_data_dir()}")
        lbl_storage_path.setWordWrap(True)
        lbl_storage_path.setStyleSheet("color: #a0a0b8; font-family: monospace; font-size: 12px;")
        s_layout.addWidget(lbl_storage_path)

        self.btn_open_data_folder = QPushButton("Abrir Pasta de Dados no Explorer")
        self.btn_open_data_folder.setProperty("tipo", "discreto")
        self.btn_open_data_folder.setMinimumHeight(34)
        self.btn_open_data_folder.clicked.connect(self._open_data_folder)
        s_layout.addWidget(self.btn_open_data_folder)

        layout.addWidget(group_storage)

        # 5. Seção Sobre as versões da Bíblia
        self.group_bibles = QGroupBox("Sobre as Versões da Bíblia (Traduções e Licenças)")
        b_layout = QVBoxLayout(self.group_bibles)
        b_layout.setContentsMargins(16, 16, 16, 16)
        b_layout.setSpacing(12)

        self._populate_bible_licenses(b_layout)
        layout.addWidget(self.group_bibles)

        # 6. Seção de Créditos no final do conteúdo rolável
        credits_widget = QWidget()
        c_layout = QVBoxLayout(credits_widget)
        c_layout.setContentsMargins(10, 24, 10, 20)
        c_layout.setSpacing(4)
        c_layout.setAlignment(Qt.AlignCenter)

        self.lbl_credits_logo = QLabel()
        self.lbl_credits_logo.setAlignment(Qt.AlignCenter)
        current_theme = self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE)
        self.update_theme_logo(current_theme)
        c_layout.addWidget(self.lbl_credits_logo)

        lbl_c1 = QLabel(f"Sistema desenvolvido por {APP_AUTHOR}, {APP_YEAR}.")
        lbl_c1.setAlignment(Qt.AlignCenter)
        lbl_c1.setStyleSheet("font-size: 12px; font-weight: 500;")
        c_layout.addWidget(lbl_c1)

        lbl_c2 = QLabel("Todos os direitos reservados.")
        lbl_c2.setAlignment(Qt.AlignCenter)
        lbl_c2.setStyleSheet("font-size: 11px; opacity: 0.7;")
        c_layout.addWidget(lbl_c2)

        lbl_c3 = QLabel(f"TeleLy v{APP_VERSION}")
        lbl_c3.setAlignment(Qt.AlignCenter)
        lbl_c3.setStyleSheet("font-size: 11px; font-weight: bold; opacity: 0.7;")
        c_layout.addWidget(lbl_c3)

        layout.addWidget(credits_widget)

        layout.addStretch(1)

        self.scroll_area.setWidget(content_widget)
        root_layout.addWidget(self.scroll_area, stretch=1)

        # 2. Barra Fixa de Rodapé com Botões Editar / Cancelar / Salvar (Requisito 5)
        footer_frame = QFrame(self)
        footer_frame.setStyleSheet("border-top: 1px solid rgba(140, 150, 170, 0.25);")
        footer_layout = QHBoxLayout(footer_frame)
        footer_layout.setContentsMargins(20, 10, 20, 12)
        footer_layout.setSpacing(10)

        footer_layout.addStretch(1)

        self.btn_edit = QPushButton("Editar Configurações")
        self.btn_edit.setProperty("tipo", "primario")
        self.btn_edit.setMinimumWidth(185)
        self.btn_edit.clicked.connect(self.start_editing)
        footer_layout.addWidget(self.btn_edit)

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.setProperty("tipo", "neutro")
        self.btn_cancel.setMinimumWidth(110)
        self.btn_cancel.clicked.connect(self.cancel_settings)
        self.btn_cancel.setVisible(False)
        footer_layout.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Salvar")
        self.btn_save.setProperty("tipo", "primario")
        self.btn_save.setMinimumWidth(120)
        self.btn_save.clicked.connect(self.save_settings)
        self.btn_save.setVisible(False)
        footer_layout.addWidget(self.btn_save)

        root_layout.addWidget(footer_frame)

    def update_theme_icons(self, theme_mode: str) -> None:
        """Atualiza os ícones Lucide SVG da aba Configurações conforme o tema ativo."""
        icon_color = "#e4e4e7" if theme_mode == THEME_DARK else "#334155"
        muted_color = "#a1a1aa" if theme_mode == THEME_DARK else "#475569"
        sz = QSize(15, 15)

        bindings = [
            (self.btn_refresh_screens, "refresh-cw", icon_color),
            (self.btn_cfg_bible_bg, "image", icon_color),
            (self.btn_cfg_song_bg, "image", icon_color),
            (self.btn_refresh_audio, "refresh-cw", icon_color),
            (self.btn_open_data_folder, "folder-open", muted_color),
            (self.btn_edit, "pencil", "#ffffff"),
            (self.btn_cancel, "x", icon_color),
            (self.btn_save, "save", "#ffffff"),
        ]
        for btn, name, color in bindings:
            btn.setIcon(lucide_icon(name, color=color, size=15))
            btn.setIconSize(sz)

    def update_theme_logo(self, theme_mode: str) -> None:
        """Atualiza a imagem do logo nos créditos conforme o tema."""
        if not hasattr(self, "lbl_credits_logo"):
            return
        if theme_mode == THEME_DARK:
            primary_name = "logo_escuro.png"
            fallback_name = "logo.png"
        else:
            primary_name = "logo.png"
            fallback_name = "logo_escuro.png"

        logo_path = get_icon_path(primary_name)
        if not (logo_path and logo_path.exists()):
            logo_path = get_icon_path(fallback_name)

        if logo_path and logo_path.exists():
            pix = QPixmap(str(logo_path))
            if not pix.isNull():
                self.lbl_credits_logo.setPixmap(pix.scaledToHeight(32, Qt.SmoothTransformation))

    def set_locked(self, locked: bool) -> None:
        """Trava ou destrava os campos da tela de configurações."""
        self._is_editing = not locked
        self.combo_theme.setEnabled(not locked)
        self.combo_screens.setEnabled(not locked)
        self.btn_refresh_screens.setEnabled(not locked)
        self.chk_always_test_window.setEnabled(not locked)
        self.combo_dpi.setEnabled(not locked)
        self.btn_cfg_bible_bg.setEnabled(not locked)
        self.btn_cfg_song_bg.setEnabled(not locked)
        self.combo_audio_output.setEnabled(not locked)
        self.btn_refresh_audio.setEnabled(not locked)
        self.chk_copy_videos.setEnabled(not locked)
        self.btn_open_data_folder.setEnabled(True)  # Sempre habilitado!

        self.btn_edit.setVisible(locked)
        self.btn_save.setVisible(not locked)
        self.btn_cancel.setVisible(not locked)

    def _take_snapshot(self) -> None:
        """Armazena os valores atuais para permitir reversão em caso de cancelamento."""
        self._snapshot_theme = self.combo_theme.currentData() or DEFAULT_THEME_MODE
        self._snapshot_screen = self.combo_screens.currentData() or ""
        self._snapshot_dpi = self.combo_dpi.currentData() or "150"
        self._snapshot_always_test = self.chk_always_test_window.isChecked()
        self._snapshot_copy_videos = self.chk_copy_videos.isChecked()
        self._snapshot_audio_device = self.combo_audio_output.currentData() or ""

    def detect_audio_outputs(self) -> None:
        """Detecta dispositivos de saída de áudio disponíveis no sistema operacional."""
        self.combo_audio_output.clear()
        self.combo_audio_output.addItem("Padrão do sistema", "")

        saved_audio_id = self.settings_repo.get(CONFIG_KEY_AUDIO_OUTPUT_DEVICE, "")
        selected_idx = 0

        try:
            from PySide6.QtMultimedia import QMediaDevices

            for idx, dev in enumerate(QMediaDevices.audioOutputs(), start=1):
                dev_id = bytes(dev.id()).decode("utf-8", errors="ignore")
                label = dev.description() or dev_id
                self.combo_audio_output.addItem(label, dev_id)
                if saved_audio_id and dev_id == saved_audio_id:
                    selected_idx = idx
        except Exception as e:
            logger.debug("Não foi possível listar dispositivos de áudio: %s", e)

        self.combo_audio_output.setCurrentIndex(selected_idx)

    def start_editing(self) -> None:
        """Habilita a edição dos campos."""
        self._take_snapshot()
        self.set_locked(False)

    def detect_screens(self) -> None:
        """Detecta todas as telas disponíveis no sistema operacional."""
        self.combo_screens.clear()
        screens = QGuiApplication.screens()

        saved_screen_name = self.settings_repo.get(CONFIG_KEY_PROJECTOR_SCREEN, "")

        selected_idx = 0
        for idx, s in enumerate(screens):
            geom = s.geometry()
            name = s.name()
            is_primary = (s == QGuiApplication.primaryScreen())
            label = f"{name} ({geom.width()}x{geom.height()})" + (" [Principal]" if is_primary else " [Secundário]")

            self.combo_screens.addItem(label, name)

            if saved_screen_name and name == saved_screen_name:
                selected_idx = idx
            elif not saved_screen_name and not is_primary and selected_idx == 0:
                selected_idx = idx

        if self.combo_screens.count() > 0:
            self.combo_screens.setCurrentIndex(selected_idx)

    def load_saved_settings(self) -> None:
        """Carrega preferências salvas no banco de dados."""
        self.detect_screens()
        self.detect_audio_outputs()

        saved_dpi = self.settings_repo.get(CONFIG_KEY_DEFAULT_DPI, "150")
        idx_dpi = self.combo_dpi.findData(saved_dpi)
        if idx_dpi >= 0:
            self.combo_dpi.setCurrentIndex(idx_dpi)

        always_open = self.settings_repo.get(CONFIG_KEY_ALWAYS_OPEN_TEST_WINDOW, "false").lower() == "true"
        self.chk_always_test_window.setChecked(always_open)

        copy_videos = self.settings_repo.get(CONFIG_KEY_COPY_VIDEOS_ON_IMPORT, "false").lower() == "true"
        self.chk_copy_videos.setChecked(copy_videos)

        saved_theme = self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE)
        idx_theme = self.combo_theme.findData(saved_theme)
        if idx_theme >= 0:
            self.combo_theme.blockSignals(True)
            self.combo_theme.setCurrentIndex(idx_theme)
            self.combo_theme.blockSignals(False)

        self._take_snapshot()

    def _on_theme_combo_changed(self, index: int) -> None:
        theme_mode = self.combo_theme.currentData()
        if theme_mode:
            self.settings_repo.set(CONFIG_KEY_THEME_MODE, theme_mode)
            self.theme_changed.emit(theme_mode)
            self.update_theme_logo(theme_mode)

    def save_settings(self) -> None:
        """Persiste as preferências do usuário no banco SQLite e volta a travar."""
        screen_name = self.combo_screens.currentData()
        if screen_name:
            self.settings_repo.set(CONFIG_KEY_PROJECTOR_SCREEN, str(screen_name))

        dpi_val = self.combo_dpi.currentData()
        if dpi_val:
            self.settings_repo.set(CONFIG_KEY_DEFAULT_DPI, str(dpi_val))

        always_open_str = "true" if self.chk_always_test_window.isChecked() else "false"
        self.settings_repo.set(CONFIG_KEY_ALWAYS_OPEN_TEST_WINDOW, always_open_str)

        copy_videos_str = "true" if self.chk_copy_videos.isChecked() else "false"
        self.settings_repo.set(CONFIG_KEY_COPY_VIDEOS_ON_IMPORT, copy_videos_str)

        audio_dev_id = self.combo_audio_output.currentData() or ""
        self.settings_repo.set(CONFIG_KEY_AUDIO_OUTPUT_DEVICE, str(audio_dev_id))
        self.audio_device_changed.emit(str(audio_dev_id))

        theme_mode = self.combo_theme.currentData() or DEFAULT_THEME_MODE
        self.settings_repo.set(CONFIG_KEY_THEME_MODE, theme_mode)
        self.theme_changed.emit(theme_mode)
        self.update_theme_logo(theme_mode)

        self._take_snapshot()
        self.set_locked(True)

        logger.info("Configurações salvas: tela=%s, dpi=%s, espelho=%s, tema=%s, copiar_videos=%s", screen_name, dpi_val, always_open_str, theme_mode, copy_videos_str)
        QMessageBox.information(self, "Sucesso", "Configurações salvas com sucesso!")

    def cancel_settings(self) -> None:
        """Descarta as alterações, restaura os valores anteriores e volta a travar."""
        idx_theme = self.combo_theme.findData(self._snapshot_theme)
        if idx_theme >= 0:
            self.combo_theme.blockSignals(True)
            self.combo_theme.setCurrentIndex(idx_theme)
            self.combo_theme.blockSignals(False)
        self.settings_repo.set(CONFIG_KEY_THEME_MODE, self._snapshot_theme)
        self.theme_changed.emit(self._snapshot_theme)
        self.update_theme_logo(self._snapshot_theme)

        idx_screen = self.combo_screens.findData(self._snapshot_screen)
        if idx_screen >= 0:
            self.combo_screens.setCurrentIndex(idx_screen)

        idx_dpi = self.combo_dpi.findData(self._snapshot_dpi)
        if idx_dpi >= 0:
            self.combo_dpi.setCurrentIndex(idx_dpi)

        self.chk_always_test_window.setChecked(self._snapshot_always_test)
        self.chk_copy_videos.setChecked(self._snapshot_copy_videos)

        idx_audio = self.combo_audio_output.findData(self._snapshot_audio_device)
        if idx_audio >= 0:
            self.combo_audio_output.setCurrentIndex(idx_audio)

        self.set_locked(True)

    def has_unsaved_changes(self) -> bool:
        """Retorna True se estiver em modo de edição com valores modificados."""
        if not self._is_editing:
            return False
        current_theme = self.combo_theme.currentData() or DEFAULT_THEME_MODE
        current_screen = self.combo_screens.currentData() or ""
        current_dpi = self.combo_dpi.currentData() or "150"
        current_always = self.chk_always_test_window.isChecked()
        current_copy_videos = self.chk_copy_videos.isChecked()
        current_audio = self.combo_audio_output.currentData() or ""

        return (
            current_theme != self._snapshot_theme
            or current_screen != self._snapshot_screen
            or current_dpi != self._snapshot_dpi
            or current_always != self._snapshot_always_test
            or current_copy_videos != self._snapshot_copy_videos
            or current_audio != self._snapshot_audio_device
        )

    def prompt_unsaved_changes(self) -> str:
        """Pergunta ao usuário se deseja Salvar, Descartar ou Cancelar.
        
        Retorna 'save', 'discard' ou 'cancel'.
        """
        if not self.has_unsaved_changes():
            return "discard"

        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("Alterações Não Salvas")
        msg_box.setText("Existem configurações alteradas que ainda não foram salvas.")
        msg_box.setInformativeText("Deseja salvar as alterações agora?")
        btn_save = msg_box.addButton("Salvar", QMessageBox.AcceptRole)
        btn_discard = msg_box.addButton("Descartar", QMessageBox.DestructiveRole)
        btn_cancel = msg_box.addButton("Cancelar", QMessageBox.RejectRole)
        msg_box.setDefaultButton(btn_save)
        msg_box.exec()

        clicked = msg_box.clickedButton()
        if clicked == btn_save:
            self.save_settings()
            return "save"
        elif clicked == btn_discard:
            self.cancel_settings()
            return "discard"
        else:
            return "cancel"

    def _open_data_folder(self) -> None:
        """Abre a pasta local de dados no Windows Explorer."""
        data_dir = get_base_data_dir()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir)))

    def _populate_bible_licenses(self, layout: QVBoxLayout) -> None:
        """Preenche o card informativo com as licenças de cada versão da Bíblia."""
        versions = self.bible_repo.list_versions()
        if not versions:
            lbl_none = QLabel("Nenhuma versão bíblica instalada.")
            lbl_none.setStyleSheet("color: #88889a;")
            layout.addWidget(lbl_none)
            return

        for v in versions:
            v_frame = QWidget()
            v_box = QVBoxLayout(v_frame)
            v_box.setContentsMargins(6, 4, 6, 6)
            v_box.setSpacing(3)

            tag = " <span style='color: #4caf50; font-size: 11px; font-weight: bold;'>[EMBUTIDA]</span>" if v.embutida else ""
            lbl_name = QLabel(f"<b>{v.sigla}</b> — {v.nome}{tag}")
            lbl_name.setStyleSheet("font-size: 13px;")
            v_box.addWidget(lbl_name)

            licenca_text = v.licenca or "Uso litúrgico e eclesiástico em exibições comunitárias de culto."
            lbl_lic = QLabel(licenca_text)
            lbl_lic.setWordWrap(True)
            lbl_lic.setStyleSheet("font-size: 11px; opacity: 0.8; line-height: 1.3;")
            v_box.addWidget(lbl_lic)

            layout.addWidget(v_frame)

    def _open_bg_dialog(self, target_type: str) -> None:
        """Abre o diálogo de configuração de plano de fundo para Bíblia ou Músicas."""
        from app.db.repositories.background_repo import BackgroundRepository
        from app.ui.widgets.background_dialog import BackgroundDialog

        dlg = BackgroundDialog(
            target_type=target_type,
            settings_repo=self.settings_repo,
            bg_repo=BackgroundRepository(),
            projection_service=self.projection_service,
            parent=self,
        )
        dlg.exec()
