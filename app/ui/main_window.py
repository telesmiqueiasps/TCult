"""Janela principal do operador (Console de Controle do TeleLy)."""
from __future__ import annotations

import logging
import sys
from typing import Optional

from PySide6.QtCore import Qt, QSize, QEvent, QObject, QTimer
from PySide6.QtGui import QGuiApplication, QIcon, QKeySequence, QShortcut, QKeyEvent, QPixmap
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
from app.services.image_service import ImageService
from app.services.presentation_service import PresentationService
from app.services.projection_service import ProjectionService
from app.services.song_service import SongService
from app.services.video_player_controller import VideoPlaybackController
from app.services.video_service import VideoService
from app.ui.pages.bible_page import BiblePage
from app.ui.pages.images_page import ImagesPage
from app.ui.pages.notices_page import NoticesPage
from app.ui.pages.settings_page import SettingsPage
from app.ui.pages.slides_page import SlidesPage
from app.ui.pages.songs_page import SongsPage
from app.ui.pages.videos_page import VideosPage
from app.ui.projection_window import ProjectionWindow, ProjectionMirrorWindow
from app.ui.styles import get_theme_qss

logger = logging.getLogger("telely.main_window")


class TabBarEventFilter(QObject):
    """Filtro para interceptar clique nas abas caso existam configurações pendentes de salvar."""

    def __init__(self, main_window: MainWindow):
        super().__init__(main_window)
        self.main_window = main_window

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseButtonPress:
            pos = event.pos()
            tab_index = self.main_window.tabs.tabBar().tabAt(pos)
            settings_index = self.main_window.tabs.indexOf(self.main_window.page_settings)
            current_index = self.main_window.tabs.currentIndex()
            if current_index == settings_index and tab_index != settings_index and tab_index >= 0:
                if self.main_window.page_settings.has_unsaved_changes():
                    result = self.main_window.page_settings.prompt_unsaved_changes()
                    if result == "cancel":
                        event.ignore()
                        return True
        return super().eventFilter(obj, event)


