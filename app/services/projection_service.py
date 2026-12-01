"""Serviço de gerenciamento do estado da projeção e pilha de camadas."""
from __future__ import annotations

import logging
from typing import Optional, List
from PySide6.QtCore import QObject, Signal

from app.models.presentation import Presentation, Slide
from app.models.projection import ProjectionState, OverlayContent, OverlayType

logger = logging.getLogger("tcult.projection_service")


class ProjectionService(QObject):
    """Gerencia a projeção, pilha de camadas e sincronização entre operador e telão."""

    state_changed = Signal(object)           # ProjectionState
    slide_changed = Signal(object, object, int, int) # (current_slide, next_slide, index, total)
    overlay_changed = Signal(object)         # OverlayContent ou None
    video_frame_updated = Signal(object)     # QImage do quadro atual do vídeo
    blackout_toggled = Signal(bool)          # is_blackout
    whiteout_toggled = Signal(bool)          # is_whiteout
    projection_toggled = Signal(bool)        # is_live

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self._current_presentation: Optional[Presentation] = None
        self._slides: List[Slide] = []
        self._current_slide_index: int = -1
        self._overlay: Optional[OverlayContent] = None
        self._current_video_frame: Optional[object] = None
        self._is_live: bool = False
        self._is_blackout: bool = False
        self._is_whiteout: bool = False
        self._projection_source: str = "none"  # "none", "slides", "overlay"

    @property
    def current_presentation(self) -> Optional[Presentation]:
        return self._current_presentation

    @property
    def slides(self) -> List[Slide]:
        return self._slides

    @property
    def current_slide_index(self) -> int:
        return self._current_slide_index

    @property
    def is_live(self) -> bool:
        return self._is_live

    @property
    def is_blackout(self) -> bool:
        return self._is_blackout

    @property
    def is_whiteout(self) -> bool:
        return self._is_whiteout

    @property
    def overlay(self) -> Optional[OverlayContent]:
        return self._overlay

    @property
    def current_video_frame(self) -> Optional[object]:
        """Retorna o último quadro de vídeo (QImage) entregue pelo player único."""
        return self._current_video_frame

    def set_video_frame(self, frame: Optional[object]) -> None:
        """Atualiza o quadro atual de vídeo e notifica todas as janelas sem recarregar estado."""
        self._current_video_frame = frame
        self.video_frame_updated.emit(frame)

    def clear_video_frame(self) -> None:
        """Limpa o quadro atual de vídeo."""
        if self._current_video_frame is not None:
            self._current_video_frame = None
            self.video_frame_updated.emit(None)

    @property
    def has_overlay(self) -> bool:
        """Indica se há um overlay ativo no momento."""
        return self._overlay is not None

    @property
    def projection_source(self) -> str:
        return self._projection_source

    @property
    def has_base_presentation(self) -> bool:
        """Indica se há uma apresentação de slides válida carregada."""
        return (
            self._current_presentation is not None
            and len(self._slides) > 0
            and self._current_slide_index >= 0
        )

    def set_projection_source(self, source: str) -> None:
        """Define explicitamente a origem da projeção ('slides' ou 'overlay')."""
        self._projection_source = source

    def set_live(self, live: bool, source: Optional[str] = None) -> None:
        """Ativa ou desativa a projeção na tela secundária."""
        if source is not None:
            self._projection_source = source if live else "none"
        elif not live:
            self._projection_source = "none"
        elif self._projection_source == "none":
            self._projection_source = "overlay" if self._overlay is not None else "slides"

        if self._is_live != live:
            self._is_live = live
            self.projection_toggled.emit(self._is_live)
            self._notify_state_changed()

    def load_presentation(self, presentation: Presentation, start_index: int = 0) -> None:
        """Carrega uma nova apresentação para projeção."""
        self._current_presentation = presentation
        self._slides = presentation.slides or []
        if self._slides:
            clamped_index = max(0, min(start_index, len(self._slides) - 1))
            self._current_slide_index = clamped_index
        else:
            self._current_slide_index = -1

        if self._is_live:
            self._projection_source = "slides"

        self._emit_slide_changed()
        self._notify_state_changed()

    def unload_presentation(self) -> None:
        """Descarrega a apresentação atual, limpando slides e índices.
        
        Se a projeção estiver ao vivo:
        - Se houver overlay ativo: mantém a projeção ativa com o overlay e muda a origem para 'overlay'.
        - Se não houver overlay: encerra a projeção por completo.
        """
        self._current_presentation = None
        self._slides = []
        self._current_slide_index = -1

        if self._is_live:
            if self._overlay is not None:
                self._projection_source = "overlay"
            else:
                self.set_live(False, source="none")
        else:
            if self._overlay is not None:
                self._projection_source = "overlay"
            else:
                self._projection_source = "none"

        self._emit_slide_changed()
        self._notify_state_changed()

    def next_slide(self) -> bool:
        """Avança para o próximo slide da camada base (mesmo com overlay ativo)."""
        if not self._slides or self._current_slide_index >= len(self._slides) - 1:
            return False

        self._current_slide_index += 1
        self._emit_slide_changed()
        self._notify_state_changed()
        return True

    def previous_slide(self) -> bool:
        """Retorna ao slide anterior da camada base (mesmo com overlay ativo)."""
        if not self._slides or self._current_slide_index <= 0:
            return False

        self._current_slide_index -= 1
        self._emit_slide_changed()
        self._notify_state_changed()
        return True

    def goto_slide(self, index: int) -> bool:
        """Pula para um slide específico pelo índice (0-based)."""
        if not self._slides or index < 0 or index >= len(self._slides):
            return False

        self._current_slide_index = index
        self._emit_slide_changed()
        self._notify_state_changed()
        return True

    def show_overlay(self, overlay: OverlayContent) -> None:
        """Exibe conteúdo temporário na camada sobreposta (Bíblia, Música ou Mensagem)."""
        if not self._is_live or not self.has_base_presentation:
            self._projection_source = "overlay"
        self._overlay = overlay
        self.overlay_changed.emit(self._overlay)
        self._notify_state_changed()

    def hide_overlay(self) -> None:
        """Fecha o overlay e retorna imediatamente a visualização do slide base."""
        if self._overlay is not None:
            was_video = (self._overlay.tipo == OverlayType.VIDEO)
            self._overlay = None
            if was_video:
                self._current_video_frame = None
                self.video_frame_updated.emit(None)
            self.overlay_changed.emit(None)
            self._notify_state_changed()

    def handle_escape(self) -> bool:
        """Trata o pressionamento de ESC com base na origem da projeção e no estado dos slides.
        
        Regras:
        1. Se houver overlay e a projeção teve origem em overlay (ou não há slides na base):
           Fecha o overlay E encerra a projeção por completo.
        2. Se houver overlay e há apresentação de slides ativa:
           Fecha somente o overlay e volta ao slide de base (a projeção continua ativa).
        3. Se não houver overlay, mas a projeção teve origem em overlay (sem slides):
           Encerra a projeção por completo.
        """
        if self._overlay is not None:
            was_video = (self._overlay.tipo == OverlayType.VIDEO)
            self._overlay = None
            if was_video:
                self._current_video_frame = None
                self.video_frame_updated.emit(None)
            self.overlay_changed.emit(None)

            if self._projection_source == "overlay" or not self.has_base_presentation:
                self.set_live(False, source="none")
            else:
                self._notify_state_changed()
            return True
        else:
            if self._is_live and (self._projection_source == "overlay" or not self.has_base_presentation):
                self.set_live(False, source="none")
                return True
        return False

    def refresh_projection(self) -> None:
        """Notifica repintura de telas e componentes (útil para fontes e fundos)."""
        self._notify_state_changed()

    def toggle_blackout(self) -> None:
        """Alterna o modo tela preta."""
        self._is_blackout = not self._is_blackout
        if self._is_blackout:
            self._is_whiteout = False  # Mutuamente exclusivos
        self.blackout_toggled.emit(self._is_blackout)
        self._notify_state_changed()

    def toggle_whiteout(self) -> None:
        """Alterna o modo tela branca."""
        self._is_whiteout = not self._is_whiteout
        if self._is_whiteout:
            self._is_blackout = False  # Mutuamente exclusivos
        self.whiteout_toggled.emit(self._is_whiteout)
        self._notify_state_changed()

    def clear_screen_effects(self) -> None:
        """Desativa tela preta e tela branca."""
        if self._is_blackout or self._is_whiteout:
            self._is_blackout = False
            self._is_whiteout = False
            self.blackout_toggled.emit(False)
            self.whiteout_toggled.emit(False)
            self._notify_state_changed()

    def get_current_slide(self) -> Optional[Slide]:
        """Retorna o slide base atual."""
        if 0 <= self._current_slide_index < len(self._slides):
            return self._slides[self._current_slide_index]
        return None

    def get_next_slide(self) -> Optional[Slide]:
        """Retorna o próximo slide da sequência base."""
        next_idx = self._current_slide_index + 1
        if 0 <= next_idx < len(self._slides):
            return self._slides[next_idx]
        return None

    def get_state(self) -> ProjectionState:
        """Constrói um snapshot do estado atual da projeção."""
        return ProjectionState(
            is_live=self._is_live,
            is_blackout=self._is_blackout,
            is_whiteout=self._is_whiteout,
            current_slide=self.get_current_slide(),
            next_slide=self.get_next_slide(),
            current_slide_index=self._current_slide_index,
            total_slides=len(self._slides),
            overlay=self._overlay,
            projection_source=self._projection_source,
        )

    def _emit_slide_changed(self) -> None:
        current = self.get_current_slide()
        nxt = self.get_next_slide()
        total = len(self._slides)
        self.slide_changed.emit(current, nxt, self._current_slide_index, total)

    def _notify_state_changed(self) -> None:
        self.state_changed.emit(self.get_state())
