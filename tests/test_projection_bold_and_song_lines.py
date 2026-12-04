"""Testes para projeção em negrito (Bíblia e Músicas) e respeito exato às quebras de linha em Músicas."""
from __future__ import annotations

from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QFontMetrics, QPainter, QPixmap

from app.models.background import OverlayBackgroundConfig
from app.models.projection import OverlayContent, OverlayType
from app.ui.render_helper import (
    build_bible_overlay_html,
    fit_song_font_no_wrap,
    render_overlay_box,
)


def test_bible_overlay_html_is_bold():
    """O texto bíblico projetado deve ser renderizado em negrito (bold)."""
    html_out = build_bible_overlay_html("16 Porque Deus amou o mundo.", "#ffffff", 12)
    assert "font-weight: bold;" in html_out
    assert "Porque Deus amou o mundo." in html_out


def test_song_font_is_bold_and_never_wraps_long_line(qapp):
    """A fonte da música deve ser negrito e reduzir automaticamente para manter cada linha intacta."""
    lyrics = (
        "Então minh'alma canta a Ti, Senhor, com todo o meu coração e toda a minha força\n"
        "Grandioso és Tu, grandioso és Tu!"
    )
    max_w = 900
    max_h = 500
    font = fit_song_font_no_wrap(
        lyrics,
        max_width=max_w,
        max_height=max_h,
        start_px=96,
        min_px=10,
        step_px=2,
    )

    assert font.bold() is True
    assert font.pixelSize() < 96

    metrics = QFontMetrics(font)
    for line in lyrics.splitlines():
        assert metrics.horizontalAdvance(line) <= max_w

    bounding = metrics.boundingRect(QRect(0, 0, 100000, 100000), Qt.AlignCenter, lyrics)
    assert bounding.width() <= max_w
    assert bounding.height() <= max_h


def test_song_render_overlay_box_with_large_font_renders_without_overflow(qapp):
    """render_overlay_box para música com fonte grande deve ajustar e renderizar com sucesso."""
    overlay = OverlayContent(
        tipo=OverlayType.SONG,
        titulo="Grandioso És Tu",
        corpo=(
            "Senhor meu Deus, quando eu maravilhado fico a pensar nas obras de Tuas mãos\n"
            "No céu azul de estrelas pontilhado, o Teu poder mostrando a criação"
        ),
    )
    bg = OverlayBackgroundConfig(mode="color", color="#000000")
    pix = QPixmap(1280, 720)
    painter = QPainter(pix)
    render_overlay_box(painter, 1280, 720, overlay, font_size=120, bg_config=bg)
    painter.end()

    assert not pix.isNull()
