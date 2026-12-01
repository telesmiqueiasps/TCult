"""Testes automatizados para Overlay Full-Bleed em Múltiplas Resoluções e Diagnóstico de Projeção."""
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest

from PySide6.QtCore import Qt, QRect, QSize
from PySide6.QtGui import QPainter, QImage, QColor, QPixmap
from PySide6.QtWidgets import QApplication

from app.db.migrations import run_migrations
from app.db.repositories.settings_repo import SettingsRepository
from app.models.background import OverlayBackgroundConfig
from app.models.projection import ProjectionState, OverlayContent, OverlayType
from app.services.projection_service import ProjectionService
from app.ui.projection_window import ProjectionWindow, ProjectionMirrorWindow
from app.ui.render_helper import render_projection_frame, render_overlay_box


RESOLUTIONS = [
    (1024, 768),   # 4:3 (Projetor clássico XGA)
    (1280, 720),   # 16:9 (HD 720p)
    (1920, 1080),  # 16:9 (Full HD 1080p)
    (3840, 2160),  # 16:9 (4K UHD)
]


@pytest.fixture
def clean_settings():
    run_migrations()
    return SettingsRepository()


@pytest.mark.parametrize("w,h", RESOLUTIONS)
def test_overlay_full_bleed_covers_entire_window_solid_color(w, h):
    """Testa que o overlay cobre 100% da janela em cantos e bordas (sem card, sem letterbox preto)."""
    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 0))

    painter = QPainter(img)
    overlay = OverlayContent(
        tipo=OverlayType.BIBLE,
        titulo="João 3:16",
        corpo="Porque Deus amou o mundo de tal maneira...",
        referencia_opcional="ARA",
    )
    # Fundo azul sólido customizado
    bg_config = OverlayBackgroundConfig(
        mode="solid",
        color="#1e3a8a",  # Azul marinho
        darken_percent=0,
    )

    render_overlay_box(painter, w, h, overlay, bg_config=bg_config)
    painter.end()

    # No modelo antigo de card (88% x 78%), os cantos (0,0), (w-1, 0), etc. ficavam fora do card.
    # No modelo full-bleed, todo o retângulo de 0 a w e 0 a h é preenchido com a cor de fundo!
    target_color = QColor("#1e3a8a").rgb()

    # Testa os 4 cantos e bordas extremas
    assert img.pixel(0, 0) == target_color, f"Canto superior esquerdo não coberto em {w}x{h}"
    assert img.pixel(w - 1, 0) == target_color, f"Canto superior direito não coberto em {w}x{h}"
    assert img.pixel(0, h - 1) == target_color, f"Canto inferior esquerdo não coberto em {w}x{h}"
    assert img.pixel(w - 1, h - 1) == target_color, f"Canto inferior direito não coberto em {w}x{h}"


@pytest.mark.parametrize("w,h", RESOLUTIONS)
def test_overlay_full_bleed_covers_entire_window_image_background(w, h, tmp_path):
    """Testa que imagem de fundo no modo cover preenche 100% da janela."""
    # Cria imagem de fundo temporária vermelha
    bg_img_path = tmp_path / "bg_test.png"
    temp_bg = QImage(640, 480, QImage.Format_ARGB32)
    temp_bg.fill(QColor(180, 20, 20))
    temp_bg.save(str(bg_img_path))

    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 0))

    painter = QPainter(img)
    overlay = OverlayContent(
        tipo=OverlayType.SONG,
        titulo="♫ Porque Ele Vive",
        corpo="Deus enviou seu Filho amado\nPara morrer em meu lugar",
    )
    bg_config = OverlayBackgroundConfig(
        mode="image",
        image_path=str(bg_img_path),
        image_fit_mode="cover",
        darken_percent=0,
    )

    render_overlay_box(painter, w, h, overlay, bg_config=bg_config)
    painter.end()

    # Valida que os cantos foram pintados com a imagem de fundo (vermelha)
    red_pixel = QColor(180, 20, 20).rgb()
    assert img.pixel(0, 0) == red_pixel, f"Canto (0,0) não preenchido com imagem cover em {w}x{h}"
    assert img.pixel(w - 1, h - 1) == red_pixel, f"Canto inferior não preenchido em {w}x{h}"


def test_overlay_content_types_render_safely():
    """Valida renderização de todos os tipos: Versículo, Título de Música e Estrofe de Música."""
    w, h = 1920, 1080

    for overlay in [
        OverlayContent(tipo=OverlayType.BIBLE, titulo="Salmos 23:1", corpo="O Senhor é meu pastor", referencia_opcional="NVI"),
        OverlayContent(tipo=OverlayType.SONG, titulo="♫ Agnus Dei", corpo="Autor: Michael W. Smith\nTom: C"),
        OverlayContent(tipo=OverlayType.SONG, titulo="♫ Agnus Dei", corpo="Aleluia, aleluia\nAo Santo Deus"),
    ]:
        img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        painter = QPainter(img)
        state = ProjectionState(
            is_live=True,
            overlay=overlay,
        )
        render_projection_frame(painter, w, h, state, is_preview=False)
        painter.end()
        # Não levanta exceções e desenha quadro preenchido
        assert not img.isNull()


def test_mirror_window_uses_same_frame_and_aspect_ratio(clean_settings):
    """Testa que ProjectionMirrorWindow usa render_projection_frame e calcula proporção correta."""
    proj_service = ProjectionService()
    mirror = ProjectionMirrorWindow(proj_service, settings_repo=clean_settings)

    # 1. Por padrão sem monitor secundário, assume 16:9
    aspect_w, aspect_h = mirror._get_target_aspect_ratio()
    assert (aspect_w, aspect_h) == (16, 9)
    assert mirror.width() == 960
    assert mirror.height() == 540

    # 2. Simula monitor 4:3 (ex: 1024x768)
    mock_screen = MagicMock()
    mock_screen.name.return_value = "Projector 4:3"
    mock_screen.geometry.return_value = QRect(0, 0, 1024, 768)

    with patch("PySide6.QtGui.QGuiApplication.screens", return_value=[MagicMock(), mock_screen]):
        clean_settings.set("projector_screen_name", "Projector 4:3")
        mirror_4_3 = ProjectionMirrorWindow(proj_service, settings_repo=clean_settings)
        w43, h43 = mirror_4_3._get_target_aspect_ratio()
        assert (w43, h43) == (4, 3)
        assert "4:3" in mirror_4_3.windowTitle()
        assert mirror_4_3.height() == int(960 * (3 / 4))


def test_projection_diagnostics_logging(clean_settings, caplog):
    """Valida emissão de log de diagnóstico em nível INFO com os dados solicitados."""
    import logging
    proj_service = ProjectionService()
    win = ProjectionWindow(proj_service, settings_repo=clean_settings)

    with caplog.at_level(logging.INFO, logger="tcult.projection_window"):
        win.log_projection_diagnostics("teste_unitario")

    assert any(
        "[DIAGNÓSTICO PROJEÇÃO - TESTE_UNITARIO]" in record.message
        and "geometry:" in record.message
        and "devicePixelRatio:" in record.message
        and "Janela projeção:" in record.message
        and "Retângulo do overlay:" in record.message
        for record in caplog.records
    )
