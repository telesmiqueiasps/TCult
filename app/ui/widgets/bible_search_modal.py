"""Modal de busca rápida por digitação direta na aba Bíblia (Livro -> Capítulo -> Versículo)."""
from __future__ import annotations

import re
from typing import Optional, List, Tuple
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QFocusEvent, QFont, QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QFrame,
)

from app.models.bible import BibleBook, BibleVerse
from app.services.bible_service import BibleService


class _NoSelectOnFocusLineEdit(QLineEdit):
    """QLineEdit que mantém o cursor no fim ao receber foco, evitando sobrescrever a 1ª letra digitada."""

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self.deselect()
        self.end(False)


class BibleQuickSearchModal(QDialog):
    """Modal compacto e em destaque para digitação direta e navegação bíblica só com teclado."""

    reference_confirmed = Signal(object, int, object)  # (BibleBook, chapter, verse)

    def __init__(
        self,
        bible_service: BibleService,
        versao_id: int,
        initial_text: str = "",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.bible_service = bible_service
        self.versao_id = versao_id
        self._all_books: List[BibleBook] = self.bible_service.list_books(versao_id)

        self._step: str = "book"  # "book", "chapter", "verse"
        self._selected_book: Optional[BibleBook] = None
        self._selected_chapter: Optional[int] = None
        self._selected_verse: Optional[int] = None
        self.selected_verse_end: Optional[int] = None

        self._advance_timer = QTimer(self)
        self._advance_timer.setSingleShot(True)
        self._advance_timer.timeout.connect(self._on_advance_timer_timeout)

        self._init_window()
        self._init_ui()

        if initial_text:
            self.txt_input.setText(initial_text)
            self.txt_input.end(False)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.txt_input.setFocus()
        self.txt_input.end(False)

    def _init_window(self) -> None:
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(580, 240)

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)

        # Caixa principal com borda moderna
        box = QFrame(self)
        box.setStyleSheet("""
            QFrame {
                background-color: #1a1a24;
                border: 2px solid #3d5afe;
                border-radius: 10px;
            }
        """)
        b_layout = QVBoxLayout(box)
        b_layout.setContentsMargins(18, 16, 18, 16)
        b_layout.setSpacing(10)

        # Referência Montada em Tempo Real (Destaque Grande)
        self.lbl_reference_preview = QLabel("BUSCA BÍBLICA RÁPIDA")
        self.lbl_reference_preview.setStyleSheet("color: #3d5afe; font-size: 20px; font-weight: bold;")
        self.lbl_reference_preview.setAlignment(Qt.AlignCenter)
        b_layout.addWidget(self.lbl_reference_preview)

        # Campo de Entrada (não seleciona texto ao receber foco para não apagar a 1ª letra digitada)
        self.txt_input = _NoSelectOnFocusLineEdit()
        self.txt_input.setStyleSheet("""
            QLineEdit {
                background-color: #242436;
                color: #ffffff;
                font-size: 18px;
                font-weight: bold;
                border: 1px solid #4a4d6d;
                border-radius: 6px;
                padding: 8px 12px;
            }
            QLineEdit:focus {
                border: 2px solid #536dfe;
                background-color: #2a2a40;
            }
        """)
        self.txt_input.setPlaceholderText("Digite livro, capítulo e versículo (ex: jo 3 16, sl 23)...")
        self.txt_input.textChanged.connect(self._on_text_changed)
        b_layout.addWidget(self.txt_input)

        # Faixa de Candidatos (Até 8 livros)
        self.lbl_candidates = QLabel("")
        self.lbl_candidates.setStyleSheet("color: #a0a0c0; font-size: 12px;")
        self.lbl_candidates.setWordWrap(True)
        self.lbl_candidates.setAlignment(Qt.AlignCenter)
        b_layout.addWidget(self.lbl_candidates)

        # Dica de Rodapé
        lbl_hint = QLabel("Enter/Espaço avança • Backspace volta • Esc fecha")
        lbl_hint.setStyleSheet("color: #707088; font-size: 11px;")
        lbl_hint.setAlignment(Qt.AlignCenter)
        b_layout.addWidget(lbl_hint)

        root.addWidget(box)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()

        if key == Qt.Key_Escape:
            self._advance_timer.stop()
            self.reject()
            event.accept()
            return

        if key in (Qt.Key_Return, Qt.Key_Enter):
            self._advance_timer.stop()
            self._handle_enter()
            event.accept()
            return

        if key == Qt.Key_Tab:
            self._advance_timer.stop()
            self._handle_tab_or_space()
            event.accept()
            return

        if key == Qt.Key_Space:
            # Se estiver na etapa de livro e houver exato ou candidato
            if self._step == "book":
                raw = self.txt_input.text().strip().lower()
                exact = self._find_exact_match(raw)
                if exact:
                    self._advance_timer.stop()
                    self._confirm_book(exact)
                    event.accept()
                    return
            elif self._step == "chapter":
                raw = self.txt_input.text().strip()
                if raw.isdigit() and self._selected_book:
                    self._advance_timer.stop()
                    self._confirm_chapter(int(raw))
                    event.accept()
                    return

        if key == Qt.Key_Backspace and not self.txt_input.text():
            # Volta de etapa se o campo estiver vazio
            if self._step == "verse":
                self._step = "chapter"
                self.txt_input.setText(str(self._selected_chapter or ""))
                self._update_preview()
                event.accept()
                return
            elif self._step == "chapter":
                self._step = "book"
                self.txt_input.setText(self._selected_book.abreviacao if self._selected_book else "")
                self._selected_book = None
                self._update_preview()
                event.accept()
                return

        super().keyPressEvent(event)

    def _on_text_changed(self, text: str) -> None:
        self._advance_timer.stop()
        raw = text.strip()

        # 1. Verifica padrão em linha única (ex: 'jo 3 16', 'jo 3:16', 'jo 3 16-18', '1co 13:4', 'sl 23')
        single_line_match = re.match(r"^(.*?)(?:\s+(\d+)(?:[:.\s](\d+)(?:\s*(?:-|a|à|até)\s*(\d+))?)?)?$", raw, re.IGNORECASE)
        if single_line_match and single_line_match.group(2):
            book_str = single_line_match.group(1).strip()
            chap_str = single_line_match.group(2)
            verse_str = single_line_match.group(3)
            verse_end_str = single_line_match.group(4)

            book = self.bible_service.find_book(self.versao_id, book_str)
            if book:
                self._selected_book = book
                self._selected_chapter = int(chap_str)
                self._selected_verse = int(verse_str) if verse_str else None
                self.selected_verse_end = int(verse_end_str) if verse_end_str else None
                self._update_preview()
                self.lbl_candidates.setText(f"Candidato: <b>{book.nome} ({book.abreviacao})</b>")
                return

        # 2. Se estiver na etapa de livro
        if self._step == "book":
            self._handle_book_step_input(raw)
        elif self._step == "chapter":
            self._handle_chapter_step_input(raw)
        elif self._step == "verse":
            self._handle_verse_step_input(raw)

    def _handle_book_step_input(self, raw: str) -> None:
        clean = raw.lower().replace(" ", "")
        if not clean:
            self._selected_book = None
            self.lbl_reference_preview.setText("BUSCA BÍBLICA RÁPIDA")
            self.lbl_candidates.setText("")
            return

        candidates = self._find_matching_candidates(raw)

        # Formata texto dos candidatos (até 8)
        c_text = "   ".join([f"<b>{b.abreviacao}</b> {b.nome}" for b in candidates[:8]])
        if len(candidates) > 8:
            c_text += f" ... (+{len(candidates) - 8})"
        self.lbl_candidates.setText(c_text if candidates else "<span style='color: #e57373;'>Nenhum livro encontrado</span>")

        # Regra do Item 2:
        # Nunca avançar com menos de 2 caracteres
        if len(clean) < 2:
            if candidates:
                self._selected_book = candidates[0]
                self._update_preview()
            return

        # Avançar imediatamente se só sobra 1 candidato com >= 2 caracteres
        if len(candidates) == 1:
            self._confirm_book(candidates[0])
            return

        # Se houver correspondência exata de sigla/apelido mas ainda houver outros candidatos
        exact = self._find_exact_match(raw)
        if exact:
            self._selected_book = exact
            self._update_preview()
            # Dispara timer de ~600ms para avançar automaticamente se o usuário parar de digitar
            self._advance_timer.start(600)
        elif candidates:
            self._selected_book = candidates[0]
            self._update_preview()

    def _on_advance_timer_timeout(self) -> None:
        """Avança para o livro exato após 600ms de inatividade."""
        if self._step == "book" and self._selected_book:
            self._confirm_book(self._selected_book)

    def _confirm_book(self, book: BibleBook) -> None:
        self._selected_book = book
        self._step = "chapter"
        self._update_preview()
        self.txt_input.blockSignals(True)
        self.txt_input.clear()
        self.txt_input.setPlaceholderText(f"Capítulo de {book.nome} (1 a {self._get_total_chapters(book)})...")
        self.txt_input.blockSignals(False)
        self.lbl_candidates.setText(f"Livro selecionado: <b>{book.nome}</b>. Digite o capítulo.")

    def _handle_chapter_step_input(self, raw: str) -> None:
        if not raw.isdigit() or not self._selected_book:
            return
        chap_num = int(raw)
        total_chaps = self._get_total_chapters(self._selected_book)

        if 1 <= chap_num <= total_chaps:
            self._selected_chapter = chap_num
            self._update_preview()

            # Se o número digitado não puder crescer mais (ex: 6 em 50 capítulos, pois 60 > 50)
            if (chap_num * 10) > total_chaps:
                self._confirm_chapter(chap_num)

    def _confirm_chapter(self, chap_num: int) -> None:
        self._selected_chapter = chap_num
        self._step = "verse"
        self._update_preview()
        self.txt_input.blockSignals(True)
        self.txt_input.clear()
        self.txt_input.setPlaceholderText(f"Versículo de {self._selected_book.nome} {chap_num}...")
        self.txt_input.blockSignals(False)
        self.lbl_candidates.setText("Digite o número do versículo e aperte Enter.")

    def _handle_verse_step_input(self, raw: str) -> None:
        range_match = re.match(r"^(\d+)\s*(?:-|a|à|até)\s*(\d+)$", raw, re.IGNORECASE)
        if range_match:
            v_start = int(range_match.group(1))
            v_end = int(range_match.group(2))
            if v_start > v_end:
                v_start, v_end = v_end, v_start
            self._selected_verse = v_start
            self.selected_verse_end = v_end
            self._update_preview()
        elif raw.isdigit():
            self._selected_verse = int(raw)
            self.selected_verse_end = None
            self._update_preview()
        else:
            self._selected_verse = None
            self.selected_verse_end = None
            self._update_preview()

    def _handle_enter(self) -> None:
        # Se for linha única resolvida
        if self._selected_book and self._selected_chapter:
            self.reference_confirmed.emit(
                self._selected_book,
                self._selected_chapter,
                self._selected_verse,
            )
            self.accept()
            return

        if self._step == "book":
            raw = self.txt_input.text().strip()
            exact = self._find_exact_match(raw)
            if exact:
                self._confirm_book(exact)
            else:
                candidates = self._find_matching_candidates(raw)
                if candidates:
                    self._confirm_book(candidates[0])
        elif self._step == "chapter":
            raw = self.txt_input.text().strip()
            if raw.isdigit() and self._selected_book:
                self._confirm_chapter(int(raw))
        elif self._step == "verse":
            if self._selected_book and self._selected_chapter:
                self.reference_confirmed.emit(
                    self._selected_book,
                    self._selected_chapter,
                    self._selected_verse,
                )
                self.accept()

    def _handle_tab_or_space(self) -> None:
        if self._step == "book":
            raw = self.txt_input.text().strip()
            candidates = self._find_matching_candidates(raw)
            if candidates:
                self._confirm_book(candidates[0])
        elif self._step == "chapter":
            raw = self.txt_input.text().strip()
            if raw.isdigit():
                self._confirm_chapter(int(raw))

    def _find_matching_candidates(self, query: str) -> List[BibleBook]:
        q = query.strip().lower()
        q_no_space = q.replace(" ", "")
        if not q:
            return []

        exact_matches = []
        prefix_matches = []
        other_matches = []

        for b in self._all_books:
            abbr_clean = b.abreviacao.lower().replace(" ", "")
            nome_clean = b.nome.lower().replace(" ", "")

            if q == b.abreviacao.lower() or q_no_space == abbr_clean:
                exact_matches.append(b)
            elif abbr_clean.startswith(q_no_space) or nome_clean.startswith(q_no_space):
                prefix_matches.append(b)
            elif q_no_space in nome_clean or q in b.nome.lower():
                other_matches.append(b)

        return exact_matches + prefix_matches + other_matches

    def _find_exact_match(self, query: str) -> Optional[BibleBook]:
        q = query.strip().lower().replace(" ", "")
        for b in self._all_books:
            if b.abreviacao.lower().replace(" ", "") == q:
                return b
        # Tenta com o BibleService para apelidos canônicos
        return self.bible_service.find_book(self.versao_id, query.strip())

    def _get_total_chapters(self, book: BibleBook) -> int:
        return self.bible_service.repo.get_book_chapters_count(book.id)

    def _update_preview(self) -> None:
        parts = []
        if self._selected_book:
            parts.append(self._selected_book.nome.upper())
            if self._selected_chapter:
                parts.append(str(self._selected_chapter))
                if self._selected_verse:
                    if self.selected_verse_end and self.selected_verse_end > self._selected_verse:
                        parts.append(f":{self._selected_verse}-{self.selected_verse_end}")
                    else:
                        parts.append(f":{self._selected_verse}")
        self.lbl_reference_preview.setText(" ".join(parts) if parts else "BUSCA BÍBLICA RÁPIDA")
