"""Modelos para o estado de projeção e camadas (overlay)."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional
from app.models.presentation import Slide


class OverlayType(Enum):
    NONE = "none"
    BIBLE = "bible"
    SONG = "song"
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    NOTICE = "notice"


@dataclass
class OverlayContent:
    """Conteúdo exibido na camada sobreposta (overlay)."""
    tipo: OverlayType
    titulo: str
    corpo: str = ""
    referencia_opcional: Optional[str] = None
    subtitulo_topo: Optional[str] = None  # Ex.: "Dirigente" ou "Congregação" na leitura alternada
    media_path: Optional[str] = None
    fit_mode: str = "fit"  # "fit" (Ajustar) | "fill" (Preencher)
    media_pixmap: Optional[object] = None  # QPixmap ou QImage pré-carregado
    notice_config: Optional[Dict[str, Any]] = None  # Configuração de fonte, cor, fundo e posição do aviso


@dataclass
class ProjectionState:
    """Estado unificado da projeção."""
    is_live: bool = False
    is_blackout: bool = False  # Tela preta
    is_whiteout: bool = False  # Tela branca
    current_slide: Optional[Slide] = None
    next_slide: Optional[Slide] = None
    current_slide_index: int = -1
    total_slides: int = 0
    overlay: Optional[OverlayContent] = None
    projection_source: str = "none"  # "none", "slides", "overlay"

    @property
    def has_overlay(self) -> bool:
        """Verifica se há um overlay ativo no momento."""
        return self.overlay is not None and self.overlay.tipo != OverlayType.NONE
