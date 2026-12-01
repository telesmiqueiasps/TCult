"""Testes automatizados para:
1. Inicialização do programa com a biblioteca preenchida e grade/painéis/controles/projeção vazios.
2. Cor unificada do número do versículo, referência, sigla da versão e título/autor de música
   (automática por contraste e manual, em fundos escuro e claro, sem azul fixo nem transparência).
"""
from pathlib import Path
import pytest

from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtTest import QTest

from app.db.connection import set_custom_db_path
from app.db.migrations import run_migrations
from app.db.repositories.background_repo import BackgroundRepository
from app.db.repositories.bible_repo import BibleRepository
from app.db.repositories.presentation_repo import PresentationRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.db.repositories.song_repo import SongRepository
from app.models.background import OverlayBackgroundConfig
from app.models.presentation import Slide
from app.models.projection import OverlayContent, OverlayType
from app.services.bible_service import BibleService
from app.services.presentation_service import PresentationService
from app.services.projection_service import ProjectionService
from app.services.song_service import SongService
from app.ui.main_window import MainWindow
from app.ui.projection_window import ProjectionMirrorWindow
from app.ui.render_helper import build_bible_overlay_html, render_overlay_box
from app.ui.widgets.background_dialog import BackgroundDialog


def _create_dummy_slide_image(path: Path, color: QColor) -> str:
    img = QImage(320, 180, QImage.Format_ARGB32)
    img.fill(color)
    img.save(str(path))
    return str(path)


def _color_distance(c1: QColor, c2: QColor) -> float:
    return (
        (c1.red() - c2.red()) ** 2
        + (c1.green() - c2.green()) ** 2
        + (c1.blue() - c2.blue()) ** 2
    ) ** 0.5


def _assert_region_uses_exact_text_color(
    img: QImage,
    rect: QRect,
    bg_hex: str,
    text_hex: str,
    region_name: str,
) -> None:
    """Valida que uma região desenhada contém pixels da cor exata do texto (opaca)
    e nenhum pixel fora do gradiente de antialiasing entre fundo e cor do texto."""
    bg = QColor(bg_hex)
    fg = QColor(text_hex)
    fg.setAlpha(255)

    dr = fg.red() - bg.red()
    dg = fg.green() - bg.green()
    db = fg.blue() - bg.blue()
    norm_sq = dr * dr + dg * dg + db * db
    assert norm_sq > 0

    found_exact_fg = False
    drawn_pixels = 0

    x0 = max(0, rect.left())
    y0 = max(0, rect.top())
    x1 = min(img.width(), rect.right() + 1)
    y1 = min(img.height(), rect.bottom() + 1)

    for y in range(y0, y1):
        for x in range(x0, x1):
            px = QColor(img.pixel(x, y))
            if px == bg:
                continue
            drawn_pixels += 1

            # Verifica se o pixel está próximo do segmento linear bg -> fg (antialiasing puro)
            t = (
                (px.red() - bg.red()) * dr
                + (px.green() - bg.green()) * dg
                + (px.blue() - bg.blue()) * db
            ) / norm_sq
            t_clamped = max(0.0, min(1.0, t))
            proj_r = bg.red() + t_clamped * dr
            proj_g = bg.green() + t_clamped * dg
            proj_b = bg.blue() + t_clamped * db
            perp_dist = (
                (px.red() - proj_r) ** 2
                + (px.green() - proj_g) ** 2
                + (px.blue() - proj_b) ** 2
            ) ** 0.5
            assert perp_dist <= 12.0, (
                f"[{region_name}] Pixel inesperado {px.name()} em ({x},{y}); "
                f"esperado somente antialiasing entre fundo {bg_hex} e texto {text_hex}"
            )

            # Verifica se há pixels chegando na cor opaca completa (sem transparência fixa)
            if _color_distance(px, fg) <= 10.0:
                found_exact_fg = True

    assert drawn_pixels > 0, f"[{region_name}] Nenhum texto foi renderizado na região {rect}"
    assert found_exact_fg, (
        f"[{region_name}] Nenhum pixel atingiu a cor opaca esperada {text_hex} "
        f"(possível transparência indevida ou cor divergente)"
    )


# ==============================================================================
# 1. INICIALIZAÇÃO COM GRADE E PROJEÇÃO VAZIAS
# ==============================================================================


