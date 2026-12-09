"""Folha de estilos (QSS) para temas Claro e Escuro do TeleLy."""
from __future__ import annotations

# ==============================================================================
# TOKENS DE CORES FIXAS DAS ABAS PRINCIPAIS (independentes do tema claro/escuro)
# ==============================================================================
TAB_BAR_BG_SOLID = "#172554"          # Azul escuro sólido para abas em estado normal
TAB_BAR_HOVER_SOLID = "#1e40af"       # Azul intermediário ao passar o mouse
TAB_BAR_SELECTED_SOLID = "#2563eb"    # Azul vivo sólido para a aba selecionada
TAB_BAR_ACCENT_LINE = "#60a5fa"       # Detalhe discreto de destaque inferior
TAB_BAR_TEXT_COLOR = "#ffffff"        # Texto sempre branco

# ==========================================
# ☀️ TEMA CLARO MODERNO (PADRÃO DE FÁBRICA)
# ==========================================
LIGHT_THEME_QSS = """
/* Reset e Geral */
QWidget {
    background-color: #f8f9fa;
    color: #1e293b;
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
    font-size: 13px;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
}

/* Janela Principal */
QMainWindow {
    background-color: #f1f5f9;
}

/* Barra de Abas Principal */
QTabWidget::pane {
    border: 1px solid #e2e8f0;
    background-color: #ffffff;
    border-radius: 6px;
}

QTabBar::tab {
    background-color: #172554;
    color: #ffffff;
    padding: 4px 12px;
    margin-right: 3px;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    font-weight: 600;
    font-size: 12px;
    min-height: 28px;
    max-height: 30px;
    border-bottom: 2px solid transparent;
}

QTabBar::tab:selected {
    background-color: #2563eb;
    color: #ffffff;
    border-bottom: 2px solid #60a5fa;
}

QTabBar::tab:hover:!selected {
    background-color: #1e40af;
    color: #ffffff;
}

/* Botões Gerais */
QPushButton {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 5px;
    padding: 6px 14px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #f1f5f9;
    border-color: #94a3b8;
}

QPushButton:pressed {
    background-color: #e2e8f0;
}

QPushButton:disabled {
    background-color: #f8fafc;
    color: #94a3b8;
    border-color: #e2e8f0;
}

/* Botões de Aumento/Diminuição de Fonte */
QPushButton.btn-font-step {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
    min-width: 44px;
    max-width: 52px;
    min-height: 28px;
    padding: 2px 4px;
    font-weight: bold;
    font-size: 13px;
}

QPushButton.btn-font-step:hover {
    background-color: #e0e7ff;
    border-color: #2563eb;
    color: #1e40af;
}

QPushButton.btn-font-step:pressed {
    background-color: #c7d2fe;
}

/* Botão de Destaque / Ação Primária */
QPushButton.btn-primary {
    background-color: #2563eb;
    color: #ffffff;
    border: 1px solid #1d4ed8;
    font-weight: 600;
}

QPushButton.btn-primary:hover {
    background-color: #1d4ed8;
}

QPushButton.btn-primary:pressed {
    background-color: #1e40af;
}

QPushButton.btn-primary:disabled {
    background-color: #93c5fd;
    color: #eff6ff;
    border-color: #bfdbfe;
}

/* Botão Sucesso / Adicionar ao Dia (Verde) */
QPushButton.btn-success {
    background-color: #16a34a;
    color: #ffffff;
    border: 1px solid #15803d;
    font-weight: 600;
}

QPushButton.btn-success:hover {
    background-color: #15803d;
}

QPushButton.btn-success:pressed {
    background-color: #166534;
}

QPushButton.btn-success:disabled {
    background-color: #86efac;
    color: #f0fdf4;
    border-color: #bbf7d0;
}

/* Botão Excluir / Perigo (Vermelho) */
QPushButton.btn-danger {
    background-color: #dc2626;
    color: #ffffff;
    border: 1px solid #b91c1c;
    font-weight: 600;
}

QPushButton.btn-danger:hover {
    background-color: #b91c1c;
}

QPushButton.btn-danger:pressed {
    background-color: #991b1b;
}

QPushButton.btn-danger:disabled {
    background-color: #fca5a5;
    color: #fef2f2;
    border-color: #fecaca;
}

/* Botão Limpar / Aviso (Amarelo Claro com Texto Escuro) */
QPushButton.btn-warning {
    background-color: #fef08a;
    color: #713f12;
    border: 1px solid #facc15;
    font-weight: 600;
}

QPushButton.btn-warning:hover {
    background-color: #fde047;
    border-color: #eab308;
    color: #582f09;
}

QPushButton.btn-warning:pressed {
    background-color: #facc15;
}

QPushButton.btn-warning:disabled {
    background-color: #fef9c3;
    color: #a1a1aa;
    border-color: #fef08a;
}

/* Botão Editar / Informação (Azul) */
QPushButton.btn-edit, QPushButton.btn-info {
    background-color: #0284c7;
    color: #ffffff;
    border: 1px solid #0369a1;
    font-weight: 600;
}

QPushButton.btn-edit:hover, QPushButton.btn-info:hover {
    background-color: #0369a1;
}

QPushButton.btn-edit:pressed, QPushButton.btn-info:pressed {
    background-color: #075985;
}

QPushButton.btn-edit:disabled, QPushButton.btn-info:disabled {
    background-color: #7dd3fc;
    color: #f0f9ff;
    border-color: #bae6fd;
}

/* Botão Projeção / Live */
QPushButton.btn-live {
    background-color: #16a34a;
    color: #ffffff;
    border: 1px solid #15803d;
    font-weight: 600;
}

QPushButton.btn-live:hover {
    background-color: #15803d;
}

/* Botões Ghost para o Cabeçalho */
QPushButton.btn-ghost {
    background-color: transparent;
    color: #475569;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 500;
}

QPushButton.btn-ghost:hover {
    background-color: #f1f5f9;
    color: #0f172a;
    border-color: #94a3b8;
}

QPushButton.btn-ghost:pressed {
    background-color: #e2e8f0;
}

/* Barra de Controles de Projeção (Aba Apresentações) */
ControlBarWidget {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 6px 12px;
}

ControlBarWidget QLabel {
    color: #1e293b;
    font-size: 13px;
    background-color: transparent;
}

/* Cards de Pré-visualização (LivePreviewPanel) */
QFrame.preview-card {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 4px;
}

/* Campos de Entrada */
QLineEdit, QComboBox, QDateEdit, QTextEdit {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 5px;
    padding: 6px 10px;
    min-height: 24px;
}

QSpinBox {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 5px;
    padding: 2px 20px 2px 6px;
    min-height: 24px;
}

QSpinBox::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 18px;
    border-left: 1px solid #cbd5e1;
    border-bottom: 1px solid #cbd5e1;
    border-top-right-radius: 4px;
    background-color: #f8fafc;
}

QSpinBox::up-button:hover {
    background-color: #e2e8f0;
}

QSpinBox::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 18px;
    border-left: 1px solid #cbd5e1;
    border-bottom-right-radius: 4px;
    background-color: #f8fafc;
}

QSpinBox::down-button:hover {
    background-color: #e2e8f0;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QDateEdit:focus, QTextEdit:focus {
    border: 1px solid #2563eb;
    background-color: #ffffff;
}

/* Listas */
QListWidget, QListView {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 4px;
}

QListWidget::item {
    padding: 6px 10px;
    border-radius: 4px;
    margin-bottom: 2px;
}

QListWidget::item:hover {
    background-color: #f1f5f9;
}

QListWidget::item:selected {
    background-color: #2563eb;
    color: #ffffff;
}

/* Barras de Rolagem Claras */
QScrollBar:vertical {
    border: none;
    background-color: #f1f5f9;
    width: 8px;
    margin: 0px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background-color: #cbd5e1;
    min-height: 24px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background-color: #94a3b8;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    border: none;
    height: 0px;
}

QScrollBar:horizontal {
    border: none;
    background-color: #f1f5f9;
    height: 8px;
    margin: 0px;
    border-radius: 4px;
}

QScrollBar::handle:horizontal {
    background-color: #cbd5e1;
    min-width: 24px;
    border-radius: 4px;
}

QScrollBar::handle:horizontal:hover {
    background-color: #94a3b8;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
    border: none;
    width: 0px;
}

/* Divisores (QSplitter) */
QSplitter::handle {
    background-color: #e2e8f0;
}

QSplitter::handle:horizontal {
    width: 4px;
}

QSplitter::handle:vertical {
    height: 4px;
}

QSplitter::handle:hover {
    background-color: #2563eb;
}

/* Área de Rolagem */
QScrollArea {
    border: none;
    background-color: transparent;
}

/* Menus de Contexto */
QMenu {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 4px;
}

QMenu::item {
    padding: 6px 20px;
    border-radius: 4px;
}

QMenu::item:selected {
    background-color: #2563eb;
    color: #ffffff;
}

QMenu::separator {
    height: 1px;
    background-color: #e2e8f0;
    margin: 4px 0px;
}

/* Painéis de Agrupamento */
QGroupBox {
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    margin-top: 14px;
    padding-top: 14px;
    font-weight: 600;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 6px;
    color: #475569;
}
"""

