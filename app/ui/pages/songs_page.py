"""Página de músicas, repertório do dia e faixa de cards navegáveis de projeção."""
from __future__ import annotations

import datetime
import logging
from typing import Optional, List, Tuple

from PySide6.QtCore import Qt, QDate, QRectF, Signal, QSize
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QKeyEvent, QDropEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QMessageBox,
    QDialog,
    QTextEdit,
    QFormLayout,
    QDateEdit,
    QScrollArea,
    QFrame,
    QComboBox,
    QMenu,
    QCheckBox,
    QFileDialog,
    QStyle,
    QStyledItemDelegate,
)

from app.core.constants import (
    CONFIG_KEY_THEME_MODE,
    DEFAULT_SONG_FONT_SIZE,
    DEFAULT_THEME_MODE,
    MIN_FONT_SIZE,
    MAX_FONT_SIZE,
    FONT_SIZE_STEP,
)
from app.ui.icons_lucide import lucide_icon
from app.db.repositories.background_repo import BackgroundRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.models.projection import OverlayContent, OverlayType
from app.models.song import Song, SongStanza, SongCard, Repertoire, RepertoireItem
from app.services.song_service import SongService
from app.services.song_txt_parser import import_parsed_songs, parse_song_txt_file
from app.services.projection_service import ProjectionService
from app.ui.widgets.background_dialog import BackgroundDialog
from app.ui.widgets.flow_layout import FlowLayout, create_toolbar_group
from app.ui.widgets.new_song_choice_dialog import NewSongChoiceDialog
from app.ui.widgets.txt_import_dialogs import (
    DuplicateSongDialog,
    TxtImportInstructionsDialog,
    TxtImportPreviewDialog,
)
from app.ui.widgets.song_stats_dialog import SongStatsDialog
from app.ui.widgets.web_song_search_dialog import WebSongSearchDialog

logger = logging.getLogger("tcult.songs_page")

PLAYED_REPERTOIRE_BG_COLOR = QColor(34, 197, 94, 52)
PLAYED_REPERTOIRE_BORDER_COLOR = QColor(34, 197, 94, 135)


class PlayedRepertoireDelegate(QStyledItemDelegate):
    """Pinta destaque suave verde-menta nos itens do repertório marcados como tocados."""

    def paint(self, painter: QPainter, option, index) -> None:
        rep_item = index.data(Qt.UserRole)
        is_played = bool(rep_item and getattr(rep_item, "tocada", False))
        is_selected = bool(option.state & QStyle.State_Selected)

        if is_played and not is_selected:
            painter.save()
            painter.setRenderHint(QPainter.Antialiasing)
            rect = QRectF(option.rect).adjusted(1.0, 1.0, -1.0, -1.0)
            painter.setBrush(QBrush(PLAYED_REPERTOIRE_BG_COLOR))
            painter.setPen(QPen(PLAYED_REPERTOIRE_BORDER_COLOR, 1.0))
            painter.drawRoundedRect(rect, 4.0, 4.0)
            painter.restore()

        super().paint(painter, option, index)

        if is_played and is_selected:
            painter.save()
            painter.setRenderHint(QPainter.Antialiasing)
            rect = QRectF(option.rect).adjusted(1.0, 1.0, -1.0, -1.0)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(74, 222, 128), 1.8))
            painter.drawRoundedRect(rect, 4.0, 4.0)
            painter.restore()


class CatalogListWidget(QListWidget):
    """Lista do catálogo com captura de tecla Delete."""
    delete_pressed = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key_Delete:
            self.delete_pressed.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class RepertoireListWidget(QListWidget):
    """Lista do repertório com drag & drop interno e tecla Delete."""
    delete_pressed = Signal()
    items_reordered = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key_Delete:
            self.delete_pressed.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        super().dropEvent(event)
        self.items_reordered.emit()


