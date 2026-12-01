"""Testes automatizados para Fechar Apresentação, Excluir do Catálogo e Abas Invertidas."""
from pathlib import Path
from unittest.mock import patch
import pytest

from PySide6.QtCore import Qt, QSize
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from app.db.migrations import run_migrations
from app.db.repositories.presentation_repo import PresentationRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.models.presentation import Slide
from app.models.projection import OverlayContent, OverlayType
from app.services.presentation_service import PresentationService
from app.services.projection_service import ProjectionService
from app.ui.pages.slides_page import SlidesPage
from app.ui.main_window import MainWindow
from app.ui.styles import (
    TAB_BAR_BG_SOLID,
    TAB_BAR_HOVER_SOLID,
    TAB_BAR_SELECTED_SOLID,
    TAB_BAR_ACCENT_LINE,
    TAB_BAR_TEXT_COLOR,
    LIGHT_THEME_QSS,
    DARK_THEME_QSS,
)


@pytest.fixture
def env(tmp_path: Path):
    run_migrations()
    settings_repo = SettingsRepository()
    pres_repo = PresentationRepository()
    proj_service = ProjectionService()
    pres_service = PresentationService(pres_repo)
    return settings_repo, pres_repo, proj_service, pres_service


def test_close_presentation_clears_ui_without_deleting_from_db_or_disk(env, tmp_path):
    """Testa que 'Fechar apresentação' limpa grade, painéis e controles sem apagar do banco nem do disco."""
    _, pres_repo, proj_service, pres_service = env

    pdf_file = tmp_path / "culto_domingo.pdf"
    pdf_file.write_text("dummy pdf content", encoding="utf-8")
    s1_file = tmp_path / "s1.jpg"
    s1_file.write_text("image1", encoding="utf-8")
    s2_file = tmp_path / "s2.jpg"
    s2_file.write_text("image2", encoding="utf-8")

    pres_id = pres_repo.create("Culto de Domingo", str(pdf_file), 2)
    pres_repo.add_slides([
        Slide(id=None, apresentacao_id=pres_id, ordem=1, imagem_path=str(s1_file)),
        Slide(id=None, apresentacao_id=pres_id, ordem=2, imagem_path=str(s2_file)),
    ])

    page = SlidesPage(pres_service, proj_service)
    page.refresh_presentations(select_id=pres_id)

    # 1. Verifica estado aberto
    assert proj_service.current_presentation is not None
    assert proj_service.current_presentation.id == pres_id
    assert page.thumbnail_grid.list_widget.count() == 2
    assert page.control_bar.lbl_total.text() == "de 2"
    assert page.btn_close_pres.isEnabled() is True

    # Verifica indicador na biblioteca (marcador ▶ e negrito)
    item = page.list_pres.item(0)
    assert "▶" in item.text()
    assert item.font().bold() is True

    # 2. Aciona 'Fechar Apresentação'
    result = page._on_close_presentation_clicked()
    assert result is True

    # 3. Valida limpeza da interface
    assert proj_service.current_presentation is None
    assert page.thumbnail_grid.list_widget.count() == 0
    assert page.control_bar.lbl_total.text() == "de 0"
    assert page.btn_close_pres.isEnabled() is False
    assert page.list_pres.currentRow() == -1

    # Valida que o marcador e negrito foram removidos
    item_after = page.list_pres.item(0)
    assert "▶" not in item_after.text()
    assert item_after.font().bold() is False

    # 4. Valida persistência: NÃO apagou nada do banco nem do disco
    pres_in_db = pres_service.get_presentation(pres_id)
    assert pres_in_db is not None
    assert pres_in_db.nome == "Culto de Domingo"
    assert len(pres_in_db.slides) == 2
    assert pdf_file.exists() is True
    assert s1_file.exists() is True
    assert s2_file.exists() is True


