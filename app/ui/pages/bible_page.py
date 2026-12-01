"""Página de consulta bíblica, histórico de leituras do dia (chips) e projeção em overlay."""
from __future__ import annotations

import datetime
import logging
import re
from pathlib import Path
from typing import Optional, List

from PySide6.QtCore import Qt, QDate, Signal, QTimer, QByteArray
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QComboBox,
    QLineEdit,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QMessageBox,
    QDateEdit,
    QScrollArea,
    QFrame,
    QFileDialog,
    QSizePolicy,
    QAbstractItemView,
)

from app.core.constants import (
    DEFAULT_BIBLE_FONT_SIZE,
    MIN_FONT_SIZE,
    MAX_FONT_SIZE,
    FONT_SIZE_STEP,
)
from app.db.repositories.background_repo import BackgroundRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.models.bible import BibleVersion, BibleBook, BibleVerse, BibleHistoryEntry
from app.models.projection import OverlayContent, OverlayType
from app.services.bible_service import BibleService
from app.services.projection_service import ProjectionService
from app.services.bible_seed_installer import install_embedded_bibles
from app.services.bible_importer import JsonBibleImporter
from app.ui.widgets.background_dialog import BackgroundDialog
from app.ui.widgets.bible_search_modal import BibleQuickSearchModal

logger = logging.getLogger("tcult.bible_page")

CONFIG_KEY_BIBLE_SPLITTER = "bible_splitter_state"


class HistoryChipButton(QPushButton):
    """Chip compacto representando uma referência bíblica lida no histórico do dia (sem emojis)."""

    chip_clicked = Signal(object)  # BibleHistoryEntry

    def __init__(self, entry: BibleHistoryEntry, parent: Optional[QWidget] = None):
        ref_text = f"{entry.livro_nome or 'Livro'} {entry.capitulo}:{entry.versiculo_inicio}"
        if entry.versiculo_fim > entry.versiculo_inicio:
            ref_text += f"-{entry.versiculo_fim}"
        if entry.versao_sigla:
            ref_text += f" ({entry.versao_sigla})"

        super().__init__(ref_text, parent)
        self.entry = entry
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("""
            QPushButton {
                background-color: rgba(37, 99, 235, 0.12);
                color: #2563eb;
                border: 1px solid #2563eb;
                border-radius: 12px;
                padding: 4px 12px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #2563eb;
                color: #ffffff;
            }
        """)
        self.clicked.connect(lambda: self.chip_clicked.emit(self.entry))


class QuickSearchLineEdit(QLineEdit):
    """Campo de busca com tratamento de tecla ESC para limpar texto sem fechar projeção."""

    escape_pressed = Signal()
    tab_or_enter_pressed = Signal()
    space_or_digit_pressed = Signal(str)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key_Escape:
            self.clear()
            self.escape_pressed.emit()
            event.accept()
            return
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab):
            self.tab_or_enter_pressed.emit()
            event.accept()
            return
        elif event.key() == Qt.Key_Space:
            self.space_or_digit_pressed.emit(" ")
        elif event.text().isdigit():
            self.space_or_digit_pressed.emit(event.text())

        super().keyPressEvent(event)


