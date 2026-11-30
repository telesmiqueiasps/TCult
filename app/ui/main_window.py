"""Janela principal do operador (Console de Controle do T-Cult)."""
from __future__ import annotations

import logging
import sys
from typing import Optional

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QKeySequence, QShortcut, QKeyEvent, QPixmap
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTabWidget,
    QPushButton,
    QLabel,
    QStatusBar,
)

from app.core.constants import (
    APP_TITLE,
    APP_VERSION,
    CONFIG_KEY_ALWAYS_OPEN_TEST_WINDOW,
    CONFIG_KEY_THEME_MODE,
    DEFAULT_THEME_MODE,
)
from app.core.paths import get_icon_path
from app.db.repositories.settings_repo import SettingsRepository
from app.models.projection import OverlayContent, OverlayType
from app.services.bible_service import BibleService
from app.services.presentation_service import PresentationService
from app.services.projection_service import ProjectionService
from app.services.song_service import SongService
from app.ui.pages.bible_page import BiblePage
from app.ui.pages.settings_page import SettingsPage
from app.ui.pages.slides_page import SlidesPage
from app.ui.pages.songs_page import SongsPage
from app.ui.projection_window import ProjectionWindow, ProjectionMirrorWindow
from app.ui.styles import get_theme_qss

logger = logging.getLogger("tcult.main_window")


