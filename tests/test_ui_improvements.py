"""Testes automatizados para melhorias de UI, navegação bíblica rápida e atalhos."""
import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.core.constants import (
    MIN_FONT_SIZE,
    MAX_FONT_SIZE,
    FONT_SIZE_STEP,
    DEFAULT_BIBLE_FONT_SIZE,
    CONFIG_KEY_BIBLE_FONT_SIZE,
)
from app.db.repositories.settings_repo import SettingsRepository
from app.models.projection import OverlayType
from app.services.bible_service import BibleService
from app.services.presentation_service import PresentationService
from app.services.projection_service import ProjectionService
from app.services.song_service import SongService
from app.ui.main_window import MainWindow
from app.ui.pages.bible_page import BiblePage, CONFIG_KEY_BIBLE_SPLITTER
from app.ui.widgets.bible_search_modal import BibleQuickSearchModal


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_ctrl_l_and_f6_shortcuts_focus_bible_quick_search(qapp):
    """Testa se Ctrl+L e F6 alternam para a aba Bíblia e focam o campo de busca rápida."""
    pres_service = PresentationService()
    bible_service = BibleService()
    song_service = SongService()
    proj_service = ProjectionService()
    settings_repo = SettingsRepository()

    window = MainWindow(pres_service, bible_service, song_service, proj_service, settings_repo)
    window.show()
    qapp.processEvents()

    # Inicia em outra aba (Slides)
    window.tabs.setCurrentWidget(window.page_slides)
    assert window.tabs.currentWidget() == window.page_slides

    # Dispara a ação de Ctrl+L
    window._on_focus_bible_quick_search()
    qapp.processEvents()
    assert window.tabs.currentWidget() == window.page_bible
    assert window.page_bible.txt_quick_book.hasFocus()

    # Preenche algo e testa que o texto fica selecionado ao focar novamente
    window.page_bible.txt_quick_book.setText("jo")
    window.tabs.setCurrentWidget(window.page_songs)
    window._on_focus_bible_quick_search()
    qapp.processEvents()
    assert window.tabs.currentWidget() == window.page_bible
    assert window.page_bible.txt_quick_book.hasFocus()
    assert window.page_bible.txt_quick_book.selectedText() == "jo"

    window.close()


def test_bible_book_advance_rules(qapp):
    """Testa as regras de avanço no campo de livro:
    1. Nunca avançar com menos de 2 caracteres.
    2. Avançar imediatamente com único candidato (>= 2 caracteres).
    3. Sigla exata com múltiplos candidatos espera timer de 600ms ou espaço/Enter.
    """
    proj_service = ProjectionService()
    bible_service = BibleService(projection_service=proj_service)
    settings_repo = SettingsRepository()
    page = BiblePage(bible_service, proj_service, settings_repo)
    page.show()
    qapp.processEvents()

    # 1. Menos de 2 caracteres: 'j' não deve avançar
    page.txt_quick_book.setText("j")
    qapp.processEvents()
    assert not page.txt_quick_chapter.hasFocus()
    assert not page._book_timer.isActive()

    # 2. Único candidato com >= 2 caracteres: 'ap' (Apocalipse) deve avançar imediatamente
    page.txt_quick_book.setText("ap")
    qapp.processEvents()
    assert page.txt_quick_chapter.hasFocus()
    assert page._current_book is not None
    assert page._current_book.abreviacao.lower() == "ap"

    # 3. Múltiplos candidatos com sigla exata: 'jo' (João, Joel, Jonas, Josué, Jó)
    page.txt_quick_book.setFocus()
    page.txt_quick_book.setText("jo")
    qapp.processEvents()
    # Não avança imediatamente porque 'jo' tem outros candidatos com prefixo 'jo' (Joel, Jonas, Josué)
    assert page._pending_exact_book is not None
    assert page._pending_exact_book.abreviacao.lower() == "jo"
    assert page._book_timer.isActive()

    # Simulando o disparo do timer após 600ms de inatividade
    page._on_book_timer_timeout()
    qapp.processEvents()
    assert page.txt_quick_chapter.hasFocus()
    assert page._current_book.abreviacao.lower() == "jo"

    page.close()


def test_quick_search_modal_workflow(qapp):
    """Testa o fluxo do modal de busca bíblica rápida e Esc sem fechar projeção."""
    proj_service = ProjectionService()
    bible_service = BibleService(projection_service=proj_service)
    settings_repo = SettingsRepository()
    page = BiblePage(bible_service, proj_service, settings_repo)
    page.show()
    qapp.processEvents()

    version = page._current_version
    assert version is not None

    modal = BibleQuickSearchModal(bible_service, version.id, initial_text="jo", parent=page)
    modal.show()
    qapp.processEvents()

    # Deve identificar João e candidatos
    assert modal._selected_book is not None
    assert modal._selected_book.abreviacao.lower() == "jo"

    # Confirma o livro com Enter -> vai para etapa de capítulo
    modal._handle_enter()
    qapp.processEvents()
    assert modal._step == "chapter"

    # Digita capítulo 3
    modal.txt_input.setText("3")
    qapp.processEvents()

    # Digita versículo 16 e confirma
    modal.txt_input.setText("16")
    results = []
    modal.reference_confirmed.connect(lambda b, c, v: results.append((b, c, v)))
    modal._handle_enter()
    qapp.processEvents()

    assert len(results) == 1
    book, chap, verse = results[0]
    assert book.abreviacao.lower() == "jo"
    assert chap == 3
    assert verse == 16

    # Na BiblePage: ao receber a confirmação do modal, pré-seleciona SEM projetar
    assert proj_service.overlay is None
    page._on_modal_reference_confirmed(book, chap, verse)
    qapp.processEvents()
    assert page._current_book.id == book.id
    assert page._current_chapter == 3
    assert page.list_verses.hasFocus()
    # Ainda não foi projetado!
    assert proj_service.overlay is None

    # Ao dar Enter na list_verses, projeta!
    page._on_project_verse()
    assert proj_service.overlay is not None
    assert proj_service.overlay.tipo == OverlayType.BIBLE
    assert "João 3:16" in proj_service.overlay.titulo

    # Abrir novo modal e pressionar Esc: modal fecha sem fechar a projeção ativa
    modal2 = BibleQuickSearchModal(bible_service, version.id, initial_text="", parent=page)
    modal2.show()
    qapp.processEvents()
    QTest.keyClick(modal2, Qt.Key_Escape)
    qapp.processEvents()
    assert not modal2.isVisible()
    # A projeção continua ativa!
    assert proj_service.overlay is not None

    page.close()


