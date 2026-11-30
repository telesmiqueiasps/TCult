"""Funções utilitárias de renderização de projeção e overlays (usadas pelo projetor, espelho e previews)."""
from __future__ import annotations

from pathlib import Path
from typing import Optional
from PySide6.QtCore import Qt, QSize, QRect, QRectF
from PySide6.QtGui import (
    QPainter,
    QColor,
    QFont,
    QFontMetrics,
    QPixmap,
    QPainterPath,
)

from app.core.constants import (
    DEFAULT_BIBLE_FONT_SIZE,
    DEFAULT_SONG_FONT_SIZE,
)
from app.db.repositories.settings_repo import SettingsRepository
from app.models.background import OverlayBackgroundConfig
from app.models.projection import ProjectionState, OverlayContent, OverlayType

_settings_repo: Optional[SettingsRepository] = None


def _get_settings() -> SettingsRepository:
    global _settings_repo
    if _settings_repo is None:
        _settings_repo = SettingsRepository()
    return _settings_repo


def render_projection_frame(
    painter: QPainter,
    w: int,
    h: int,
    state: ProjectionState,
    base_pixmap: Optional[QPixmap] = None,
    is_preview: bool = False,
    font_size: Optional[int] = None,
    bg_config: Optional[OverlayBackgroundConfig] = None,
) -> None:
    """Renderiza com fidelidade o quadro atual de projeção: Blackout/Whiteout -> Slide -> Overlay."""
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.TextAntialiasing)

    # 1. Efeitos de tela cheia
    if state.is_blackout:
        painter.fillRect(0, 0, w, h, QColor(0, 0, 0))
        if is_preview:
            painter.setPen(QColor(100, 100, 100))
            painter.setFont(QFont("Segoe UI", max(10, int(h * 0.05)), QFont.Bold))
            painter.drawText(0, 0, w, h, Qt.AlignCenter, "[TELA PRETA - BLACKOUT]")
        return

    if state.is_whiteout:
        painter.fillRect(0, 0, w, h, QColor(255, 255, 255))
        if is_preview:
            painter.setPen(QColor(120, 120, 120))
            painter.setFont(QFont("Segoe UI", max(10, int(h * 0.05)), QFont.Bold))
            painter.drawText(0, 0, w, h, Qt.AlignCenter, "[TELA BRANCA - WHITEOUT]")
        return

    # 2. Fundo letterbox (preto)
    painter.fillRect(0, 0, w, h, QColor(10, 10, 14))

    # 3. Slide Base
    if base_pixmap and not base_pixmap.isNull():
        scaled = base_pixmap.scaled(
            QSize(w, h),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )
        x = (w - scaled.width()) // 2
        y = (h - scaled.height()) // 2
        painter.drawPixmap(x, y, scaled)
    elif not state.has_overlay and is_preview:
        painter.setPen(QColor(80, 80, 100))
        painter.setFont(QFont("Segoe UI", max(10, int(h * 0.05))))
        painter.drawText(0, 0, w, h, Qt.AlignCenter, "Nenhum conteúdo em transmissão")

    # 4. Camada de Overlay
    if state.has_overlay and state.overlay:
        render_overlay_box(
            painter,
            w,
            h,
            state.overlay,
            font_size=font_size,
            bg_config=bg_config,
        )