class MainWindow(QMainWindow):
    """Janela principal de controle do operador de projeção."""

    def __init__(
        self,
        pres_service: PresentationService,
        bible_service: BibleService,
        song_service: SongService,
        projection_service: ProjectionService,
        settings_repo: SettingsRepository,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.pres_service = pres_service
        self.bible_service = bible_service
        self.song_service = song_service
        self.projection_service = projection_service
        self.settings_repo = settings_repo

        self.projection_window: Optional[ProjectionWindow] = None
        self.mirror_window: Optional[ProjectionMirrorWindow] = None

        self._init_window()
        self._init_ui()
        self._setup_shortcuts()
        self._connect_signals()

    def _init_window(self) -> None:
        self.setWindowTitle(f"{APP_TITLE} - v{APP_VERSION}")
        self.setMinimumSize(960, 600)

        # Configura AppUserModelID no Windows para agrupar e exibir ícone correto
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("tcult.projection.system.1.0")
            except Exception as e:
                logger.debug("Não foi possível definir AppUserModelID: %s", e)

        # Ícone da Janela
        ico_path = get_icon_path("logo.ico")
        if ico_path and ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        # Aplica o tema salvo (ou padrão claro)
        theme_mode = self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE)
        self.apply_theme(theme_mode)

    def apply_theme(self, theme_mode: str) -> None:
        """Aplica a folha de estilos do tema (claro ou escuro) na aplicação."""
        from PySide6.QtWidgets import QApplication
        qss = get_theme_qss(theme_mode)
        app = QApplication.instance()
        if app:
            app.setStyleSheet(qss)
        else:
            self.setStyleSheet(qss)

    def _init_ui(self) -> None:
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)

        root_layout = QVBoxLayout(central_widget)
        root_layout.setContentsMargins(10, 10, 10, 10)
        root_layout.setSpacing(6)

        # Barra de Ferramentas / Status Superior
        top_bar = QHBoxLayout()

        # Logo no cabeçalho (~28px de altura)
        logo_path = get_icon_path("logo.png")
        if logo_path and logo_path.exists():
            lbl_logo = QLabel()
            pix = QPixmap(str(logo_path)).scaledToHeight(28, Qt.SmoothTransformation)
            lbl_logo.setPixmap(pix)
            top_bar.addWidget(lbl_logo)
            top_bar.addSpacing(4)

        lbl_brand = QLabel(f"<b>T-CULT</b> <span style='opacity: 0.6;'>v{APP_VERSION}</span>")
        lbl_brand.setStyleSheet("font-size: 15px; color: #2563eb;")
        top_bar.addWidget(lbl_brand)

        top_bar.addSpacing(16)

        # Botão Janela de Teste / Espelho 16:9
        self.btn_test_window = QPushButton("Janela de Teste")
        self.btn_test_window.setToolTip("Abre uma janela 16:9 espelhando fielmente o que vai para o telão")
        self.btn_test_window.clicked.connect(self._toggle_test_mirror_window)
        top_bar.addWidget(self.btn_test_window)

        # Botão de Teste Rápido de Overlay (Requisito da arquitetura)
        self.btn_test_overlay = QPushButton("Testar Overlay")
        self.btn_test_overlay.setToolTip("Abre um versículo de teste na camada sobreposta")
        self.btn_test_overlay.clicked.connect(self._trigger_sample_overlay)
        top_bar.addWidget(self.btn_test_overlay)

        top_bar.addStretch(1)

        self.lbl_projection_status = QLabel("Telão: DESATIVADO")
        self.lbl_projection_status.setStyleSheet("color: #9e9e9e; font-weight: 600; font-size: 12px;")
        top_bar.addWidget(self.lbl_projection_status)

        root_layout.addLayout(top_bar)

        # Abas de Navegação Principal com Ícones (~22px)
        self.tabs = QTabWidget()
        self.tabs.setIconSize(QSize(22, 22))

        self.page_slides = SlidesPage(
            self.pres_service,
            self.projection_service,
            parent=self,
        )
        self.page_bible = BiblePage(
            self.bible_service,
            self.projection_service,
            settings_repo=self.settings_repo,
            parent=self,
        )
        self.page_songs = SongsPage(
            self.song_service,
            self.projection_service,
            settings_repo=self.settings_repo,
            parent=self,
        )
        self.page_settings = SettingsPage(
            self.settings_repo,
            bible_repo=self.bible_service.repo,
            projection_service=self.projection_service,
            parent=self,
        )
        self.page_settings.theme_changed.connect(self.apply_theme)

        # Adiciona abas tolerante a arquivos ausentes
        slide_icon = get_icon_path("slide.png")
        if slide_icon and slide_icon.exists():
            self.tabs.addTab(self.page_slides, QIcon(str(slide_icon)), "Apresentações / Slides")
        else:
            self.tabs.addTab(self.page_slides, "Apresentações / Slides")

        bible_icon = get_icon_path("biblia.png")
        if bible_icon and bible_icon.exists():
            self.tabs.addTab(self.page_bible, QIcon(str(bible_icon)), "Bíblia Sagrada")
        else:
            self.tabs.addTab(self.page_bible, "Bíblia Sagrada")

        song_icon = get_icon_path("musicas.png")
        if song_icon and song_icon.exists():
            self.tabs.addTab(self.page_songs, QIcon(str(song_icon)), "Músicas & Louvores")
        else:
            self.tabs.addTab(self.page_songs, "Músicas & Louvores")

        config_icon = get_icon_path("config.png")
        if config_icon and config_icon.exists():
            self.tabs.addTab(self.page_settings, QIcon(str(config_icon)), "Configurações & Telas")
        else:
            self.tabs.addTab(self.page_settings, "Configurações & Telas")

        root_layout.addWidget(self.tabs, stretch=1)

        # Barra de status no rodapé
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Pronto. Pressione 'Iniciar Projeção' para abrir o telão.")

    def _setup_shortcuts(self) -> None:
        """Configura atalhos globais de teclado contextuais para o operador."""
        # Atalho Ctrl+L e F6 para focar a referência rápida bíblica (Item 1)
        shortcut_ctrl_l = QShortcut(QKeySequence("Ctrl+L"), self)
        shortcut_ctrl_l.setContext(Qt.WindowShortcut)
        shortcut_ctrl_l.activated.connect(self._on_focus_bible_quick_search)

        shortcut_f6 = QShortcut(QKeySequence(Qt.Key_F6), self)
        shortcut_f6.setContext(Qt.WindowShortcut)
        shortcut_f6.activated.connect(self._on_focus_bible_quick_search)

        # Avançar contextual (Setas / Espaço)
        QShortcut(QKeySequence(Qt.Key_Right), self, self._on_navigate_forward)
        QShortcut(QKeySequence(Qt.Key_Space), self, self._on_navigate_forward)

        # Voltar contextual (Seta Esquerda)
        QShortcut(QKeySequence(Qt.Key_Left), self, self._on_navigate_backward)

        # PageUp / PageDown SEMPRE navegam os slides da apresentação base (mesmo com overlay)
        QShortcut(QKeySequence(Qt.Key_PageDown), self, self._on_pagedown)
        QShortcut(QKeySequence(Qt.Key_PageUp), self, self._on_pageup)

        # Primeiro e Último slide
        QShortcut(QKeySequence(Qt.Key_Home), self, lambda: self.projection_service.goto_slide(0))
        QShortcut(QKeySequence(Qt.Key_End), self, lambda: self.projection_service.goto_slide(len(self.projection_service.slides) - 1))

        # Efeitos de tela: B e W (nas abas Slides, Músicas e Configurações)
        QShortcut(QKeySequence(Qt.Key_B), self, self._on_toggle_blackout)
        QShortcut(QKeySequence(Qt.Key_W), self, self._on_toggle_whiteout)

        # Efeitos de tela globais com Ctrl (especialmente útil na aba Bíblia, onde B e W iniciam busca)
        QShortcut(QKeySequence("Ctrl+B"), self, self.projection_service.toggle_blackout)
        QShortcut(QKeySequence("Ctrl+W"), self, self.projection_service.toggle_whiteout)

        # Fechar overlay / encerrar projeção: Esc
        QShortcut(QKeySequence(Qt.Key_Escape), self, self._on_escape_pressed)

    def _is_text_input_focused(self) -> bool:
        from PySide6.QtWidgets import QApplication, QLineEdit, QTextEdit
        focused = QApplication.focusWidget()
        return isinstance(focused, (QLineEdit, QTextEdit))

    def _on_focus_bible_quick_search(self) -> None:
        self.tabs.setCurrentWidget(self.page_bible)
        self.page_bible.focus_quick_search()

    def _on_toggle_blackout(self) -> None:
        if self._is_text_input_focused():
            return
        # Na aba Bíblia, a tecla 'B' inicia a busca rápida; use Ctrl+B para tela preta
        if self.tabs.currentWidget() == self.page_bible:
            return
        self.projection_service.toggle_blackout()

    def _on_toggle_whiteout(self) -> None:
        if self._is_text_input_focused():
            return
        # Na aba Bíblia, a tecla 'W' inicia a busca rápida; use Ctrl+W para tela branca
        if self.tabs.currentWidget() == self.page_bible:
            return
        self.projection_service.toggle_whiteout()

    def _on_pagedown(self) -> None:
        if self._is_text_input_focused():
            return
        self.projection_service.next_slide()

    def _on_pageup(self) -> None:
        if self._is_text_input_focused():
            return
        self.projection_service.previous_slide()

    def _on_escape_pressed(self) -> None:
        from PySide6.QtWidgets import QApplication, QLineEdit
        focused = QApplication.focusWidget()
        if isinstance(focused, QLineEdit):
            focused.clear()
            return
        self.projection_service.handle_escape()

    def _on_navigate_forward(self) -> None:
        """Navega para frente respeitando o contexto da aba e overlay ativos."""
        if self._is_text_input_focused():
            return

        current_tab_widget = self.tabs.currentWidget()
        overlay = self.projection_service.overlay

        # Se estiver na aba Músicas e houver overlay de música ativo
        if current_tab_widget == self.page_songs and overlay and overlay.tipo == OverlayType.SONG:
            handled = self.page_songs.navigate_card(+1)
            if handled:
                return

        # Se estiver na aba Bíblia e houver overlay de versículo ativo
        if current_tab_widget == self.page_bible and overlay and overlay.tipo == OverlayType.BIBLE:
            handled = self.page_bible.navigate_verse(+1)
            if handled:
                return

        # Padrão: navega o slide da apresentação base
        self.projection_service.next_slide()

    def _on_navigate_backward(self) -> None:
        """Navega para trás respeitando o contexto da aba e overlay ativos."""
        if self._is_text_input_focused():
            return

        current_tab_widget = self.tabs.currentWidget()
        overlay = self.projection_service.overlay

        # Se estiver na aba Músicas e houver overlay de música ativo
        if current_tab_widget == self.page_songs and overlay and overlay.tipo == OverlayType.SONG:
            handled = self.page_songs.navigate_card(-1)
            if handled:
                return

        # Se estiver na aba Bíblia e houver overlay de versículo ativo
        if current_tab_widget == self.page_bible and overlay and overlay.tipo == OverlayType.BIBLE:
            handled = self.page_bible.navigate_verse(-1)
            if handled:
                return

        # Padrão: navega o slide da apresentação base
        self.projection_service.previous_slide()

    def _connect_signals(self) -> None:
        """Conecta eventos de projeção e controles."""
        # Botão de toggle live na control bar da aba Slides
        self.page_slides.control_bar.toggle_live_clicked.connect(self._toggle_projection_window)
        self.projection_service.projection_toggled.connect(self._on_projection_toggled)
        self.projection_service.overlay_changed.connect(self._on_overlay_changed)

    def _on_overlay_changed(self, overlay) -> None:
        """Ao projetar um versículo ou estrofe sem projeção aberta, abre automaticamente."""
        if overlay is not None and not self.projection_service.is_live:
            self._open_projection_window(source="overlay")

    def _toggle_projection_window(self) -> None:
        """Abre ou fecha a janela do projetor."""
        if self.projection_service.is_live:
            self._close_projection_window()
        else:
            self._open_projection_window(source="slides")

    def _toggle_test_mirror_window(self) -> None:
        """Abre ou fecha a janela espelho 16:9 para testes."""
        if self.mirror_window and self.mirror_window.isVisible():
            self.mirror_window.close()
            self.mirror_window = None
        else:
            self._open_test_mirror_window()

    def _open_test_mirror_window(self) -> None:
        if self.mirror_window is None:
            self.mirror_window = ProjectionMirrorWindow(self.projection_service)
        self.mirror_window.show()
        self.mirror_window.raise_()
        self.mirror_window.activateWindow()

    def _open_projection_window(self, source: str = "slides") -> None:
        if self.projection_window is None:
            self.projection_window = ProjectionWindow(
                self.projection_service,
                self.settings_repo,
            )
            self.projection_window.destroyed.connect(self._on_projection_window_destroyed)

        self.projection_window.show_on_target_screen()
        if not self.projection_service.is_live:
            self.projection_service.set_live(True, source=source)

        # Verifica se deve abrir a janela de teste espelho junto
        always_open_mirror = (
            self.settings_repo.get(CONFIG_KEY_ALWAYS_OPEN_TEST_WINDOW, "false").lower() == "true"
        )
        if always_open_mirror:
            self._open_test_mirror_window()

    def _close_projection_window(self) -> None:
        if self.projection_service.is_live:
            self.projection_service.set_live(False)
        if self.projection_window:
            self.projection_window.close()
            self.projection_window = None
        if self.mirror_window:
            self.mirror_window.close()
            self.mirror_window = None

    def _on_projection_window_destroyed(self) -> None:
        self.projection_window = None
        self.projection_service.set_live(False)

    def _on_projection_toggled(self, is_live: bool) -> None:
        if is_live:
            self.lbl_projection_status.setText("Telão: AO VIVO")
            self.lbl_projection_status.setStyleSheet("color: #4caf50; font-weight: bold; font-size: 12px;")
            self.status_bar.showMessage("Projeção ATIVA na segunda tela / modo teste.")
        else:
            self.lbl_projection_status.setText("Telão: DESATIVADO")
            self.lbl_projection_status.setStyleSheet("color: #9e9e9e; font-weight: 600; font-size: 12px;")
            self.status_bar.showMessage("Projeção encerrada.")
            if self.projection_window:
                self.projection_window.close()
                self.projection_window = None
            if self.mirror_window:
                self.mirror_window.close()
                self.mirror_window = None

    def _trigger_sample_overlay(self) -> None:
        """Ativa um versículo de teste em overlay para comprovar o comportamento das camadas."""
        overlay = OverlayContent(
            tipo=OverlayType.BIBLE,
            titulo="SALMOS 23:1",
            corpo='"O SENHOR é o meu pastor; nada me faltará."',
            referencia_opcional="ARA",
        )
        self.projection_service.show_overlay(overlay)
        self.status_bar.showMessage("Overlay de teste projetado! Pressione ESC ou o botão amarelo para voltar ao slide.")

    def closeEvent(self, event) -> None:
        """Ao fechar a tela do operador, garante o fechamento da janela de projeção e espelho."""
        if self.projection_window:
            self.projection_window.close()
            self.projection_window = None
        if self.mirror_window:
            self.mirror_window.close()
            self.mirror_window = None
        super().closeEvent(event)
