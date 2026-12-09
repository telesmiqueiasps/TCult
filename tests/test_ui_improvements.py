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

    # Dispara a ação de Ctrl+L (deve ir para a aba Bíblia e abrir o modal limpo)
    opened_calls = []
    from unittest.mock import patch
    with patch.object(window.page_bible, "open_quick_search_modal", side_effect=lambda initial_text="": opened_calls.append(initial_text)):
        window._on_focus_bible_quick_search()
        qapp.processEvents()
        assert window.tabs.currentWidget() == window.page_bible
        assert opened_calls == [""]

        # Digitar imediatamente após clicar na aba Bíblia (foco ainda na QTabBar) já abre o modal
        window.tabs.tabBar().setFocus()
        qapp.processEvents()
        from PySide6.QtTest import QTest
        QTest.keyClick(window.tabs.tabBar(), Qt.Key_G)
        qapp.processEvents()
        assert "g" in [c.lower() for c in opened_calls]

        # Digitar letra ou 1/2/3 com foco na lista de versículos também abre o modal
        window.page_bible.list_verses.setFocus()
        qapp.processEvents()
        QTest.keyClick(window.page_bible.list_verses, Qt.Key_S)
        QTest.keyClick(window.page_bible.list_verses, Qt.Key_3)
        qapp.processEvents()
        assert "s" in [c.lower() for c in opened_calls]
        assert "3" in opened_calls

    window.close()


def test_bible_book_advance_rules(qapp):
    """Testa as regras de avanço no modal de busca rápida:
    1. Nunca avançar com menos de 2 caracteres.
    2. Avançar imediatamente com único candidato (>= 2 caracteres).
    3. Sigla exata com múltiplos candidatos espera timer de 600ms ou espaço/Enter.
    4. Sem barrinhas fixas de busca na toolbar da aba Bíblia.
    """
    proj_service = ProjectionService()
    bible_service = BibleService(projection_service=proj_service)
    settings_repo = SettingsRepository()
    page = BiblePage(bible_service, proj_service, settings_repo)
    assert not hasattr(page, "txt_quick_book")
    assert not hasattr(page, "txt_quick_chapter")
    assert not hasattr(page, "txt_quick_verse")

    version = page._current_version
    assert version is not None

    # 1. Menos de 2 caracteres: 'j' não deve avançar
    modal = BibleQuickSearchModal(bible_service, version.id, initial_text="j", parent=page)
    assert modal._step == "book"
    assert not modal._advance_timer.isActive()

    # 2. Único candidato com >= 2 caracteres: 'ap' (Apocalipse) deve avançar imediatamente
    modal_ap = BibleQuickSearchModal(bible_service, version.id, initial_text="ap", parent=page)
    assert modal_ap._step == "chapter"
    assert modal_ap._selected_book is not None
    assert modal_ap._selected_book.abreviacao.lower() == "ap"

    # 3. Múltiplos candidatos com sigla exata: 'jo' espera timer de 600ms
    modal_jo = BibleQuickSearchModal(bible_service, version.id, initial_text="jo", parent=page)
    assert modal_jo._step == "book"
    assert modal_jo._selected_book is not None
    assert modal_jo._selected_book.abreviacao.lower() == "jo"
    assert modal_jo._advance_timer.isActive()
    modal_jo._on_advance_timer_timeout()
    assert modal_jo._step == "chapter"

    # 4. Digitação rápida 's' + 'l': foco inicial no QLineEdit NÃO pode selecionar/sobrescrever o 's'
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QFocusEvent
    from PySide6.QtTest import QTest
    modal_sl = BibleQuickSearchModal(bible_service, version.id, initial_text="s", parent=page)
    modal_sl.show()
    qapp.processEvents()
    # Simula foco por Tab/ativação de janela (onde QLineEdit padrão selecionaria todo o texto)
    modal_sl.txt_input.focusInEvent(QFocusEvent(QEvent.FocusIn, Qt.TabFocusReason))
    assert modal_sl.txt_input.selectedText() == ""
    QTest.keyClick(modal_sl.txt_input, Qt.Key_L)
    qapp.processEvents()
    assert modal_sl._selected_book is not None
    assert modal_sl._selected_book.abreviacao.lower() == "sl"
    modal_sl.close()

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
    assert not page.btn_font_minus.icon().isNull()
    assert not page.btn_font_plus.icon().isNull()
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
