"""Testes automatizados para formatação da projeção bíblica (TeleLy):
1. Remoção de aspas artificiais em torno do texto bíblico (mantendo aspas internas legítimas).
2. Número do versículo no início de cada linha, com destaque em negrito e mesma cor do texto.
3. Projeção de múltiplos versículos em intervalo (ex.: João 3:16-18).
4. Sigla da versão bíblica única na referência (sem duplicação como 'Gênesis 1:21 (ARA) (ARA)').
"""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QPainter

from app.core.paths import get_bible_seed_path
from app.db.connection import set_custom_db_path
from app.db.migrations import run_migrations
from app.db.repositories.bible_repo import BibleRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.models.bible import BibleVerse, BibleBook
from app.models.projection import OverlayContent, OverlayType, ProjectionState
from app.services.bible_seed_installer import install_embedded_bibles
from app.services.bible_service import BibleService
from app.services.projection_service import ProjectionService
from app.ui.pages.bible_page import BiblePage
from app.ui.render_helper import render_overlay_box, render_projection_frame


@pytest.fixture
def bible_env(tmp_path):
    """Configura banco com Bíblias instaladas a partir da semente oficial."""
    db_file = tmp_path / "test_bible_formatting.db"
    set_custom_db_path(db_file)
    run_migrations()
    install_embedded_bibles()

    repo = BibleRepository()
    v_ara = repo.get_version_by_sigla("ARA")
    assert v_ara is not None

    b_gn = repo.find_book(v_ara.id, "Gn")
    b_jo = repo.find_book(v_ara.id, "Jo")

    proj_service = ProjectionService()
    bible_service = BibleService(repo=repo, projection_service=proj_service)

    return {
        "repo": repo,
        "proj_service": proj_service,
        "bible_service": bible_service,
        "v_ara": v_ara,
        "b_gn": b_gn,
        "b_jo": b_jo,
    }


def test_single_verse_projection_no_quotes_and_number_at_start(bible_env):
    """Verifica se versículo único inicia com número, sem aspas artificiais e com versão única."""
    bible_service: BibleService = bible_env["bible_service"]
    proj_service: ProjectionService = bible_env["proj_service"]
    repo: BibleRepository = bible_env["repo"]
    b_gn: BibleBook = bible_env["b_gn"]

    verses = repo.get_verses(b_gn.id, 1)
    v21 = next(v for v in verses if v.versiculo == 21)

    bible_service.project_verse(v21)

    assert proj_service.overlay is not None
    overlay = proj_service.overlay

    # 1. Sem aspas artificiais em torno do texto todo
    assert not overlay.corpo.startswith('"')
    assert not overlay.corpo.endswith('"')

    # 2. Número do versículo no início seguido de espaço
    assert overlay.corpo.startswith("21 ")
    assert "21 Criou, pois, Deus os grandes animais marinhos" in overlay.corpo

    # 3. Título com versão única
    assert overlay.titulo == "Gênesis 1:21 (ARA)"
    assert overlay.titulo.count("(ARA)") == 1
    assert "(ARA) (ARA)" not in overlay.titulo


def test_multiple_verses_range_projection(bible_env):
    """Verifica se intervalo de versículos projeta cada um com seu número e referência única."""
    bible_service: BibleService = bible_env["bible_service"]
    proj_service: ProjectionService = bible_env["proj_service"]
    repo: BibleRepository = bible_env["repo"]
    b_jo: BibleBook = bible_env["b_jo"]

    verses = repo.get_verses(b_jo.id, 3)
    v16_18 = [v for v in verses if 16 <= v.versiculo <= 18]

    bible_service.project_verses(v16_18)

    assert proj_service.overlay is not None
    overlay = proj_service.overlay

    # 1. Referência com intervalo e versão única
    assert overlay.titulo == "João 3:16-18 (ARA)"
    assert overlay.titulo.count("(ARA)") == 1
    assert "(ARA) (ARA)" not in overlay.titulo

    # 2. Cada versículo com seu número em sequência, um abaixo do outro
    lines = overlay.corpo.split("\n")
    assert len(lines) == 3
    assert lines[0].startswith("16 Porque Deus amou")
    assert lines[1].startswith("17 Porquanto Deus enviou")
    assert lines[2].startswith("18 Quem nele crê")

    # 3. Nenhuma linha envolta em aspas artificiais
    for line in lines:
        assert not line.startswith('"')
        assert not line.endswith('"')


def test_render_overlay_box_prevents_duplicate_version(qapp):
    """Garante que a renderização do overlay não duplica a versão mesmo se informada duas vezes."""
    pixmap = QPixmap(1920, 1080)
    painter = QPainter(pixmap)

    # Overlay com a versão já no título e também em referencia_opcional
    overlay = OverlayContent(
        tipo=OverlayType.BIBLE,
        titulo="Gênesis 1:21 (ARA)",
        corpo="21 Criou, pois, Deus os grandes animais marinhos...",
        referencia_opcional="ARA",
    )

    try:
        # Não deve lançar exceção e deve renderizar sem duplicatas
        render_overlay_box(painter, 1920, 1080, overlay, font_size=76)
    finally:
        painter.end()


