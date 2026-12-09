"""Página de consulta bíblica, histórico de leituras do dia (chips) e projeção em overlay."""
from __future__ import annotations

import datetime
import logging
import re
from pathlib import Path
from typing import Optional, List

from PySide6.QtCore import Qt, QDate, QEvent, QSize, Signal, QByteArray
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QComboBox,
    QLineEdit,
    QTextEdit,
    QAbstractSpinBox,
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
    CONFIG_KEY_THEME_MODE,
    DEFAULT_BIBLE_FONT_SIZE,
    DEFAULT_THEME_MODE,
    MIN_FONT_SIZE,
    MAX_FONT_SIZE,
    FONT_SIZE_STEP,
)
from app.ui.icons_lucide import lucide_icon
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
from app.ui.widgets.flow_layout import FlowLayout, create_toolbar_group

logger = logging.getLogger("tcult.bible_page")

CONFIG_KEY_BIBLE_SPLITTER = "bible_splitter_state"
CONFIG_KEY_ALT_ODD_VERSION = "bible_alt_odd_version_sigla"
CONFIG_KEY_ALT_EVEN_VERSION = "bible_alt_even_version_sigla"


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
        self._alternating_mode: bool = False
        self._odd_version: Optional[BibleVersion] = None
        self._even_version: Optional[BibleVersion] = None
        self._current_book: Optional[BibleBook] = None
        self._current_chapter: int = 1
        self._current_verses: List[BibleVerse] = []
        self._selected_verse_index: int = -1
        self._chapter_buttons: List[QPushButton] = []
        self._font_size: int = self.settings_repo.get_bible_font_size()
        self._modal_open: bool = False

        self._init_ui()
        self._seed_sample_verses_if_empty()
        self._load_versions()
        self.refresh_history_chips()
        self._connect_signals()

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(6)

        # 1. Faixa Superior: Histórico de Leituras por Data com Chips (sem emojis)
        history_box = QFrame()
        history_box.setObjectName("bible_history_box")
        history_box.setStyleSheet("""
            #bible_history_box {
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
        lbl_hist.setStyleSheet("font-weight: bold; color: #2563eb; font-size: 11px; border: none; background: transparent;")
        hist_top_row.addWidget(lbl_hist)

        self.date_picker = QDateEdit()
        self.date_picker.setCalendarPopup(True)
        self.date_picker.setDate(QDate.currentDate())
        self.date_picker.setMinimumWidth(118)
        self.date_picker.dateChanged.connect(self._on_history_date_changed)
        hist_top_row.addWidget(self.date_picker)

        self.btn_today_history = QPushButton("Hoje")
        self.btn_today_history.setProperty("tipo", "neutro")
        self.btn_today_history.clicked.connect(self._on_today_history_clicked)
        hist_top_row.addWidget(self.btn_today_history)

        self.btn_clear_history = QPushButton("Limpar dia")
        self.btn_clear_history.setProperty("tipo", "perigo")
        self.btn_clear_history.clicked.connect(self._on_clear_history_clicked)
        hist_top_row.addWidget(self.btn_clear_history)

        hist_top_row.addStretch(1)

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

        # 2. Barra de Ferramentas Responsiva (quebra automaticamente em telas menores sem cortar botões)
        tools_bar = FlowLayout(h_spacing=8, v_spacing=6)

        # Seletor de Versão (ocultado no modo Leitura Alternada para evitar confusão)
        self.lbl_version = QLabel("Versão:")
        self.combo_version = QComboBox()
        self.combo_version.setMinimumWidth(210)
        self.combo_version.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.combo_version.currentIndexChanged.connect(self._on_version_changed)
        self.version_group = create_toolbar_group(self.lbl_version, self.combo_version, spacing=6, parent=self)
        tools_bar.addWidget(self.version_group)

        # Botão Leitura Alternada (Ímpares = Dirigente / Pares = Congregação)
        self.btn_alternating = QPushButton("Leitura alternada")
        self.btn_alternating.setProperty("tipo", "neutro")
        self.btn_alternating.setCheckable(True)
        self.btn_alternating.setCursor(Qt.PointingHandCursor)
        self.btn_alternating.setToolTip(
            "Alterna automaticamente entre duas versões da Bíblia:\n"
            "Versículos ímpares (Dirigente) e versículos pares (Congregação)."
        )
        self.btn_alternating.setStyleSheet("""
            QPushButton:checked {
                background-color: #2563eb;
                color: #ffffff;
                border: 1px solid #2563eb;
                font-weight: 600;
            }
        """)
        self.btn_alternating.toggled.connect(self._on_alternating_toggled)
        tools_bar.addWidget(self.btn_alternating)

        # Controle agrupado de Fonte: [ - | 42 pt | + ] + Padrão
        font_stepper = QFrame(self)
        font_stepper.setObjectName("font_stepper")
        stepper_layout = QHBoxLayout(font_stepper)
        stepper_layout.setContentsMargins(2, 0, 2, 0)
        stepper_layout.setSpacing(0)

        self.btn_font_minus = QPushButton("")
        self.btn_font_minus.setToolTip(f"Diminuir tamanho da fonte (-{FONT_SIZE_STEP} pt)")
        self.btn_font_minus.setAutoRepeat(True)
        self.btn_font_minus.setAutoRepeatDelay(400)
        self.btn_font_minus.setAutoRepeatInterval(100)
        self.btn_font_minus.clicked.connect(self._on_font_minus)
        stepper_layout.addWidget(self.btn_font_minus)

        self.lbl_font_val = QLabel(f"{self._font_size} pt")
        self.lbl_font_val.setAlignment(Qt.AlignCenter)
        stepper_layout.addWidget(self.lbl_font_val)

        self.btn_font_plus = QPushButton("")
        self.btn_font_plus.setToolTip(f"Aumentar tamanho da fonte (+{FONT_SIZE_STEP} pt)")
        self.btn_font_plus.setAutoRepeat(True)
        self.btn_font_plus.setAutoRepeatDelay(400)
        self.btn_font_plus.setAutoRepeatInterval(100)
        self.btn_font_plus.clicked.connect(self._on_font_plus)
        stepper_layout.addWidget(self.btn_font_plus)

        self.btn_font_reset = QPushButton("Padrão")
        self.btn_font_reset.setProperty("tipo", "neutro")
        self.btn_font_reset.setToolTip(f"Restaura o tamanho padrão ({DEFAULT_BIBLE_FONT_SIZE} pt)")
        self.btn_font_reset.clicked.connect(self._on_font_reset)

        font_group = create_toolbar_group(
            font_stepper,
            self.btn_font_reset,
            spacing=6,
            parent=self,
        )
        tools_bar.addWidget(font_group)

        # Botão Plano de Fundo
        self.btn_background = QPushButton("Fundo")
        self.btn_background.setProperty("tipo", "neutro")
        self.btn_background.clicked.connect(self._on_background_clicked)
        tools_bar.addWidget(self.btn_background)

        # Botão Importar Externa (discreto)
        self.btn_import_external = QPushButton("Importar Bíblia")
        self.btn_import_external.setProperty("tipo", "discreto")
        self.btn_import_external.clicked.connect(self._on_import_external_clicked)
        tools_bar.addWidget(self.btn_import_external)

        # Botão Projetar Versículo (único destaque azul da barra)
        self.btn_project = QPushButton("Projetar versículo")
        self.btn_project.setProperty("tipo", "primario")
        self.btn_project.clicked.connect(self._on_project_verse)
        tools_bar.addWidget(self.btn_project)

        main_layout.addLayout(tools_bar)

        # 2b. Faixa de Configuração da Leitura Alternada (visível apenas quando ativada)
        self.alternating_bar = QFrame()
        self.alternating_bar.setObjectName("bible_alternating_bar")
        self.alternating_bar.setStyleSheet("""
            #bible_alternating_bar {
                background-color: rgba(37, 99, 235, 0.08);
                border: 1px solid rgba(37, 99, 235, 0.35);
                border-radius: 6px;
            }
        """)
        alt_layout = FlowLayout(self.alternating_bar, margin=0, h_spacing=10, v_spacing=6)
        alt_layout.setContentsMargins(10, 6, 10, 6)

        lbl_alt_title = QLabel("Leitura Alternada:")
        lbl_alt_title.setStyleSheet("font-weight: bold; color: #2563eb; border: none; background: transparent;")
        alt_layout.addWidget(lbl_alt_title)

        lbl_odd = QLabel("Ímpares (Dirigente):")
        lbl_odd.setStyleSheet("font-weight: 600; border: none; background: transparent;")
        self.combo_odd_version = QComboBox()
        self.combo_odd_version.setMinimumWidth(190)
        self.combo_odd_version.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.combo_odd_version.currentIndexChanged.connect(self._on_alternating_versions_changed)
        alt_layout.addWidget(create_toolbar_group(lbl_odd, self.combo_odd_version, spacing=6, parent=self.alternating_bar))

        lbl_even = QLabel("Pares (Congregação):")
        lbl_even.setStyleSheet("font-weight: 600; border: none; background: transparent;")
        self.combo_even_version = QComboBox()
        self.combo_even_version.setMinimumWidth(190)
        self.combo_even_version.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.combo_even_version.currentIndexChanged.connect(self._on_alternating_versions_changed)
        alt_layout.addWidget(create_toolbar_group(lbl_even, self.combo_even_version, spacing=6, parent=self.alternating_bar))

        self.btn_swap_alternating = QPushButton("Inverter")
        self.btn_swap_alternating.setProperty("tipo", "neutro")
        self.btn_swap_alternating.setCursor(Qt.PointingHandCursor)
        self.btn_swap_alternating.setToolTip("Trocar as versões entre Ímpares (Dirigente) e Pares (Congregação)")
        self.btn_swap_alternating.clicked.connect(self._on_swap_alternating_versions)
        alt_layout.addWidget(self.btn_swap_alternating)

        self.alternating_bar.setVisible(False)
        main_layout.addWidget(self.alternating_bar)

        current_theme = self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE)
        self.update_theme_icons(current_theme)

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

    def update_theme_icons(self, theme_mode: str) -> None:
        """Atualiza os ícones Lucide SVG da aba Bíblia conforme o tema ativo."""
        icon_color = "#e4e4e7" if theme_mode == "dark" else "#334155"
        muted_color = "#a1a1aa" if theme_mode == "dark" else "#475569"
        alt_color = "#ffffff" if self.btn_alternating.isChecked() else icon_color
        sz = QSize(15, 15)

        bindings = [
            (self.btn_clear_history, "eraser", muted_color),
            (self.btn_alternating, "arrow-left-right", alt_color),
            (self.btn_font_minus, "minus", icon_color),
            (self.btn_font_plus, "plus", icon_color),
            (self.btn_background, "image", icon_color),
            (self.btn_import_external, "upload", muted_color),
            (self.btn_project, "play", "#ffffff"),
            (self.btn_swap_alternating, "arrow-left-right", icon_color),
        ]
        for btn, name, color in bindings:
            btn.setIcon(lucide_icon(name, color=color, size=15))
            btn.setIconSize(sz)

    def _on_splitter_moved(self, pos: int, index: int) -> None:
        try:
            state_hex = bytes(self.splitter.saveState().toHex()).decode("utf-8")
            self.settings_repo.set(CONFIG_KEY_BIBLE_SPLITTER, state_hex)
        except Exception as e:
            logger.debug("Falha ao salvar estado do splitter: %s", e)

    def focus_quick_search(self) -> None:
        """Abre o modal de busca rápida limpo (chamado por atalhos globais Ctrl+L / F6)."""
        self.open_quick_search_modal(initial_text="")

    def _should_trigger_direct_search(self, event: QKeyEvent) -> Optional[str]:
        """Verifica se a tecla pressionada deve abrir o modal de busca rápida bíblica."""
        if self._modal_open or not self.isVisible():
            return None
        if QApplication.activeModalWidget() is not None:
            return None
        win = self.window()
        if win is not None and not win.isActiveWindow():
            return None

        modifiers = event.modifiers()
        if modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier):
            return None

        focused = QApplication.focusWidget()
        if isinstance(focused, (QLineEdit, QTextEdit, QDateEdit, QAbstractSpinBox, QComboBox)):
            return None

        text = event.text()
        if text and len(text) == 1 and (text.isalpha() or text in ("1", "2", "3")):
            return text
        return None

    def eventFilter(self, obj, event) -> bool:
        """Intercepta digitação direta sempre que a aba Bíblia estiver ativa (mesmo com foco na barra de abas)."""
        if event.type() == QEvent.KeyPress:
            if isinstance(obj, QWidget) and obj.window() is self.window():
                initial = self._should_trigger_direct_search(event)
                if initial:
                    self.open_quick_search_modal(initial_text=initial)
                    event.accept()
                    return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Captura digitação direta na aba Bíblia para abrir o modal de busca rápida."""
        initial = self._should_trigger_direct_search(event)
        if initial:
            self.open_quick_search_modal(initial_text=initial)
            event.accept()
            return
        super().keyPressEvent(event)

    def open_quick_search_modal(self, initial_text: str = "") -> None:
        """Abre sempre um modal de busca bíblica limpo, opcionalmente já com a 1ª tecla digitada."""
        if self._modal_open or not self._current_version:
            return

        self._modal_open = True
        try:
            modal = BibleQuickSearchModal(
                self.bible_service,
                self._current_version.id,
                initial_text=initial_text,
                parent=self,
            )
            self._last_quick_search_modal = modal
            modal.reference_confirmed.connect(
                lambda book, chap, verse, m=modal: self._on_modal_reference_confirmed(
                    book, chap, verse, m.selected_verse_end
                )
            )
            modal.exec()
        finally:
            self._modal_open = False

    def _open_quick_search_modal(self, initial_text: str = "") -> None:
        self.open_quick_search_modal(initial_text=initial_text)

    def _on_modal_reference_confirmed(
        self,
        book: BibleBook,
        chapter: int,
        verse: Optional[int],
        verse_end: Optional[int] = None,
    ) -> None:
        self._select_book_in_ui(book)
        self._select_chapter(chapter)
        if verse is not None and verse_end is not None and verse_end > verse:
            self._highlight_verse_range(verse, verse_end)
        elif verse is not None:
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
        # Evita revalidar as 4 Bíblias no startup se o main.py já garantiu versões instaladas
        if self.bible_service.list_versions():
            return
        try:
            counts = install_embedded_bibles()
            if counts:
                return
        except Exception as e:
            logger.warning("Falha ao sincronizar semente bíblica: %s", e)

    def _load_versions(self) -> None:
        self.combo_version.blockSignals(True)
        self.combo_odd_version.blockSignals(True)
        self.combo_even_version.blockSignals(True)
        try:
            self.combo_version.clear()
            self.combo_odd_version.clear()
            self.combo_even_version.clear()
            versions = self.bible_service.list_versions()
            for v in versions:
                label = f"{v.nome} ({v.sigla})"
                self.combo_version.addItem(label, v)
                self.combo_odd_version.addItem(label, v)
                self.combo_even_version.addItem(label, v)

            if self.combo_version.count() > 0:
                self.combo_version.setCurrentIndex(0)

            # Restaura a última dupla configurada na Leitura Alternada (ou padrão 0 e 1)
            saved_odd = (self.settings_repo.get(CONFIG_KEY_ALT_ODD_VERSION, "") or "").upper()
            saved_even = (self.settings_repo.get(CONFIG_KEY_ALT_EVEN_VERSION, "") or "").upper()

            odd_idx = 0
            even_idx = 1 if len(versions) > 1 else 0
            for idx, v in enumerate(versions):
                if saved_odd and v.sigla.upper() == saved_odd:
                    odd_idx = idx
                if saved_even and v.sigla.upper() == saved_even:
                    even_idx = idx

            if self.combo_odd_version.count() > 0:
                self.combo_odd_version.setCurrentIndex(odd_idx)
                self._odd_version = self.combo_odd_version.currentData()
            if self.combo_even_version.count() > 0:
                self.combo_even_version.setCurrentIndex(even_idx)
                self._even_version = self.combo_even_version.currentData()
        finally:
            self.combo_version.blockSignals(False)
            self.combo_odd_version.blockSignals(False)
            self.combo_even_version.blockSignals(False)

        if self.combo_version.count() > 0:
            self._on_version_changed()

    def _on_version_changed(self) -> None:
        self._current_version = self.combo_version.currentData()
        if not self._current_version:
            return
        self._load_books()

    def _on_alternating_toggled(self, checked: bool) -> None:
        self._alternating_mode = bool(checked)
        self.version_group.setVisible(not self._alternating_mode)
        self.lbl_version.setVisible(not self._alternating_mode)
        self.combo_version.setVisible(not self._alternating_mode)
        self.alternating_bar.setVisible(self._alternating_mode)
        self.update_theme_icons(self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE))

        if self._current_book:
            prev_verse_num = self._get_selected_verse_number()
            self._load_verses_for_chapter(self._current_book, self._current_chapter, preserve_verse=prev_verse_num)

    def _on_alternating_versions_changed(self) -> None:
        self._odd_version = self.combo_odd_version.currentData()
        self._even_version = self.combo_even_version.currentData()

        if self._odd_version:
            self.settings_repo.set(CONFIG_KEY_ALT_ODD_VERSION, self._odd_version.sigla)
        if self._even_version:
            self.settings_repo.set(CONFIG_KEY_ALT_EVEN_VERSION, self._even_version.sigla)

        if self._alternating_mode and self._current_book:
            prev_verse_num = self._get_selected_verse_number()
            self._load_verses_for_chapter(self._current_book, self._current_chapter, preserve_verse=prev_verse_num)

    def _on_swap_alternating_versions(self) -> None:
        odd_idx = self.combo_odd_version.currentIndex()
        even_idx = self.combo_even_version.currentIndex()
        if odd_idx < 0 or even_idx < 0:
            return
        self.combo_odd_version.blockSignals(True)
        self.combo_even_version.blockSignals(True)
        try:
            self.combo_odd_version.setCurrentIndex(even_idx)
            self.combo_even_version.setCurrentIndex(odd_idx)
        finally:
            self.combo_odd_version.blockSignals(False)
            self.combo_even_version.blockSignals(False)
        self._on_alternating_versions_changed()

    def _get_selected_verse_number(self) -> Optional[int]:
        if 0 <= self._selected_verse_index < len(self._current_verses):
            return self._current_verses[self._selected_verse_index].versiculo
        return None

    def _resolve_role_label(self, verses: List[BibleVerse]) -> Optional[str]:
        """Retorna o rótulo discreto de leitura alternada (Dirigente / Congregação) ou None no modo normal."""
        if not self._alternating_mode or not verses:
            return None
        has_odd = any(v.versiculo % 2 == 1 for v in verses)
        has_even = any(v.versiculo % 2 == 0 for v in verses)
        if has_odd and has_even:
            return "Dirigente / Congregação"
        return "Dirigente" if has_odd else "Congregação"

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

    def _load_verses_for_chapter(
        self,
        book: BibleBook,
        chapter: int,
        preserve_verse: Optional[int] = None,
    ) -> None:
        self.list_verses.clear()
        if not book:
            return

        if (
            self._alternating_mode
            and self._odd_version
            and self._even_version
            and self._odd_version.id is not None
            and self._even_version.id is not None
        ):
            self.lbl_verses_title.setText(
                f"Versículos — {book.nome} {chapter} "
                f"(Alternada: {self._odd_version.sigla} / {self._even_version.sigla})"
            )
            self._current_verses = self.bible_service.get_alternating_verses(
                book.numero,
                chapter,
                self._odd_version.id,
                self._even_version.id,
            )
            for verse in self._current_verses:
                role = "Dirigente" if (verse.versiculo % 2 == 1) else "Congregação"
                sigla = verse.versao_sigla or ""
                prefix = f"[{role} · {sigla}]" if sigla else f"[{role}]"
                item = QListWidgetItem(f"{verse.versiculo}  {prefix}  {verse.texto}")
                item.setData(Qt.UserRole, verse)
                self.list_verses.addItem(item)
        else:
            self.lbl_verses_title.setText(f"Versículos — {book.nome} {chapter}")
            self._current_verses = self.bible_service.list_verses(book.id, chapter)

            for verse in self._current_verses:
                item = QListWidgetItem(f"{verse.versiculo}  {verse.texto}")
                item.setData(Qt.UserRole, verse)
                self.list_verses.addItem(item)

        if self.list_verses.count() > 0:
            if preserve_verse is not None:
                for idx, v in enumerate(self._current_verses):
                    if v.versiculo == preserve_verse:
                        self.list_verses.setCurrentRow(idx)
                        self._selected_verse_index = idx
                        self.list_verses.scrollToItem(self.list_verses.item(idx))
                        return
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
                self.bible_service.project_verses(verses, role_label=self._resolve_role_label(verses))
                self.refresh_history_chips()
                return

        if self._selected_verse_index < 0 or not self._current_verses:
            return
        verse = self._current_verses[self._selected_verse_index]
        self.bible_service.project_verse(verse, role_label=self._resolve_role_label([verse]))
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

    # ---------------- SELEÇÃO DE LIVRO E DESTAQUE DE VERSÍCULOS ----------------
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

    def _highlight_verse_number(self, verse_num: int) -> None:
        for idx in range(self.list_verses.count()):
            verse: BibleVerse = self.list_verses.item(idx).data(Qt.UserRole)
            if verse.versiculo == verse_num:
                self.list_verses.setCurrentRow(idx)
                self._selected_verse_index = idx
                self.list_verses.scrollToItem(self.list_verses.item(idx))
                break

    def _highlight_verse_range(self, v_start: int, v_end: int) -> None:
        self.list_verses.clearSelection()
        first_idx = -1
        for idx in range(self.list_verses.count()):
            item = self.list_verses.item(idx)
            verse: BibleVerse = item.data(Qt.UserRole)
            if verse and v_start <= verse.versiculo <= v_end:
                item.setSelected(True)
                if first_idx == -1:
                    first_idx = idx
        if first_idx >= 0:
            self._selected_verse_index = first_idx
            self.list_verses.scrollToItem(self.list_verses.item(first_idx))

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
