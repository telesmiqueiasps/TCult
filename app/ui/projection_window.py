"""Janela de projeção em segunda tela (Data show / Projetor)."""
from __future__ import annotations

import logging
from typing import Optional
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QRect
from PySide6.QtGui import (
    QGuiApplication,
    QPainter,
    QColor,
    QPixmap,
    QFont,
    QKeyEvent,
    QScreen,
    QIcon,
)
from PySide6.QtWidgets import QWidget

from app.core.constants import CONFIG_KEY_PROJECTOR_SCREEN
from app.core.paths import get_icon_path
from app.db.repositories.settings_repo import SettingsRepository
from app.models.projection import ProjectionState, OverlayType
from app.services.projection_service import ProjectionService
from app.ui.render_helper import render_projection_frame

logger = logging.getLogger("tcult.projection_window")


class ProjectionWindow(QWidget):
    """Janela de projeção sem bordas, tela cheia na segunda tela."""

    def __init__(
        self,
        projection_service: ProjectionService,
        settings_repo: SettingsRepository,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.projection_service = projection_service
        self.settings_repo = settings_repo

        self.setWindowTitle("T-Cult - Projeção (Telão)")
        self.setMouseTracking(True)

        ico_path = get_icon_path("logo.ico")
        if ico_path and ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        self._current_pixmap: Optional[QPixmap] = None
        self._state: ProjectionState = projection_service.get_state()

        self.projection_service.state_changed.connect(self._on_state_changed)
        self._update_pixmap_from_state()

    def _on_state_changed(self, state: ProjectionState) -> None:
        """Atualiza a renderização quando o estado muda."""
        self._state = state
        self._update_pixmap_from_state()
        self.update()

    def _update_pixmap_from_state(self) -> None:
        slide = self._state.current_slide
        if slide and slide.imagem_path and Path(slide.imagem_path).exists():
            self._current_pixmap = QPixmap(slide.imagem_path)
        else:
            self._current_pixmap = None

    def show_on_target_screen(self) -> None:
        """Posiciona a janela no monitor configurado e a exibe em tela cheia (ou janela de teste se houver apenas 1 tela)."""
        screens = QGuiApplication.screens()
        saved_name = self.settings_repo.get(CONFIG_KEY_PROJECTOR_SCREEN, "")

        target_screen: Optional[QScreen] = None

        if len(screens) > 1:
            # Tenta encontrar a tela configurada
            for s in screens:
                if s.name() == saved_name:
                    target_screen = s
                    break

            # Se não encontrou, seleciona a primeira tela secundária
            if target_screen is None:
                for s in screens:
                    if s != QGuiApplication.primaryScreen():
                        target_screen = s
                        break

        # Se encontrou uma tela secundária dedicada: tela cheia sem bordas
        if target_screen:
            logger.info("Abrindo projeção no monitor: %s", target_screen.name())
            self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
            self.setScreen(target_screen)
            geom = target_screen.geometry()
            self.setGeometry(geom)
            self.showFullScreen()
        else:
            # Apenas 1 monitor: Modo de Teste em janela flutuante
            logger.info("Apenas 1 tela detectada. Abrindo projeção em Modo de Teste (Janela).")
            self.setWindowFlags(Qt.Window)
            self.setWindowTitle("T-Cult - Projeção [Modo de Teste]")
            self.resize(1024, 576)  # Resolução 16:9 compacta de teste
            self.showNormal()

    def paintEvent(self, event) -> None:
        """Renderiza as camadas: Fundo -> Slide Base -> Overlay -> Efeitos (Blackout/Whiteout)."""
        painter = QPainter(self)
        render_projection_frame(
            painter,
            self.width(),
            self.height(),
            self._state,
            self._current_pixmap,
            is_preview=False,
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Atalhos no projetor."""
        key = event.key()
        if key == Qt.Key_Escape:
            handled = self.projection_service.handle_escape()
            if not handled or not self.projection_service.is_live:
                self.close()
        elif key == Qt.Key_B:
            self.projection_service.toggle_blackout()
        elif key == Qt.Key_W:
            self.projection_service.toggle_whiteout()
        elif key in (Qt.Key_Right, Qt.Key_PageDown, Qt.Key_Space):
            self.projection_service.next_slide()
        elif key in (Qt.Key_Left, Qt.Key_PageUp):
            self.projection_service.previous_slide()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        """Se a janela de projeção for fechada (ex: botão X no modo de teste), atualiza o estado."""
        if self.projection_service.is_live:
            self.projection_service.set_live(False)
        super().closeEvent(event)


class ProjectionMirrorWindow(QWidget):
    """Janela de teste/espelho 16:9 redimensionável que reflete fielmente o que está indo para o projetor."""

    def __init__(
        self,
        projection_service: ProjectionService,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.projection_service = projection_service
        self.setWindowTitle("T-Cult - Janela de Teste / Espelho (16:9)")
        self.resize(960, 540)  # Proporção padrão 16:9
        self.setMinimumSize(480, 270)

        ico_path = get_icon_path("logo.ico")
        if ico_path and ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        self._current_pixmap: Optional[QPixmap] = None
        self._state: ProjectionState = projection_service.get_state()

        self.projection_service.state_changed.connect(self._on_state_changed)
        self._update_pixmap_from_state()

    def _on_state_changed(self, state: ProjectionState) -> None:
        self._state = state
        self._update_pixmap_from_state()
        self.update()

    def _update_pixmap_from_state(self) -> None:
        slide = self._state.current_slide
        if slide and slide.imagem_path and Path(slide.imagem_path).exists():
            self._current_pixmap = QPixmap(slide.imagem_path)
        else:
            self._current_pixmap = None

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        render_projection_frame(
            painter,
            self.width(),
            self.height(),
            self._state,
            self._current_pixmap,
            is_preview=True,
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key_Escape:
            handled = self.projection_service.handle_escape()
            if not handled or not self.projection_service.is_live:
                self.close()
        elif key == Qt.Key_B:
            self.projection_service.toggle_blackout()
        elif key == Qt.Key_W:
            self.projection_service.toggle_whiteout()
        else:
            super().keyPressEvent(event)

