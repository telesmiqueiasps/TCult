"""Janela de projeção em segunda tela (Data show / Projetor)."""
from __future__ import annotations

import logging
from typing import Callable, Optional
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
        on_navigate_forward: Optional[Callable[[], None]] = None,
        on_navigate_backward: Optional[Callable[[], None]] = None,
        on_space_pressed: Optional[Callable[[], None]] = None,
    ):
        super().__init__(parent)
        self.projection_service = projection_service
        self.settings_repo = settings_repo
        self._on_navigate_forward = on_navigate_forward
        self._on_navigate_backward = on_navigate_backward
        self._on_space_pressed = on_space_pressed

        self.setWindowTitle("TeleLy - Projeção (Telão)")
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)

        ico_path = get_icon_path("logo.ico")
        if ico_path and ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        self._current_pixmap: Optional[QPixmap] = None
        self._current_video_frame: Optional[object] = projection_service.current_video_frame
        self._state: ProjectionState = projection_service.get_state()
        self._target_screen: Optional[QScreen] = None
        self._last_logged_overlay: Optional[str] = None

        self.projection_service.state_changed.connect(self._on_state_changed)
        self.projection_service.video_frame_updated.connect(self._on_video_frame_updated)
        self._update_pixmap_from_state()

    def _on_video_frame_updated(self, frame) -> None:
        self._current_video_frame = frame
        if self._state.has_overlay and self._state.overlay and self._state.overlay.tipo == OverlayType.VIDEO:
            self.update()

    def log_projection_diagnostics(self, context: str, overlay_rect: Optional[QRect] = None) -> None:
        """Registra log de diagnóstico (nível INFO) com dados do monitor, escala e dimensões."""
        screen = self.screen() or self._target_screen or QGuiApplication.primaryScreen()
        screen_name = screen.name() if screen else "Desconhecido"
        geom = screen.geometry() if screen else QRect(0, 0, 0, 0)
        avail_geom = screen.availableGeometry() if screen else QRect(0, 0, 0, 0)
        dpr = screen.devicePixelRatio() if screen else 1.0
        win_size = QSize(self.width(), self.height())
        # No modo full-bleed, o overlay cobre 100% da janela
        ov_rect = overlay_rect if overlay_rect is not None else QRect(0, 0, self.width(), self.height())

        logger.info(
            "[DIAGNÓSTICO PROJEÇÃO - %s] Monitor: '%s' | geometry: %dx%d+%d+%d | availableGeometry: %dx%d+%d+%d | "
            "devicePixelRatio: %.2f | Janela projeção: %dx%d px | Retângulo do overlay: %dx%d+%d+%d",
            context.upper(),
            screen_name,
            geom.width(), geom.height(), geom.x(), geom.y(),
            avail_geom.width(), avail_geom.height(), avail_geom.x(), avail_geom.y(),
            dpr,
            win_size.width(), win_size.height(),
            ov_rect.width(), ov_rect.height(), ov_rect.x(), ov_rect.y(),
        )

    def _on_state_changed(self, state: ProjectionState) -> None:
        """Atualiza a renderização quando o estado muda e registra diagnóstico de overlay."""
        old_has_overlay = self._state.has_overlay
        self._state = state
        self._update_pixmap_from_state()

        if state.has_overlay and state.overlay:
            overlay_key = f"{state.overlay.tipo}_{state.overlay.titulo}_{state.overlay.corpo[:20]}"
            if not old_has_overlay or overlay_key != self._last_logged_overlay:
                self._last_logged_overlay = overlay_key
                self.log_projection_diagnostics("exibição de overlay")
        else:
            self._last_logged_overlay = None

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
            for s in screens:
                if s.name() == saved_name:
                    target_screen = s
                    break

            if target_screen is None:
                for s in screens:
                    if s != QGuiApplication.primaryScreen():
                        target_screen = s
                        break

        self._target_screen = target_screen

        # Se encontrou uma tela secundária dedicada: tela cheia sem bordas
        if target_screen:
            self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
            self.setScreen(target_screen)
            if self.windowHandle():
                self.windowHandle().setScreen(target_screen)

            geom = target_screen.geometry()
            self.setGeometry(geom)
            self.showFullScreen()

            # Conecta para atualizar caso a resolução do monitor mude
            try:
                target_screen.geometryChanged.connect(self._on_target_screen_geometry_changed)
            except Exception:
                pass

            self.log_projection_diagnostics("abertura do telão")
        else:
            # Apenas 1 monitor: Modo de Teste em janela flutuante
            self.setWindowFlags(Qt.Window)
            self.setWindowTitle("TeleLy - Projeção [Modo de Teste]")
            self.resize(1024, 576)  # Resolução 16:9 compacta de teste
            self.showNormal()
            self.log_projection_diagnostics("abertura em modo janela")

    def _on_target_screen_geometry_changed(self, geom: QRect) -> None:
        """Ajusta a janela se a resolução ou geometria do monitor do projetor mudar em tempo de execução."""
        logger.info("Resolução do monitor alterada para: %dx%d", geom.width(), geom.height())
        self.setGeometry(geom)
        self.log_projection_diagnostics("mudança de resolução do monitor")
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.update()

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
            video_frame=self._current_video_frame,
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
        elif key == Qt.Key_Right:
            if self._on_navigate_forward:
                self._on_navigate_forward()
            else:
                self.projection_service.next_slide()
        elif key == Qt.Key_Left:
            if self._on_navigate_backward:
                self._on_navigate_backward()
            else:
                self.projection_service.previous_slide()
        elif key == Qt.Key_Space:
            if self._on_space_pressed:
                self._on_space_pressed()
            elif self._on_navigate_forward:
                self._on_navigate_forward()
            else:
                self.projection_service.next_slide()
        elif key == Qt.Key_PageDown:
            self.projection_service.next_slide()
        elif key == Qt.Key_PageUp:
            self.projection_service.previous_slide()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        """Se a janela de projeção for fechada (ex: botão X no modo de teste), atualiza o estado."""
        if self.projection_service.is_live:
            self.projection_service.set_live(False)
        super().closeEvent(event)