def test_reopen_presentation_after_close(env, tmp_path):
    """Testa que a apresentação fechada pode ser reaberta normalmente pela biblioteca."""
    _, pres_repo, proj_service, pres_service = env

    pdf_file = tmp_path / "test_reopen.pdf"
    pdf_file.write_text("dummy", encoding="utf-8")
    s1 = tmp_path / "reopen_s1.jpg"
    s1.write_text("s1", encoding="utf-8")

    pres_id = pres_repo.create("Reabertura Teste", str(pdf_file), 1)
    pres_repo.add_slides([
        Slide(id=None, apresentacao_id=pres_id, ordem=1, imagem_path=str(s1)),
    ])

    page = SlidesPage(pres_service, proj_service)
    page.refresh_presentations(select_id=pres_id)

    # Fecha
    page._on_close_presentation_clicked()
    assert proj_service.current_presentation is None

    # Reabre com duplo clique no item da biblioteca
    item = page.list_pres.item(0)
    page._on_pres_double_clicked(item)

    # Valida que reabriu corretamente
    assert proj_service.current_presentation is not None
    assert proj_service.current_presentation.id == pres_id
    assert page.thumbnail_grid.list_widget.count() == 1
    assert page.control_bar.lbl_total.text() == "de 1"
    assert "▶" in page.list_pres.item(0).text()


def test_close_presentation_live_without_overlay(env, tmp_path):
    """Testa fechar apresentação em projeção ao vivo sem overlay: pergunta antes e encerra projeção."""
    _, pres_repo, proj_service, pres_service = env

    pres_id = pres_repo.create("Ao Vivo Sem Overlay", str(tmp_path / "p.pdf"), 1)
    pres_repo.add_slides([Slide(id=None, apresentacao_id=pres_id, ordem=1, imagem_path=str(tmp_path / "s.jpg"))])

    page = SlidesPage(pres_service, proj_service)
    page.refresh_presentations(select_id=pres_id)

    proj_service.set_live(True, source="slides")
    assert proj_service.is_live is True

    # 1. Usuário cancela quando perguntado
    with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
        res = page._on_close_presentation_clicked()
        assert res is False

    # Projeção e apresentação continuam ativas
    assert proj_service.is_live is True
    assert proj_service.current_presentation is not None

    # 2. Usuário aceita
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        res = page._on_close_presentation_clicked()
        assert res is True

    # Projeção foi totalmente encerrada e apresentação fechada
    assert proj_service.is_live is False
    assert proj_service.current_presentation is None
    assert page.thumbnail_grid.list_widget.count() == 0


def test_close_presentation_live_with_active_overlay(env, tmp_path):
    """Testa fechar apresentação com overlay ativo: mantém overlay no telão e muda origem para overlay."""
    _, pres_repo, proj_service, pres_service = env

    pres_id = pres_repo.create("Base com Overlay", str(tmp_path / "base.pdf"), 1)
    pres_repo.add_slides([Slide(id=None, apresentacao_id=pres_id, ordem=1, imagem_path=str(tmp_path / "base.jpg"))])

    page = SlidesPage(pres_service, proj_service)
    page.refresh_presentations(select_id=pres_id)

    # Inicia projeção com slides na base e exibe overlay por cima
    proj_service.set_live(True, source="slides")
    overlay = OverlayContent(tipo=OverlayType.BIBLE, titulo="Salmos 23:1", corpo="O Senhor é o meu pastor")
    proj_service.show_overlay(overlay)

    assert proj_service.is_live is True
    assert proj_service.has_overlay is True
    assert proj_service.has_base_presentation is True

    # Fecha apresentação (não deve fechar o telão, pois o overlay continua projetando)
    page._on_close_presentation_clicked()

    assert proj_service.current_presentation is None
    assert proj_service.has_base_presentation is False
    assert page.thumbnail_grid.list_widget.count() == 0

    # Telão continua ativo e com o overlay!
    assert proj_service.is_live is True
    assert proj_service.projection_source == "overlay"
    assert proj_service.overlay is not None

    # Próximo ESC encerra a projeção por completo (conforme regra de origem overlay)
    handled = proj_service.handle_escape()
    assert handled is True
    assert proj_service.is_live is False
    assert proj_service.overlay is None