def test_app_starts_with_populated_library_and_empty_grid_panels_and_projection(qapp, tmp_path):
    """Ao abrir o programa com apresentações na biblioteca, nenhuma deve vir selecionada ou carregada."""
    set_custom_db_path(tmp_path / "test_startup_empty.db")
    run_migrations()

    pres_repo = PresentationRepository()
    bible_repo = BibleRepository()
    song_repo = SongRepository()
    settings_repo = SettingsRepository()

    # Popula a biblioteca com 2 apresentações antes de abrir o app
    s1_path = _create_dummy_slide_image(tmp_path / "p1_s1.png", QColor("#112233"))
    s2_path = _create_dummy_slide_image(tmp_path / "p1_s2.png", QColor("#334455"))
    pres1_id = pres_repo.create("Culto da Manhã", str(tmp_path / "manha.pdf"), 2)
    pres_repo.add_slides([
        Slide(id=None, apresentacao_id=pres1_id, ordem=1, imagem_path=s1_path),
        Slide(id=None, apresentacao_id=pres1_id, ordem=2, imagem_path=s2_path),
    ])

    s3_path = _create_dummy_slide_image(tmp_path / "p2_s1.png", QColor("#556677"))
    pres2_id = pres_repo.create("Culto da Noite", str(tmp_path / "noite.pdf"), 1)
    pres_repo.add_slides([
        Slide(id=None, apresentacao_id=pres2_id, ordem=1, imagem_path=s3_path),
    ])

    proj_service = ProjectionService()
    pres_service = PresentationService(pres_repo)
    bible_service = BibleService(bible_repo, proj_service)
    song_service = SongService(song_repo, proj_service)

    window = MainWindow(
        pres_service=pres_service,
        bible_service=bible_service,
        song_service=song_service,
        projection_service=proj_service,
        settings_repo=settings_repo,
    )

    page = window.page_slides

    # 1. Biblioteca lista as apresentações cadastradas, mas NENHUMA selecionada
    assert page.list_pres.count() == 2
    assert page.list_pres.currentRow() == -1
    assert len(page.list_pres.selectedItems()) == 0
    for i in range(page.list_pres.count()):
        item = page.list_pres.item(i)
        assert "▶" not in item.text()
        assert item.font().bold() is False

    # 2. Grade de miniaturas vazia
    assert page.thumbnail_grid.list_widget.count() == 0

    # 3. Painéis 'Em transmissão agora' e 'Próximo' em estado vazio
    assert page.live_preview.canvas_live._base_pixmap is None
    assert page.live_preview.lbl_live_info.text() == "Nenhum slide / Fundo preto"
    assert page.live_preview.canvas_next._next_pixmap is None
    assert page.live_preview.lbl_next_info.text() == "—"

    # 4. Controles zerados ("de 0") e botões de navegação/fechar desabilitados
    assert page.control_bar.lbl_total.text() == "de 0"
    assert page.control_bar.btn_prev.isEnabled() is False
    assert page.control_bar.btn_next.isEnabled() is False
    assert page.control_bar.btn_goto.isEnabled() is False
    assert page.btn_close_pres.isEnabled() is False

    # 5. Projeção sem slide de base
    assert proj_service.current_presentation is None
    assert proj_service.has_base_presentation is False
    assert proj_service.slides == []
    assert proj_service.current_slide_index == -1

    # 6. Trocar de aba e voltar NÃO seleciona nem carrega nenhuma apresentação
    window.tabs.setCurrentWidget(window.page_bible)
    window.tabs.setCurrentWidget(window.page_slides)
    assert page.list_pres.currentRow() == -1
    assert proj_service.current_presentation is None
    assert page.thumbnail_grid.list_widget.count() == 0

    # 7. Buscar e limpar busca NÃO auto-seleciona nem carrega nenhuma apresentação
    page.txt_search.setText("Noite")
    assert page.list_pres.count() == 1
    assert page.list_pres.currentRow() == -1
    assert proj_service.current_presentation is None
    page.txt_search.clear()
    assert page.list_pres.count() == 2
    assert page.list_pres.currentRow() == -1
    assert proj_service.current_presentation is None

    # 8. Ação explícita do usuário (clique na biblioteca) abre a apresentação
    first_item = page.list_pres.item(0)
    page.list_pres.setCurrentItem(first_item)
    page._on_pres_selected(first_item)

    assert proj_service.current_presentation is not None
    assert proj_service.has_base_presentation is True
    assert page.thumbnail_grid.list_widget.count() > 0
    assert page.control_bar.lbl_total.text() != "de 0"
    assert page.btn_close_pres.isEnabled() is True

    # 9. Testar abertura via Enter após fechar
    assert page._on_close_presentation_clicked() is True
    assert proj_service.current_presentation is None
    assert page.thumbnail_grid.list_widget.count() == 0
    assert page.control_bar.lbl_total.text() == "de 0"

    page.list_pres.setCurrentRow(0)
    QTest.keyClick(page.list_pres, Qt.Key_Return)
    assert proj_service.current_presentation is not None
    assert page.thumbnail_grid.list_widget.count() > 0

    window.close()