# ==========================================
# 🌙 TEMA ESCURO (OPCIONAL / ALTERNÁVEL)
# ==========================================
DARK_THEME_QSS = """
/* Reset e Geral */
QWidget {
    background-color: #1e1e24;
    color: #f0f0f5;
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
    font-size: 13px;
    selection-background-color: #3d5afe;
    selection-color: #ffffff;
}

/* Janela Principal */
QMainWindow {
    background-color: #18181c;
}

/* Barra de Abas Principal */
QTabWidget::pane {
    border: 1px solid #2d2d38;
    background-color: #1e1e24;
    border-radius: 6px;
}

QTabBar::tab {
    background-color: #172554;
    color: #ffffff;
    padding: 4px 12px;
    margin-right: 3px;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    font-weight: 600;
    font-size: 12px;
    min-height: 28px;
    max-height: 30px;
    border-bottom: 2px solid transparent;
}

QTabBar::tab:selected {
    background-color: #2563eb;
    color: #ffffff;
    border-bottom: 2px solid #60a5fa;
}

QTabBar::tab:hover:!selected {
    background-color: #1e40af;
    color: #ffffff;
}

/* Botões */
QPushButton {
    background-color: #2b2b36;
    color: #f0f0f5;
    border: 1px solid #3d3d4e;
    border-radius: 5px;
    padding: 6px 14px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #383848;
    border-color: #55556d;
}

QPushButton:pressed {
    background-color: #22222c;
}

QPushButton:disabled {
    background-color: #1b1b22;
    color: #606070;
    border-color: #272733;
}

/* Botões de Aumento/Diminuição de Fonte */
QPushButton.btn-font-step {
    background-color: #2b2b3a;
    color: #ffffff;
    border: 1px solid #4a4d6d;
    border-radius: 4px;
    min-width: 44px;
    max-width: 52px;
    min-height: 28px;
    padding: 2px 4px;
    font-weight: bold;
    font-size: 13px;
}

QPushButton.btn-font-step:hover {
    background-color: #3d4263;
    border-color: #3d5afe;
    color: #ffffff;
}

QPushButton.btn-font-step:pressed {
    background-color: #1d2033;
}

/* Botão de Destaque / Ação Primária */
QPushButton.btn-primary {
    background-color: #3d5afe;
    color: #ffffff;
    border: 1px solid #304ffe;
    font-weight: 600;
}

QPushButton.btn-primary:hover {
    background-color: #536dfe;
}

QPushButton.btn-primary:pressed {
    background-color: #304ffe;
}

/* Botão Sucesso / Adicionar ao Dia (Verde) */
QPushButton.btn-success {
    background-color: #2e7d32;
    color: #ffffff;
    border: 1px solid #1b5e20;
    font-weight: 600;
}

QPushButton.btn-success:hover {
    background-color: #388e3c;
}

QPushButton.btn-success:pressed {
    background-color: #1b5e20;
}

QPushButton.btn-success:disabled {
    background-color: #1e3e22;
    color: #557759;
    border-color: #27472b;
}

/* Botão Excluir / Perigo (Vermelho) */
QPushButton.btn-danger {
    background-color: #c62828;
    color: #ffffff;
    border: 1px solid #8e0000;
    font-weight: 600;
}

QPushButton.btn-danger:hover {
    background-color: #d32f2f;
}

QPushButton.btn-danger:pressed {
    background-color: #b71c1c;
}

QPushButton.btn-danger:disabled {
    background-color: #441818;
    color: #885555;
    border-color: #552222;
}

/* Botão Limpar / Aviso (Amarelo Claro com Texto Escuro) */
QPushButton.btn-warning {
    background-color: #fff176;
    color: #212121;
    border: 1px solid #fbc02d;
    font-weight: 600;
}

QPushButton.btn-warning:hover {
    background-color: #ffee58;
    border-color: #f57f17;
}

QPushButton.btn-warning:pressed {
    background-color: #fbc02d;
}

QPushButton.btn-warning:disabled {
    background-color: #4a452a;
    color: #777255;
    border-color: #555030;
}

/* Botão Editar / Informação (Azul) */
QPushButton.btn-edit, QPushButton.btn-info {
    background-color: #0288d1;
    color: #ffffff;
    border: 1px solid #01579b;
    font-weight: 600;
}

QPushButton.btn-edit:hover, QPushButton.btn-info:hover {
    background-color: #039be5;
}

QPushButton.btn-edit:pressed, QPushButton.btn-info:pressed {
    background-color: #01579b;
}

QPushButton.btn-edit:disabled, QPushButton.btn-info:disabled {
    background-color: #16364a;
    color: #507085;
    border-color: #1f4560;
}

/* Botão Projeção / Live */
QPushButton.btn-live {
    background-color: #2e7d32;
    color: #ffffff;
    border: none;
    font-weight: 600;
}

QPushButton.btn-live:hover {
    background-color: #388e3c;
}

/* Botões Ghost para o Cabeçalho */
QPushButton.btn-ghost {
    background-color: transparent;
    color: #94a3b8;
    border: 1px solid #38384a;
    border-radius: 4px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 500;
}

QPushButton.btn-ghost:hover {
    background-color: #242430;
    color: #f0f0f5;
    border-color: #4f4f66;
}

QPushButton.btn-ghost:pressed {
    background-color: #1a1a24;
}

/* Barra de Controles de Projeção (Aba Apresentações) */
ControlBarWidget {
    background-color: #242430;
    border: 1px solid #323242;
    border-radius: 6px;
    padding: 6px 12px;
}

ControlBarWidget QLabel {
    color: #d0d0e0;
    font-size: 13px;
    background-color: transparent;
}

/* Cards de Pré-visualização (LivePreviewPanel) */
QFrame.preview-card {
    background-color: #20202a;
    border: 1px solid #323242;
    border-radius: 6px;
    padding: 4px;
}

/* Campos de Texto */
QLineEdit, QComboBox, QDateEdit, QTextEdit {
    background-color: #262632;
    color: #f0f0f5;
    border: 1px solid #3a3a4c;
    border-radius: 5px;
    padding: 6px 10px;
    min-height: 24px;
}

QSpinBox {
    background-color: #262632;
    color: #f0f0f5;
    border: 1px solid #3a3a4c;
    border-radius: 5px;
    padding: 2px 20px 2px 6px;
    min-height: 24px;
}

QSpinBox::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 18px;
    border-left: 1px solid #3a3a4c;
    border-bottom: 1px solid #3a3a4c;
    border-top-right-radius: 4px;
    background-color: #242430;
}

QSpinBox::up-button:hover {
    background-color: #323242;
}

QSpinBox::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 18px;
    border-left: 1px solid #3a3a4c;
    border-bottom-right-radius: 4px;
    background-color: #242430;
}

QSpinBox::down-button:hover {
    background-color: #323242;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QDateEdit:focus, QTextEdit:focus {
    border: 1px solid #3d5afe;
    background-color: #2b2b3a;
}

/* Listas */
QListWidget, QListView {
    background-color: #22222b;
    color: #f0f0f5;
    border: 1px solid #2d2d3a;
    border-radius: 6px;
    padding: 4px;
}

QListWidget::item {
    padding: 6px 10px;
    border-radius: 4px;
    margin-bottom: 2px;
}

QListWidget::item:hover {
    background-color: #2c2c38;
}

QListWidget::item:selected {
    background-color: #3d5afe;
    color: #ffffff;
}

/* Barras de Rolagem Sem Textura Quadriculada */
QScrollBar:vertical {
    border: none;
    background-color: #1a1a22;
    width: 8px;
    margin: 0px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background-color: #3e3e50;
    min-height: 24px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background-color: #55556d;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    border: none;
    height: 0px;
}

QScrollBar:horizontal {
    border: none;
    background-color: #1a1a22;
    height: 8px;
    margin: 0px;
    border-radius: 4px;
}

QScrollBar::handle:horizontal {
    background-color: #3e3e50;
    min-width: 24px;
    border-radius: 4px;
}

QScrollBar::handle:horizontal:hover {
    background-color: #55556d;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
    border: none;
    width: 0px;
}

/* Divisores (QSplitter) */
QSplitter::handle {
    background-color: #282836;
}

QSplitter::handle:horizontal {
    width: 4px;
}

QSplitter::handle:vertical {
    height: 4px;
}

QSplitter::handle:hover {
    background-color: #3d5afe;
}

/* Área de Rolagem */
QScrollArea {
    border: none;
    background-color: transparent;
}

/* Menus de Contexto */
QMenu {
    background-color: #252532;
    color: #f0f0f5;
    border: 1px solid #3d3d52;
    border-radius: 6px;
    padding: 4px;
}

QMenu::item {
    padding: 6px 20px;
    border-radius: 4px;
}

QMenu::item:selected {
    background-color: #3d5afe;
    color: #ffffff;
}

QMenu::separator {
    height: 1px;
    background-color: #3a3a4c;
    margin: 4px 0px;
}

/* Painéis de Agrupamento */
QGroupBox {
    border: 1px solid #323242;
    border-radius: 6px;
    margin-top: 14px;
    padding-top: 14px;
    font-weight: 600;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 6px;
    color: #a0a0c0;
}
"""