def test_delete_presentation_from_catalog_preserves_original_pdf(env, tmp_path):
    """Testa que 'Excluir do catálogo' remove do banco e cache, mas NÃO apaga o arquivo PDF original."""
    _, pres_repo, proj_service, pres_service = env

    pdf_user_doc = tmp_path / "meu_sermao_original.pdf"
    pdf_user_doc.write_text("meu documento original", encoding="utf-8")
    slide_cache = tmp_path / "slide_cache.jpg"
    slide_cache.write_text("cache", encoding="utf-8")

    pres_id = pres_repo.create("Sermão Original", str(pdf_user_doc), 1)
    pres_repo.add_slides([Slide(id=None, apresentacao_id=pres_id, ordem=1, imagem_path=str(slide_cache))])

    page = SlidesPage(pres_service, proj_service)
    page.refresh_presentations(select_id=pres_id)

    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        page._on_delete_presentation_clicked()

    # Apresentação excluída do banco
    assert pres_service.get_presentation(pres_id) is None
    # Arquivo PDF original do usuário NÃO foi apagado
    assert pdf_user_doc.exists() is True


def test_tab_bar_inverted_colors_and_compact_sizes(env):
    """Valida tokens invertidos, tamanhos de ícones e propriedades de estilo das 4 abas principais."""
    settings_repo, _, proj_service, pres_service = env
    from unittest.mock import MagicMock
    bible_service = MagicMock()
    song_service = MagicMock()

    main_window = MainWindow(
        pres_service=pres_service,
        bible_service=bible_service,
        song_service=song_service,
        projection_service=proj_service,
        settings_repo=settings_repo,
    )

    # 1. Validação do tamanho do ícone (reduzido para 16x16)
    assert main_window.tabs.iconSize() == QSize(16, 16)

    # 2. Validação dos tokens de cor invertidos
    assert TAB_BAR_BG_SOLID == "#172554"          # Normal: azul escuro
    assert TAB_BAR_HOVER_SOLID == "#1e40af"       # Hover: intermediário
    assert TAB_BAR_SELECTED_SOLID == "#2563eb"    # Selecionado: azul vivo
    assert TAB_BAR_ACCENT_LINE == "#60a5fa"
    assert TAB_BAR_TEXT_COLOR == "#ffffff"

    # 3. Validação dos estilos QSS de altura e padding compactos
    for qss in (LIGHT_THEME_QSS, DARK_THEME_QSS):
        assert "min-height: 28px;" in qss
        assert "max-height: 30px;" in qss
        assert "font-size: 12px;" in qss
        assert "padding: 4px 12px;" in qss
        assert "background-color: #172554;" in qss
        assert "background-color: #2563eb;" in qss