class MainWindow(QMainWindow):
    """Janela principal de controle do operador de projeção."""

    def __init__(
        self,
        pres_service: PresentationService,
        bible_service: BibleService,
        song_service: SongService,
        projection_service: ProjectionService,
        settings_repo: SettingsRepository,
        image_service: Optional[ImageService] = None,
        video_service: Optional[VideoService] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.pres_service = pres_service
        self.bible_service = bible_service
        self.song_service = song_service
        self.projection_service = projection_service
        self.settings_repo = settings_repo
        self.image_service = image_service or ImageService()
        self.video_service = video_service or VideoService(settings_repo=self.settings_repo)
        self.video_controller = VideoPlaybackController(
            self.projection_service,
            settings_repo=self.settings_repo,
            parent=self,
        )

        self.projection_window: Optional[ProjectionWindow] = None
        self.mirror_window: Optional[ProjectionMirrorWindow] = None

        self._init_window()
        self._init_ui()
        self._setup_shortcuts()
        self._connect_signals()

    def _init_window(self) -> None:
        self.setWindowTitle("TeleLy")
        self.setMinimumSize(960, 600)

        # Configura AppUserModelID no Windows para agrupar e exibir ícone correto
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TeleLy.App")
            except Exception as e:
                logger.debug("Não foi possível definir AppUserModelID: %s", e)

        # Ícone da Janela
        ico_path = get_icon_path("logo.ico")
        if ico_path and ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        # Aplica o tema salvo (ou padrão claro)
        theme_mode = self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE)
        self.apply_theme(theme_mode)

    def _update_header_logo(self, theme_mode: str) -> None:
        """Atualiza a imagem do logotipo do cabeçalho mantendo proporção (~34px)."""
        if not hasattr(self, "lbl_logo"):
            return

        if theme_mode == "dark":
            primary_name = "logo_escuro.png"
            fallback_name = "logo.png"
        else:
            primary_name = "logo.png"
            fallback_name = "logo_escuro.png"

        logo_path = get_icon_path(primary_name)
        if not (logo_path and logo_path.exists()):
            logger.warning("Ícone de logo '%s' não encontrado. Tentando fallback '%s'.", primary_name, fallback_name)
            logo_path = get_icon_path(fallback_name)

        if logo_path and logo_path.exists():
            pix = QPixmap(str(logo_path))
            if not pix.isNull():
                scaled = pix.scaledToHeight(34, Qt.SmoothTransformation)
                self.lbl_logo.setPixmap(scaled)
        else:
            logger.warning("Nenhum arquivo de logotipo encontrado em resources/icons/.")

        if hasattr(self, "lbl_slogan"):
            if theme_mode == "dark":
                slogan_color = "#ffffff"
                divider_color = "rgba(255, 255, 255, 0.28)"
            else:
                slogan_color = "#2563eb"
                divider_color = "rgba(37, 99, 235, 0.32)"
            self.lbl_slogan.setStyleSheet(
                f"color: {slogan_color}; "
                f"font-family: 'Bahnschrift', 'Trebuchet MS', 'Segoe UI', sans-serif; "
                f"font-size: 17px; "
                f"font-weight: 700; "
                f"letter-spacing: 0.6px; "
                f"border-left: 1px solid {divider_color}; "
                f"padding-left: 12px; "
                f"margin-left: 4px;"
            )

    def apply_theme(self, theme_mode: str) -> None:
        """Aplica a folha de estilos do tema (claro ou escuro) na aplicação."""
        from PySide6.QtWidgets import QApplication
        qss = get_theme_qss(theme_mode)
        app = QApplication.instance()
        if app:
            app.setStyleSheet(qss)
        else:
            self.setStyleSheet(qss)

        self._update_header_logo(theme_mode)
        if hasattr(self, "page_slides"):
            self.page_slides.update_theme_icons(theme_mode)
        if hasattr(self, "page_bible"):
            self.page_bible.update_theme_icons(theme_mode)
        if hasattr(self, "page_songs"):
            self.page_songs.update_theme_icons(theme_mode)
        if hasattr(self, "page_images"):
            self.page_images.update_theme_icons(theme_mode)
        if hasattr(self, "page_videos"):
            self.page_videos.update_theme_icons(theme_mode)
        if hasattr(self, "page_notices"):
            self.page_notices.update_theme_icons(theme_mode)
        if hasattr(self, "page_settings"):
            self.page_settings.update_theme_logo(theme_mode)
            self.page_settings.update_theme_icons(theme_mode)

    def _init_ui(self) -> None:
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)

        root_layout = QVBoxLayout(central_widget)
        root_layout.setContentsMargins(10, 8, 10, 8)
        root_layout.setSpacing(6)

        # Barra de Ferramentas / Cabeçalho Superior
        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(4, 2, 4, 4)
        top_bar.setSpacing(8)

        # 1. Canto esquerdo: Logotipo + slogan dinâmico conforme o tema
        self.lbl_logo = QLabel(self)
        self.lbl_slogan = QLabel("Projeção sem complicação", self)
        self.lbl_slogan.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        current_theme = self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE)
        self._update_header_logo(current_theme)
        top_bar.addWidget(self.lbl_logo)
        top_bar.addWidget(self.lbl_slogan)

        # Espaço flexível
        top_bar.addStretch(1)

        # 2. Canto direito: Botões de teste discretos (estilo ghost/plano) e status do telão
        self.btn_test_window = QPushButton("Janela de Teste")
        self.btn_test_window.setProperty("class", "btn-ghost")
        self.btn_test_window.setToolTip("Abre uma janela 16:9 espelhando fielmente o que vai para o telão")
        self.btn_test_window.clicked.connect(self._toggle_test_mirror_window)
        top_bar.addWidget(self.btn_test_window)

        self.btn_test_overlay = QPushButton("Testar Overlay")
        self.btn_test_overlay.setProperty("class", "btn-ghost")
        self.btn_test_overlay.setToolTip("Abre um versículo de teste na camada sobreposta")
        self.btn_test_overlay.clicked.connect(self._trigger_sample_overlay)
        top_bar.addWidget(self.btn_test_overlay)

        top_bar.addSpacing(6)

        self.lbl_projection_status = QLabel("Telão: DESATIVADO")
        self.lbl_projection_status.setStyleSheet("color: #94a3b8; font-weight: 600; font-size: 11px; padding-right: 4px;")
        top_bar.addWidget(self.lbl_projection_status)

        root_layout.addLayout(top_bar)

        # Abas de Navegação Principal com Ícones (~16px) e barra compacta
        self.tabs = QTabWidget()
        self.tabs.setIconSize(QSize(16, 16))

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
        self.page_images = ImagesPage(
            self.image_service,
            self.projection_service,
            settings_repo=self.settings_repo,
            parent=self,
        )
        self.page_videos = VideosPage(
            self.video_service,
            self.video_controller,
            self.projection_service,
            settings_repo=self.settings_repo,
            parent=self,
        )
        self.page_notices = NoticesPage(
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
        self.page_settings.audio_device_changed.connect(self.video_controller.set_audio_device)

        # Sincroniza ícones Lucide de todas as abas com o tema inicial salvo
        self.apply_theme(self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE))

        # Adiciona abas tolerante a arquivos ausentes
        # Ordem: Apresentações, Bíblia, Músicas, Imagens, Vídeos, Configurações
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
            self.tabs.addTab(self.page_songs, QIcon(str(song_icon)), "Músicas")
        else:
            self.tabs.addTab(self.page_songs, "Músicas")

        image_icon = get_icon_path("imagem.png")
        if image_icon and image_icon.exists():
            self.tabs.addTab(self.page_images, QIcon(str(image_icon)), "Imagens")
        else:
            self.tabs.addTab(self.page_images, "Imagens")

        video_icon = get_icon_path("video.png")
        if video_icon and video_icon.exists():
            self.tabs.addTab(self.page_videos, QIcon(str(video_icon)), "Vídeos")
        else:
            self.tabs.addTab(self.page_videos, "Vídeos")

        notices_icon = get_icon_path("avisos.png")
        if notices_icon and notices_icon.exists():
            self.tabs.addTab(self.page_notices, QIcon(str(notices_icon)), "Avisos")
        else:
            self.tabs.addTab(self.page_notices, "Avisos")

        config_icon = get_icon_path("config.png")
        if config_icon and config_icon.exists():
            self.tabs.addTab(self.page_settings, QIcon(str(config_icon)), "Configurações & Telas")
        else:
            self.tabs.addTab(self.page_settings, "Configurações & Telas")

        self._tab_bar_filter = TabBarEventFilter(self)
        self.tabs.tabBar().installEventFilter(self._tab_bar_filter)
        self._last_tab_index = 0
        self.tabs.currentChanged.connect(self._on_tab_changed)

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
        QShortcut(QKeySequence(Qt.Key_Space), self, self._on_space_pressed)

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
        from PySide6.QtWidgets import QApplication
        if self._is_text_input_focused() or QApplication.activeModalWidget() is not None:
            return
        # Na aba Bíblia, a tecla 'B' inicia a busca rápida; use Ctrl+B para tela preta
        if self.tabs.currentWidget() == self.page_bible:
            self.page_bible.open_quick_search_modal("b")
            return
        self.projection_service.toggle_blackout()

    def _on_toggle_whiteout(self) -> None:
        from PySide6.QtWidgets import QApplication
        if self._is_text_input_focused() or QApplication.activeModalWidget() is not None:
            return
        # Na aba Bíblia, a tecla 'W' inicia a busca rápida; use Ctrl+W para tela branca
        if self.tabs.currentWidget() == self.page_bible:
            self.page_bible.open_quick_search_modal("w")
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

    def _on_space_pressed(self) -> None:
        """Espaço: Play/Pause na aba Vídeos; nos demais contextos, avança slide/versículo/estrofe."""
        if self._is_text_input_focused():
            return
        if self.tabs.currentWidget() == self.page_videos:
            self.page_videos.toggle_play_pause_shortcut()
            return
        self._on_navigate_forward()

    def _on_navigate_forward(self) -> None:
        """Navega para frente respeitando o contexto da aba e overlay ativos."""
        if self._is_text_input_focused():
            return

        current_tab_widget = self.tabs.currentWidget()
        overlay = self.projection_service.overlay

        # Se estiver na aba Imagens e houver overlay de imagem ativo
        if current_tab_widget == self.page_images and overlay and overlay.tipo == OverlayType.IMAGE:
            handled = self.page_images.navigate_image(+1)
            if handled:
                return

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

        # Se estiver na aba Imagens e houver overlay de imagem ativo
        if current_tab_widget == self.page_images and overlay and overlay.tipo == OverlayType.IMAGE:
            handled = self.page_images.navigate_image(-1)
            if handled:
                return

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

    def _open_test_mirror_window(self, preserve_operator_focus: bool = False) -> None:
        if self.mirror_window is None:
            self.mirror_window = ProjectionMirrorWindow(
                self.projection_service,
                settings_repo=self.settings_repo,
                on_navigate_forward=self._on_navigate_forward,
                on_navigate_backward=self._on_navigate_backward,
                on_space_pressed=self._on_space_pressed,
            )
        self.mirror_window.show()
        self.mirror_window.raise_()
        if not preserve_operator_focus:
            self.mirror_window.activateWindow()

    def _restore_operator_focus(self, previous_focus: Optional[QWidget] = None) -> None:
        """Mantém o foco de teclado na janela do operador ao abrir o telão em segundo monitor."""
        if not self.isVisible():
            return
        self.activateWindow()
        if previous_focus is not None:
            try:
                if previous_focus.isVisible() and previous_focus.window() is self:
                    previous_focus.setFocus()
            except RuntimeError:
                pass

    def _open_projection_window(self, source: str = "slides") -> None:
        from PySide6.QtWidgets import QApplication
        prev_focus = QApplication.focusWidget()
        if prev_focus is not None and prev_focus.window() is not self:
            prev_focus = None

        if self.projection_window is None:
            self.projection_window = ProjectionWindow(
                self.projection_service,
                self.settings_repo,
                on_navigate_forward=self._on_navigate_forward,
                on_navigate_backward=self._on_navigate_backward,
                on_space_pressed=self._on_space_pressed,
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
            self._open_test_mirror_window(preserve_operator_focus=True)

        # Em configuração multi-monitor (telão dedicado), devolve foco ao console do operador
        if len(QGuiApplication.screens()) > 1:
            self._restore_operator_focus(prev_focus)
            QTimer.singleShot(0, lambda w=prev_focus: self._restore_operator_focus(w))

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
            self.lbl_projection_status.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 11px;")
            self.status_bar.showMessage("Projeção ATIVA na segunda tela / modo teste.")
        else:
            self.lbl_projection_status.setText("Telão: DESATIVADO")
            self.lbl_projection_status.setStyleSheet("color: #94a3b8; font-weight: 600; font-size: 11px;")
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
            titulo="SALMOS 23:1 (ARA)",
            corpo="1 O SENHOR é o meu pastor; nada me faltará.",
            referencia_opcional="ARA",
        )
        self.projection_service.show_overlay(overlay)
        self.status_bar.showMessage("Overlay de teste projetado! Pressione ESC ou o botão amarelo para voltar ao slide.")

    def _on_tab_changed(self, new_index: int) -> None:
        """Trata a navegação de abas verificando se configurações possuem edições pendentes."""
        if hasattr(self, "page_settings"):
            settings_index = self.tabs.indexOf(self.page_settings)
            if hasattr(self, "_last_tab_index") and self._last_tab_index == settings_index and new_index != settings_index:
                if self.page_settings.has_unsaved_changes():
                    result = self.page_settings.prompt_unsaved_changes()
                    if result == "cancel":
                        self.tabs.blockSignals(True)
                        self.tabs.setCurrentIndex(settings_index)
                        self.tabs.blockSignals(False)
                        return
        self._last_tab_index = new_index

    def closeEvent(self, event) -> None:
        """Ao fechar a tela do operador, valida alterações pendentes e fecha projeção e espelho."""
        if hasattr(self, "page_settings") and self.page_settings.has_unsaved_changes():
            result = self.page_settings.prompt_unsaved_changes()
            if result == "cancel":
                event.ignore()
                return

        if hasattr(self, "page_slides"):
            self.page_slides.shutdown()
        if hasattr(self, "page_videos"):
            self.page_videos.shutdown()

        if self.projection_window:
            self.projection_window.close()
            self.projection_window = None
        if self.mirror_window:
            self.mirror_window.close()
            self.mirror_window = None
        super().closeEvent(event)
