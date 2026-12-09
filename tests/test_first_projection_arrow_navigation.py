"""Testes de regressão para navegação por setas já na 1ª projeção (Bíblia e Músicas)."""
from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from app.db.connection import set_custom_db_path
from app.db.migrations import run_migrations
from app.db.repositories.bible_repo import BibleRepository
from app.db.repositories.presentation_repo import PresentationRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.db.repositories.song_repo import SongRepository
from app.models.projection import OverlayType
from app.services.bible_seed_installer import install_embedded_bibles
from app.services.bible_service import BibleService
from app.services.presentation_service import PresentationService
from app.services.projection_service import ProjectionService
from app.services.song_service import SongService
from app.ui.main_window import MainWindow


@pytest.fixture
def main_window_env(tmp_path, qapp):
    db_path = tmp_path / "test_nav.db"
    set_custom_db_path(db_path)
    run_migrations()

    settings_repo = SettingsRepository()
    proj_service = ProjectionService()
    pres_service = PresentationService(PresentationRepository())

    bible_repo = BibleRepository()
    install_embedded_bibles()
    bible_service = BibleService(bible_repo, proj_service)

    song_repo = SongRepository()
    song_service = SongService(song_repo, proj_service)
    song_service.create_song(
        titulo="Grandioso És Tu",
        autor="Stuart K. Hine",
        tom="Bb",
        estrofes_texto=[
            ("estrofe", "Senhor meu Deus, quando eu maravilhado"),
            ("refrão", "Então minh'alma canta a Ti, Senhor"),
        ],
    )

    win = MainWindow(
        pres_service=pres_service,
        bible_service=bible_service,
        song_service=song_service,
        projection_service=proj_service,
        settings_repo=settings_repo,
    )
    yield win
    win.close()
    qapp.processEvents()


def test_bible_first_projection_arrow_navigation_works_even_from_projection_window(main_window_env, qapp):
    """Na 1ª projeção da Bíblia, setas ←/→ devem navegar versículos imediatamente."""
    win = main_window_env
    win.tabs.setCurrentWidget(win.page_bible)
    page = win.page_bible

    assert page.list_verses.count() >= 3
    # Simula 1ª projeção (telão ainda fechado)
    assert not win.projection_service.is_live
    item0 = page.list_verses.item(0)
    page._on_verse_double_clicked(item0)
    qapp.processEvents()

    assert win.projection_service.is_live
    assert win.projection_window is not None
    assert win.projection_window.testAttribute(Qt.WA_ShowWithoutActivating) is True
    assert win.projection_service.overlay is not None
    assert win.projection_service.overlay.tipo == OverlayType.BIBLE
    assert "1:1" in win.projection_service.overlay.titulo

    # Mesmo se o evento de seta direita chegar na ProjectionWindow, deve avançar para o versículo 2
    QTest.keyClick(win.projection_window, Qt.Key_Right)
    qapp.processEvents()
    assert "1:2" in win.projection_service.overlay.titulo

    # Seta esquerda volta para o versículo 1
    QTest.keyClick(win.projection_window, Qt.Key_Left)
    qapp.processEvents()
    assert "1:1" in win.projection_service.overlay.titulo

    # Espaço avança para o versículo 2
    QTest.keyClick(win.projection_window, Qt.Key_Space)
    qapp.processEvents()
    assert "1:2" in win.projection_service.overlay.titulo


def test_songs_first_projection_arrow_navigation_works_even_from_projection_and_mirror(main_window_env, qapp):
    """Na 1ª projeção de Músicas, setas ←/→ devem navegar cards imediatamente."""
    win = main_window_env
    win.tabs.setCurrentWidget(win.page_songs)
    page = win.page_songs

    songs = win.song_service.list_songs()
    assert len(songs) >= 1
    page._load_song_for_projection(songs[0])
    assert len(page._current_cards) >= 3

    # Simula 1ª projeção clicando no primeiro card (TÍTULO)
    assert not win.projection_service.is_live
    page._on_card_clicked(page._current_cards[0].ordem)
    qapp.processEvents()

    assert win.projection_service.is_live
    assert win.projection_window is not None
    assert win.projection_window.testAttribute(Qt.WA_ShowWithoutActivating) is True
    assert win.projection_service.overlay.tipo == OverlayType.SONG
    assert page._active_card_index == 0

    # Seta direita na ProjectionWindow avança para o card 1
    QTest.keyClick(win.projection_window, Qt.Key_Right)
    qapp.processEvents()
    assert page._active_card_index == 1

    # Abre janela espelho e confirma que setas também funcionam nela
    win._open_test_mirror_window(preserve_operator_focus=True)
    qapp.processEvents()
    assert win.mirror_window is not None
    assert win.mirror_window.testAttribute(Qt.WA_ShowWithoutActivating) is True

    QTest.keyClick(win.mirror_window, Qt.Key_Right)
    qapp.processEvents()
    assert page._active_card_index == 2

    QTest.keyClick(win.mirror_window, Qt.Key_Left)
    qapp.processEvents()
    assert page._active_card_index == 1


def test_bible_modal_confirm_focuses_verse_list_for_arrows(main_window_env, qapp):
    """Após confirmar uma referência no modal de busca, foco vai para list_verses e setas funcionam."""
    win = main_window_env
    win.show()
    win.tabs.setCurrentWidget(win.page_bible)
    page = win.page_bible

    book = page._current_book
    assert book is not None
    page._on_modal_reference_confirmed(book, 1, 2)
    page._on_project_verse()
    qapp.processEvents()

    assert page.list_verses.hasFocus()
    win._on_navigate_forward()
    qapp.processEvents()
    assert "1:3" in win.projection_service.overlay.titulo


def test_songs_card_click_clears_search_focus(main_window_env, qapp):
    """Clicar em um card de música com o campo de busca focado libera navegação por setas."""
    win = main_window_env
    win.show()
    win.tabs.setCurrentWidget(win.page_songs)
    page = win.page_songs

    songs = win.song_service.list_songs()
    page._load_song_for_projection(songs[0])
    page.txt_search.setFocus()
    qapp.processEvents()

    page._on_card_clicked(page._current_cards[0].ordem)
    qapp.processEvents()

    assert not page.txt_search.hasFocus()
    win._on_navigate_forward()
    qapp.processEvents()
    assert page._active_card_index == 1