def test_mark_slide_as_presented_persists_and_highlights_thumbnail(env, tmp_path):
    """Testa marcar/desmarcar slide como apresentado na grade e persistência no SQLite."""
    from app.ui.widgets.thumbnail_grid import PRESENTED_SLIDE_BG_COLOR

    _, pres_repo, proj_service, pres_service = env

    s1 = tmp_path / "cat1.jpg"
    s2 = tmp_path / "cat2.jpg"
    s1.write_text("1", encoding="utf-8")
    s2.write_text("2", encoding="utf-8")

    pres_id = pres_repo.create("Breve Catecismo", str(tmp_path / "catecismo.pdf"), 2)
    pres_repo.add_slides([
        Slide(id=None, apresentacao_id=pres_id, ordem=1, imagem_path=str(s1)),
        Slide(id=None, apresentacao_id=pres_id, ordem=2, imagem_path=str(s2)),
    ])

    page = SlidesPage(pres_service, proj_service)
    page.refresh_presentations(select_id=pres_id)

    # Por padrão nenhum slide está marcado
    item0 = page.thumbnail_grid.list_widget.item(0)
    assert item0.text() == "Slide 1"
    assert item0.background().style() == Qt.NoBrush
    assert page.btn_toggle_presented.isEnabled() is True

    # Marca o Slide 1 como apresentado
    page.btn_toggle_presented.click()
    assert item0.text() == "✓ Slide 1"
    assert item0.background().color() == PRESENTED_SLIDE_BG_COLOR
    assert page.btn_toggle_presented.text() == "Desmarcar apresentado"

    # Valida persistência no SQLite ao reabrir a apresentação em outra sessão
    reloaded = pres_service.get_presentation(pres_id)
    assert reloaded is not None
    assert reloaded.slides[0].apresentado is True
    assert reloaded.slides[1].apresentado is False

    # Reabre em uma nova instância de SlidesPage -> marcação aparece automaticamente
    page2 = SlidesPage(pres_service, ProjectionService())
    page2.refresh_presentations(select_id=pres_id)
    assert page2.thumbnail_grid.list_widget.item(0).text() == "✓ Slide 1"
    assert page2.thumbnail_grid.list_widget.item(0).background().color() == PRESENTED_SLIDE_BG_COLOR
    assert page2.thumbnail_grid.list_widget.item(1).text() == "Slide 2"

    # Desmarca e valida persistência
    page2.btn_toggle_presented.click()
    assert page2.thumbnail_grid.list_widget.item(0).text() == "Slide 1"
    assert pres_service.get_presentation(pres_id).slides[0].apresentado is False


def test_async_thumbnail_loading_progress_bar_and_disk_cache(env, tmp_path):
    """Testa carregamento assíncrono das miniaturas, barra de progresso e cache em disco."""
    from PySide6.QtCore import QThreadPool
    from PySide6.QtGui import QImage, QColor
    from PySide6.QtWidgets import QApplication

    _, pres_repo, proj_service, pres_service = env

    slide_files = []
    for idx in range(1, 9):
        p = tmp_path / f"slide_{idx:03d}.png"
        img = QImage(640, 360, QImage.Format_RGB32)
        img.fill(QColor(30 + idx * 15, 80, 140))
        assert img.save(str(p), "PNG")
        slide_files.append(p)

    pres_id = pres_repo.create("Apresentação Grande", str(tmp_path / "grande.pdf"), len(slide_files))
    pres_repo.add_slides([
        Slide(id=None, apresentacao_id=pres_id, ordem=i + 1, imagem_path=str(p))
        for i, p in enumerate(slide_files)
    ])

    page = SlidesPage(pres_service, proj_service)
    started_totals = []
    finished_count = []
    page.thumbnail_grid.loading_started.connect(lambda total: started_totals.append(total))
    page.thumbnail_grid.loading_finished.connect(lambda: finished_count.append(True))

    page.refresh_presentations(select_id=pres_id)

    # Itens são populados instantaneamente na grade e a barra de progresso inicia visível
    assert page.thumbnail_grid.list_widget.count() == len(slide_files)
    assert started_totals == [len(slide_files)]
    assert page.thumb_loading_bar.isHidden() is False
    assert page.lbl_thumb_loading.isHidden() is False

    # Aguarda o worker terminar e processa os eventos da UI
    assert page.thumbnail_grid.wait_for_loading(5.0)
    QApplication.processEvents()

    assert finished_count == [True]
    assert page.thumb_loading_bar.isHidden() is True
    assert page.lbl_thumb_loading.isHidden() is True

    # Cache de miniatura (.thumb_*.jpg) foi criado ao lado de cada slide
    for p in slide_files:
        thumb_cache = p.parent / f".thumb_{p.stem}.jpg"
        assert thumb_cache.is_file()

    page.shutdown()