# ==============================================================================
# 2. COR UNIFICADA NOS OVERLAYS DE BÍBLIA E MÚSICAS
# ==============================================================================


COLOR_SCENARIOS = [
    # (descrição, bg_color, text_color_mode, custom_text_color, expected_text_hex)
    ("fundo_escuro_auto", "#0f0f16", "auto", "#ffffff", "#ffffff"),
    ("fundo_claro_auto", "#f0f0f5", "auto", "#ffffff", "#14141c"),
    ("fundo_escuro_manual", "#0f0f16", "custom", "#ffd700", "#ffd700"),
    ("fundo_claro_manual", "#f0f0f5", "custom", "#8b0000", "#8b0000"),
]


@pytest.mark.parametrize(
    "label,bg_color,text_mode,custom_color,expected_hex",
    COLOR_SCENARIOS,
)
def test_bible_overlay_verse_number_and_reference_match_text_color(
    qapp, label, bg_color, text_mode, custom_color, expected_hex
):
    """Número do versículo, corpo, referência e sigla da versão usam exatamente a mesma cor configurada."""
    bg_config = OverlayBackgroundConfig(
        mode="color",
        color=bg_color,
        darken_percent=0,
        text_color_mode=text_mode,
        text_color=custom_color,
    )
    assert bg_config.get_effective_text_color().lower() == expected_hex.lower()

    # 1. Valida HTML do corpo bíblico: sem azul fixo (#60a5fa), usando exatamente expected_hex
    corpo = "21 Criou, pois, Deus os grandes animais marinhos e todos os seres viventes."
    html_out = build_bible_overlay_html(corpo, expected_hex, para_spacing=10)
    assert "#60a5fa" not in html_out.lower()
    assert f'style="color: {expected_hex}; font-weight: bold;">21<' in html_out
    assert f'style="color: {expected_hex};">Criou' in html_out

    # 2. Renderização em QImage e conferência pixel a pixel no corpo (número+texto) e na referência (com sigla)
    w, h = 1280, 720
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(QColor(0, 0, 0))

    overlay = OverlayContent(
        tipo=OverlayType.BIBLE,
        titulo="Gênesis 1:21 (ARA)",
        corpo=corpo,
        referencia_opcional="ARA",
    )

    painter = QPainter(img)
    render_overlay_box(painter, w, h, overlay, font_size=48, bg_config=bg_config)
    painter.end()

    margin_x = max(16, int(w * 0.05))
    margin_y = max(12, int(h * 0.05))
    safe_rect = QRect(margin_x, margin_y, w - 2 * margin_x, h - 2 * margin_y)
    ref_h = max(20, int(h * 0.055))
    ref_rect = QRect(safe_rect.left(), safe_rect.bottom() - ref_h, safe_rect.width(), ref_h)
    body_rect = QRect(safe_rect.left(), safe_rect.top(), safe_rect.width(), ref_rect.top() - int(h * 0.02) - safe_rect.top())

    _assert_region_uses_exact_text_color(img, body_rect, bg_color, expected_hex, f"bible_body_{label}")
    _assert_region_uses_exact_text_color(img, ref_rect, bg_color, expected_hex, f"bible_ref_{label}")


@pytest.mark.parametrize(
    "label,bg_color,text_mode,custom_color,expected_hex",
    COLOR_SCENARIOS,
)
def test_song_stanza_title_and_lyrics_match_text_color(
    qapp, label, bg_color, text_mode, custom_color, expected_hex
):
    """Título da música no topo do card de estrofe e letra usam exatamente a mesma cor configurada."""
    bg_config = OverlayBackgroundConfig(
        mode="color",
        color=bg_color,
        darken_percent=0,
        text_color_mode=text_mode,
        text_color=custom_color,
    )

    w, h = 1280, 720
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(QColor(0, 0, 0))

    overlay = OverlayContent(
        tipo=OverlayType.SONG,
        titulo="GRAÇA MAIOR",
        corpo="Maravilhosa graça\nQue perdoa o pecador",
    )

    painter = QPainter(img)
    render_overlay_box(painter, w, h, overlay, font_size=48, bg_config=bg_config)
    painter.end()

    margin_x = max(16, int(w * 0.05))
    margin_y = max(12, int(h * 0.05))
    safe_rect = QRect(margin_x, margin_y, w - 2 * margin_x, h - 2 * margin_y)
    header_h = max(18, int(h * 0.045))
    header_rect = QRect(safe_rect.left(), safe_rect.top(), safe_rect.width(), header_h)
    body_top = header_rect.bottom() + int(h * 0.02)
    body_rect = QRect(safe_rect.left(), body_top, safe_rect.width(), safe_rect.bottom() - body_top)

    _assert_region_uses_exact_text_color(img, header_rect, bg_color, expected_hex, f"song_header_{label}")
    _assert_region_uses_exact_text_color(img, body_rect, bg_color, expected_hex, f"song_body_{label}")


