"""Diálogo de pesquisa de letras na web com QWebEngineView (e fallback para navegador padrão)."""
from __future__ import annotations

import logging
import re
from typing import Optional
from urllib.parse import quote_plus

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QProgressBar,
    QMessageBox,
    QWidget,
    QFrame,
)

from app.core.paths import get_icon_path, get_web_profile_dir
from app.services.song_txt_parser import normalize_captured_lyrics

logger = logging.getLogger("telely.web_song_search")

_shared_web_profile = None


def _get_shared_web_profile():
    """Mantém um único QWebEngineProfile ligado ao QApplication para evitar destruição antes da QWebEnginePage."""
    global _shared_web_profile
    if _shared_web_profile is None:
        from PySide6.QtWebEngineCore import QWebEngineProfile

        profile_dir = get_web_profile_dir()
        _shared_web_profile = QWebEngineProfile("TeleLyWebSearch", QApplication.instance())
        _shared_web_profile.setPersistentStoragePath(str(profile_dir / "storage"))
        _shared_web_profile.setCachePath(str(profile_dir / "cache"))
        _shared_web_profile.downloadRequested.connect(lambda item: item.cancel())
    return _shared_web_profile

OFFLINE_HTML = """
<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<style>
  body {
    font-family: 'Segoe UI', sans-serif;
    background: #f8fafc;
    color: #1e293b;
    display: flex;
    align-items: center;
    justify-content: center;
    height: 90vh;
    margin: 0;
  }
  .card {
    background: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 10px;
    padding: 28px 32px;
    max-width: 480px;
    text-align: center;
    box-shadow: 0 2px 10px rgba(0,0,0,0.06);
  }
  h2 { margin-top: 0; color: #1e293b; }
  p { color: #475569; line-height: 1.5; }
</style>
</head>
<body>
  <div class="card">
    <h2>Sem conexão com a internet</h2>
    <p>Não foi possível carregar a página solicitada. Verifique sua conexão de rede e tente recarregar.</p>
    <p>O restante do <b>TeleLy</b> continua funcionando 100% offline.</p>
  </div>
</body>
</html>
"""

COPYRIGHT_NOTICE = (
    "Letras de músicas costumam ter direitos autorais. "
    "Use de acordo com as permissões da sua igreja."
)


