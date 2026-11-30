"""Widget para pré-visualização de slides com proporção preservada (letterbox)."""
from __future__ import annotations

from typing import Optional
from pathlib import Path

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap, QPainter, QColor, QFont
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QFrame


class AspectRatioPixmapLabel(QLabel):
    """Rótulo que renderiza QPixmap preservando aspect ratio com fundo letterbox."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumSize(240, 135)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("background-color: #0d0d11; border-radius: 4px;")
        self._pixmap: Optional[QPixmap] = None
        self._overlay_text: Optional[str] = None

    def set_slide_image(self, image_path: Optional[str]) -> None:
        """Carrega a imagem do slide."""
        if image_path and Path(image_path).exists():
            self._pixmap = QPixmap(image_path)
        else:
            self._pixmap = None
        self.update()

    def set_overlay_text(self, text: Optional[str]) -> None:
        """Define o texto a ser desenhado sobreposto."""
        self._overlay_text = text
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        w, h = self.width(), self.height()

        # Fundo letterbox preto
        painter.fillRect(0, 0, w, h, QColor(13, 13, 17))

        if self._pixmap and not self._pixmap.isNull():
            # Escala a imagem mantendo o aspect ratio
            scaled = self._pixmap.scaled(
                QSize(w, h),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            x = (w - scaled.width()) // 2
            y = (h - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)
        elif not self._overlay_text:
            # Placeholder quando não há slide
            painter.setPen(QColor(90, 90, 110))
            painter.setFont(QFont("Segoe UI", 12))
            painter.drawText(0, 0, w, h, Qt.AlignCenter, "Nenhum slide selecionado")

        # Se houver overlay ativo, desenha faixa destacada por cima
        if self._overlay_text:
            painter.fillRect(0, h - 60, w, 60, QColor(0, 0, 0, 210))
            painter.setPen(QColor(255, 235, 59))
            painter.setFont(QFont("Segoe UI", 10, QFont.Bold))
            painter.drawText(10, h - 55, w - 20, 20, Qt.AlignLeft, "CAMADA SOBREPOSTA (OVERLAY):")
            painter.setPen(QColor(255, 255, 255))
            painter.setFont(QFont("Segoe UI", 11))
            painter.drawText(10, h - 35, w - 20, 25, Qt.AlignLeft, self._overlay_text)


class SlidePreviewWidget(QFrame):
    """Card de visualização com cabeçalho de título e o preview com letterbox."""

    def __init__(self, title: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setStyleSheet("""
            SlidePreviewWidget {
                background-color: #22222c;
                border: 1px solid #323242;
                border-radius: 6px;
                padding: 6px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.lbl_title = QLabel(title)
        self.lbl_title.setStyleSheet("font-weight: 600; color: #b0b0c5; font-size: 12px;")
        layout.addWidget(self.lbl_title)

        self.preview_label = AspectRatioPixmapLabel(self)
        layout.addWidget(self.preview_label, stretch=1)

        self.lbl_info = QLabel("—")
        self.lbl_info.setStyleSheet("color: #75758a; font-size: 11px;")
        self.lbl_info.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.lbl_info)

    def set_slide(self, image_path: Optional[str], info_text: str = "") -> None:
        """Atualiza a imagem e a legenda do slide."""
        self.preview_label.set_slide_image(image_path)
        self.lbl_info.setText(info_text if info_text else "—")

    def set_overlay(self, overlay_text: Optional[str]) -> None:
        """Atualiza aviso de overlay no preview."""
        self.preview_label.set_overlay_text(overlay_text)