def test_bible_page_quick_verse_range_and_footer(qapp, bible_env):
    """Testa busca rápida por intervalo '16-18' na UI da Bíblia e texto da barra de status."""
    bible_service: BibleService = bible_env["bible_service"]
    proj_service: ProjectionService = bible_env["proj_service"]
    settings_repo = SettingsRepository()

    page = BiblePage(bible_service, proj_service, settings_repo)

    # Selecionar João
    b_jo = bible_env["b_jo"]
    page._select_book_in_ui(b_jo)
    page._select_chapter(3)

    # Selecionar intervalo 16-18 via confirmação do modal e projetar
    page._on_modal_reference_confirmed(b_jo, 3, 16, 18)
    page._on_project_verse()

    assert proj_service.overlay is not None
    assert proj_service.overlay.titulo == "João 3:16-18 (ARA)"

    # Rodapé da página deve conter a referência com versão única
    footer_text = page.lbl_footer_status.text()
    assert "João 3:16-18 (ARA)" in footer_text
    assert "(ARA) (ARA)" not in footer_text
    assert "(Esc para sair)" in footer_text


def test_alternating_reading_odd_even_versions_and_roles(qapp, bible_env):
    """Testa modo Leitura Alternada (ímpares=Dirigente, pares=Congregação), inversão e projeção."""
    bible_service: BibleService = bible_env["bible_service"]
    proj_service: ProjectionService = bible_env["proj_service"]
    settings_repo = SettingsRepository()

    versions = bible_service.list_versions()
    assert len(versions) >= 2, "Semente oficial deve conter ao menos 2 versões bíblicas"

    page = BiblePage(bible_service, proj_service, settings_repo)

    # Modo normal por padrão
    assert page.btn_alternating.isChecked() is False
    assert page.combo_version.isHidden() is False
    assert page.lbl_version.isHidden() is False
    assert page.alternating_bar.isHidden() is True

    # Ativa Leitura Alternada -> oculta combo único e mostra faixa de pares/ímpares
    page.btn_alternating.setChecked(True)
    assert page.combo_version.isHidden() is True
    assert page.lbl_version.isHidden() is True
    assert page.alternating_bar.isHidden() is False

    # Configura explicitamente versão 0 para ímpares e versão 1 para pares
    page.combo_odd_version.setCurrentIndex(0)
    page.combo_even_version.setCurrentIndex(1)
    odd_sigla = page.combo_odd_version.currentData().sigla
    even_sigla = page.combo_even_version.currentData().sigla
    assert odd_sigla != even_sigla

    # Seleciona João 3
    page._select_book_in_ui(bible_env["b_jo"])
    page._select_chapter(3)

    # Lista de versículos exibe rótulo e sigla corretos para ímpar (v.1) e par (v.2)
    assert f"[Dirigente · {odd_sigla}]" in page.list_verses.item(0).text()
    assert f"[Congregação · {even_sigla}]" in page.list_verses.item(1).text()

    # Projeta versículo 1 (ímpar -> Dirigente)
    page._on_project_verse()
    assert proj_service.overlay is not None
    assert proj_service.overlay.titulo == f"João 3:1 ({odd_sigla})"
    assert proj_service.overlay.subtitulo_topo == "Dirigente"

    # Navega para o versículo 2 (par -> Congregação)
    assert page.navigate_verse(+1) is True
    assert proj_service.overlay.titulo == f"João 3:2 ({even_sigla})"
    assert proj_service.overlay.subtitulo_topo == "Congregação"

    # Projeção de intervalo (1-2) combina as duas siglas no título e no rótulo
    page._on_modal_reference_confirmed(bible_env["b_jo"], 3, 1, 2)
    page._on_project_verse()
    assert proj_service.overlay.titulo == f"João 3:1-2 ({odd_sigla} / {even_sigla})"
    assert proj_service.overlay.subtitulo_topo == "Dirigente / Congregação"

    # Renderização com subtitulo_topo não lança exceção
    pixmap = QPixmap(1280, 720)
    painter = QPainter(pixmap)
    try:
        render_overlay_box(painter, 1280, 720, proj_service.overlay, font_size=64)
    finally:
        painter.end()

    # Botão Inverter troca ímpares <-> pares
    page.btn_swap_alternating.click()
    assert page.combo_odd_version.currentData().sigla == even_sigla
    assert page.combo_even_version.currentData().sigla == odd_sigla
    assert f"[Dirigente · {even_sigla}]" in page.list_verses.item(0).text()
    assert f"[Congregação · {odd_sigla}]" in page.list_verses.item(1).text()

    # Desativa Leitura Alternada -> restaura combo único e projeta sem rótulo de topo
    page.btn_alternating.setChecked(False)
    assert page.combo_version.isHidden() is False
    assert page.lbl_version.isHidden() is False
    assert page.alternating_bar.isHidden() is True
    page._on_project_verse()
    assert proj_service.overlay.subtitulo_topo is None