def is_webengine_available() -> bool:
    """Verifica se PySide6 QtWebEngine está disponível neste ambiente."""
    try:
        from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: F401
        from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEnginePage  # noqa: F401
        return True
    except Exception:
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
    """Janela de pesquisa de música na web com navegador embutido ou fallback do sistema."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("TeleLy - Pesquisar Música na Web")
        self.resize(1024, 700)
        self.setMinimumSize(720, 500)

        ico_path = get_icon_path("logo.ico")
        if ico_path and ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        self.captured_lyrics: str = ""
        self.captured_title: str = ""
        self._last_search_term: str = ""
        self._using_fallback: bool = False
        self.web_view = None
        self._web_profile = None
        self._web_page = None

        self._init_ui()

    @property
    def is_fallback_mode(self) -> bool:
        return self._using_fallback

    def _init_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(10, 10, 10, 8)
        root_layout.setSpacing(8)

        # Tenta inicializar o navegador embutido (QWebEngineView)
        webengine_ok = False
        if is_webengine_available():
            try:
                webengine_ok = self._build_webengine_ui(root_layout)
            except Exception as e:
                logger.warning("Falha ao inicializar QWebEngineView, usando fallback: %s", e)
                webengine_ok = False

        if not webengine_ok:
            self._using_fallback = True
            self._build_fallback_ui(root_layout)

        # Rodapé discreto de direitos autorais (presente nos dois modos)
        self.lbl_copyright = QLabel(COPYRIGHT_NOTICE)
        self.lbl_copyright.setStyleSheet("color: #888899; font-size: 11px; padding-top: 2px;")
        self.lbl_copyright.setWordWrap(True)
        root_layout.addWidget(self.lbl_copyright)

    def _build_webengine_ui(self, root_layout: QVBoxLayout) -> bool:
        from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
        from PySide6.QtWebEngineWidgets import QWebEngineView

        class SafeWebEnginePage(QWebEnginePage):
            """Bloqueia navegação file://, pop-ups e silencia spam de console JS de anúncios."""

            def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:
                if url.scheme().lower() == "file":
                    return False
                return super().acceptNavigationRequest(url, nav_type, is_main_frame)

            def createWindow(self, win_type):
                # Bloqueia pop-ups
                return None

            def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID) -> None:
                # Evita poluição do terminal com erros de scripts de anúncios de terceiros
                return

        # Barra superior de navegação e busca
        nav_bar = QHBoxLayout()
        nav_bar.setSpacing(6)

        self.btn_back = QPushButton("◄")
        self.btn_back.setFixedWidth(34)
        self.btn_back.setToolTip("Voltar")
        nav_bar.addWidget(self.btn_back)

        self.btn_forward = QPushButton("►")
        self.btn_forward.setFixedWidth(34)
        self.btn_forward.setToolTip("Avançar")
        nav_bar.addWidget(self.btn_forward)

        self.btn_reload = QPushButton("↻")
        self.btn_reload.setFixedWidth(34)
        self.btn_reload.setToolTip("Recarregar")
        nav_bar.addWidget(self.btn_reload)

        self.txt_address = QLineEdit()
        self.txt_address.setPlaceholderText("Digite o nome da música para buscar ou um endereço web...")
        self.txt_address.returnPressed.connect(self._on_navigate_clicked)
        nav_bar.addWidget(self.txt_address, stretch=1)

        self.btn_go = QPushButton("Buscar / Ir")
        self.btn_go.setProperty("class", "btn-primary")
        self.btn_go.clicked.connect(self._on_navigate_clicked)
        nav_bar.addWidget(self.btn_go)

        root_layout.addLayout(nav_bar)

        # Indicador de carregamento
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumHeight(4)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setVisible(False)
        root_layout.addWidget(self.progress_bar)

        # Perfil isolado compartilhado (ligado ao QApplication) -> evita crash/aviso ao fechar a página
        self._web_profile = _get_shared_web_profile()
        self._web_page = SafeWebEnginePage(self._web_profile, self)

        # Desativa recursos pesados/WebGL/WebGPU desnecessários para leitura de letras
        settings = self._web_page.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.AutoLoadIconsForPage, False)

        self.web_view = QWebEngineView(self)
        self.web_view.setPage(self._web_page)

        self.btn_back.clicked.connect(self.web_view.back)
        self.btn_forward.clicked.connect(self.web_view.forward)
        self.btn_reload.clicked.connect(self.web_view.reload)

        self.web_view.loadStarted.connect(self._on_load_started)
        self.web_view.loadProgress.connect(self._on_load_progress)
        self.web_view.loadFinished.connect(self._on_load_finished)
        self.web_view.urlChanged.connect(self._on_url_changed)

        root_layout.addWidget(self.web_view, stretch=1)

        # Barra de instruções + captura
        hint_lbl = QLabel(
            "Pesquise a música, abra a página desejada, selecione a letra com o mouse e clique em 'Usar texto selecionado'."
        )
        hint_lbl.setStyleSheet("color: #64748b; font-size: 11px;")
        root_layout.addWidget(hint_lbl)

        action_bar = QHBoxLayout()
        action_bar.setSpacing(8)

        self.btn_use_selected = QPushButton("Usar texto selecionado")
        self.btn_use_selected.setProperty("class", "btn-primary")
        self.btn_use_selected.clicked.connect(self._on_use_selected_text)
        action_bar.addWidget(self.btn_use_selected)

        self.btn_use_clipboard = QPushButton("Usar texto da área de transferência")
        self.btn_use_clipboard.clicked.connect(self._on_use_clipboard_text)
        action_bar.addWidget(self.btn_use_clipboard)

        action_bar.addStretch(1)

        self.btn_close = QPushButton("Fechar")
        self.btn_close.clicked.connect(self.reject)
        action_bar.addWidget(self.btn_close)

        root_layout.addLayout(action_bar)
        return True

    def _build_fallback_ui(self, root_layout: QVBoxLayout) -> None:
        """Fallback quando QWebEngineView não está disponível ou falha ao carregar."""
        card = QFrame(self)
        card.setProperty("class", "preview-card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(20, 20, 20, 20)
        c_layout.setSpacing(12)

        lbl_info = QLabel(
            "<b>Navegador embutido indisponível neste ambiente.</b><br>"
            "Você pode abrir a busca no navegador padrão do computador, copiar a letra desejada "
            "e clicar em <b>Colar letra da área de transferência</b>."
        )
        lbl_info.setWordWrap(True)
        c_layout.addWidget(lbl_info)

        search_row = QHBoxLayout()
        self.txt_address = QLineEdit()
        self.txt_address.setPlaceholderText("Digite o nome da música para buscar...")
        self.txt_address.returnPressed.connect(self._on_open_external_browser)
        search_row.addWidget(self.txt_address, stretch=1)

        self.btn_open_external = QPushButton("Abrir busca no navegador")
        self.btn_open_external.clicked.connect(self._on_open_external_browser)
        search_row.addWidget(self.btn_open_external)
        c_layout.addLayout(search_row)

        btn_row = QHBoxLayout()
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
    def _on_navigate_clicked(self) -> None:
        raw = self.txt_address.text().strip()
        if not raw:
            return
        self._last_search_term = raw
        try:
            url_str = build_search_url(raw)
        except ValueError as e:
            QMessageBox.warning(self, "Endereço Bloqueado", str(e))
            return

        if self.web_view is not None:
            self.web_view.setUrl(QUrl(url_str))

    def _on_open_external_browser(self) -> None:
        raw = self.txt_address.text().strip()
        self._last_search_term = raw
        try:
            url_str = build_search_url(raw)
        except ValueError as e:
            QMessageBox.warning(self, "Endereço Bloqueado", str(e))
            return
        QDesktopServices.openUrl(QUrl(url_str))

    def _on_load_started(self) -> None:
        self.progress_bar.setValue(10)
        self.progress_bar.setVisible(True)

    def _on_load_progress(self, progress: int) -> None:
        self.progress_bar.setValue(progress)

    def _on_load_finished(self, ok: bool) -> None:
        self.progress_bar.setVisible(False)
        if not ok and self.web_view is not None and self._web_page is not None:
            current_url = self.web_view.url().toString()
            if current_url and current_url != "about:blank" and not current_url.startswith("data:"):
                # Só exibe página de sem conexão se o documento realmente estiver vazio
                # (evita sobrescrever páginas válidas após redirecionamentos ou scripts de anúncios abortados)
                def _check_empty_body(text_len) -> None:
                    if not text_len and self.web_view is not None:
                        self.web_view.setHtml(OFFLINE_HTML)

                try:
                    self._web_page.runJavaScript(
                        "document.body ? document.body.innerText.trim().length : 0",
                        _check_empty_body,
                    )
                except Exception:
                    pass

    def done(self, result: int) -> None:
        """Desanexa e libera a QWebEnginePage antes do fechamento para evitar avisos do QWebEngineProfile."""
        if self.web_view is not None:
            try:
                self.web_view.stop()
                self.web_view.setPage(None)
            except Exception:
                pass
        if self._web_page is not None:
            try:
                self._web_page.deleteLater()
            except Exception:
                pass
            self._web_page = None
        super().done(result)

    def _on_url_changed(self, url: QUrl) -> None:
        s = url.toString()
        if s and s != "about:blank" and not s.startswith("data:"):
            self.txt_address.setText(s)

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