class ProjectionMirrorWindow(QWidget):
    """Janela de teste/espelho redimensionável que reflete fielmente o que está indo para o projetor."""

    def __init__(
        self,
        projection_service: ProjectionService,
        settings_repo: Optional[SettingsRepository] = None,
        parent: Optional[QWidget] = None,
        on_navigate_forward: Optional[Callable[[], None]] = None,
        on_navigate_backward: Optional[Callable[[], None]] = None,
        on_space_pressed: Optional[Callable[[], None]] = None,
    ):
        super().__init__(parent)
        self.projection_service = projection_service
        self.settings_repo = settings_repo
        self._on_navigate_forward = on_navigate_forward
        self._on_navigate_backward = on_navigate_backward
        self._on_space_pressed = on_space_pressed

        aspect_w, aspect_h = self._get_target_aspect_ratio()
        aspect_label = f"{aspect_w}:{aspect_h}"
        self.setWindowTitle(f"TeleLy - Janela de Teste / Espelho ({aspect_label})")
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)

        # Proporção fiel ao monitor configurado do projetor
        base_w = 960
        base_h = int(base_w * (aspect_h / aspect_w))
        self.resize(base_w, base_h)
        self.setMinimumSize(320, max(180, int(320 * (aspect_h / aspect_w))))

        ico_path = get_icon_path("logo.ico")
        if ico_path and ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        self._current_pixmap: Optional[QPixmap] = None
        self._current_video_frame: Optional[object] = projection_service.current_video_frame
        self._state: ProjectionState = projection_service.get_state()

        self.projection_service.state_changed.connect(self._on_state_changed)
        self.projection_service.video_frame_updated.connect(self._on_video_frame_updated)
        self._update_pixmap_from_state()

    def _on_video_frame_updated(self, frame) -> None:
        self._current_video_frame = frame
        if self._state.has_overlay and self._state.overlay and self._state.overlay.tipo == OverlayType.VIDEO:
            self.update()

    def _get_target_aspect_ratio(self) -> tuple[int, int]:
        """Calcula a proporção real (aspect ratio) do monitor configurado ou padrão 16:9."""
        screens = QGuiApplication.screens()
        saved_name = self.settings_repo.get(CONFIG_KEY_PROJECTOR_SCREEN, "") if self.settings_repo else ""
        target_screen: Optional[QScreen] = None

        if len(screens) > 1:
            for s in screens:
                if s.name() == saved_name:
                    target_screen = s
                    break
            if target_screen is None:
                for s in screens:
                    if s != QGuiApplication.primaryScreen():
                        target_screen = s
                        break
        elif len(screens) == 1:
            target_screen = screens[0]

        if target_screen:
            geom = target_screen.geometry()
            w, h = geom.width(), geom.height()
            if w > 0 and h > 0:
                ratio = w / h
                if abs(ratio - (4.0 / 3.0)) < 0.06:
                    return 4, 3
                if abs(ratio - (16.0 / 10.0)) < 0.06:
                    return 16, 10
                if abs(ratio - (16.0 / 9.0)) < 0.06:
                    return 16, 9
                from math import gcd
                common = gcd(w, h)
                if common > 10:
                    return w // common, h // common

        return 16, 9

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
            video_frame=self._current_video_frame,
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
        elif key == Qt.Key_Right:
            if self._on_navigate_forward:
                self._on_navigate_forward()
            else:
                self.projection_service.next_slide()
        elif key == Qt.Key_Left:
            if self._on_navigate_backward:
                self._on_navigate_backward()
            else:
                self.projection_service.previous_slide()
        elif key == Qt.Key_Space:
            if self._on_space_pressed:
                self._on_space_pressed()
            elif self._on_navigate_forward:
                self._on_navigate_forward()
            else:
                self.projection_service.next_slide()
        elif key == Qt.Key_PageDown:
            self.projection_service.next_slide()
        elif key == Qt.Key_PageUp:
            self.projection_service.previous_slide()
        else:
            super().keyPressEvent(event)