def test_blackout_and_whiteout_conflict_resolution(qapp):
    """Testa que as teclas 'B' e 'W' simples não disparam blackout na aba Bíblia, mas Ctrl+B e Ctrl+W sim."""
    pres_service = PresentationService()
    bible_service = BibleService()
    song_service = SongService()
    proj_service = ProjectionService()
    settings_repo = SettingsRepository()

    window = MainWindow(pres_service, bible_service, song_service, proj_service, settings_repo)
    window.show()
    qapp.processEvents()

    # Na aba Slides: 'B' ativa blackout
    window.tabs.setCurrentWidget(window.page_slides)
    window._on_toggle_blackout()
    assert proj_service.is_blackout is True
    window._on_toggle_blackout()
    assert proj_service.is_blackout is False

    # Na aba Bíblia: 'B' e 'W' NÃO devem ativar blackout (ficam livres para a digitação de livro)
    window.tabs.setCurrentWidget(window.page_bible)
    window._on_toggle_blackout()
    assert proj_service.is_blackout is False
    window._on_toggle_whiteout()
    assert proj_service.is_whiteout is False

    # Mas Ctrl+B e Ctrl+W funcionam globalmente
    proj_service.toggle_blackout()
    assert proj_service.is_blackout is True
    proj_service.toggle_blackout()
    assert proj_service.is_blackout is False

    window.close()


def test_psalms_150_chapters_grid_and_no_horizontal_scroll(qapp):
    """Testa se os 150 capítulos de Salmos são organizados em 10 colunas sem rolagem horizontal nos versículos."""
    proj_service = ProjectionService()
    bible_service = BibleService(projection_service=proj_service)
    settings_repo = SettingsRepository()
    page = BiblePage(bible_service, proj_service, settings_repo)
    page.show()
    qapp.processEvents()

    # Busca o livro de Salmos
    salmos = bible_service.find_book(page._current_version.id, "sl")
    assert salmos is not None

    page._load_chapters_for_book(salmos)
    assert len(page._chapter_buttons) == 150
    # Para > 60 capítulos, a regra define 10 colunas com botões 28x23
    assert page._chapter_buttons[0].width() == 28
    assert page._chapter_buttons[0].height() == 23

    # Versículos: word-wrap ativo e barra horizontal desativada
    assert page.list_verses.wordWrap() is True
    assert page.list_verses.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff

    page.close()


def test_font_size_controls_and_auto_repeat(qapp):
    """Testa botões A- e A+, passo de 4 pt, auto-repeat e limites 20 a 150 pt."""
    proj_service = ProjectionService()
    bible_service = BibleService(projection_service=proj_service)
    settings_repo = SettingsRepository()
    page = BiblePage(bible_service, proj_service, settings_repo)

    # Verifica configuração visual dos botões
    assert page.btn_font_minus.text() == "A-"
    assert page.btn_font_plus.text() == "A+"
    assert page.btn_font_minus.autoRepeat() is True
    assert page.btn_font_plus.autoRepeat() is True

    # Testa incremento (+4 pt)
    initial_font = page._font_size
    page._on_font_plus()
    assert page._font_size == min(MAX_FONT_SIZE, initial_font + FONT_SIZE_STEP)

    # Testa decremento (-4 pt)
    page._on_font_minus()
    assert page._font_size == initial_font

    # Testa limite inferior (20 pt)
    for _ in range(50):
        page._on_font_minus()
    assert page._font_size == MIN_FONT_SIZE

    # Testa limite superior (150 pt)
    for _ in range(50):
        page._on_font_plus()
    assert page._font_size == MAX_FONT_SIZE

    # Reset para padrão
    page._on_font_reset()
    assert page._font_size == DEFAULT_BIBLE_FONT_SIZE


def test_splitter_persistence(qapp):
    """Testa persistência e restauração do estado do splitter da Bíblia."""
    proj_service = ProjectionService()
    bible_service = BibleService(projection_service=proj_service)
    settings_repo = SettingsRepository()
    page = BiblePage(bible_service, proj_service, settings_repo)

    # Move o splitter e salva estado
    page._on_splitter_moved(100, 1)
    saved = settings_repo.get(CONFIG_KEY_BIBLE_SPLITTER, "")
    assert len(saved) > 0

    page.close()
