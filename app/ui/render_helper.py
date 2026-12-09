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
    QImage,
    QImageReader,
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


def compute_media_rects(
    src_w: int,
    src_h: int,
    dst_w: int,
    dst_h: int,
    fit_mode: str = "fit",
) -> tuple[QRect, QRect]:
    """Calcula (source_rect, target_rect) para renderizar imagem ou vídeo em tela cheia.

    - fit_mode == 'fit' (Ajustar): exibe mídia inteira centralizada mantendo proporção (faixas pretas se necessário).
    - fit_mode == 'fill' (Preencher): cobre 100% da tela cortando bordas excedentes de forma centralizada.
    """
    if src_w <= 0 or src_h <= 0 or dst_w <= 0 or dst_h <= 0:
        return QRect(), QRect()

    src_ratio = src_w / src_h
    dst_ratio = dst_w / dst_h

    if fit_mode == "fill":
        target_rect = QRect(0, 0, dst_w, dst_h)
        if src_ratio > dst_ratio:
            crop_w = max(1, min(src_w, int(round(src_h * dst_ratio))))
            crop_x = (src_w - crop_w) // 2
            source_rect = QRect(crop_x, 0, crop_w, src_h)
        else:
            crop_h = max(1, min(src_h, int(round(src_w / dst_ratio))))
            crop_y = (src_h - crop_h) // 2
            source_rect = QRect(0, crop_y, src_w, crop_h)
        return source_rect, target_rect

    # Padrão: 'fit' (Ajustar / Contain)
    source_rect = QRect(0, 0, src_w, src_h)
    if src_ratio > dst_ratio:
        draw_w = dst_w
        draw_h = max(1, min(dst_h, int(round(dst_w / src_ratio))))
        draw_x = 0
        draw_y = (dst_h - draw_h) // 2
    else:
        draw_h = dst_h
        draw_w = max(1, min(dst_w, int(round(dst_h * src_ratio))))
        draw_x = (dst_w - draw_w) // 2
        draw_y = 0
    return source_rect, QRect(draw_x, draw_y, draw_w, draw_h)


def load_scaled_qimage(image_path: str | Path, max_w: int, max_h: int) -> QImage:
    """Lê uma imagem com QImageReader respeitando EXIF e já escalada ao tamanho alvo para economizar memória."""
    reader = QImageReader(str(image_path))
    reader.setAutoTransform(True)
    orig_size = reader.size()
    if orig_size.isValid() and orig_size.width() > 0 and orig_size.height() > 0 and max_w > 0 and max_h > 0:
        if orig_size.width() > max_w or orig_size.height() > max_h:
            scaled = orig_size.scaled(max_w, max_h, Qt.KeepAspectRatio)
            reader.setScaledSize(scaled)
    return reader.read()


def render_media_overlay(
    painter: QPainter,
    w: int,
    h: int,
    overlay: OverlayContent,
    video_frame: Optional[object] = None,
) -> None:
    """Renderiza overlay de imagem ou vídeo em tela cheia (100% da janela, fundo preto nas faixas)."""
    painter.fillRect(0, 0, w, h, QColor(0, 0, 0))

    media_img: Optional[QImage] = None
    media_pix: Optional[QPixmap] = None

    if overlay.tipo == OverlayType.VIDEO:
        frame = video_frame if video_frame is not None else overlay.media_pixmap
        if isinstance(frame, QImage) and not frame.isNull():
            media_img = frame
        elif isinstance(frame, QPixmap) and not frame.isNull():
            media_pix = frame
    else:
        # OverlayType.IMAGE
        if isinstance(overlay.media_pixmap, QPixmap) and not overlay.media_pixmap.isNull():
            media_pix = overlay.media_pixmap
        elif isinstance(overlay.media_pixmap, QImage) and not overlay.media_pixmap.isNull():
            media_img = overlay.media_pixmap
        elif overlay.media_path and Path(overlay.media_path).is_file():
            img = load_scaled_qimage(overlay.media_path, w, h)
            if not img.isNull():
                media_img = img

    fit_mode = overlay.fit_mode or "fit"
    if media_pix is not None:
        src_rect, dst_rect = compute_media_rects(media_pix.width(), media_pix.height(), w, h, fit_mode)
        if not src_rect.isEmpty() and not dst_rect.isEmpty():
            painter.drawPixmap(dst_rect, media_pix, src_rect)
    elif media_img is not None:
        src_rect, dst_rect = compute_media_rects(media_img.width(), media_img.height(), w, h, fit_mode)
        if not src_rect.isEmpty() and not dst_rect.isEmpty():
            painter.drawImage(dst_rect, media_img, src_rect)


