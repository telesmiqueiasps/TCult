"""Funções utilitárias de renderização de projeção e overlays (usadas pelo projetor, espelho e previews)."""
from __future__ import annotations

from pathlib import Path
from typing import Optional
import html
import re

from PySide6.QtCore import Qt, QSize, QRect, QRectF
from PySide6.QtGui import (
    QPainter,
    QColor,
    QFont,
    QFontMetrics,
    QPixmap,
    QPainterPath,
    QTextDocument,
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
    """Desenha o overlay em tela cheia (full-bleed, 100% da área), com fundo, safe area e fontes dinâmicas."""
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

    # Retângulo de 100% da janela de projeção (sem card, sem moldura, sem cantos arredondados)
    overlay_rect = QRect(0, 0, w, h)

    # 1. Renderiza o Plano de Fundo (Imagem ou Cor Sólida) cobrindo 100% da janela
    if bg_config.mode == "image" and bg_config.image_path and Path(bg_config.image_path).exists():
        bg_pixmap = QPixmap(bg_config.image_path)
        if not bg_pixmap.isNull():
            if bg_config.image_fit_mode == "fit":
                # Fundo preto para letterbox de imagens caso selecionado "fit"
                painter.fillRect(overlay_rect, QColor(0, 0, 0))
                scaled = bg_pixmap.scaled(
                    QSize(w, h),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
                img_x = (w - scaled.width()) // 2
                img_y = (h - scaled.height()) // 2
                painter.drawPixmap(img_x, img_y, scaled)
            else:
                # Cover / Preencher cobrindo toda a janela sem bordas
                scaled = bg_pixmap.scaled(
                    QSize(w, h),
                    Qt.KeepAspectRatioByExpanding,
                    Qt.SmoothTransformation,
                )
                src_x = (scaled.width() - w) // 2
                src_y = (scaled.height() - h) // 2
                cropped = scaled.copy(src_x, src_y, w, h)
                painter.drawPixmap(0, 0, cropped)
        else:
            solid_color = QColor(bg_config.color)
            painter.fillRect(overlay_rect, solid_color if solid_color.isValid() else QColor(15, 15, 22))
    else:
        # Cor Sólida cobrindo 100%
        solid_color = QColor(bg_config.color)
        if not solid_color.isValid():
            solid_color = QColor(15, 15, 22)
        painter.fillRect(overlay_rect, solid_color)

    # 2. Camada de Escurecimento (Darken)
    if bg_config.darken_percent > 0:
        darken_alpha = int(255 * (min(80, bg_config.darken_percent) / 100.0))
        painter.fillRect(overlay_rect, QColor(0, 0, 0, darken_alpha))

    # 3. Área Segura (Safe Area de ~5% da largura e altura)
    margin_x = max(16, int(w * 0.05))
    margin_y = max(12, int(h * 0.05))
    safe_rect = QRect(margin_x, margin_y, w - 2 * margin_x, h - 2 * margin_y)

    effective_text_color = QColor(bg_config.get_effective_text_color())
    is_song_title_slide = is_song and (overlay.corpo.startswith("Autor:") or not overlay.corpo.strip())

    # CASO A: Slide de Título e Autor de Música (centralizado na tela)
    if is_song_title_slide:
        clean_title = overlay.titulo.replace("♫ ", "").strip().upper()
        title_font = QFont("Segoe UI", max(20, int(h * 0.075)), QFont.Bold)
        painter.setFont(title_font)
        painter.setPen(effective_text_color)

        if overlay.corpo.strip():
            title_rect = QRect(
                safe_rect.left(),
                safe_rect.top() + int(safe_rect.height() * 0.25),
                safe_rect.width(),
                int(safe_rect.height() * 0.30),
            )
            painter.drawText(title_rect, Qt.AlignCenter | Qt.TextWordWrap, clean_title)

            author_font = QFont("Segoe UI", max(14, int(h * 0.040)))
            painter.setFont(author_font)
            painter.setPen(QColor(180, 180, 205, 220))
            author_rect = QRect(
                safe_rect.left(),
                safe_rect.top() + int(safe_rect.height() * 0.55),
                safe_rect.width(),
                int(safe_rect.height() * 0.15),
            )
            painter.drawText(author_rect, Qt.AlignCenter, overlay.corpo.strip())
        else:
            painter.drawText(safe_rect, Qt.AlignCenter | Qt.TextWordWrap, clean_title)
        return

    # CASO B: Versículo Bíblico (texto em destaque no centro + referência e versão fixas e discretas no rodapé)
    if not is_song:
        ref_h = max(20, int(h * 0.055))
        ref_rect = QRect(safe_rect.left(), safe_rect.bottom() - ref_h, safe_rect.width(), ref_h)

        ref_text = overlay.titulo.strip()
        if overlay.referencia_opcional:
            sigla = overlay.referencia_opcional.strip(" ()")
            if f"({sigla})" not in ref_text and not ref_text.endswith(sigla):
                ref_text = f"{ref_text} ({sigla})"

        # Referência discreta no rodapé da área segura
        ref_font = QFont("Segoe UI", max(12, int(h * 0.034)), QFont.Bold)
        painter.setFont(ref_font)
        accent_color = QColor(96, 165, 250)  # Azul claro suave
        painter.setPen(accent_color)
        painter.drawText(ref_rect, Qt.AlignCenter, ref_text)

        # Área do corpo do versículo
        body_bottom = ref_rect.top() - int(h * 0.02)
        text_rect = QRect(
            safe_rect.left(),
            safe_rect.top(),
            safe_rect.width(),
            body_bottom - safe_rect.top(),
        )

    # CASO C: Estrofe de Música (nome da música discreto no topo + letra centralizada ocupando a tela)
    else:
        header_h = max(18, int(h * 0.045))
        header_rect = QRect(safe_rect.left(), safe_rect.top(), safe_rect.width(), header_h)

        header_text = overlay.titulo.replace("♫ ", "").strip().upper()
        header_font = QFont("Segoe UI", max(11, int(h * 0.028)), QFont.Bold)
        painter.setFont(header_font)
        painter.setPen(QColor(220, 220, 240, 200))
        painter.drawText(header_rect, Qt.AlignCenter, header_text)

        # Área do corpo da estrofe
        body_top = header_rect.bottom() + int(h * 0.02)
        text_rect = QRect(
            safe_rect.left(),
            body_top,
            safe_rect.width(),
            safe_rect.bottom() - body_top,
        )

    # 4. Ajuste Dinâmico e Proteção de Estouro de Fonte
    target_font_px = max(14, int(h * (font_size / 1080.0)))
    body_font = QFont("Segoe UI")
    body_font.setPixelSize(target_font_px)
    min_allowed_px = max(10, int(h * 0.018))

    if not is_song:
        # Bíblia: Renderização formatada via QTextDocument (número em negrito e azul de destaque)
        accent_hex = accent_color.name()
        text_hex = effective_text_color.name()

        paragraphs = []
        para_spacing = max(6, int(h * 0.015))
        for raw_line in overlay.corpo.split("\n"):
            line = raw_line.strip()
            if not line:
                continue
            m = re.match(r"^(\d+)\s+(.*)$", line, re.DOTALL)
            if m:
                num_str = m.group(1)
                verse_txt = html.escape(m.group(2))
                p_html = (
                    f'<p style="margin: 0; padding-bottom: {para_spacing}px;">'
                    f'<span style="color: {accent_hex}; font-weight: bold;">{num_str}</span> '
                    f'<span style="color: {text_hex};">{verse_txt}</span>'
                    f'</p>'
                )
            else:
                p_html = f'<p style="margin: 0; padding-bottom: {para_spacing}px; color: {text_hex};">{html.escape(line)}</p>'
            paragraphs.append(p_html)

        html_body = f'<div style="text-align: center; line-height: 1.35;">{"".join(paragraphs)}</div>'

        doc = QTextDocument()
        doc.setDocumentMargin(0)
        doc.setTextWidth(text_rect.width())

        while target_font_px > min_allowed_px:
            body_font.setPixelSize(target_font_px)
            doc.setDefaultFont(body_font)
            doc.setHtml(html_body)
            doc.setTextWidth(text_rect.width())
            if doc.size().height() <= text_rect.height():
                break
            target_font_px -= max(1, int(h * 0.004))

        doc_h = doc.size().height()
        doc_y = text_rect.top() + max(0.0, (text_rect.height() - doc_h) / 2.0)

        painter.save()
        painter.translate(text_rect.left(), doc_y)
        painter.setClipRect(0, 0, text_rect.width(), int(doc_h) + 1)
        doc.drawContents(painter)
        painter.restore()

    else:
        # Músicas: Ajuste dinâmico e desenho de estrofe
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
