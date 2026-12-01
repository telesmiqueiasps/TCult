"""Widget reutilizável de pré-visualização dupla: 'Em transmissão agora' e 'Próximo'."""
from __future__ import annotations

from typing import Optional
from pathlib import Path

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPainter, QPixmap, QColor
from PySide6.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QFrame,
)

from app.models.projection import ProjectionState
from app.services.projection_service import ProjectionService
from app.ui.render_helper import render_projection_frame, render_card_preview


class LiveScreenCanvas(QWidget):
    """Canvas que renderiza em tempo real o que está indo para o projetor (ou o próximo card)."""

    def __init__(self, is_live_stream: bool = True, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.is_live_stream = is_live_stream
        self.setMinimumSize(220, 124)  # Proporção 16:9 compacta
        self.setStyleSheet("background-color: #0d0d11; border-radius: 4px;")

        # Estado para Live Stream
        self._state: Optional[ProjectionState] = None
        self._base_pixmap: Optional[QPixmap] = None
        self._video_frame: Optional[object] = None

        # Estado para Próximo Card / Versículo
        self._next_pixmap: Optional[QPixmap] = None
        self._next_title: str = ""
        self._next_body: str = ""
        self._next_accent: QColor = QColor(61, 90, 254)
        self._empty_message: str = "Nenhum próximo item"

    def set_live_state(self, state: ProjectionState, base_pixmap: Optional[QPixmap], video_frame: Optional[object] = None) -> None:
        self._state = state
        self._base_pixmap = base_pixmap
        if video_frame is not None or not (state.has_overlay and state.overlay and state.overlay.tipo.value == "video"):
            self._video_frame = video_frame
        self.update()

    def set_video_frame(self, video_frame: Optional[object]) -> None:
        self._video_frame = video_frame
        self.update()

    def set_next_slide_pixmap(self, pixmap: Optional[QPixmap]) -> None:
        self._next_pixmap = pixmap
        self._next_title = ""
        self._next_body = ""
        self.update()

    def set_next_card(self, title: str, body: str, accent: QColor) -> None:
        self._next_pixmap = None
        self._next_title = title
        self._next_body = body
        self._next_accent = accent
        self.update()

    def clear_next(self, message: str = "Nenhum próximo item") -> None:
        self._next_pixmap = None
        self._next_title = ""
        self._next_body = ""
        self._empty_message = message
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        w, h = self.width(), self.height()

        if self.is_live_stream:
            if self._state:
                render_projection_frame(
                    painter,
                    w,
                    h,
                    self._state,
                    self._base_pixmap,
                    is_preview=True,
                    video_frame=self._video_frame,
                )
            else:
                painter.fillRect(0, 0, w, h, QColor(10, 10, 14))
        else:
            # Painel "Próximo"
            if self._next_pixmap and not self._next_pixmap.isNull():
                painter.fillRect(0, 0, w, h, QColor(10, 10, 14))
                scaled = self._next_pixmap.scaled(
                    QSize(w, h),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
                x = (w - scaled.width()) // 2
                y = (h - scaled.height()) // 2
                painter.drawPixmap(x, y, scaled)
            elif self._next_title or self._next_body:
                render_card_preview(
                    painter,
                    w,
                    h,
                    self._next_title,
                    self._next_body,
                    self._next_accent,
                )
            else:
                render_card_preview(
                    painter,
                    w,
                    h,
                    "",
                    "",
                    self._next_accent,
                    empty_message=self._empty_message,
                )


class LivePreviewPanel(QWidget):
    """Painel reutilizável exibindo 'Em transmissão agora' e 'Próximo' lado a lado."""

    def __init__(
        self,
        projection_service: ProjectionService,
        context_name: str = "slides",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.projection_service = projection_service
        self.context_name = context_name

        self._init_ui()
        self._connect_service()

    def _init_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # 1. Card "Em transmissão agora"
        self.card_live = QFrame(self)
        self.card_live.setProperty("class", "preview-card")
        l_live = QVBoxLayout(self.card_live)
        l_live.setContentsMargins(6, 6, 6, 6)
        l_live.setSpacing(4)

        header_live = QLabel("● EM TRANSMISSÃO AGORA")
        header_live.setStyleSheet("font-weight: bold; font-size: 11px; color: #16a34a;")
        l_live.addWidget(header_live)

        self.canvas_live = LiveScreenCanvas(is_live_stream=True, parent=self.card_live)
        l_live.addWidget(self.canvas_live, stretch=1)

        self.lbl_live_info = QLabel("Projetor desconectado")
        self.lbl_live_info.setStyleSheet("color: #88889a; font-size: 11px;")
        self.lbl_live_info.setAlignment(Qt.AlignCenter)
        l_live.addWidget(self.lbl_live_info)

        layout.addWidget(self.card_live, stretch=1)

        # 2. Card "Próximo"
        self.card_next = QFrame(self)
        self.card_next.setProperty("class", "preview-card")
        l_next = QVBoxLayout(self.card_next)
        l_next.setContentsMargins(6, 6, 6, 6)
        l_next.setSpacing(4)

        header_next = QLabel("PRÓXIMO A EXIBIR")
        header_next.setStyleSheet("font-weight: bold; font-size: 11px; color: #a0a0b8;")
        l_next.addWidget(header_next)

        self.canvas_next = LiveScreenCanvas(is_live_stream=False, parent=self.card_next)
        l_next.addWidget(self.canvas_next, stretch=1)

        self.lbl_next_info = QLabel("—")
        self.lbl_next_info.setStyleSheet("color: #88889a; font-size: 11px;")
        self.lbl_next_info.setAlignment(Qt.AlignCenter)
        l_next.addWidget(self.lbl_next_info)

        layout.addWidget(self.card_next, stretch=1)

    def _connect_service(self) -> None:
        self.projection_service.state_changed.connect(self._on_state_changed)
        self.projection_service.video_frame_updated.connect(self._on_video_frame_updated)
        self._on_state_changed(self.projection_service.get_state())

    def _on_video_frame_updated(self, frame) -> None:
        self.canvas_live.set_video_frame(frame)

    def _on_state_changed(self, state: ProjectionState) -> None:
        """Sincroniza o painel 'Em transmissão agora' com o telão."""
        pixmap = None
        if state.current_slide and state.current_slide.imagem_path:
            p = Path(state.current_slide.imagem_path)
            if p.exists():
                pixmap = QPixmap(str(p))

        self.canvas_live.set_live_state(state, pixmap, video_frame=self.projection_service.current_video_frame)

        # Atualiza a legenda de status
        if state.is_blackout:
            self.lbl_live_info.setText("⬛ TELA PRETA ATIVA")
        elif state.is_whiteout:
            self.lbl_live_info.setText("⬜ TELA BRANCA ATIVA")
        elif state.has_overlay and state.overlay:
            self.lbl_live_info.setText(f"OVERLAY: {state.overlay.titulo}")
        elif state.current_slide:
            self.lbl_live_info.setText(f"Slide {state.current_slide.ordem} de {state.total_slides}")
        else:
            self.lbl_live_info.setText("Nenhum slide / Fundo preto")

        # Se for contexto de slides, sincroniza automaticamente o próximo slide
        if self.context_name == "slides":
            if state.total_slides == 0 or state.current_slide is None:
                self.canvas_next.clear_next("Nenhum próximo item")
                self.lbl_next_info.setText("—")
            elif state.next_slide and state.next_slide.imagem_path:
                p_next = Path(state.next_slide.imagem_path)
                if p_next.exists():
                    self.canvas_next.set_next_slide_pixmap(QPixmap(str(p_next)))
                    self.lbl_next_info.setText(f"Próximo: Slide {state.next_slide.ordem}")
                else:
                    self.canvas_next.clear_next("Fim da apresentação")
                    self.lbl_next_info.setText("Fim da apresentação")
            else:
                self.canvas_next.clear_next("Fim da apresentação")
                self.lbl_next_info.setText("Fim da apresentação")
        else:
            # Garante repintura do card "Próximo" ao mudar fundo/cor do texto
            self.canvas_next.update()

    # Métodos para contextos de Músicas e Bíblia
    def set_next_card(self, title: str, body: str, accent: QColor, info: str = "") -> None:
        """Define o próximo card de música ou versículo da Bíblia."""
        self.canvas_next.set_next_card(title, body, accent)
        self.lbl_next_info.setText(info or title)

    def set_next_slide(self, image_path: Optional[str], info: str = "") -> None:
        """Define o próximo slide manual."""
        if image_path and Path(image_path).exists():
            self.canvas_next.set_next_slide_pixmap(QPixmap(image_path))
            self.lbl_next_info.setText(info)
        else:
            self.canvas_next.clear_next("Fim da apresentação")
            self.lbl_next_info.setText(info or "Fim da apresentação")

    def clear_next(self, message: str = "Nenhum próximo item") -> None:
        self.canvas_next.clear_next(message)
        self.lbl_next_info.setText(message)
