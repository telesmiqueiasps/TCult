"""Diálogo de pesquisa de letras na web usando o navegador padrão do sistema e área de transferência."""
from __future__ import annotations

import logging
import re
from typing import Optional
from urllib.parse import quote_plus

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QMessageBox,
    QWidget,
    QFrame,
)

from app.core.paths import get_icon_path
from app.services.song_txt_parser import normalize_captured_lyrics

logger = logging.getLogger("telely.web_song_search")

COPYRIGHT_NOTICE = (
    "Letras de músicas costumam ter direitos autorais. "
    "Use de acordo com as permissões da sua igreja."
)


def is_webengine_available() -> bool:
    """QtWebEngine não é empacotado para manter o executável leve; usa navegador padrão do sistema."""
    return False


def build_search_url(query_or_url: str) -> str:
    """Converte um termo em busca 'letra <termo>' ou mantém URL http/https válida (bloqueia file://)."""
    raw = query_or_url.strip()
    if not raw:
        return "https://duckduckgo.com/"

    lower = raw.lower()
    if lower.startswith("file://"):
        raise ValueError("Acesso a arquivos locais (file://) é bloqueado por segurança.")

    if lower.startswith("http://") or lower.startswith("https://"):
        return raw

    # Detecta domínio digitado sem protocolo (ex: letras.mus.br/...)
    if " " not in raw and "." in raw and not raw.startswith("."):
        return f"https://{raw}"

    search_term = raw if lower.startswith("letra ") else f"letra {raw}"
    return f"https://duckduckgo.com/?q={quote_plus(search_term)}"


def suggest_song_title(search_term: str, page_title: str = "") -> str:
    """Sugere um título limpo para a música a partir do termo pesquisado ou do título da página."""
    term = search_term.strip()
    if term and not term.lower().startswith(("http://", "https://")) and "." not in term:
        cleaned = re.sub(r"^\s*letra\s+", "", term, flags=re.IGNORECASE).strip()
        if cleaned:
            return cleaned.title()

    pt = page_title.strip()
    if pt:
        # Remove sufixos comuns de sites/buscadores
        pt = re.split(r"\s*[\-|–|—|\|]\s*", pt)[0].strip()
        pt = re.sub(r"^\s*letra\s+(de\s+)?", "", pt, flags=re.IGNORECASE).strip()
        if pt:
            return pt
    return ""


class WebSongSearchDialog(QDialog):
    """Janela de pesquisa de música na web usando o navegador padrão do sistema e área de transferência."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("TeleLy - Pesquisar Música na Web")
        self.resize(620, 270)
        self.setMinimumSize(520, 240)

        ico_path = get_icon_path("logo.ico")
        if ico_path and ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        self.captured_lyrics: str = ""
        self.captured_title: str = ""
        self._last_search_term: str = ""
        self._using_fallback: bool = True
        self.web_view = None

        self._init_ui()

    @property
    def is_fallback_mode(self) -> bool:
        return self._using_fallback

    def _init_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(14, 14, 14, 10)
        root_layout.setSpacing(10)

        self._using_fallback = True
        self._build_fallback_ui(root_layout)

        # Rodapé discreto de direitos autorais
        self.lbl_copyright = QLabel(COPYRIGHT_NOTICE)
        self.lbl_copyright.setStyleSheet("color: #888899; font-size: 11px; padding-top: 2px;")
        self.lbl_copyright.setWordWrap(True)
        root_layout.addWidget(self.lbl_copyright)

    def _build_fallback_ui(self, root_layout: QVBoxLayout) -> None:
        """Interface leve usando o navegador padrão do sistema + colar da área de transferência."""
        card = QFrame(self)
        card.setProperty("class", "preview-card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(18, 16, 18, 16)
        c_layout.setSpacing(12)

        lbl_info = QLabel(
            "<b>Pesquisar letra na internet</b><br>"
            "1. Digite o nome da música abaixo e clique em <b>Abrir busca no navegador</b>.<br>"
            "2. Copie a letra desejada no site (<b>Ctrl+C</b>).<br>"
            "3. Volte aqui e clique em <b>Colar letra da área de transferência</b>."
        )
        lbl_info.setWordWrap(True)
        c_layout.addWidget(lbl_info)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.txt_address = QLineEdit()
        self.txt_address.setPlaceholderText("Digite o nome da música para buscar (ex: Grandioso És Tu)...")
        self.txt_address.returnPressed.connect(self._on_open_external_browser)
        search_row.addWidget(self.txt_address, stretch=1)

        self.btn_open_external = QPushButton("Abrir busca no navegador")
        self.btn_open_external.clicked.connect(self._on_open_external_browser)
        search_row.addWidget(self.btn_open_external)
        c_layout.addLayout(search_row)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.btn_use_clipboard = QPushButton("Colar letra da área de transferência")
        self.btn_use_clipboard.setProperty("class", "btn-primary")
        self.btn_use_clipboard.clicked.connect(self._on_use_clipboard_text)
        btn_row.addWidget(self.btn_use_clipboard)

        btn_row.addStretch(1)
        self.btn_close = QPushButton("Cancelar")
        self.btn_close.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_close)
        c_layout.addLayout(btn_row)

        root_layout.addWidget(card, stretch=1)

    # ---------------- AÇÕES DE NAVEGAÇÃO ----------------
    def _on_open_external_browser(self) -> None:
        raw = self.txt_address.text().strip()
        self._last_search_term = raw
        try:
            url_str = build_search_url(raw)
        except ValueError as e:
            QMessageBox.warning(self, "Endereço Bloqueado", str(e))
            return
        QDesktopServices.openUrl(QUrl(url_str))

    # ---------------- CAPTURA DE LETRA ----------------
    def _on_use_selected_text(self) -> None:
        if self.web_view is None:
            return
        page = self.web_view.page()
        raw = page.selectedText() if page is not None else ""
        normalized = normalize_captured_lyrics(raw)
        if not normalized:
            QMessageBox.information(
                self,
                "Nenhum Texto Selecionado",
                "Selecione a letra da música na página com o mouse antes de clicar em 'Usar texto selecionado'.",
            )
            return

        page_title = page.title() if page is not None else ""
        self.captured_lyrics = normalized
        self.captured_title = suggest_song_title(self._last_search_term, page_title)
        self.accept()

    def _on_use_clipboard_text(self) -> None:
        clipboard = QGuiApplication.clipboard()
        raw = clipboard.text() if clipboard else ""
        normalized = normalize_captured_lyrics(raw)
        if not normalized:
            QMessageBox.information(
                self,
                "Área de Transferência Vazia",
                "Não há texto na área de transferência. Copie a letra desejada (Ctrl+C) e tente novamente.",
            )
            return

        page_title = ""
        if self.web_view is not None and self.web_view.page() is not None:
            page_title = self.web_view.page().title()
        self.captured_lyrics = normalized
        self.captured_title = suggest_song_title(self._last_search_term or self.txt_address.text(), page_title)
        self.accept()