class VerseListWidget(QListWidget):
    """Lista de versículos com word-wrap e disparo de projeção com Enter."""

    enter_pressed = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.enter_pressed.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class BiblePage(QWidget):
    """Navegação bíblica moderna, teclado rápido, grade de capítulos e projeção."""

    def __init__(
        self,
        bible_service: BibleService,
        projection_service: ProjectionService,
        settings_repo: Optional[SettingsRepository] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.bible_service = bible_service
        self.projection_service = projection_service
        self.settings_repo = settings_repo or SettingsRepository()

        self._selected_date: str = datetime.date.today().isoformat()
        self._current_version: Optional[BibleVersion] = None
        self._current_book: Optional[BibleBook] = None
        self._current_chapter: int = 1
        self._current_verses: List[BibleVerse] = []
        self._selected_verse_index: int = -1
        self._chapter_buttons: List[QPushButton] = []
        self._font_size: int = self.settings_repo.get_bible_font_size()

        # Timer para avanço após 600ms de inatividade quando bater exatamente com sigla
        self._book_timer = QTimer(self)
        self._book_timer.setSingleShot(True)
        self._book_timer.setInterval(600)
        self._book_timer.timeout.connect(self._on_book_timer_timeout)
        self._pending_exact_book: Optional[BibleBook] = None

        self._init_ui()
        self._seed_sample_verses_if_empty()
        self._load_versions()
        self.refresh_history_chips()
        self._connect_signals()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(6)

        # 1. Faixa Superior: Histórico de Leituras por Data com Chips (sem emojis)
        history_box = QFrame()
        history_box.setStyleSheet("""
            QFrame {
                border: 1px solid rgba(140, 150, 170, 0.25);
                border-radius: 6px;
                padding: 3px;
            }
        """)
        h_layout = QVBoxLayout(history_box)
        h_layout.setContentsMargins(6, 4, 6, 4)
        h_layout.setSpacing(4)

        hist_top_row = QHBoxLayout()
        hist_top_row.setSpacing(8)

        lbl_hist = QLabel("Histórico:")
        lbl_hist.setStyleSheet("font-weight: bold; color: #2563eb; font-size: 11px;")
        hist_top_row.addWidget(lbl_hist)

        self.date_picker = QDateEdit()
        self.date_picker.setCalendarPopup(True)
        self.date_picker.setDate(QDate.currentDate())
        self.date_picker.dateChanged.connect(self._on_history_date_changed)
        hist_top_row.addWidget(self.date_picker)

        self.btn_today_history = QPushButton("Hoje")
        self.btn_today_history.clicked.connect(self._on_today_history_clicked)
        hist_top_row.addWidget(self.btn_today_history)

        self.btn_clear_history = QPushButton("Limpar Dia")
        self.btn_clear_history.clicked.connect(self._on_clear_history_clicked)
        hist_top_row.addWidget(self.btn_clear_history)

        hist_top_row.addStretch(1)

        self.btn_hide_overlay = QPushButton("Voltar ao Slide (Esc)")
        self.btn_hide_overlay.setStyleSheet("background-color: #f59e0b; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px 10px;")
        self.btn_hide_overlay.clicked.connect(self.projection_service.hide_overlay)
        hist_top_row.addWidget(self.btn_hide_overlay)

        h_layout.addLayout(hist_top_row)

        # Scroll horizontal de chips do dia
        self.scroll_chips = QScrollArea()
        self.scroll_chips.setWidgetResizable(True)
        self.scroll_chips.setFixedHeight(34)
        self.scroll_chips.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_chips.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        self.container_chips = QWidget()
        self.layout_chips = QHBoxLayout(self.container_chips)
        self.layout_chips.setContentsMargins(2, 2, 2, 2)
        self.layout_chips.setSpacing(6)
        self.layout_chips.addStretch(1)

        self.scroll_chips.setWidget(self.container_chips)
        h_layout.addWidget(self.scroll_chips)

        main_layout.addWidget(history_box)

        # 2. Barra de Ferramentas / Referência Rápida / Fontes / Fundo (sem emojis)
        tools_bar = QHBoxLayout()
        tools_bar.setSpacing(8)

        # Seletor de Versão
        tools_bar.addWidget(QLabel("Versão:"))
        self.combo_version = QComboBox()
        self.combo_version.currentIndexChanged.connect(self._on_version_changed)
        tools_bar.addWidget(self.combo_version)

        tools_bar.addSpacing(8)

        # Referência Rápida (Atalhos Ctrl+L e F6 gerenciados pela MainWindow)
        lbl_quick = QLabel("Ref. Rápida (Ctrl+L):")
        lbl_quick.setStyleSheet("font-weight: bold; color: #3d5afe;")
        tools_bar.addWidget(lbl_quick)

        self.txt_quick_book = QuickSearchLineEdit()
        self.txt_quick_book.setPlaceholderText("Livro (ex: jo, sl, 1co)")
        self.txt_quick_book.setFixedWidth(145)
        self.txt_quick_book.textChanged.connect(self._on_quick_book_text_changed)
        self.txt_quick_book.tab_or_enter_pressed.connect(self._on_quick_book_confirmed)
        self.txt_quick_book.space_or_digit_pressed.connect(self._on_quick_book_space_or_digit)
        tools_bar.addWidget(self.txt_quick_book)

        self.txt_quick_chapter = QuickSearchLineEdit()
        self.txt_quick_chapter.setPlaceholderText("Cap.")
        self.txt_quick_chapter.setFixedWidth(50)
        self.txt_quick_chapter.textChanged.connect(self._on_quick_chapter_text_changed)
        self.txt_quick_chapter.tab_or_enter_pressed.connect(lambda: self.txt_quick_verse.setFocus())
        tools_bar.addWidget(self.txt_quick_chapter)

        self.txt_quick_verse = QuickSearchLineEdit()
        self.txt_quick_verse.setPlaceholderText("Vers.")
        self.txt_quick_verse.setFixedWidth(55)
        self.txt_quick_verse.tab_or_enter_pressed.connect(self._on_quick_verse_confirmed)
        tools_bar.addWidget(self.txt_quick_verse)

        tools_bar.addSpacing(10)

        # Controles de Tamanho de Fonte (A- e A+ com largura mínima de 44px e auto-repeat)
        lbl_font = QLabel("Fonte:")
        tools_bar.addWidget(lbl_font)

        self.btn_font_minus = QPushButton("A-")
        self.btn_font_minus.setProperty("class", "btn-font-step")
        self.btn_font_minus.setToolTip(f"Diminuir tamanho da fonte (-{FONT_SIZE_STEP} pt)")
        self.btn_font_minus.setAutoRepeat(True)
        self.btn_font_minus.setAutoRepeatDelay(400)
        self.btn_font_minus.setAutoRepeatInterval(100)
        self.btn_font_minus.clicked.connect(self._on_font_minus)
        tools_bar.addWidget(self.btn_font_minus)

        self.lbl_font_val = QLabel(f"{self._font_size} pt")
        self.lbl_font_val.setStyleSheet("font-weight: bold; min-width: 48px; color: #ffffff;")
        self.lbl_font_val.setAlignment(Qt.AlignCenter)
        tools_bar.addWidget(self.lbl_font_val)

        self.btn_font_plus = QPushButton("A+")
        self.btn_font_plus.setProperty("class", "btn-font-step")
        self.btn_font_plus.setToolTip(f"Aumentar tamanho da fonte (+{FONT_SIZE_STEP} pt)")
        self.btn_font_plus.setAutoRepeat(True)
        self.btn_font_plus.setAutoRepeatDelay(400)
        self.btn_font_plus.setAutoRepeatInterval(100)
        self.btn_font_plus.clicked.connect(self._on_font_plus)
        tools_bar.addWidget(self.btn_font_plus)

        self.btn_font_reset = QPushButton("Padrão")
        self.btn_font_reset.setToolTip(f"Restaura o tamanho padrão ({DEFAULT_BIBLE_FONT_SIZE} pt)")
        self.btn_font_reset.clicked.connect(self._on_font_reset)
        tools_bar.addWidget(self.btn_font_reset)

        # Botão Plano de Fundo (sem emojis)
        self.btn_background = QPushButton("Plano de Fundo...")
        self.btn_background.clicked.connect(self._on_background_clicked)
        tools_bar.addWidget(self.btn_background)

        tools_bar.addStretch(1)

        # Botão Importar Externa (sem emojis)
        self.btn_import_external = QPushButton("Importar Bíblia...")
        self.btn_import_external.clicked.connect(self._on_import_external_clicked)
        tools_bar.addWidget(self.btn_import_external)

        # Botão Projetar Versículo (sem emojis)
        self.btn_project = QPushButton("Projetar Versículo")
        self.btn_project.setProperty("class", "btn-primary")
        self.btn_project.setFixedHeight(30)
        self.btn_project.clicked.connect(self._on_project_verse)
        tools_bar.addWidget(self.btn_project)

        main_layout.addLayout(tools_bar)

        # 3. Navegador Principal em 3 Colunas via QSplitter: Livros | Capítulos | Versículos
        self.splitter = QSplitter(Qt.Horizontal, self)
        self.splitter.setObjectName("bible_splitter")

        # Coluna 1: Livros (VT e NT lado a lado em subcolunas compactas)
        col_books = QWidget()
        l_books = QVBoxLayout(col_books)
        l_books.setContentsMargins(0, 0, 0, 0)
        l_books.setSpacing(4)

        lbl_books_title = QLabel("Livros da Bíblia (66)")
        lbl_books_title.setStyleSheet("font-weight: bold; font-size: 12px; color: #b0b0c8;")
        l_books.addWidget(lbl_books_title)

        books_sub_layout = QHBoxLayout()
        books_sub_layout.setSpacing(4)

        # Sub-coluna Antigo Testamento
        col_vt = QWidget()
        l_vt = QVBoxLayout(col_vt)
        l_vt.setContentsMargins(0, 0, 0, 0)
        l_vt.setSpacing(2)
        lbl_vt = QLabel("Antigo Testamento (39)")
        lbl_vt.setStyleSheet("font-size: 11px; font-weight: bold; color: #8090b0;")
        l_vt.addWidget(lbl_vt)
        self.list_books_vt = QListWidget()
        self.list_books_vt.setStyleSheet("""
            QListWidget::item {
                height: 22px;
                padding: 1px 4px;
                font-size: 11px;
            }
        """)
        self.list_books_vt.itemClicked.connect(lambda item: self._on_book_selected(item, "vt"))
        l_vt.addWidget(self.list_books_vt)
        books_sub_layout.addWidget(col_vt)

        # Sub-coluna Novo Testamento
        col_nt = QWidget()
        l_nt = QVBoxLayout(col_nt)
        l_nt.setContentsMargins(0, 0, 0, 0)
        l_nt.setSpacing(2)
        lbl_nt = QLabel("Novo Testamento (27)")
        lbl_nt.setStyleSheet("font-size: 11px; font-weight: bold; opacity: 0.8;")
        l_nt.addWidget(lbl_nt)
        self.list_books_nt = QListWidget()
        self.list_books_nt.setStyleSheet("""
            QListWidget::item {
                height: 22px;
                padding: 1px 4px;
                font-size: 11px;
            }
        """)
        self.list_books_nt.itemClicked.connect(lambda item: self._on_book_selected(item, "nt"))
        l_nt.addWidget(self.list_books_nt)
        books_sub_layout.addWidget(col_nt)

        l_books.addLayout(books_sub_layout)
        self.splitter.addWidget(col_books)

        # Coluna 2: Capítulos (Grade Dinâmica Sem Rolagem)
        col_chaps = QWidget()
        l_chaps = QVBoxLayout(col_chaps)
        l_chaps.setContentsMargins(0, 0, 0, 0)
        l_chaps.setSpacing(4)

        self.lbl_chaps_title = QLabel("Capítulos")
        self.lbl_chaps_title.setStyleSheet("font-weight: bold; font-size: 12px;")
        l_chaps.addWidget(self.lbl_chaps_title)

        self.scroll_chaps = QScrollArea()
        self.scroll_chaps.setWidgetResizable(True)
        self.scroll_chaps.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_chaps.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.container_chaps = QWidget()
        self.grid_chaps = QGridLayout(self.container_chaps)
        self.grid_chaps.setSpacing(2)
        self.grid_chaps.setContentsMargins(2, 2, 2, 2)
        self.scroll_chaps.setWidget(self.container_chaps)
        l_chaps.addWidget(self.scroll_chaps)

        self.splitter.addWidget(col_chaps)

        # Coluna 3: Versículos (Lista Vertical com Word-Wrap e Enter para Projetar)
        col_verses = QWidget()
        l_verses = QVBoxLayout(col_verses)
        l_verses.setContentsMargins(0, 0, 0, 0)
        l_verses.setSpacing(4)

        self.lbl_verses_title = QLabel("Versículos")
        self.lbl_verses_title.setStyleSheet("font-weight: bold; font-size: 12px; color: #2563eb;")
        l_verses.addWidget(self.lbl_verses_title)

        self.list_verses = VerseListWidget()
        self.list_verses.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list_verses.setWordWrap(True)
        self.list_verses.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_verses.setStyleSheet("""
            QListWidget::item {
                padding: 6px 10px;
                font-size: 13px;
                line-height: 1.4;
            }
        """)
        self.list_verses.itemClicked.connect(self._on_verse_clicked)
        self.list_verses.itemDoubleClicked.connect(self._on_verse_double_clicked)
        self.list_verses.enter_pressed.connect(self._on_project_verse)
        l_verses.addWidget(self.list_verses)

        self.splitter.addWidget(col_verses)

        # Configurações de redimensionamento e persistência do splitter
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 3)
        self.splitter.setStretchFactor(2, 6)

        saved_state = self.settings_repo.get(CONFIG_KEY_BIBLE_SPLITTER, "")
        if saved_state:
            try:
                self.splitter.restoreState(QByteArray.fromHex(saved_state.encode("utf-8")))
            except Exception as e:
                logger.debug("Falha ao restaurar estado do splitter da Bíblia: %s", e)
        else:
            self.splitter.setSizes([320, 320, 560])

        self.splitter.splitterMoved.connect(self._on_splitter_moved)

        main_layout.addWidget(self.splitter, stretch=1)

        # 4. Barra de Status de Uma Linha no Rodapé (sem emojis)
        self.lbl_footer_status = QLabel("Pronto")
        self.lbl_footer_status.setStyleSheet("color: #888899; font-size: 11px; padding: 2px;")
        main_layout.addWidget(self.lbl_footer_status)

    def _on_splitter_moved(self, pos: int, index: int) -> None:
        try:
            state_hex = bytes(self.splitter.saveState().toHex()).decode("utf-8")
            self.settings_repo.set(CONFIG_KEY_BIBLE_SPLITTER, state_hex)
        except Exception as e:
            logger.debug("Falha ao salvar estado do splitter: %s", e)

    def focus_quick_search(self) -> None:
        """Foca o campo de busca rápida com o texto selecionado (chamado por atalhos globais Ctrl+L / F6)."""
        self.txt_quick_book.setFocus()
        self.txt_quick_book.selectAll()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Captura digitação direta na aba Bíblia para abrir o modal de busca rápida."""
        focused = self.focusWidget()
        if isinstance(focused, (QLineEdit, QDateEdit, QComboBox)):
            super().keyPressEvent(event)
            return

        text = event.text()
        # Se for caractere alfanumérico imprimível (incluindo B e W, e números para livros como 1Co)
        if text and (text.isalnum() or text in ("1", "2", "3")):
            self._open_quick_search_modal(initial_text=text)
            event.accept()
            return

        super().keyPressEvent(event)

    def _open_quick_search_modal(self, initial_text: str = "") -> None:
        if not self._current_version:
            return

        modal = BibleQuickSearchModal(
            self.bible_service,
            self._current_version.id,
            initial_text=initial_text,
            parent=self,
        )
        modal.reference_confirmed.connect(self._on_modal_reference_confirmed)
        modal.exec()

    def _on_modal_reference_confirmed(self, book: BibleBook, chapter: int, verse: Optional[int]) -> None:
        self._select_book_in_ui(book)
        self._select_chapter(chapter)
        if verse is not None:
            self._highlight_verse_number(verse)
        else:
            if self.list_verses.count() > 0:
                self.list_verses.setCurrentRow(0)
                self._selected_verse_index = 0

        # Pré-seleciona e transfere o foco para a lista de versículos sem projetar
        self.list_verses.setFocus()

    def _connect_signals(self) -> None:
        self.projection_service.overlay_changed.connect(self._on_overlay_changed)

    def _on_overlay_changed(self, overlay: Optional[OverlayContent]) -> None:
        if overlay and overlay.tipo == OverlayType.BIBLE:
            self.lbl_footer_status.setText(f"Projetando: {overlay.titulo} (Esc para sair)")
            self.lbl_footer_status.setStyleSheet("color: #4caf50; font-weight: bold; font-size: 11px;")
        else:
            self.lbl_footer_status.setText("Pronto")
            self.lbl_footer_status.setStyleSheet("color: #888899; font-size: 11px;")

    def _seed_sample_verses_if_empty(self) -> None:
        try:
            counts = install_embedded_bibles()
            if counts:
                return
        except Exception as e:
            logger.warning("Falha ao sincronizar semente bíblica: %s", e)

    def _load_versions(self) -> None:
        self.combo_version.clear()
        versions = self.bible_service.list_versions()
        for v in versions:
            self.combo_version.addItem(f"{v.nome} ({v.sigla})", v)
        if self.combo_version.count() > 0:
            self.combo_version.setCurrentIndex(0)
            self._on_version_changed()

    def _on_version_changed(self) -> None:
        self._current_version = self.combo_version.currentData()
        if not self._current_version:
            return
        self._load_books()

    def _load_books(self) -> None:
        self.list_books_vt.clear()
        self.list_books_nt.clear()
        self._clear_chapters_grid()
        self.list_verses.clear()

        if not self._current_version:
            return

        books = self.bible_service.list_books(self._current_version.id)
        for b in books:
            item = QListWidgetItem(f"{b.abreviacao} - {b.nome}")
            item.setData(Qt.UserRole, b)
            if b.testamento == "VT":
                self.list_books_vt.addItem(item)
            else:
                self.list_books_nt.addItem(item)

        # Seleciona o primeiro livro por padrão se nada estiver selecionado
        if self.list_books_vt.count() > 0:
            self.list_books_vt.setCurrentRow(0)
            self._on_book_selected(self.list_books_vt.item(0), "vt")

    def _on_book_selected(self, item: QListWidgetItem, source: str) -> None:
        if not item:
            return
        book: BibleBook = item.data(Qt.UserRole)
        self._current_book = book

        if source == "vt":
            self.list_books_nt.clearSelection()
        else:
            self.list_books_vt.clearSelection()

        self._load_chapters_for_book(book)

    def _load_chapters_for_book(self, book: BibleBook, auto_select_chapter: int = 1) -> None:
        """Carrega a grade de capítulos dinamicamente para caber sem rolagem, inclusive Salmos 150."""
        self._clear_chapters_grid()
        self.list_verses.clear()

        total_chaps = self.bible_service.repo.get_book_chapters_count(book.id)
        self.lbl_chaps_title.setText(f"Capítulos ({total_chaps})")

        # Ajuste dinâmico de colunas e botões para caber perfeitamente na vertical
        if total_chaps > 60:
            columns = 10
            btn_w, btn_h = 28, 23
            font_sz = 9
        elif total_chaps > 30:
            columns = 6
            btn_w, btn_h = 34, 28
            font_sz = 10
        else:
            columns = 5
            btn_w, btn_h = 38, 30
            font_sz = 11

        self._chapter_buttons = []

        for ch in range(1, total_chaps + 1):
            btn = QPushButton(str(ch))
            btn.setFixedSize(btn_w, btn_h)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setProperty("chapter_num", ch)
            btn.setProperty("font_sz", font_sz)
            btn.clicked.connect(lambda checked=False, c=ch: self._on_chapter_button_clicked(c))
            self._chapter_buttons.append(btn)

            row = (ch - 1) // columns
            col = (ch - 1) % columns
            self.grid_chaps.addWidget(btn, row, col)

        self._select_chapter(auto_select_chapter)

    def _clear_chapters_grid(self) -> None:
        while self.grid_chaps.count():
            child = self.grid_chaps.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self._chapter_buttons = []

    def _select_chapter(self, chapter: int) -> None:
        self._current_chapter = chapter
        for btn in self._chapter_buttons:
            c_val = btn.property("chapter_num")
            font_sz = btn.property("font_sz") or 10
            if c_val == chapter:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: #2563eb;
                        color: #ffffff;
                        font-weight: bold;
                        font-size: {font_sz}px;
                        border-radius: 3px;
                        padding: 0px;
                    }}
                """)
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        font-size: {font_sz}px;
                        border-radius: 3px;
                        padding: 0px;
                    }}
                """)

        self._load_verses_for_chapter(self._current_book, chapter)

    def _on_chapter_button_clicked(self, chapter: int) -> None:
        self._select_chapter(chapter)
        self.txt_quick_chapter.setText(str(chapter))

    def _load_verses_for_chapter(self, book: BibleBook, chapter: int) -> None:
        self.list_verses.clear()
        if not book:
            return

        self.lbl_verses_title.setText(f"Versículos — {book.nome} {chapter}")
        self._current_verses = self.bible_service.list_verses(book.id, chapter)

        for verse in self._current_verses:
            item = QListWidgetItem(f"{verse.versiculo}  {verse.texto}")
            item.setData(Qt.UserRole, verse)
            self.list_verses.addItem(item)

        if self.list_verses.count() > 0:
            self.list_verses.setCurrentRow(0)
            self._selected_verse_index = 0

    def _on_verse_clicked(self, item: QListWidgetItem) -> None:
        self._selected_verse_index = self.list_verses.row(item)

    def _on_verse_double_clicked(self, item: QListWidgetItem) -> None:
        self._selected_verse_index = self.list_verses.row(item)
        self._on_project_verse()

    def _on_project_verse(self) -> None:
        selected_items = self.list_verses.selectedItems()
        if len(selected_items) > 1:
            verses: List[BibleVerse] = [item.data(Qt.UserRole) for item in selected_items if item.data(Qt.UserRole)]
            if verses:
                verses.sort(key=lambda v: v.versiculo)
                self.bible_service.project_verses(verses)
                self.refresh_history_chips()
                return

        if self._selected_verse_index < 0 or not self._current_verses:
            return
        verse = self._current_verses[self._selected_verse_index]
        self.bible_service.project_verse(verse)
        self.refresh_history_chips()

    def navigate_verse(self, direction: int) -> bool:
        """Navega para o próximo (+1) ou anterior (-1) versículo do capítulo ativo."""
        if not self._current_verses:
            return False

        target = self._selected_verse_index + direction
        if target < 0 or target >= len(self._current_verses):
            return False

        self._selected_verse_index = target
        self.list_verses.setCurrentRow(target)
        self._on_project_verse()
        return True

    # ---------------- BUSCA RÁPIDA POR TECLADO E AVANÇO AUTOMÁTICO ----------------
    def _on_quick_book_text_changed(self, text: str) -> None:
        self._book_timer.stop()
        self._pending_exact_book = None

        query = text.strip()
        if not query or not self._current_version:
            self._reset_book_filter()
            return

        # 1. Linha única com capítulo/versículo (ex: 'jo 3 16', '1co 13:4', 'sl 23')
        ref_pattern = re.compile(r"^(.*?)(?:\s+(\d+)(?:[:.\s](\d+))?)?$")
        match = ref_pattern.match(query)
        if match and match.group(2):
            book_str = match.group(1).strip()
            chap_str = match.group(2)
            verse_str = match.group(3)

            book = self.bible_service.find_book(self._current_version.id, book_str)
            if book:
                self._select_book_in_ui(book)
                self.txt_quick_chapter.blockSignals(True)
                self.txt_quick_chapter.setText(chap_str)
                self.txt_quick_chapter.blockSignals(False)

                chap_num = int(chap_str)
                self._select_chapter(chap_num)

                if verse_str:
                    self.txt_quick_verse.blockSignals(True)
                    self.txt_quick_verse.setText(verse_str)
                    self.txt_quick_verse.blockSignals(False)
                    v_num = int(verse_str)
                    self._highlight_verse_number(v_num)
                return

        # 2. Filtragem e contagem de correspondências em tempo real
        vt_matches = []
        for i in range(self.list_books_vt.count()):
            item = self.list_books_vt.item(i)
            b: BibleBook = item.data(Qt.UserRole)
            matches = self._book_matches_query(b, query)
            item.setHidden(not matches)
            if matches:
                vt_matches.append((item, b, "vt"))

        nt_matches = []
        for i in range(self.list_books_nt.count()):
            item = self.list_books_nt.item(i)
            b: BibleBook = item.data(Qt.UserRole)
            matches = self._book_matches_query(b, query)
            item.setHidden(not matches)
            if matches:
                nt_matches.append((item, b, "nt"))

        total_visible = len(vt_matches) + len(nt_matches)

        # Destacar visualmente na lista o primeiro candidato
        if vt_matches:
            self.list_books_vt.setCurrentItem(vt_matches[0][0])
        elif nt_matches:
            self.list_books_nt.setCurrentItem(nt_matches[0][0])

        clean_q = query.lower().replace(" ", "")

        # Regra Item 2: Nunca avançar com menos de 2 caracteres
        if len(clean_q) < 2:
            return

        # Avançar imediatamente se só resta 1 único candidato com >= 2 caracteres
        if total_visible == 1:
            match_book = vt_matches[0][1] if vt_matches else nt_matches[0][1]
            self._select_book_in_ui(match_book)
            self.txt_quick_chapter.setFocus()
            self.txt_quick_chapter.selectAll()
            return

        # Se houver correspondência exata de sigla/apelido (ex: 'jo') mas ainda houver outros candidatos
        exact_book = self.bible_service.find_book(self._current_version.id, query)
        if exact_book:
            self._pending_exact_book = exact_book
            # Timer de 600ms para avançar automaticamente se o usuário parar de digitar
            self._book_timer.start(600)

    def _on_book_timer_timeout(self) -> None:
        """Avança para o livro com sigla exata após ~600ms de inatividade."""
        if self._pending_exact_book:
            self._select_book_in_ui(self._pending_exact_book)
            self.txt_quick_chapter.setFocus()
            self.txt_quick_chapter.selectAll()
            self._pending_exact_book = None

    def _on_quick_book_space_or_digit(self, char: str) -> None:
        """Ao digitar espaço ou dígito, se houver livro exato pendente, confirma imediatamente."""
        if self._pending_exact_book:
            self._book_timer.stop()
            book = self._pending_exact_book
            self._pending_exact_book = None
            self._select_book_in_ui(book)
            self.txt_quick_chapter.setFocus()
            if char.isdigit():
                self.txt_quick_chapter.setText(char)
            else:
                self.txt_quick_chapter.selectAll()

    def _on_quick_book_confirmed(self) -> None:
        """Enter ou Tab no campo de livro confirma o livro exato ou primeiro visível."""
        self._book_timer.stop()
        if self._pending_exact_book:
            self._select_book_in_ui(self._pending_exact_book)
            self.txt_quick_chapter.setFocus()
            self.txt_quick_chapter.selectAll()
            self._pending_exact_book = None
            return

        for i in range(self.list_books_vt.count()):
            item = self.list_books_vt.item(i)
            if not item.isHidden():
                self._select_book_in_ui(item.data(Qt.UserRole))
                self.txt_quick_chapter.setFocus()
                self.txt_quick_chapter.selectAll()
                return

        for i in range(self.list_books_nt.count()):
            item = self.list_books_nt.item(i)
            if not item.isHidden():
                self._select_book_in_ui(item.data(Qt.UserRole))
                self.txt_quick_chapter.setFocus()
                self.txt_quick_chapter.selectAll()
                return

    def _book_matches_query(self, book: BibleBook, query: str) -> bool:
        q = query.lower().strip()
        q_no_space = q.replace(" ", "")
        abbr_clean = book.abreviacao.lower().replace(" ", "")
        nome_clean = book.nome.lower().replace(" ", "")

        if q_no_space in abbr_clean or q_no_space in nome_clean or q in book.nome.lower():
            return True
        return False

    def _reset_book_filter(self) -> None:
        for i in range(self.list_books_vt.count()):
            self.list_books_vt.item(i).setHidden(False)
        for i in range(self.list_books_nt.count()):
            self.list_books_nt.item(i).setHidden(False)

    def _select_book_in_ui(self, book: BibleBook) -> None:
        self._current_book = book
        if book.testamento == "VT":
            for i in range(self.list_books_vt.count()):
                b: BibleBook = self.list_books_vt.item(i).data(Qt.UserRole)
                if b.id == book.id:
                    self.list_books_vt.setCurrentRow(i)
                    self._on_book_selected(self.list_books_vt.item(i), "vt")
                    break
        else:
            for i in range(self.list_books_nt.count()):
                b: BibleBook = self.list_books_nt.item(i).data(Qt.UserRole)
                if b.id == book.id:
                    self.list_books_nt.setCurrentRow(i)
                    self._on_book_selected(self.list_books_nt.item(i), "nt")
                    break

    def _on_quick_chapter_text_changed(self, text: str) -> None:
        if not text.strip().isdigit() or not self._current_book:
            return

        c_num = int(text.strip())
        total_chaps = self.bible_service.repo.get_book_chapters_count(self._current_book.id)

        if 1 <= c_num <= total_chaps:
            self._select_chapter(c_num)

            # Pula para Versículo automaticamente quando o número não puder ser maior (ex: 6 em 50 capítulos)
            if (c_num * 10) > total_chaps:
                self.txt_quick_verse.setFocus()
                self.txt_quick_verse.selectAll()

    def _on_quick_verse_confirmed(self) -> None:
        """Enter no campo de versículo: primeiro seleciona, segundo projeta (suporta intervalo ex: 16-18)."""
        v_text = self.txt_quick_verse.text().strip()
        range_match = re.match(r"^(\d+)\s*(?:-|a|à|até)\s*(\d+)$", v_text, re.IGNORECASE)
        if range_match:
            v_start = int(range_match.group(1))
            v_end = int(range_match.group(2))
            if v_start > v_end:
                v_start, v_end = v_end, v_start

            selected_verses: List[BibleVerse] = []
            self.list_verses.clearSelection()
            for idx in range(self.list_verses.count()):
                item = self.list_verses.item(idx)
                verse: BibleVerse = item.data(Qt.UserRole)
                if verse and v_start <= verse.versiculo <= v_end:
                    item.setSelected(True)
                    selected_verses.append(verse)
            if selected_verses:
                self.bible_service.project_verses(selected_verses)
                self.refresh_history_chips()
            return

        if not v_text.isdigit():
            self._on_project_verse()
            return

        v_num = int(v_text)
        current_selected = -1
        if 0 <= self._selected_verse_index < len(self._current_verses):
            current_selected = self._current_verses[self._selected_verse_index].versiculo

        if current_selected == v_num:
            self._on_project_verse()
        else:
            self._highlight_verse_number(v_num)

    def _highlight_verse_number(self, verse_num: int) -> None:
        for idx in range(self.list_verses.count()):
            verse: BibleVerse = self.list_verses.item(idx).data(Qt.UserRole)
            if verse.versiculo == verse_num:
                self.list_verses.setCurrentRow(idx)
                self._selected_verse_index = idx
                self.list_verses.scrollToItem(self.list_verses.item(idx))
                break

    # ---------------- CONTROLE DE FONTES (20 A 150 PT, PASSO 4 PT) ----------------
    def _on_font_minus(self) -> None:
        new_size = max(MIN_FONT_SIZE, self._font_size - FONT_SIZE_STEP)
        self._apply_font_size(new_size)

    def _on_font_plus(self) -> None:
        new_size = min(MAX_FONT_SIZE, self._font_size + FONT_SIZE_STEP)
        self._apply_font_size(new_size)

    def _on_font_reset(self) -> None:
        self._apply_font_size(DEFAULT_BIBLE_FONT_SIZE)

    def _apply_font_size(self, size: int) -> None:
        self._font_size = size
        self.settings_repo.set_bible_font_size(size)
        self.lbl_font_val.setText(f"{size} pt")
        self.projection_service.refresh_projection()

    # ---------------- PLANO DE FUNDO (SEM EMOJIS) ----------------
    def _on_background_clicked(self) -> None:
        dlg = BackgroundDialog(
            target_type="bible",
            settings_repo=self.settings_repo,
            bg_repo=BackgroundRepository(),
            projection_service=self.projection_service,
            parent=self,
        )
        dlg.exec()

    # ---------------- IMPORTAÇÃO EXTERNA (SEM EMOJIS) ----------------
    def _on_import_external_clicked(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Importar Bíblia Externa",
            "",
            "Arquivos de Bíblia (*.sqlite *.json);;Bancos SQLite (*.sqlite *.db);;Arquivos JSON (*.json)",
        )
        if not file_path:
            return

        path = Path(file_path)
        sigla = path.stem.upper()[:10]
        nome = f"Bíblia {sigla}"

        try:
            if path.suffix.lower() == ".json":
                importer = JsonBibleImporter(self.bible_service.repo)
                importer.import_from_file(path, nome, sigla)
            elif path.suffix.lower() in [".sqlite", ".db"]:
                install_embedded_bibles(seed_path=path)
            else:
                QMessageBox.warning(self, "Formato Inválido", "Formato de arquivo não suportado.")
                return

            self._load_versions()
            QMessageBox.information(self, "Sucesso", f"Versão '{sigla}' importada com sucesso!")
        except Exception as e:
            logger.exception("Falha na importação de Bíblia externa:")
            QMessageBox.critical(self, "Erro na Importação", f"Não foi possível importar a Bíblia: {e}")

    # ---------------- HISTÓRICO DE LEITURAS (CHIPS) ----------------
    def _on_history_date_changed(self, qdate: QDate) -> None:
        self._selected_date = qdate.toString("yyyy-MM-dd")
        self.refresh_history_chips()

    def _on_today_history_clicked(self) -> None:
        self.date_picker.setDate(QDate.currentDate())

    def refresh_history_chips(self) -> None:
        while self.layout_chips.count() > 1:
            child = self.layout_chips.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        entries = self.bible_service.list_history_for_date(self._selected_date)
        for entry in entries:
            chip = HistoryChipButton(entry)
            chip.chip_clicked.connect(self._on_chip_clicked)
            self.layout_chips.insertWidget(self.layout_chips.count() - 1, chip)

    def _on_chip_clicked(self, entry: BibleHistoryEntry) -> None:
        for idx in range(self.combo_version.count()):
            v: BibleVersion = self.combo_version.itemData(idx)
            if v and v.id == entry.versao_id:
                if self.combo_version.currentIndex() != idx:
                    self.combo_version.setCurrentIndex(idx)
                break

        # Procura e seleciona o livro
        book = self.bible_service.repo.get_book_by_id(entry.livro_id)
        if book:
            self._select_book_in_ui(book)
            self._select_chapter(entry.capitulo)
            self._highlight_verse_number(entry.versiculo_fim)

    def _on_clear_history_clicked(self) -> None:
        reply = QMessageBox.question(
            self,
            "Limpar Histórico",
            f"Deseja realmente limpar o histórico de leituras de {self._selected_date}?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.bible_service.clear_history_for_date(self._selected_date)
            self.refresh_history_chips()