class SongDialog(QDialog):
    """Diálogo para cadastro e edição de música com divisão por linha em branco e tipos de estrofe."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        song: Optional[Song] = None,
        prefill_title: str = "",
        prefill_author: str = "",
        prefill_lyrics: str = "",
        show_add_to_repertoire: bool = False,
    ):
        super().__init__(parent)
        self.song = song
        self.setWindowTitle("Editar Música / Hino" if song else "Cadastrar Nova Música / Hino")
        self.resize(550, 540)

        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.txt_title = QLineEdit()
        self.txt_title.setPlaceholderText("Ex: Grandioso És Tu")
        form.addRow("Título:", self.txt_title)

        self.txt_author = QLineEdit()
        self.txt_author.setPlaceholderText("Ex: Stuart K. Hine (opcional)")
        form.addRow("Autor:", self.txt_author)

        self.txt_tone = QLineEdit()
        self.txt_tone.setPlaceholderText("Ex: G, D, Bb (opcional)")
        form.addRow("Tom:", self.txt_tone)

        layout.addLayout(form)

        lbl_lyrics_desc = QLabel(
            "Letra da música (separe cada estrofe por uma linha em branco).\n"
            "Dica: inicie o parágrafo com [Refrão] ou [Ponte] para definir o tipo automaticamente."
        )
        lbl_lyrics_desc.setStyleSheet("color: #888899; font-size: 11px;")
        layout.addWidget(lbl_lyrics_desc)

        self.txt_lyrics = QTextEdit()
        self.txt_lyrics.setPlaceholderText(
            "Senhor meu Deus, quando eu maravilhado...\n\n"
            "[Refrão]\n"
            "Então minh'alma canta a Ti, Senhor: Grandioso és Tu!\n\n"
            "E quando penso que Jesus não poupou seu próprio Filho..."
        )
        layout.addWidget(self.txt_lyrics, stretch=1)

        self.chk_add_to_repertoire = QCheckBox("Adicionar também ao repertório do dia")
        self.chk_add_to_repertoire.setVisible(show_add_to_repertoire)
        layout.addWidget(self.chk_add_to_repertoire)

        btn_row = QHBoxLayout()
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        btn_save = QPushButton("Salvar Alterações" if song else "Salvar Música")
        btn_save.setProperty("class", "btn-primary")
        btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(btn_save)

        layout.addLayout(btn_row)

        if song:
            self._populate(song)
        else:
            if prefill_title:
                self.txt_title.setText(prefill_title)
            if prefill_author:
                self.txt_author.setText(prefill_author)
            if prefill_lyrics:
                self.txt_lyrics.setPlainText(prefill_lyrics)

    def should_add_to_repertoire(self) -> bool:
        return self.chk_add_to_repertoire.isVisible() and self.chk_add_to_repertoire.isChecked()

    def _populate(self, song: Song) -> None:
        self.txt_title.setText(song.titulo or "")
        self.txt_author.setText(song.autor or "")
        self.txt_tone.setText(song.tom_opcional or "")
        lyrics_parts = []
        for st in (song.estrofes or []):
            if st.tipo == "refrão":
                lyrics_parts.append(f"[Refrão]\n{st.texto}")
            elif st.tipo == "ponte":
                lyrics_parts.append(f"[Ponte]\n{st.texto}")
            else:
                lyrics_parts.append(st.texto)
        self.txt_lyrics.setPlainText("\n\n".join(lyrics_parts))

    def _on_save(self) -> None:
        if not self.txt_title.text().strip():
            QMessageBox.warning(self, "Aviso", "Por favor, digite o título da música.")
            return
        if not self.txt_lyrics.toPlainText().strip():
            QMessageBox.warning(self, "Aviso", "Por favor, digite a letra da música.")
            return
        self.accept()

    def get_data(self) -> Tuple[str, Optional[str], Optional[str], List[Tuple[str, str]]]:
        title = self.txt_title.text().strip()
        author = self.txt_author.text().strip() or None
        tone = self.txt_tone.text().strip() or None

        raw_lyrics = self.txt_lyrics.toPlainText()
        blocks = [b.strip() for b in raw_lyrics.split("\n\n") if b.strip()]

        stanzas_typed = []
        for block in blocks:
            lower = block.lower()
            if lower.startswith("[refrão]") or lower.startswith("refrão"):
                clean = block.replace("[Refrão]", "").replace("[refrão]", "").replace("Refrão:", "").strip()
                stanzas_typed.append(("refrão", clean))
            elif lower.startswith("[ponte]") or lower.startswith("ponte"):
                clean = block.replace("[Ponte]", "").replace("[ponte]", "").replace("Ponte:", "").strip()
                stanzas_typed.append(("ponte", clean))
            else:
                stanzas_typed.append(("estrofe", block))

        return title, author, tone, stanzas_typed


class SongCardButton(QFrame):
    """Card clicável representando um slide de música na faixa de projeção (texto limpo)."""

    clicked = Signal(int)

    def __init__(self, card: SongCard, is_active: bool = False, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.card = card
        self.is_active = is_active
        self.setFixedSize(185, 120)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.ClickFocus)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(3)

        # Header do Card: limpo (apenas 'TÍTULO' para o primeiro card ou '# N' para estrofes)
        header_str = "TÍTULO" if card.tipo == "titulo" else f"#{card.ordem}"
        self.lbl_type = QLabel(header_str)
        layout.addWidget(self.lbl_type)

        # Corpo do Card (Limpo, sem rótulos de estrofe/refrão)
        text_preview = card.corpo if card.tipo != "titulo" else f"<b>{card.titulo}</b>"
        if card.tipo == "titulo" and card.autor:
            text_preview += f"\n<span style='font-size: 10px; opacity: 0.8;'>Autor: {card.autor}</span>"

        self.lbl_body = QLabel(text_preview)
        self.lbl_body.setWordWrap(True)
        self.lbl_body.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        layout.addWidget(self.lbl_body, stretch=1)

        self._update_style()

    def set_active(self, active: bool) -> None:
        self.is_active = active
        self._update_style()

    def _update_style(self) -> None:
        if self.is_active:
            self.setStyleSheet("""
                SongCardButton {
                    background-color: rgba(37, 99, 235, 0.16);
                    border: 2px solid #2563eb;
                    border-radius: 6px;
                }
            """)
            self.lbl_type.setStyleSheet("font-weight: bold; font-size: 10px; color: #2563eb;")
            self.lbl_body.setStyleSheet("font-size: 11px; font-weight: 500;")
        else:
            self.setStyleSheet("""
                SongCardButton {
                    background-color: transparent;
                    border: 1px solid rgba(140, 150, 170, 0.35);
                    border-radius: 6px;
                }
                SongCardButton:hover {
                    border-color: #2563eb;
                    background-color: rgba(37, 99, 235, 0.05);
                }
            """)
            self.lbl_type.setStyleSheet("font-weight: bold; font-size: 10px; color: #d97706;")
            self.lbl_body.setStyleSheet("font-size: 11px;")

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.card.ordem)


class SongsPage(QWidget):
    """Página de catálogo, repertório do dia e projeção de músicas com espaço maximizado."""

    def __init__(
        self,
        song_service: SongService,
        projection_service: ProjectionService,
        settings_repo: Optional[SettingsRepository] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.song_service = song_service
        self.projection_service = projection_service
        self.settings_repo = settings_repo or SettingsRepository()

        self._selected_date: str = datetime.date.today().isoformat()
        self._current_repertoire: Optional[Repertoire] = None
        self._current_song: Optional[Song] = None
        self._current_cards: List[SongCard] = []
        self._active_card_index: int = -1
        self._card_buttons: List[SongCardButton] = []
        self._font_size: int = self.settings_repo.get_song_font_size()

        self._init_ui()
        self._seed_sample_songs_if_empty()
        self.refresh_catalog()
        self.load_repertoire_for_date(self._selected_date)
        self._connect_signals()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(6)

        # 1. Barra de Topo Responsiva: Data do Repertório, Ações, Controles de Fonte e Fundo
        top_bar = FlowLayout(h_spacing=8, v_spacing=6)

        lbl_date = QLabel("Repertório:")
        lbl_date.setStyleSheet("font-weight: bold;")

        self.date_picker = QDateEdit()
        self.date_picker.setCalendarPopup(True)
        self.date_picker.setDate(QDate.currentDate())
        self.date_picker.setMinimumWidth(118)
        self.date_picker.dateChanged.connect(self._on_date_changed)

        self.btn_today = QPushButton("Hoje")
        self.btn_today.setProperty("tipo", "neutro")
        self.btn_today.clicked.connect(self._on_today_clicked)

        self.btn_copy_today = QPushButton("Copiar para hoje")
        self.btn_copy_today.setProperty("tipo", "neutro")
        self.btn_copy_today.setToolTip("Copia as músicas do repertório desta data para o repertório de hoje")
        self.btn_copy_today.clicked.connect(self._on_copy_to_today)

        repertoire_group = create_toolbar_group(
            lbl_date,
            self.date_picker,
            self.btn_today,
            self.btn_copy_today,
            spacing=6,
            parent=self,
        )
        top_bar.addWidget(repertoire_group)

        self.btn_new_song = QPushButton("Nova música")
        self.btn_new_song.setProperty("tipo", "neutro")
        self.btn_new_song.clicked.connect(self._on_new_song_clicked)
        top_bar.addWidget(self.btn_new_song)

        # Controle agrupado de Fonte: [ - | 46 pt | + ] + Padrão
        font_stepper = QFrame(self)
        font_stepper.setObjectName("font_stepper")
        stepper_layout = QHBoxLayout(font_stepper)
        stepper_layout.setContentsMargins(2, 0, 2, 0)
        stepper_layout.setSpacing(0)

        self.btn_font_minus = QPushButton("")
        self.btn_font_minus.setToolTip("Diminuir fonte (passo de 4 pt)")
        self.btn_font_minus.setAutoRepeat(True)
        self.btn_font_minus.setAutoRepeatDelay(400)
        self.btn_font_minus.setAutoRepeatInterval(80)
        self.btn_font_minus.clicked.connect(self._on_font_minus)
        stepper_layout.addWidget(self.btn_font_minus)

        self.lbl_font_val = QLabel(f"{self._font_size} pt")
        self.lbl_font_val.setAlignment(Qt.AlignCenter)
        stepper_layout.addWidget(self.lbl_font_val)

        self.btn_font_plus = QPushButton("")
        self.btn_font_plus.setToolTip("Aumentar fonte (passo de 4 pt)")
        self.btn_font_plus.setAutoRepeat(True)
        self.btn_font_plus.setAutoRepeatDelay(400)
        self.btn_font_plus.setAutoRepeatInterval(80)
        self.btn_font_plus.clicked.connect(self._on_font_plus)
        stepper_layout.addWidget(self.btn_font_plus)

        self.btn_font_reset = QPushButton("Padrão")
        self.btn_font_reset.setProperty("tipo", "neutro")
        self.btn_font_reset.setToolTip("Restaura o tamanho padrão (46 pt)")
        self.btn_font_reset.clicked.connect(self._on_font_reset)

        font_group = create_toolbar_group(
            font_stepper,
            self.btn_font_reset,
            spacing=6,
            parent=self,
        )
        top_bar.addWidget(font_group)

        # Botão Plano de Fundo
        self.btn_background = QPushButton("Fundo")
        self.btn_background.setProperty("tipo", "neutro")
        self.btn_background.clicked.connect(self._on_background_clicked)
        top_bar.addWidget(self.btn_background)

        # Botão Estatísticas (discreto)
        self.btn_stats = QPushButton("Estatísticas")
        self.btn_stats.setProperty("tipo", "discreto")
        self.btn_stats.setToolTip("Ver ranking das músicas mais tocadas por mês e por ano")
        self.btn_stats.clicked.connect(self._on_stats_clicked)
        top_bar.addWidget(self.btn_stats)

        main_layout.addLayout(top_bar)

        # 2. Três Colunas em Splitter (Aproveitamento Total de Altura e Largura)
        splitter = QSplitter(Qt.Horizontal, self)

        # ÁREA 1: Catálogo Geral
        area_cat = QWidget()
        l_cat = QVBoxLayout(area_cat)
        l_cat.setContentsMargins(0, 0, 0, 0)
        l_cat.setSpacing(6)

        lbl_cat_title = QLabel("Catálogo de Músicas")
        lbl_cat_title.setStyleSheet("font-weight: bold; font-size: 12px;")
        l_cat.addWidget(lbl_cat_title)

        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Buscar no catálogo...")
        self.txt_search.textChanged.connect(self._on_search_changed)
        l_cat.addWidget(self.txt_search)

        artist_filter_row = QHBoxLayout()
        artist_filter_row.setSpacing(6)
        lbl_artist_filter = QLabel("Artista:")
        lbl_artist_filter.setStyleSheet("font-size: 11px; font-weight: 600;")
        artist_filter_row.addWidget(lbl_artist_filter)

        self.combo_artist_filter = QComboBox()
        self.combo_artist_filter.addItem("Geral (Todos)", "")
        self.combo_artist_filter.setToolTip("Filtrar catálogo por artista ou exibir todas as músicas")
        self.combo_artist_filter.currentIndexChanged.connect(self._on_artist_filter_changed)
        artist_filter_row.addWidget(self.combo_artist_filter, stretch=1)
        l_cat.addLayout(artist_filter_row)

        self.list_catalog = CatalogListWidget()
        self.list_catalog.itemDoubleClicked.connect(self._on_catalog_double_clicked)
        self.list_catalog.delete_pressed.connect(self._on_delete_catalog_song)
        self.list_catalog.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_catalog.customContextMenuRequested.connect(self._show_catalog_context_menu)
        l_cat.addWidget(self.list_catalog, stretch=1)

        cat_buttons = QHBoxLayout()
        cat_buttons.setSpacing(6)

        self.btn_add_to_day = QPushButton("Adicionar ao dia")
        self.btn_add_to_day.setProperty("tipo", "primario")
        self.btn_add_to_day.clicked.connect(self._on_add_to_day_clicked)
        cat_buttons.addWidget(self.btn_add_to_day, stretch=1)

        self.btn_edit_song = QPushButton("")
        self.btn_edit_song.setProperty("tipo", "icone")
        self.btn_edit_song.setToolTip("Editar música selecionada")
        self.btn_edit_song.clicked.connect(self._on_edit_catalog_song)
        cat_buttons.addWidget(self.btn_edit_song)

        self.btn_delete_song = QPushButton("")
        self.btn_delete_song.setProperty("tipo", "icone-perigo")
        self.btn_delete_song.setToolTip("Excluir música selecionada do catálogo")
        self.btn_delete_song.clicked.connect(self._on_delete_catalog_song)
        cat_buttons.addWidget(self.btn_delete_song)

        l_cat.addLayout(cat_buttons)

        splitter.addWidget(area_cat)

        # ÁREA 2: Músicas do Dia (Repertório)
        area_rep = QWidget()
        l_rep = QVBoxLayout(area_rep)
        l_rep.setContentsMargins(0, 0, 0, 0)
        l_rep.setSpacing(6)

        self.lbl_rep_title = QLabel(f"Músicas do Dia ({self._selected_date})")
        self.lbl_rep_title.setStyleSheet("font-weight: bold; font-size: 12px; color: #2563eb;")
        l_rep.addWidget(self.lbl_rep_title)

        rep_tools = QHBoxLayout()
        rep_tools.setSpacing(6)
        self.btn_move_up = QPushButton("")
        self.btn_move_up.setProperty("tipo", "icone")
        self.btn_move_up.setToolTip("Subir música no repertório")
        self.btn_move_up.clicked.connect(self._on_move_up)
        rep_tools.addWidget(self.btn_move_up)

        self.btn_move_down = QPushButton("")
        self.btn_move_down.setProperty("tipo", "icone")
        self.btn_move_down.setToolTip("Descer música no repertório")
        self.btn_move_down.clicked.connect(self._on_move_down)
        rep_tools.addWidget(self.btn_move_down)

        rep_tools.addStretch(1)

        self.btn_clear_rep = QPushButton("Limpar")
        self.btn_clear_rep.setProperty("tipo", "perigo")
        self.btn_clear_rep.setToolTip("Limpar todo o repertório do dia")
        self.btn_clear_rep.clicked.connect(self._on_clear_repertoire)
        rep_tools.addWidget(self.btn_clear_rep)

        self.btn_remove_item = QPushButton("Remover")
        self.btn_remove_item.setProperty("tipo", "perigo")
        self.btn_remove_item.setToolTip("Remover do repertório do dia (a música continua no catálogo)")
        self.btn_remove_item.clicked.connect(self._on_remove_from_repertoire)
        rep_tools.addWidget(self.btn_remove_item)

        l_rep.addLayout(rep_tools)

        self.list_repertoire = RepertoireListWidget()
        self.list_repertoire.setItemDelegate(PlayedRepertoireDelegate(self.list_repertoire))
        self.list_repertoire.setDragDropMode(QListWidget.InternalMove)
        self.list_repertoire.setDefaultDropAction(Qt.MoveAction)
        self.list_repertoire.setDragEnabled(True)
        self.list_repertoire.setAcceptDrops(True)
        self.list_repertoire.setDropIndicatorShown(True)
        self.list_repertoire.itemClicked.connect(self._on_repertoire_item_clicked)
        self.list_repertoire.currentRowChanged.connect(lambda _r: self._update_toggle_played_button())
        self.list_repertoire.delete_pressed.connect(self._on_remove_from_repertoire)
        self.list_repertoire.items_reordered.connect(self._on_repertoire_dropped)
        self.list_repertoire.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_repertoire.customContextMenuRequested.connect(self._show_repertoire_context_menu)
        l_rep.addWidget(self.list_repertoire, stretch=1)

        self.btn_toggle_played = QPushButton("Marcar como tocada")
        self.btn_toggle_played.setProperty("tipo", "neutro")
        self.btn_toggle_played.setEnabled(False)
        self.btn_toggle_played.setToolTip(
            "Marca ou desmarca a música selecionada no repertório como tocada (conta nas Estatísticas)"
        )
        self.btn_toggle_played.clicked.connect(self._on_toggle_repertoire_played)
        l_rep.addWidget(self.btn_toggle_played)

        nav_rep = QHBoxLayout()
        nav_rep.setSpacing(6)
        self.btn_prev_song = QPushButton("Anterior")
        self.btn_prev_song.setProperty("tipo", "navegacao")
        self.btn_prev_song.clicked.connect(self._on_prev_song_clicked)
        nav_rep.addWidget(self.btn_prev_song)

        self.btn_next_song = QPushButton("Próxima")
        self.btn_next_song.setProperty("tipo", "navegacao-primario")
        self.btn_next_song.setLayoutDirection(Qt.RightToLeft)
        self.btn_next_song.clicked.connect(self._on_next_song_clicked)
        nav_rep.addWidget(self.btn_next_song)
        l_rep.addLayout(nav_rep)

        # Aplica ícones Lucide SVG uniformes adaptados ao tema atual
        current_theme = self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE)
        self.update_theme_icons(current_theme)

        splitter.addWidget(area_rep)

        # ÁREA 3: Detalhes e Texto das Estrofes da Música Selecionada
        area_proj = QWidget()
        l_proj = QVBoxLayout(area_proj)
        l_proj.setContentsMargins(0, 0, 0, 0)
        l_proj.setSpacing(6)

        self.lbl_selected_song_title = QLabel("Nenhuma música carregada")
        self.lbl_selected_song_title.setStyleSheet("font-size: 14px; font-weight: bold;")
        l_proj.addWidget(self.lbl_selected_song_title)

        self.lbl_selected_song_author = QLabel("Selecione uma música do catálogo ou do repertório")
        self.lbl_selected_song_author.setStyleSheet("font-size: 11px; opacity: 0.8;")
        l_proj.addWidget(self.lbl_selected_song_author)

        # Lista completa de estrofes (visão detalhada)
        lbl_detail = QLabel("Texto das Estrofes:")
        lbl_detail.setStyleSheet("font-weight: 600; color: #d0d0e0; font-size: 11px; margin-top: 2px;")
        l_proj.addWidget(lbl_detail)

        self.list_stanzas_detail = QListWidget()
        self.list_stanzas_detail.itemClicked.connect(self._on_detail_stanza_clicked)
        l_proj.addWidget(self.list_stanzas_detail, stretch=1)

        splitter.addWidget(area_proj)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 3)
        splitter.setStretchFactor(2, 4)

        # ÁREA INFERIOR EM LARGURA TOTAL: Miniaturas dos Slides da Música (todos visíveis em grade)
        self.cards_panel = QWidget()
        cards_panel_layout = QVBoxLayout(self.cards_panel)
        cards_panel_layout.setContentsMargins(0, 4, 0, 0)
        cards_panel_layout.setSpacing(4)

        cards_header_row = QHBoxLayout()
        cards_header_row.setContentsMargins(0, 0, 0, 0)
        cards_header_row.setSpacing(8)

        lbl_cards_seq = QLabel("Miniaturas dos Slides da Música (clique para projetar):")
        lbl_cards_seq.setStyleSheet("font-weight: 600; font-size: 11px;")
        cards_header_row.addWidget(lbl_cards_seq)
        cards_header_row.addStretch(1)

        self._cards_minimized: bool = False
        self._saved_vertical_sizes: List[int] = [310, 270]
        self.btn_toggle_cards = QPushButton("Minimizar")
        self.btn_toggle_cards.setProperty("tipo", "discreto")
        self.btn_toggle_cards.setToolTip("Minimiza ou expande a área de miniaturas dos slides")
        self.btn_toggle_cards.clicked.connect(self._on_toggle_cards_panel)
        cards_header_row.addWidget(self.btn_toggle_cards)

        cards_panel_layout.addLayout(cards_header_row)

        self.scroll_cards = QScrollArea()
        self.scroll_cards.setWidgetResizable(True)
        self.scroll_cards.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_cards.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.scroll_cards.setMinimumHeight(145)

        self.container_cards = QWidget()
        self.layout_cards = FlowLayout(self.container_cards, margin=4, h_spacing=8, v_spacing=8)

        self.scroll_cards.setWidget(self.container_cards)
        cards_panel_layout.addWidget(self.scroll_cards, stretch=1)

        # Splitter vertical: colunas superiores mais compactas + faixa inferior de miniaturas em largura total
        self.vertical_splitter = QSplitter(Qt.Vertical, self)
        self.vertical_splitter.addWidget(splitter)
        self.vertical_splitter.addWidget(self.cards_panel)
        self.vertical_splitter.setStretchFactor(0, 5)
        self.vertical_splitter.setStretchFactor(1, 4)
        self.vertical_splitter.setSizes([310, 270])

        main_layout.addWidget(self.vertical_splitter, stretch=1)
        self.update_theme_icons(self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE))

        # 3. Barra de Status de Uma Linha no Rodapé
        self.lbl_footer_status = QLabel("● Pronto")
        self.lbl_footer_status.setStyleSheet("color: #888899; font-size: 11px; padding: 2px;")
        main_layout.addWidget(self.lbl_footer_status)

    def _connect_signals(self) -> None:
        self.projection_service.overlay_changed.connect(self._on_overlay_changed)

    def _on_overlay_changed(self, overlay: Optional[OverlayContent]) -> None:
        if overlay and overlay.tipo == OverlayType.SONG:
            self.lbl_footer_status.setText(f"▶ Projetando: {overlay.titulo} (Esc para sair)")
            self.lbl_footer_status.setStyleSheet("color: #ff9800; font-weight: bold; font-size: 11px;")
        else:
            self.lbl_footer_status.setText("● Pronto")
            self.lbl_footer_status.setStyleSheet("color: #888899; font-size: 11px;")

    def _seed_sample_songs_if_empty(self) -> None:
        songs = self.song_service.list_songs()
        if not songs:
            estrofes = [
                ("estrofe", "Senhor meu Deus, quando eu maravilhado,\nFico a pensar nas obras de Tuas mãos..."),
                ("refrão", "Então minh'alma canta a Ti, Senhor:\nGrandioso és Tu, grandioso és Tu!"),
                ("estrofe", "E quando penso que Jesus não poupou\nSeu próprio Filho, dando-O por mim..."),
                ("estrofe", "Quando enfim Jesus vier em glória,\nE me levar para o eterno lar..."),
            ]
            self.song_service.create_song("Grandioso És Tu", "Stuart K. Hine", "Bb", estrofes)

    def _on_date_changed(self, qdate: QDate) -> None:
        self._selected_date = qdate.toString("yyyy-MM-dd")
        self.lbl_rep_title.setText(f"Músicas do Dia ({self._selected_date})")
        self.load_repertoire_for_date(self._selected_date)

    def _on_today_clicked(self) -> None:
        self.date_picker.setDate(QDate.currentDate())

    def _on_copy_to_today(self) -> None:
        today_str = datetime.date.today().isoformat()
        if self._selected_date == today_str:
            QMessageBox.information(self, "Aviso", "A data selecionada já é o dia de hoje.")
            return

        reply = QMessageBox.question(
            self,
            "Copiar Repertório",
            f"Deseja copiar as músicas de {self._selected_date} para o repertório de hoje ({today_str})?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if reply == QMessageBox.Yes:
            self.song_service.copy_repertoire_to_today(self._selected_date)
            self.date_picker.setDate(QDate.currentDate())
            QMessageBox.information(self, "Sucesso", "Repertório copiado para hoje!")

    def _apply_repertoire_item_visual(self, w_item: QListWidgetItem, item: RepertoireItem, ordem: Optional[int] = None) -> None:
        musica = item.musica
        autor = f" ({musica.autor})" if musica and musica.autor else ""
        idx_num = ordem if ordem is not None else item.ordem
        title = musica.titulo if musica else ""
        if item.tocada:
            w_item.setText(f"✓ {idx_num}. {title}{autor}")
            w_item.setBackground(QBrush(PLAYED_REPERTOIRE_BG_COLOR))
            w_item.setToolTip(f"{title} (Marcada como tocada)")
        else:
            w_item.setText(f"{idx_num}. {title}{autor}")
            w_item.setBackground(QBrush(Qt.NoBrush))
            w_item.setToolTip(title)

    def update_theme_icons(self, theme_mode: str) -> None:
        """Atualiza a cor dos ícones Lucide SVG conforme o tema ativo ('light' ou 'dark')."""
        icon_color = "#e4e4e7" if theme_mode == "dark" else "#334155"
        muted_color = "#a1a1aa" if theme_mode == "dark" else "#475569"
        primary_color = "#ffffff"
        sz = QSize(15, 15)

        icon_bindings = [
            (self.btn_new_song, "plus", icon_color),
            (self.btn_font_minus, "minus", icon_color),
            (self.btn_font_plus, "plus", icon_color),
            (self.btn_background, "image", icon_color),
            (self.btn_stats, "bar-chart", muted_color),
            (self.btn_add_to_day, "plus", primary_color),
            (self.btn_edit_song, "pencil", icon_color),
            (self.btn_delete_song, "trash", muted_color),
            (self.btn_move_up, "arrow-up", icon_color),
            (self.btn_move_down, "arrow-down", icon_color),
            (self.btn_clear_rep, "eraser", muted_color),
            (self.btn_remove_item, "trash", muted_color),
            (self.btn_toggle_played, "check", icon_color),
            (self.btn_prev_song, "chevron-left", icon_color),
            (self.btn_next_song, "chevron-right", primary_color),
        ]
        for btn, icon_name, color in icon_bindings:
            btn.setIcon(lucide_icon(icon_name, color=color, size=15))
            btn.setIconSize(sz)
        if hasattr(self, "btn_toggle_cards"):
            toggle_icon = "chevron-up" if getattr(self, "_cards_minimized", False) else "chevron-down"
            self.btn_toggle_cards.setIcon(lucide_icon(toggle_icon, color=muted_color, size=15))
            self.btn_toggle_cards.setIconSize(sz)

    def _on_toggle_cards_panel(self) -> None:
        """Minimiza ou expande a área inferior de miniaturas dos slides da música."""
        self._cards_minimized = not self._cards_minimized
        if self._cards_minimized:
            current_sizes = self.vertical_splitter.sizes()
            if len(current_sizes) == 2 and current_sizes[1] > 40:
                self._saved_vertical_sizes = current_sizes
            self.scroll_cards.setVisible(False)
            self.cards_panel.setMaximumHeight(38)
            self.btn_toggle_cards.setText("Expandir")
        else:
            self.cards_panel.setMaximumHeight(16777215)
            self.scroll_cards.setVisible(True)
            self.vertical_splitter.setSizes(self._saved_vertical_sizes)
            self.btn_toggle_cards.setText("Minimizar")
        current_theme = self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE)
        self.update_theme_icons(current_theme)

    def _update_toggle_played_button(self) -> None:
        item = self.list_repertoire.currentItem()
        rep_item: Optional[RepertoireItem] = item.data(Qt.UserRole) if item else None
        if not rep_item or rep_item.id is None:
            self.btn_toggle_played.setEnabled(False)
            self.btn_toggle_played.setText("Marcar como tocada")
            return
        self.btn_toggle_played.setEnabled(True)
        if rep_item.tocada:
            self.btn_toggle_played.setText("Desmarcar tocada")
        else:
            self.btn_toggle_played.setText("Marcar como tocada")

    def _on_toggle_repertoire_played(self) -> None:
        item = self.list_repertoire.currentItem()
        if not item:
            return
        rep_item: Optional[RepertoireItem] = item.data(Qt.UserRole)
        if not rep_item or rep_item.id is None:
            return

        new_state = not bool(rep_item.tocada)
        self.song_service.set_repertoire_item_played(rep_item.id, new_state)
        rep_item.tocada = new_state
        item.setData(Qt.UserRole, rep_item)
        self._apply_repertoire_item_visual(item, rep_item)
        self.list_repertoire.viewport().update()
        self._update_toggle_played_button()

    def _on_stats_clicked(self) -> None:
        dlg = SongStatsDialog(self.song_service, parent=self)
        dlg.exec()

    def load_repertoire_for_date(self, date_str: str) -> None:
        self._current_repertoire = self.song_service.get_repertoire_for_date(date_str)
        self.list_repertoire.clear()

        for item in (self._current_repertoire.itens or []):
            musica = item.musica
            if musica:
                w_item = QListWidgetItem()
                w_item.setData(Qt.UserRole, item)
                self._apply_repertoire_item_visual(w_item, item)
                self.list_repertoire.addItem(w_item)

        if self.list_repertoire.count() > 0 and self._current_song is None:
            self.list_repertoire.setCurrentRow(0)
            first_item: RepertoireItem = self.list_repertoire.item(0).data(Qt.UserRole)
            self._load_song_for_projection(first_item.musica)
        self._update_toggle_played_button()

    def _refresh_artist_filter(self) -> None:
        """Atualiza o combo de filtro por artista preservando a seleção atual."""
        current_value = self.combo_artist_filter.currentData()
        artists = self.song_service.list_artists()
        has_without_artist = self.song_service.has_songs_without_artist()

        self.combo_artist_filter.blockSignals(True)
        try:
            self.combo_artist_filter.clear()
            self.combo_artist_filter.addItem("Geral (Todos)", "")
            for artist in artists:
                self.combo_artist_filter.addItem(artist, artist)
            if has_without_artist:
                self.combo_artist_filter.addItem("Sem artista", "__NO_ARTIST__")

            idx = self.combo_artist_filter.findData(current_value)
            self.combo_artist_filter.setCurrentIndex(idx if idx >= 0 else 0)
        finally:
            self.combo_artist_filter.blockSignals(False)

    def refresh_catalog(self, select_id: Optional[int] = None, _refresh_artists: bool = True) -> None:
        if _refresh_artists:
            self._refresh_artist_filter()
        search = self.txt_search.text()
        selected_artist = self.combo_artist_filter.currentData() or None
        songs = self.song_service.list_songs(search, artist=selected_artist)

        self.list_catalog.clear()
        target_row = -1
        for idx, s in enumerate(songs):
            autor_text = f" ({s.autor})" if s.autor else ""
            item = QListWidgetItem(f"{s.titulo}{autor_text}")
            item.setData(Qt.UserRole, s)
            self.list_catalog.addItem(item)
            if select_id and s.id == select_id:
                target_row = idx

        if target_row >= 0:
            self.list_catalog.setCurrentRow(target_row)

    def _on_artist_filter_changed(self) -> None:
        self.refresh_catalog(_refresh_artists=False)

    def _on_search_changed(self, text: str) -> None:
        self.refresh_catalog(_refresh_artists=False)

    def _on_catalog_double_clicked(self, item: QListWidgetItem) -> None:
        self._add_selected_catalog_song_to_repertoire(item)

    def _on_add_to_day_clicked(self) -> None:
        item = self.list_catalog.currentItem()
        if item:
            self._add_selected_catalog_song_to_repertoire(item)

    def _add_selected_catalog_song_to_repertoire(self, item: QListWidgetItem) -> None:
        song: Song = item.data(Qt.UserRole)
        if not song or not self._current_repertoire:
            return

        self.song_service.add_song_to_repertoire(self._current_repertoire.id, song.id)
        self.load_repertoire_for_date(self._selected_date)
        self._load_song_for_projection(song)

    def _on_repertoire_item_clicked(self, item: QListWidgetItem) -> None:
        rep_item: RepertoireItem = item.data(Qt.UserRole)
        if rep_item and rep_item.musica:
            self._load_song_for_projection(rep_item.musica)

    def _on_move_up(self) -> None:
        row = self.list_repertoire.currentRow()
        if row <= 0 or not self._current_repertoire:
            return

        itens = self._current_repertoire.itens or []
        itens[row - 1], itens[row] = itens[row], itens[row - 1]
        ids = [it.id for it in itens]
        self.song_service.reorder_repertoire(self._current_repertoire.id, ids)
        self.load_repertoire_for_date(self._selected_date)
        self.list_repertoire.setCurrentRow(row - 1)

    def _on_move_down(self) -> None:
        row = self.list_repertoire.currentRow()
        itens = (self._current_repertoire.itens or []) if self._current_repertoire else []
        if row < 0 or row >= len(itens) - 1:
            return

        itens[row], itens[row + 1] = itens[row + 1], itens[row]
        ids = [it.id for it in itens]
        self.song_service.reorder_repertoire(self._current_repertoire.id, ids)
        self.load_repertoire_for_date(self._selected_date)
        self.list_repertoire.setCurrentRow(row + 1)

    def _on_remove_from_repertoire(self) -> None:
        row = self.list_repertoire.currentRow()
        if row < 0:
            return
        item = self.list_repertoire.item(row)
        if not item:
            return
        rep_item: RepertoireItem = item.data(Qt.UserRole)
        if rep_item and rep_item.id:
            self.song_service.remove_from_repertoire(rep_item.id)
            self.load_repertoire_for_date(self._selected_date)
            # Seleciona o vizinho após remoção
            count = self.list_repertoire.count()
            if count > 0:
                new_row = min(row, count - 1)
                self.list_repertoire.setCurrentRow(new_row)
                new_item = self.list_repertoire.item(new_row)
                if new_item:
                    new_rep_item: RepertoireItem = new_item.data(Qt.UserRole)
                    if new_rep_item and new_rep_item.musica:
                        self._load_song_for_projection(new_rep_item.musica)
            else:
                self._current_song = None
                self.lbl_selected_song_title.setText("Nenhuma música carregada")
                self.lbl_selected_song_author.setText("Selecione uma música do catálogo ou do repertório")
                self.list_stanzas_detail.clear()
                while self.layout_cards.count():
                    child = self.layout_cards.takeAt(0)
                    if child and child.widget():
                        child.widget().deleteLater()

    def _on_repertoire_dropped(self) -> None:
        """Chamado após soltar o item ao arrastar no repertório do dia."""
        if not self._current_repertoire:
            return
        new_ids = []
        for i in range(self.list_repertoire.count()):
            item = self.list_repertoire.item(i)
            rep_item: RepertoireItem = item.data(Qt.UserRole)
            if rep_item and rep_item.id:
                new_ids.append(rep_item.id)

        if new_ids:
            self.song_service.reorder_repertoire(self._current_repertoire.id, new_ids)
            self._current_repertoire = self.song_service.get_repertoire_for_date(self._selected_date)
            # Renormaliza o texto da lista sem perder foco nem interromper projeção
            for i in range(self.list_repertoire.count()):
                item = self.list_repertoire.item(i)
                if i < len(self._current_repertoire.itens):
                    updated_rep_item = self._current_repertoire.itens[i]
                    item.setData(Qt.UserRole, updated_rep_item)
                    self._apply_repertoire_item_visual(item, updated_rep_item, ordem=i + 1)
            self.list_repertoire.viewport().update()

    def _show_catalog_context_menu(self, pos) -> None:
        item = self.list_catalog.itemAt(pos)
        if not item:
            return
        self.list_catalog.setCurrentItem(item)
        menu = QMenu(self)
        act_edit = menu.addAction("Editar música")
        act_delete = menu.addAction("Excluir do catálogo")
        menu.addSeparator()
        act_add = menu.addAction("Adicionar ao dia")

        action = menu.exec(self.list_catalog.mapToGlobal(pos))
        if action == act_edit:
            self._on_edit_catalog_song()
        elif action == act_delete:
            self._on_delete_catalog_song()
        elif action == act_add:
            self._add_selected_catalog_song_to_repertoire(item)

    def _show_repertoire_context_menu(self, pos) -> None:
        item = self.list_repertoire.itemAt(pos)
        if not item:
            return
        self.list_repertoire.setCurrentItem(item)
        rep_item: Optional[RepertoireItem] = item.data(Qt.UserRole)
        menu = QMenu(self)
        toggle_label = "Desmarcar como tocada" if (rep_item and rep_item.tocada) else "✓ Marcar como tocada"
        act_toggle_played = menu.addAction(toggle_label)
        menu.addSeparator()
        act_edit = menu.addAction("Editar música")
        act_remove = menu.addAction("Remover do dia")

        action = menu.exec(self.list_repertoire.mapToGlobal(pos))
        if action == act_toggle_played:
            self._on_toggle_repertoire_played()
        elif action == act_edit:
            if rep_item and rep_item.musica:
                self._edit_song_dialog(rep_item.musica)
        elif action == act_remove:
            self._on_remove_from_repertoire()

    def _on_edit_catalog_song(self) -> None:
        item = self.list_catalog.currentItem()
        if not item:
            return
        song: Song = item.data(Qt.UserRole)
        if song:
            self._edit_song_dialog(song)

    def _edit_song_dialog(self, song: Song) -> None:
        full_song = self.song_service.get_song(song.id) or song
        dialog = SongDialog(self, song=full_song)
        if dialog.exec() == QDialog.Accepted:
            title, author, tone, stanzas_typed = dialog.get_data()
            self.song_service.update_song(full_song.id, title, author, tone, stanzas_typed)
            self.refresh_catalog(select_id=full_song.id)
            self.load_repertoire_for_date(self._selected_date)
            # Se for a música ativa, recarrega e reprojeta card correspondente
            if self._current_song and self._current_song.id == full_song.id:
                prev_active_idx = self._active_card_index
                updated_song = self.song_service.get_song(full_song.id)
                self._load_song_for_projection(updated_song)
                if prev_active_idx >= 0 and self.projection_service.overlay:
                    target_idx = min(prev_active_idx, len(self._current_cards) - 1)
                    if target_idx >= 0:
                        self._project_card_by_index(target_idx)

    def _on_delete_catalog_song(self) -> None:
        item = self.list_catalog.currentItem()
        if not item:
            return
        song: Song = item.data(Qt.UserRole)
        if not song:
            return

        # Bloqueio de segurança se a música estiver em projeção ativa
        if self.song_service.is_song_projected(song.id):
            QMessageBox.warning(
                self,
                "Música em Projeção",
                f"A música '{song.titulo}' está sendo projetada no momento.\n"
                "Encerre a projeção antes de excluí-la do catálogo.",
            )
            return

        rep_count = self.song_service.count_repertoire_appearances(song.id)
        msg = f"Deseja realmente excluir a música '{song.titulo}' do catálogo?\n\nEsta ação removerá a música e suas estrofes permanentemente."
        if rep_count > 0:
            msg += f"\n\nAtenção: esta música também será removida de {rep_count} repertório(s) em que aparece."

        reply = QMessageBox.question(
            self,
            "Excluir Música",
            msg,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.song_service.delete_song(song.id)
            if self._current_song and self._current_song.id == song.id:
                self._current_song = None
                self.lbl_selected_song_title.setText("Nenhuma música carregada")
                self.lbl_selected_song_author.setText("Selecione uma música do catálogo ou do repertório")
                self.list_stanzas_detail.clear()
                while self.layout_cards.count():
                    child = self.layout_cards.takeAt(0)
                    if child and child.widget():
                        child.widget().deleteLater()
            self.refresh_catalog()
            self.load_repertoire_for_date(self._selected_date)

    def _on_clear_repertoire(self) -> None:
        if not self._current_repertoire:
            return
        reply = QMessageBox.question(
            self,
            "Limpar Repertório",
            f"Deseja realmente remover todas as músicas do repertório de {self._selected_date}?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.song_service.clear_repertoire(self._current_repertoire.id)
            self.load_repertoire_for_date(self._selected_date)

    def _on_prev_song_clicked(self) -> None:
        row = self.list_repertoire.currentRow()
        if row > 0:
            self.list_repertoire.setCurrentRow(row - 1)
            item: RepertoireItem = self.list_repertoire.item(row - 1).data(Qt.UserRole)
            self._load_song_for_projection(item.musica)

    def _on_next_song_clicked(self) -> None:
        row = self.list_repertoire.currentRow()
        if 0 <= row < self.list_repertoire.count() - 1:
            self.list_repertoire.setCurrentRow(row + 1)
            item: RepertoireItem = self.list_repertoire.item(row + 1).data(Qt.UserRole)
            self._load_song_for_projection(item.musica)

    def _load_song_for_projection(self, song: Optional[Song]) -> None:
        if not song:
            return

        full_song = self.song_service.get_song(song.id) if song.id else song
        self._current_song = full_song
        self.lbl_selected_song_title.setText(f"♫ {full_song.titulo.upper()}")
        author_str = f"Autor: {full_song.autor}" if full_song.autor else "Autor não informado"
        if full_song.tom_opcional:
            author_str += f" | Tom: {full_song.tom_opcional}"
        self.lbl_selected_song_author.setText(author_str)

        self._current_cards = self.song_service.generate_song_cards(full_song)
        self._active_card_index = -1

        while self.layout_cards.count():
            child = self.layout_cards.takeAt(0)
            if child and child.widget():
                child.widget().deleteLater()

        self._card_buttons = []
        for card in self._current_cards:
            btn = SongCardButton(card, is_active=False)
            btn.clicked.connect(self._on_card_clicked)
            self.layout_cards.addWidget(btn)
            self._card_buttons.append(btn)

        self.list_stanzas_detail.clear()
        for idx, card in enumerate(self._current_cards):
            label_text = f"[{'TÍTULO' if card.tipo == 'titulo' else f'Slide #{card.ordem}'}] {card.corpo}"
            s_item = QListWidgetItem(label_text)
            s_item.setData(Qt.UserRole, idx)
            self.list_stanzas_detail.addItem(s_item)

    def _on_card_clicked(self, ordem: int) -> None:
        if not self._current_song or not self._current_cards:
            return

        for idx, card in enumerate(self._current_cards):
            if card.ordem == ordem:
                self._project_card_by_index(idx)
                break

    def _project_card_by_index(self, card_index: int) -> None:
        if card_index < 0 or card_index >= len(self._current_cards):
            return

        self._active_card_index = card_index
        card = self._current_cards[card_index]

        for idx, btn in enumerate(self._card_buttons):
            btn.set_active(idx == card_index)
        if 0 <= card_index < len(self._card_buttons):
            self.scroll_cards.ensureWidgetVisible(self._card_buttons[card_index])

        if 0 <= card_index < self.list_stanzas_detail.count():
            self.list_stanzas_detail.setCurrentRow(card_index)

        if self.txt_search.hasFocus():
            self.list_stanzas_detail.setFocus()

        self.song_service.project_card(self._current_song, card)

    def _on_detail_stanza_clicked(self, item: QListWidgetItem) -> None:
        card_index = item.data(Qt.UserRole)
        if card_index is not None:
            self._project_card_by_index(card_index)

    def navigate_card(self, direction: int) -> bool:
        """Navega para o próximo (+1) ou anterior (-1) card da música ativa."""
        if not self._current_cards or not self.projection_service.overlay:
            return False

        target = self._active_card_index + direction
        if target < 0 or target >= len(self._current_cards):
            return False

        self._project_card_by_index(target)
        return True

    def _on_new_song_clicked(self) -> None:
        choice_dlg = NewSongChoiceDialog(self)
        if choice_dlg.exec() != QDialog.Accepted or not choice_dlg.selected_choice:
            return

        if choice_dlg.selected_choice == NewSongChoiceDialog.CHOICE_MANUAL:
            self._open_manual_song_dialog()
        elif choice_dlg.selected_choice == NewSongChoiceDialog.CHOICE_WEB:
            self._open_web_song_search()
        elif choice_dlg.selected_choice == NewSongChoiceDialog.CHOICE_TXT:
            self._open_txt_import_flow()

    def _open_manual_song_dialog(
        self,
        prefill_title: str = "",
        prefill_author: str = "",
        prefill_lyrics: str = "",
        show_add_to_repertoire: bool = False,
    ) -> Optional[int]:
        dialog = SongDialog(
            self,
            prefill_title=prefill_title,
            prefill_author=prefill_author,
            prefill_lyrics=prefill_lyrics,
            show_add_to_repertoire=show_add_to_repertoire,
        )
        if dialog.exec() == QDialog.Accepted:
            title, author, tone, stanzas_typed = dialog.get_data()
            new_id = self.song_service.create_song(title, author, tone, stanzas_typed)
            if dialog.should_add_to_repertoire() and self._current_repertoire:
                self.song_service.add_song_to_repertoire(self._current_repertoire.id, new_id)
                self.load_repertoire_for_date(self._selected_date)
            self.refresh_catalog(select_id=new_id)
            return new_id
        return None

    def _open_web_song_search(self) -> None:
        web_dlg = WebSongSearchDialog(self)
        if web_dlg.exec() == QDialog.Accepted and web_dlg.captured_lyrics:
            self._open_manual_song_dialog(
                prefill_title=web_dlg.captured_title,
                prefill_author="",
                prefill_lyrics=web_dlg.captured_lyrics,
                show_add_to_repertoire=True,
            )

    def _open_txt_import_flow(self) -> None:
        from pathlib import Path

        # Passo 1: Instruções
        instr_dlg = TxtImportInstructionsDialog(self)
        if instr_dlg.exec() != QDialog.Accepted:
            return

        # Passo 2: Selecionar arquivos múltiplos ou pasta inteira
        msg = QMessageBox(self)
        msg.setWindowTitle("Selecionar Origem (.txt)")
        msg.setText("Como deseja selecionar os arquivos .txt?")
        btn_files = msg.addButton("Selecionar arquivos .txt...", QMessageBox.AcceptRole)
        btn_folder = msg.addButton("Selecionar pasta inteira...", QMessageBox.ActionRole)
        btn_cancel = msg.addButton("Cancelar", QMessageBox.RejectRole)
        msg.setDefaultButton(btn_files)
        msg.exec()

        clicked = msg.clickedButton()
        if clicked == btn_cancel or clicked is None:
            return

        file_paths: List[str] = []
        if clicked == btn_files:
            files, _ = QFileDialog.getOpenFileNames(
                self,
                "Selecionar Arquivos de Música (.txt)",
                "",
                "Arquivos de Texto (*.txt)",
            )
            file_paths = list(files)
        elif clicked == btn_folder:
            folder = QFileDialog.getExistingDirectory(self, "Selecionar Pasta com Arquivos .txt")
            if folder:
                file_paths = sorted(str(p) for p in Path(folder).glob("*.txt") if p.is_file())

        if not file_paths:
            return

        # Passo 3: Análise e pré-visualização
        parsed_items = [parse_song_txt_file(p) for p in file_paths]
        preview_dlg = TxtImportPreviewDialog(parsed_items, parent=self)
        if preview_dlg.exec() != QDialog.Accepted:
            return

        # Passo 4: Importação com tratamento de duplicatas e resumo
        def resolve_duplicate(incoming, existing):
            dup_dlg = DuplicateSongDialog(incoming, existing, parent=self)
            dup_dlg.exec()
            return dup_dlg.get_result()

        summary = import_parsed_songs(self.song_service, parsed_items, duplicate_resolver=resolve_duplicate)
        created_ids = summary["created_ids"]
        self.refresh_catalog(select_id=created_ids[-1] if created_ids else None)

        res_text = (
            f"Importação concluída!\n\n"
            f"• Importadas (novas): {summary['imported']}\n"
            f"• Substituídas: {summary['replaced']}\n"
            f"• Puladas: {summary['skipped']}\n"
            f"• Com erro: {summary['errors']}"
        )
        if summary["error_details"]:
            res_text += "\n\nDetalhes dos erros:\n" + "\n".join(summary["error_details"][:5])
        QMessageBox.information(self, "Resultado da Importação", res_text)

    # ---------------- CONTROLE DE FONTES (REQUISITO 4) ----------------
    def _on_font_minus(self) -> None:
        new_size = max(MIN_FONT_SIZE, self._font_size - FONT_SIZE_STEP)
        self._apply_font_size(new_size)

    def _on_font_plus(self) -> None:
        new_size = min(MAX_FONT_SIZE, self._font_size + FONT_SIZE_STEP)
        self._apply_font_size(new_size)

    def _on_font_reset(self) -> None:
        self._apply_font_size(DEFAULT_SONG_FONT_SIZE)

    def _apply_font_size(self, size: int) -> None:
        self._font_size = size
        self.settings_repo.set_song_font_size(size)
        self.lbl_font_val.setText(f"{size} pt")
        self.projection_service.refresh_projection()

    # ---------------- PLANO DE FUNDO (REQUISITO 8) ----------------
    def _on_background_clicked(self) -> None:
        dlg = BackgroundDialog(
            target_type="song",
            settings_repo=self.settings_repo,
            bg_repo=BackgroundRepository(),
            projection_service=self.projection_service,
            parent=self,
        )
        dlg.exec()