def render_projection_frame(
    painter: QPainter,
    w: int,
    h: int,
    state: ProjectionState,
    base_pixmap: Optional[QPixmap] = None,
    is_preview: bool = False,
    font_size: Optional[int] = None,
    bg_config: Optional[OverlayBackgroundConfig] = None,
    video_frame: Optional[object] = None,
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
            video_frame=video_frame,
        )


def build_bible_overlay_html(corpo: str, text_hex: str, para_spacing: int) -> str:
    """Monta o HTML do corpo bíblico usando a cor de texto configurada (número em negrito, sem cor fixa)."""
    paragraphs = []
    for raw_line in corpo.split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        m = re.match(r"^(\d+)\s+(.*)$", line, re.DOTALL)
        if m:
            num_str = m.group(1)
            verse_txt = html.escape(m.group(2))
            p_html = (
                f'<p style="margin: 0; padding-bottom: {para_spacing}px;">'
                f'<span style="color: {text_hex}; font-weight: bold;">{num_str}</span> '
                f'<span style="color: {text_hex};">{verse_txt}</span>'
                f'</p>'
            )
        else:
            p_html = f'<p style="margin: 0; padding-bottom: {para_spacing}px; color: {text_hex};">{html.escape(line)}</p>'
        paragraphs.append(p_html)

    return f'<div style="text-align: center; line-height: 1.35; font-weight: bold;">{"".join(paragraphs)}</div>'


def fit_song_font_no_wrap(
    text: str,
    max_width: int,
    max_height: int,
    start_px: int,
    min_px: int,
    step_px: int = 1,
) -> QFont:
    """Ajusta a fonte em negrito da música para respeitar exatamente as quebras de linha salvas (sem word-wrap)."""
    font = QFont("Segoe UI")
    font.setBold(True)
    px = max(min_px, start_px)
    font.setPixelSize(px)

    lines = text.splitlines() or [text]
    step = max(1, step_px)
    unconstrained = QRect(0, 0, 100000, 100000)

    while px > min_px:
        metrics = QFontMetrics(font)
        max_line_w = max((metrics.horizontalAdvance(line) for line in lines), default=0)
        bounding = metrics.boundingRect(unconstrained, Qt.AlignCenter, text)
        needed_w = max(max_line_w, bounding.width())
        needed_h = bounding.height()
        if needed_w <= max_width and needed_h <= max_height:
            break
        px = max(min_px, px - step)
        font.setPixelSize(px)

    return font