@pytest.mark.parametrize(
    "label,bg_color,text_mode,custom_color,expected_hex",
    COLOR_SCENARIOS,
)
def test_song_title_slide_title_and_author_match_text_color(
    qapp, label, bg_color, text_mode, custom_color, expected_hex
):
    """No slide inicial de música, título e autor usam exatamente a mesma cor configurada (sem transparência)."""
    bg_config = OverlayBackgroundConfig(
        mode="color",
        color=bg_color,
        darken_percent=0,
        text_color_mode=text_mode,
        text_color=custom_color,
    )

    w, h = 1280, 720
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(QColor(0, 0, 0))

    overlay = OverlayContent(
        tipo=OverlayType.SONG,
        titulo="AGNUS DEI",
        corpo="Autor: Michael W. Smith",
    )

    painter = QPainter(img)
    render_overlay_box(painter, w, h, overlay, font_size=48, bg_config=bg_config)
    painter.end()

    margin_x = max(16, int(w * 0.05))
    margin_y = max(12, int(h * 0.05))
    safe_rect = QRect(margin_x, margin_y, w - 2 * margin_x, h - 2 * margin_y)
    title_rect = QRect(
        safe_rect.left(),
        safe_rect.top() + int(safe_rect.height() * 0.25),
        safe_rect.width(),
        int(safe_rect.height() * 0.30),
    )
    author_rect = QRect(
        safe_rect.left(),
        safe_rect.top() + int(safe_rect.height() * 0.55),
        safe_rect.width(),
        int(safe_rect.height() * 0.15),
    )

    _assert_region_uses_exact_text_color(img, title_rect, bg_color, expected_hex, f"song_title_{label}")
    _assert_region_uses_exact_text_color(img, author_rect, bg_color, expected_hex, f"song_author_{label}")


def test_bible_and_song_colors_independent_and_refresh_dialog_and_mirror(qapp, tmp_path):
    """Cor da Bíblia e das músicas são independentes e aplicam na hora na pré-visualização e no espelho."""
    set_custom_db_path(tmp_path / "test_independent_colors.db")
    run_migrations()
    settings_repo = SettingsRepository()
    bg_repo = BackgroundRepository()
    proj_service = ProjectionService()

    # Configura Bíblia com fundo claro + texto manual verde escuro
    bible_cfg = OverlayBackgroundConfig(
        mode="color",
        color="#f0f0f5",
        darken_percent=0,
        text_color_mode="custom",
        text_color="#006600",
    )
    settings_repo.set_bible_background(bible_cfg)

    # Configura Música com fundo escuro + texto manual amarelo
    song_cfg = OverlayBackgroundConfig(
        mode="color",
        color="#0f0f16",
        darken_percent=0,
        text_color_mode="custom",
        text_color="#ffff00",
    )
    settings_repo.set_song_background(song_cfg)

    assert settings_repo.get_bible_background().get_effective_text_color() == "#006600"
    assert settings_repo.get_song_background().get_effective_text_color() == "#ffff00"

    # Abre diálogo de fundo da Bíblia e valida que preview usa a cor configurada
    dlg = BackgroundDialog("bible", settings_repo, bg_repo, projection_service=proj_service)
    assert dlg.preview_widget.bg_config.get_effective_text_color() == "#006600"

    # Altera cor no diálogo para modo automático no fundo claro (#14141c) e aplica
    dlg.rb_text_auto.setChecked(True)
    assert dlg.preview_widget.bg_config.get_effective_text_color() == "#14141c"

    # Testa atualização na janela de espelho ao aplicar configuração
    mirror = ProjectionMirrorWindow(proj_service, settings_repo=settings_repo)
    proj_service.show_overlay(
        OverlayContent(
            tipo=OverlayType.BIBLE,
            titulo="Gênesis 1:21 (ARA)",
            corpo="21 Criou, pois, Deus os grandes animais marinhos.",
            referencia_opcional="ARA",
        )
    )

    state_notifications = []
    proj_service.state_changed.connect(lambda st: state_notifications.append(st))
    dlg._on_save_and_apply()

    assert len(state_notifications) >= 1
    assert settings_repo.get_bible_background().get_effective_text_color() == "#14141c"
    # Cor das músicas permanece independente!
    assert settings_repo.get_song_background().get_effective_text_color() == "#ffff00"

    mirror.close()
    dlg.close()