# ==============================================================================
# SISTEMA CENTRALIZADO DE BOTÕES SEMÂNTICOS (tipo="primario" | "neutro" | "discreto" | "perigo" | ...)
# ==============================================================================
BOTOES_DARK_QSS = """
QPushButton[tipo="neutro"] {
    background-color: #2a2a31;
    color: #e4e4e7;
    border: 1px solid #3a3a44;
    border-radius: 6px;
    padding: 0 12px;
    min-height: 30px;
    max-height: 32px;
    font-weight: 500;
}
QPushButton[tipo="neutro"]:hover {
    background-color: #34343d;
    border-color: #4a4a58;
}
QPushButton[tipo="neutro"]:pressed {
    background-color: #24242a;
}
QPushButton[tipo="neutro"]:disabled {
    background-color: #222228;
    color: #6b6b78;
    border-color: #2e2e37;
}

QPushButton[tipo="primario"] {
    background-color: #3b5bfd;
    color: #ffffff;
    border: 1px solid #3b5bfd;
    border-radius: 6px;
    padding: 0 14px;
    min-height: 30px;
    max-height: 32px;
    font-weight: 600;
}
QPushButton[tipo="primario"]:hover {
    background-color: #4d6bff;
    border-color: #4d6bff;
}
QPushButton[tipo="primario"]:pressed {
    background-color: #2f4be0;
}
QPushButton[tipo="primario"]:disabled {
    background-color: #2a3566;
    border-color: #2a3566;
    color: #8c98c8;
}

QPushButton[tipo="discreto"] {
    background-color: transparent;
    color: #d4d4d8;
    border: 1px solid #3a3a44;
    border-radius: 6px;
    padding: 0 12px;
    min-height: 30px;
    max-height: 32px;
    font-weight: 500;
}
QPushButton[tipo="discreto"]:hover {
    background-color: #2a2a31;
    color: #ffffff;
    border-color: #4a4a58;
}
QPushButton[tipo="discreto"]:pressed {
    background-color: #24242a;
}

QPushButton[tipo="perigo"] {
    background-color: transparent;
    color: #d4d4d8;
    border: 1px solid #3a3a44;
    border-radius: 6px;
    padding: 0 12px;
    min-height: 30px;
    max-height: 32px;
    font-weight: 500;
}
QPushButton[tipo="perigo"]:hover {
    background-color: #3a2024;
    border-color: #7f2d35;
    color: #ff8a8f;
}
QPushButton[tipo="perigo"]:pressed {
    background-color: #4c2329;
    border-color: #9e3640;
    color: #ffa3a7;
}

QPushButton[tipo="icone"] {
    background-color: #2a2a31;
    color: #e4e4e7;
    border: 1px solid #3a3a44;
    border-radius: 6px;
    padding: 0px;
    min-width: 34px;
    max-width: 38px;
    min-height: 30px;
    max-height: 32px;
}
QPushButton[tipo="icone"]:hover {
    background-color: #34343d;
    border-color: #4a4a58;
}
QPushButton[tipo="icone"]:pressed {
    background-color: #24242a;
}

QPushButton[tipo="icone-perigo"] {
    background-color: transparent;
    color: #a1a1aa;
    border: 1px solid #3a3a44;
    border-radius: 6px;
    padding: 0px;
    min-width: 34px;
    max-width: 38px;
    min-height: 30px;
    max-height: 32px;
}
QPushButton[tipo="icone-perigo"]:hover {
    background-color: #3a2024;
    border-color: #7f2d35;
    color: #ff8a8f;
}
QPushButton[tipo="icone-perigo"]:pressed {
    background-color: #4c2329;
}

QPushButton[tipo="navegacao"] {
    background-color: #2a2a31;
    color: #e4e4e7;
    border: 1px solid #3a3a44;
    border-radius: 6px;
    padding: 0 16px;
    min-height: 36px;
    max-height: 38px;
    font-weight: 600;
    font-size: 13px;
}
QPushButton[tipo="navegacao"]:hover {
    background-color: #34343d;
    border-color: #4a4a58;
}
QPushButton[tipo="navegacao"]:pressed {
    background-color: #24242a;
}

QPushButton[tipo="navegacao-primario"] {
    background-color: #3b5bfd;
    color: #ffffff;
    border: 1px solid #3b5bfd;
    border-radius: 6px;
    padding: 0 16px;
    min-height: 36px;
    max-height: 38px;
    font-weight: 600;
    font-size: 13px;
}
QPushButton[tipo="navegacao-primario"]:hover {
    background-color: #4d6bff;
    border-color: #4d6bff;
}
QPushButton[tipo="navegacao-primario"]:pressed {
    background-color: #2f4be0;
}

/* Controle agrupado de Fonte (- 90 pt +) */
#font_stepper {
    background-color: #24242b;
    border: 1px solid #3a3a44;
    border-radius: 6px;
    min-height: 30px;
    max-height: 32px;
}
#font_stepper QPushButton {
    background-color: transparent;
    color: #e4e4e7;
    border: none;
    border-radius: 5px;
    min-width: 30px;
    max-width: 32px;
    min-height: 28px;
    max-height: 30px;
    padding: 0px;
}
#font_stepper QPushButton:hover {
    background-color: #34343d;
}
#font_stepper QPushButton:pressed {
    background-color: #2a2a31;
}
#font_stepper QLabel {
    background-color: transparent;
    border: none;
    color: #e4e4e7;
    font-weight: 600;
    min-width: 48px;
    padding: 0 4px;
}
"""

