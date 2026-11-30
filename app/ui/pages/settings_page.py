"""Página de configurações do sistema (Monitores, Resolução, Pastas, Estilos e Licenças)."""
from __future__ import annotations

import logging
from typing import Optional
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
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
    THEME_LIGHT,
    THEME_DARK,
    DEFAULT_THEME_MODE,
)
from app.core.paths import get_base_data_dir, get_icon_path
from app.db.repositories.settings_repo import SettingsRepository
from app.db.repositories.bible_repo import BibleRepository

logger = logging.getLogger("tcult.settings_page")


class SettingsPage(QWidget):
    """Configuração de monitores, resolução, armazenamento, temas e licenças com layout rolável."""

    theme_changed = Signal(str)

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
        self._init_ui()
        self.load_saved_settings()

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

        lbl_title = QLabel("Configurações do T-Cult")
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
        screen_row.addWidget(self.combo_screens, stretch=1)

        self.btn_refresh_screens = QPushButton("Atualizar Monitores")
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
        self.btn_cfg_bible_bg.setMinimumHeight(34)
        self.btn_cfg_bible_bg.clicked.connect(lambda: self._open_bg_dialog("bible"))
        bg_btn_row.addWidget(self.btn_cfg_bible_bg)

        self.btn_cfg_song_bg = QPushButton("Fundo das Músicas...")
        self.btn_cfg_song_bg.setMinimumHeight(34)
        self.btn_cfg_song_bg.clicked.connect(lambda: self._open_bg_dialog("song"))
        bg_btn_row.addWidget(self.btn_cfg_song_bg)
        bg_layout.addLayout(bg_btn_row)

        layout.addWidget(group_bg)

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

        logo_path = get_icon_path("logo.png")
        if logo_path and logo_path.exists():
            lbl_logo = QLabel()
            pix = QPixmap(str(logo_path)).scaledToHeight(36, Qt.SmoothTransformation)
            lbl_logo.setPixmap(pix)
            lbl_logo.setAlignment(Qt.AlignCenter)
            c_layout.addWidget(lbl_logo)

        lbl_c1 = QLabel(f"Sistema desenvolvido por {APP_AUTHOR}, {APP_YEAR}.")
        lbl_c1.setAlignment(Qt.AlignCenter)
        lbl_c1.setStyleSheet("font-size: 12px; font-weight: 500;")
        c_layout.addWidget(lbl_c1)

        lbl_c2 = QLabel("Todos os direitos reservados.")
        lbl_c2.setAlignment(Qt.AlignCenter)
        lbl_c2.setStyleSheet("font-size: 11px; opacity: 0.7;")
        c_layout.addWidget(lbl_c2)

        lbl_c3 = QLabel(f"T-Cult v{APP_VERSION}")
        lbl_c3.setAlignment(Qt.AlignCenter)
        lbl_c3.setStyleSheet("font-size: 11px; font-weight: bold; opacity: 0.7;")
        c_layout.addWidget(lbl_c3)

        layout.addWidget(credits_widget)

        layout.addStretch(1)

        self.scroll_area.setWidget(content_widget)
        root_layout.addWidget(self.scroll_area, stretch=1)

        # 2. Barra Fixa de Rodapé com Botão Salvar (Requisito 5)
        footer_frame = QFrame(self)
        footer_frame.setStyleSheet("border-top: 1px solid rgba(140, 150, 170, 0.25);")
        footer_layout = QHBoxLayout(footer_frame)
        footer_layout.setContentsMargins(20, 10, 20, 12)

        footer_layout.addStretch(1)
        self.btn_save = QPushButton("Salvar Configurações")
        self.btn_save.setProperty("class", "btn-primary")
        self.btn_save.setFixedSize(200, 38)
        self.btn_save.clicked.connect(self.save_settings)
        footer_layout.addWidget(self.btn_save)

        root_layout.addWidget(footer_frame)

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

        saved_dpi = self.settings_repo.get(CONFIG_KEY_DEFAULT_DPI, "150")
        idx_dpi = self.combo_dpi.findData(saved_dpi)
        if idx_dpi >= 0:
            self.combo_dpi.setCurrentIndex(idx_dpi)

        always_open = self.settings_repo.get(CONFIG_KEY_ALWAYS_OPEN_TEST_WINDOW, "false").lower() == "true"
        self.chk_always_test_window.setChecked(always_open)

        saved_theme = self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE)
        idx_theme = self.combo_theme.findData(saved_theme)
        if idx_theme >= 0:
            self.combo_theme.blockSignals(True)
            self.combo_theme.setCurrentIndex(idx_theme)
            self.combo_theme.blockSignals(False)

    def _on_theme_combo_changed(self, index: int) -> None:
        theme_mode = self.combo_theme.currentData()
        if theme_mode:
            self.settings_repo.set(CONFIG_KEY_THEME_MODE, theme_mode)
            self.theme_changed.emit(theme_mode)

    def save_settings(self) -> None:
        """Persiste as preferências do usuário no banco SQLite."""
        screen_name = self.combo_screens.currentData()
        if screen_name:
            self.settings_repo.set(CONFIG_KEY_PROJECTOR_SCREEN, str(screen_name))

        dpi_val = self.combo_dpi.currentData()
        if dpi_val:
            self.settings_repo.set(CONFIG_KEY_DEFAULT_DPI, str(dpi_val))

        always_open_str = "true" if self.chk_always_test_window.isChecked() else "false"
        self.settings_repo.set(CONFIG_KEY_ALWAYS_OPEN_TEST_WINDOW, always_open_str)

        theme_mode = self.combo_theme.currentData() or DEFAULT_THEME_MODE
        self.settings_repo.set(CONFIG_KEY_THEME_MODE, theme_mode)
        self.theme_changed.emit(theme_mode)

        logger.info("Configurações salvas: tela=%s, dpi=%s, espelho=%s, tema=%s", screen_name, dpi_val, always_open_str, theme_mode)
        QMessageBox.information(self, "Sucesso", "Configurações salvas com sucesso!")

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