def render_overlay_box(
    painter: QPainter,
    w: int,
    h: int,
    overlay: OverlayContent,
    font_size: Optional[int] = None,
    bg_config: Optional[OverlayBackgroundConfig] = None,
) -> None:
    """Desenha a caixa de overlay centralizada com proporção mantida, fundo e fonte configuráveis."""
    settings = _get_settings()

    # Carrega configurações se não fornecidas
    is_song = (overlay.tipo == OverlayType.SONG)
    if bg_config is None:
        try:
            bg_config = (
                settings.get_song_background()
                if is_song
                else settings.get_bible_background()
            )
        except Exception:
            bg_config = OverlayBackgroundConfig()

    if font_size is None or font_size <= 0:
        try:
            font_size = (
                settings.get_song_font_size()
                if is_song
                else settings.get_bible_font_size()
            )
        except Exception:
            font_size = DEFAULT_SONG_FONT_SIZE if is_song else DEFAULT_BIBLE_FONT_SIZE

    box_width = int(w * 0.88)
    box_height = int(h * 0.78)
    box_x = (w - box_width) // 2
    box_y = (h - box_height) // 2
    radius = max(6, int(min(w, h) * 0.022))

    # Cria caminho com cantos arredondados para clip / preenchimento
    box_rect = QRect(box_x, box_y, box_width, box_height)
    path = QPainterPath()
    path.addRoundedRect(QRectF(box_rect), radius, radius)

    painter.save()
    painter.setClipPath(path)

    # 1. Renderiza o Plano de Fundo (Imagem ou Cor Sólida)
    if bg_config.mode == "image" and bg_config.image_path and Path(bg_config.image_path).exists():
        bg_pixmap = QPixmap(bg_config.image_path)
        if not bg_pixmap.isNull():
            if bg_config.image_fit_mode == "fit":
                # Fundo preto para áreas não preenchidas
                painter.fillRect(box_rect, QColor(0, 0, 0))
                scaled = bg_pixmap.scaled(
                    QSize(box_width, box_height),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
                img_x = box_x + (box_width - scaled.width()) // 2
                img_y = box_y + (box_height - scaled.height()) // 2
                painter.drawPixmap(img_x, img_y, scaled)
            else:
                # Fill / Cover preenchendo toda a caixa mantendo proporção
                scaled = bg_pixmap.scaled(
                    QSize(box_width, box_height),
                    Qt.KeepAspectRatioByExpanding,
                    Qt.SmoothTransformation,
                )
                src_x = (scaled.width() - box_width) // 2
                src_y = (scaled.height() - box_height) // 2
                cropped = scaled.copy(src_x, src_y, box_width, box_height)
                painter.drawPixmap(box_x, box_y, cropped)
        else:
            painter.fillRect(box_rect, QColor(bg_config.color))
    else:
        # Cor Sólida
        solid_color = QColor(bg_config.color)
        if not solid_color.isValid():
            solid_color = QColor(15, 15, 22)
        painter.fillRect(box_rect, solid_color)

    # 2. Camada de Escurecimento (Darken)
    if bg_config.darken_percent > 0:
        darken_alpha = int(255 * (min(80, bg_config.darken_percent) / 100.0))
        painter.fillRect(box_rect, QColor(0, 0, 0, darken_alpha))

    painter.restore()

    # Borda sutil da caixa
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QColor(80, 80, 110, 160))
    painter.drawPath(path)

    # 3. Barra de destaque no topo (decorativa)
    accent_color = (
        QColor(255, 152, 0)
        if is_song
        else QColor(61, 90, 254)
    )
    bar_height = max(3, int(h * 0.012))
    painter.setBrush(accent_color)
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(box_x, box_y, box_width, bar_height, 2, 2)

    effective_text_color = QColor(bg_config.get_effective_text_color())
    is_song_title_slide = is_song and (overlay.corpo.startswith("Autor:") or not overlay.corpo.strip())

    # Se for o slide de título da música: título em destaque no centro e autor logo abaixo
    if is_song_title_slide:
        clean_title = overlay.titulo.replace("♫ ", "").strip().upper()
        title_font = QFont("Segoe UI", max(16, int(h * 0.065)), QFont.Bold)
        painter.setFont(title_font)
        painter.setPen(effective_text_color)
        title_rect = QRect(box_x + 30, box_y + int(box_height * 0.28), box_width - 60, int(h * 0.16))
        painter.drawText(title_rect, Qt.AlignCenter | Qt.TextWordWrap, clean_title)

        if overlay.corpo.strip():
            author_font = QFont("Segoe UI", max(12, int(h * 0.038)))
            painter.setFont(author_font)
            painter.setPen(QColor(180, 180, 205, 220))
            author_rect = QRect(box_x + 30, box_y + int(box_height * 0.52), box_width - 60, int(h * 0.10))
            painter.drawText(author_rect, Qt.AlignCenter, overlay.corpo.strip())
        return

    # 4. Cabeçalho / Título Superior
    # Requisito 6: Em músicas, remover rótulos "Estrofe 1", "Refrão". Mostrar apenas o nome da música no topo (menor, discreto).
    if is_song:
        header_text = overlay.titulo.replace("♫ ", "").strip().upper()
        title_font_size = max(10, int(h * 0.030))
        painter.setFont(QFont("Segoe UI", title_font_size, QFont.Bold))
        painter.setPen(QColor(220, 220, 240, 220))
    else:
        header_text = overlay.titulo.upper()
        if overlay.referencia_opcional:
            header_text += f" — {overlay.referencia_opcional}"
        title_font_size = max(11, int(h * 0.040))
        painter.setFont(QFont("Segoe UI", title_font_size, QFont.Bold))
        painter.setPen(accent_color)

    title_y = box_y + int(h * 0.025)
    title_h = title_font_size + 8
    painter.drawText(
        QRect(box_x + 24, title_y, box_width - 48, title_h),
        Qt.AlignLeft | Qt.AlignVCenter,
        header_text,
    )

    # 5. Corpo do Texto com Tamanho Proporcional e Proteção de Estouro

    # Calcula tamanho da fonte proporcional à altura h (referência 1080p)
    target_font_px = max(12, int(h * (font_size / 1080.0)))
    body_font = QFont("Segoe UI")
    body_font.setPixelSize(target_font_px)

    text_top = title_y + title_h + int(h * 0.015)
    text_rect = QRect(
        box_x + 28,
        text_top,
        box_width - 56,
        box_height - (text_top - box_y) - 16,
    )

    # Proteção de estouro: reduz temporariamente até caber sem alterar o valor salvo
    min_allowed_px = max(10, int(h * 0.018))
    metrics = QFontMetrics(body_font)
    while target_font_px > min_allowed_px:
        bounding = metrics.boundingRect(text_rect, Qt.AlignCenter | Qt.TextWordWrap, overlay.corpo)
        if bounding.height() <= text_rect.height() and bounding.width() <= text_rect.width():
            break
        target_font_px -= max(1, int(h * 0.004))
        body_font.setPixelSize(target_font_px)
        metrics = QFontMetrics(body_font)

    painter.setFont(body_font)
    painter.setPen(effective_text_color)
    painter.drawText(
        text_rect,
        Qt.AlignCenter | Qt.TextWordWrap,
        overlay.corpo,
    )


def render_card_preview(
    painter: QPainter,
    w: int,
    h: int,
    title: str,
    body: str,
    accent_color: QColor,
    empty_message: str = "Nenhum próximo item",
) -> None:
    """Renderiza a pré-visualização de um card/próximo conteúdo."""
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.TextAntialiasing)

    painter.fillRect(0, 0, w, h, QColor(10, 10, 14))

    if not title and not body:
        painter.setPen(QColor(80, 80, 100))
        painter.setFont(QFont("Segoe UI", max(10, int(h * 0.05))))
        painter.drawText(0, 0, w, h, Qt.AlignCenter, empty_message)
        return

    fake_overlay = OverlayContent(
        tipo=OverlayType.SONG if accent_color == QColor(255, 152, 0) else OverlayType.BIBLE,
        titulo=title,
        corpo=body,
    )
    render_overlay_box(painter, w, h, fake_overlay)