def render_notice_overlay(
    painter: QPainter,
    w: int,
    h: int,
    overlay: OverlayContent,
) -> None:
    """Renderiza um aviso com imagem/cor de fundo, fonte, cor e posição exata configuráveis."""
    cfg = overlay.notice_config or {}
    overlay_rect = QRect(0, 0, w, h)

    # 1. Fundo (imagem ou cor sólida)
    bg_mode = cfg.get("bg_mode", "color")
    bg_color = QColor(cfg.get("bg_color", "#101420"))
    if not bg_color.isValid():
        bg_color = QColor("#101420")
    bg_image_path = str(cfg.get("bg_image_path") or "")
    bg_fit_mode = cfg.get("bg_fit_mode", "cover")

    drew_image = False
    if bg_mode == "image" and bg_image_path and Path(bg_image_path).is_file():
        bg_pixmap = QPixmap(bg_image_path)
        if not bg_pixmap.isNull():
            drew_image = True
            if bg_fit_mode == "fit":
                painter.fillRect(overlay_rect, bg_color)
                scaled = bg_pixmap.scaled(QSize(w, h), Qt.KeepAspectRatio, Qt.SmoothTransformation)
                painter.drawPixmap((w - scaled.width()) // 2, (h - scaled.height()) // 2, scaled)
            else:
                scaled = bg_pixmap.scaled(QSize(w, h), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                src_x = (scaled.width() - w) // 2
                src_y = (scaled.height() - h) // 2
                painter.drawPixmap(0, 0, scaled.copy(src_x, src_y, w, h))

    if not drew_image:
        painter.fillRect(overlay_rect, bg_color)

    # 2. Escurecimento opcional sobre o fundo
    darken_percent = int(cfg.get("darken_percent", 0) or 0)
    if darken_percent > 0:
        darken_alpha = int(255 * (min(80, darken_percent) / 100.0))
        painter.fillRect(overlay_rect, QColor(0, 0, 0, darken_alpha))

    # 3. Retângulo exato do texto em coordenadas normalizadas (0.0..1.0)
    box_x = max(0.0, min(0.95, float(cfg.get("box_x", 0.08))))
    box_y = max(0.0, min(0.95, float(cfg.get("box_y", 0.25))))
    box_w = max(0.05, min(1.0 - box_x, float(cfg.get("box_w", 0.84))))
    box_h = max(0.05, min(1.0 - box_y, float(cfg.get("box_h", 0.50))))

    text_rect = QRect(
        int(round(w * box_x)),
        int(round(h * box_y)),
        max(16, int(round(w * box_w))),
        max(16, int(round(h * box_h))),
    )

    body_text = overlay.corpo or ""
    if not body_text.strip():
        return

    # 4. Fonte, cor e alinhamento
    font_family = str(cfg.get("font_family") or "Segoe UI")
    font_size_pt = max(12, min(180, int(cfg.get("font_size", 56) or 56)))
    is_bold = bool(cfg.get("bold", True))
    is_italic = bool(cfg.get("italic", False))
    text_color = QColor(cfg.get("text_color", "#ffffff"))
    if not text_color.isValid():
        text_color = QColor("#ffffff")
    text_color.setAlpha(255)

    align_str = str(cfg.get("text_align", "center")).lower()
    if align_str == "left":
        h_align = Qt.AlignLeft
    elif align_str == "right":
        h_align = Qt.AlignRight
    else:
        h_align = Qt.AlignHCenter
    flags = h_align | Qt.AlignVCenter | Qt.TextWordWrap

    target_px = max(10, int(round(h * (font_size_pt / 1080.0))))
    min_px = max(8, int(round(h * 0.012)))
    step_px = max(1, int(round(h * 0.003)))

    font = QFont(font_family)
    font.setBold(is_bold)
    font.setItalic(is_italic)
    font.setPixelSize(target_px)

    while target_px > min_px:
        metrics = QFontMetrics(font)
        bounding = metrics.boundingRect(text_rect, flags, body_text)
        if bounding.height() <= text_rect.height() and bounding.width() <= text_rect.width():
            break
        target_px = max(min_px, target_px - step_px)
        font.setPixelSize(target_px)

    painter.setFont(font)
    painter.setPen(text_color)
    painter.drawText(text_rect, flags, body_text)


def render_overlay_box(
    painter: QPainter,
    w: int,
    h: int,
    overlay: OverlayContent,
    font_size: Optional[int] = None,
    bg_config: Optional[OverlayBackgroundConfig] = None,
    video_frame: Optional[object] = None,
) -> None:
    """Desenha o overlay em tela cheia (full-bleed, 100% da área), com fundo, safe area e fontes dinâmicas."""
    if overlay.tipo in (OverlayType.IMAGE, OverlayType.VIDEO):
        render_media_overlay(painter, w, h, overlay, video_frame=video_frame)
        return
    if overlay.tipo == OverlayType.NOTICE:
        render_notice_overlay(painter, w, h, overlay)
        return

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
    if not effective_text_color.isValid():
        effective_text_color = QColor("#ffffff")
    effective_text_color.setAlpha(255)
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

            author_font = QFont("Segoe UI", max(14, int(h * 0.040)), QFont.Bold)
            painter.setFont(author_font)
            painter.setPen(effective_text_color)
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

    # CASO B: Versículo Bíblico (texto em destaque no centro + referência e versão no rodapé)
    if not is_song:
        body_top = safe_rect.top()

        # Rótulo discreto opcional no topo (ex.: "DIRIGENTE" / "CONGREGAÇÃO" na leitura alternada)
        if overlay.subtitulo_topo and overlay.subtitulo_topo.strip():
            top_h = max(16, int(h * 0.042))
            top_rect = QRect(safe_rect.left(), safe_rect.top(), safe_rect.width(), top_h)
            top_font = QFont("Segoe UI", max(10, int(h * 0.024)), QFont.Bold)
            top_font.setLetterSpacing(QFont.AbsoluteSpacing, max(1.0, h * 0.002))
            painter.setFont(top_font)
            painter.setPen(effective_text_color)
            painter.drawText(top_rect, Qt.AlignCenter, overlay.subtitulo_topo.strip().upper())
            body_top = top_rect.bottom() + int(h * 0.015)

        ref_h = max(20, int(h * 0.055))
        ref_rect = QRect(safe_rect.left(), safe_rect.bottom() - ref_h, safe_rect.width(), ref_h)

        ref_text = overlay.titulo.strip()
        if overlay.referencia_opcional:
            sigla = overlay.referencia_opcional.strip(" ()")
            if f"({sigla})" not in ref_text and not ref_text.endswith(sigla):
                ref_text = f"{ref_text} ({sigla})"

        # Referência e sigla da versão no rodapé com a mesma cor configurada do texto (sem transparência)
        ref_font = QFont("Segoe UI", max(12, int(h * 0.034)), QFont.Bold)
        painter.setFont(ref_font)
        painter.setPen(effective_text_color)
        painter.drawText(ref_rect, Qt.AlignCenter, ref_text)

        # Área do corpo do versículo
        body_bottom = ref_rect.top() - int(h * 0.02)
        text_rect = QRect(
            safe_rect.left(),
            body_top,
            safe_rect.width(),
            body_bottom - body_top,
        )

    # CASO C: Estrofe de Música (nome da música no topo + letra centralizada ocupando a tela)
    else:
        header_h = max(18, int(h * 0.045))
        header_rect = QRect(safe_rect.left(), safe_rect.top(), safe_rect.width(), header_h)

        header_text = overlay.titulo.replace("♫ ", "").strip().upper()
        header_font = QFont("Segoe UI", max(11, int(h * 0.028)), QFont.Bold)
        painter.setFont(header_font)
        painter.setPen(effective_text_color)
        painter.drawText(header_rect, Qt.AlignCenter, header_text)

        # Área do corpo da estrofe
        body_top = header_rect.bottom() + int(h * 0.02)
        text_rect = QRect(
            safe_rect.left(),
            body_top,
            safe_rect.width(),
            safe_rect.bottom() - body_top,
        )

    # 4. Ajuste Dinâmico e Proteção de Estouro de Fonte (sempre em Negrito / Bold)
    target_font_px = max(14, int(h * (font_size / 1080.0)))
    body_font = QFont("Segoe UI")
    body_font.setBold(True)
    body_font.setPixelSize(target_font_px)
    min_allowed_px = max(10, int(h * 0.018))

    if not is_song:
        # Bíblia: Renderização formatada via QTextDocument (número em negrito com a mesma cor do texto)
        text_hex = effective_text_color.name()
        para_spacing = max(6, int(h * 0.015))
        html_body = build_bible_overlay_html(overlay.corpo, text_hex, para_spacing)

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
        # Músicas: Negrito + respeito estrito às quebras de linha da música (sem word-wrap)
        song_min_px = max(8, int(h * 0.012))
        song_step_px = max(1, int(h * 0.003))
        body_font = fit_song_font_no_wrap(
            overlay.corpo,
            max_width=text_rect.width(),
            max_height=text_rect.height(),
            start_px=target_font_px,
            min_px=song_min_px,
            step_px=song_step_px,
        )

        painter.setFont(body_font)
        painter.setPen(effective_text_color)
        painter.drawText(
            text_rect,
            Qt.AlignCenter,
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
