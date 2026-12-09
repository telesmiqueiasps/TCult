"""Testes automatizados para a aba Avisos (texto, fundo, fonte/cor, posição exata e projeção)."""
from __future__ import annotations

from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

from app.db.connection import set_custom_db_path
from app.db.migrations import run_migrations
from app.db.repositories.settings_repo import SettingsRepository
from app.models.projection import OverlayType
from app.services.projection_service import ProjectionService
from app.ui.pages.notices_page import NoticesPage
from app.ui.render_helper import render_overlay_box


def test_notices_page_customization_positioning_and_projection(qapp, tmp_path):
    """Testa edição de texto, fonte, cor, imagem de fundo, posição exata e projeção ao vivo."""
    set_custom_db_path(tmp_path / "notices.db")
    run_migrations()

    settings_repo = SettingsRepository()
    proj_service = ProjectionService()
    page = NoticesPage(proj_service, settings_repo=settings_repo)

    # Cria uma imagem de fundo real de teste
    bg_path = tmp_path / "bg_aviso.png"
    img = QImage(320, 180, QImage.Format_RGB32)
    img.fill(QColor("#1e3a8a"))
    assert img.save(str(bg_path))

    # Configura texto, fonte, cor, imagem de fundo e posição exata
    page.txt_notice.setPlainText("Culto de Oração\nQuarta-feira às 19h30")
    page._step_font_size(+8)  # 56 + 8 = 64
    page._config["text_color"] = "#fde047"
    page._set_alignment("left")
    page.set_background_image(str(bg_path))

    # Ajusta posição exata via canvas
    page._on_canvas_box_changed(0.15, 0.30, 0.65, 0.40)
    assert page.spin_x.value() == 15
    assert page.spin_y.value() == 30
    assert page.spin_w.value() == 65
    assert page.spin_h.value() == 40

    # Projeta o aviso
    page.project_current_notice()
    assert proj_service.overlay is not None
    assert proj_service.overlay.tipo == OverlayType.NOTICE
    assert "Culto de Oração" in proj_service.overlay.corpo
    cfg = proj_service.overlay.notice_config
    assert cfg is not None
    assert cfg["font_size"] == 64
    assert cfg["text_color"] == "#fde047"
    assert cfg["text_align"] == "left"
    assert cfg["bg_mode"] == "image"
    assert cfg["bg_image_path"] == str(bg_path)
    assert cfg["box_x"] == 0.15
    assert cfg["box_y"] == 0.30

    # Renderiza em QPixmap via render_overlay_box (mesmo caminho do telão/espelho)
    pix = QPixmap(1280, 720)
    painter = QPainter(pix)
    render_overlay_box(painter, 1280, 720, proj_service.overlay)
    painter.end()
    assert not pix.isNull()

    # Alterar texto enquanto já está ao vivo atualiza o overlay em tempo real
    page.txt_notice.setPlainText("Reunião de Jovens Sábado 19h")
    assert proj_service.overlay.corpo == "Reunião de Jovens Sábado 19h"

    # Persistência: ao recriar a aba, recupera configurações salvas
    page2 = NoticesPage(proj_service, settings_repo=settings_repo)
    assert page2._config["font_size"] == 64
    assert page2._config["text_color"] == "#fde047"
    assert page2.spin_x.value() == 15
    assert page2.spin_y.value() == 30
    page.close()
    page2.close()