BOTOES_LIGHT_QSS = """
QPushButton[tipo="neutro"] {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 0 12px;
    min-height: 30px;
    max-height: 32px;
    font-weight: 500;
}
QPushButton[tipo="neutro"]:hover {
    background-color: #f1f5f9;
    border-color: #94a3b8;
}
QPushButton[tipo="neutro"]:pressed {
    background-color: #e2e8f0;
}
QPushButton[tipo="neutro"]:disabled {
    background-color: #f8fafc;
    color: #94a3b8;
    border-color: #e2e8f0;
}

QPushButton[tipo="primario"] {
    background-color: #2563eb;
    color: #ffffff;
    border: 1px solid #2563eb;
    border-radius: 6px;
    padding: 0 14px;
    min-height: 30px;
    max-height: 32px;
    font-weight: 600;
}
QPushButton[tipo="primario"]:hover {
    background-color: #1d4ed8;
    border-color: #1d4ed8;
}
QPushButton[tipo="primario"]:pressed {
    background-color: #1e40af;
}
QPushButton[tipo="primario"]:disabled {
    background-color: #93c5fd;
    border-color: #93c5fd;
    color: #eff6ff;
}

QPushButton[tipo="discreto"] {
    background-color: transparent;
    color: #334155;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 0 12px;
    min-height: 30px;
    max-height: 32px;
    font-weight: 500;
}
QPushButton[tipo="discreto"]:hover {
    background-color: #f1f5f9;
    color: #0f172a;
    border-color: #94a3b8;
}
QPushButton[tipo="discreto"]:pressed {
    background-color: #e2e8f0;
}

QPushButton[tipo="perigo"] {
    background-color: transparent;
    color: #475569;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 0 12px;
    min-height: 30px;
    max-height: 32px;
    font-weight: 500;
}
QPushButton[tipo="perigo"]:hover {
    background-color: #fee2e2;
    border-color: #ef4444;
    color: #b91c1c;
}
QPushButton[tipo="perigo"]:pressed {
    background-color: #fecaca;
    border-color: #dc2626;
    color: #991b1b;
}

QPushButton[tipo="icone"] {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 0px;
    min-width: 34px;
    max-width: 38px;
    min-height: 30px;
    max-height: 32px;
}
QPushButton[tipo="icone"]:hover {
    background-color: #f1f5f9;
    border-color: #94a3b8;
}
QPushButton[tipo="icone"]:pressed {
    background-color: #e2e8f0;
}

QPushButton[tipo="icone-perigo"] {
    background-color: transparent;
    color: #64748b;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 0px;
    min-width: 34px;
    max-width: 38px;
    min-height: 30px;
    max-height: 32px;
}
QPushButton[tipo="icone-perigo"]:hover {
    background-color: #fee2e2;
    border-color: #ef4444;
    color: #b91c1c;
}
QPushButton[tipo="icone-perigo"]:pressed {
    background-color: #fecaca;
}

QPushButton[tipo="navegacao"] {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 0 16px;
    min-height: 36px;
    max-height: 38px;
    font-weight: 600;
    font-size: 13px;
}
QPushButton[tipo="navegacao"]:hover {
    background-color: #f1f5f9;
    border-color: #94a3b8;
}
QPushButton[tipo="navegacao"]:pressed {
    background-color: #e2e8f0;
}

QPushButton[tipo="navegacao-primario"] {
    background-color: #2563eb;
    color: #ffffff;
    border: 1px solid #2563eb;
    border-radius: 6px;
    padding: 0 16px;
    min-height: 36px;
    max-height: 38px;
    font-weight: 600;
    font-size: 13px;
}
QPushButton[tipo="navegacao-primario"]:hover {
    background-color: #1d4ed8;
    border-color: #1d4ed8;
}
QPushButton[tipo="navegacao-primario"]:pressed {
    background-color: #1e40af;
}

/* Controle agrupado de Fonte (- 90 pt +) */
#font_stepper {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    min-height: 30px;
    max-height: 32px;
}
#font_stepper QPushButton {
    background-color: transparent;
    color: #1e293b;
    border: none;
    border-radius: 5px;
    min-width: 30px;
    max-width: 32px;
    min-height: 28px;
    max-height: 30px;
    padding: 0px;
}
#font_stepper QPushButton:hover {
    background-color: #f1f5f9;
}
#font_stepper QPushButton:pressed {
    background-color: #e2e8f0;
}
#font_stepper QLabel {
    background-color: transparent;
    border: none;
    color: #1e293b;
    font-weight: 600;
    min-width: 48px;
    padding: 0 4px;
}
"""


def get_theme_qss(theme_mode: str) -> str:
    """Retorna a folha de estilo para o modo de tema especificado ('light' ou 'dark')."""
    if theme_mode == "dark":
        return DARK_THEME_QSS + BOTOES_DARK_QSS
    return LIGHT_THEME_QSS + BOTOES_LIGHT_QSS
