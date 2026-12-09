"""Aba de Avisos: digitação, imagem de fundo, fonte/cor/tamanho e posicionamento interativo do texto."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFontComboBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.core.constants import (
    CONFIG_KEY_THEME_MODE,
    DEFAULT_THEME_MODE,
    MAX_FONT_SIZE,
    MIN_FONT_SIZE,
)
from app.db.repositories.settings_repo import SettingsRepository
from app.models.projection import OverlayContent, OverlayType
from app.services.projection_service import ProjectionService
from app.ui.icons_lucide import lucide_icon
from app.ui.render_helper import render_notice_overlay

logger = logging.getLogger("telely.notices_page")

CONFIG_KEY_NOTICE_LAST = "notice_last_config"
DEFAULT_NOTICE_FONT_SIZE = 56


def default_notice_config() -> Dict[str, Any]:
    return {
        "text": "",
        "font_family": "Segoe UI",
        "font_size": DEFAULT_NOTICE_FONT_SIZE,
        "bold": True,
        "italic": False,
        "text_color": "#ffffff",
        "text_align": "center",
        "bg_mode": "color",
        "bg_color": "#101420",
        "bg_image_path": "",
        "bg_fit_mode": "cover",
        "darken_percent": 0,
        "box_x": 0.08,
        "box_y": 0.25,
        "box_w": 0.84,
        "box_h": 0.50,
    }


class NoticeCanvasWidget(QWidget):
    """Pré-visualização interativa 16:9 onde o operador arrasta e redimensiona a caixa do aviso sobre o fundo."""

    box_changed = Signal(float, float, float, float)  # (box_x, box_y, box_w, box_h)

    HANDLE_SIZE = 14

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumSize(420, 260)
        self.setMouseTracking(True)

        self._config: Dict[str, Any] = default_notice_config()
        self._drag_mode: Optional[str] = None  # "move" | "resize" | None
        self._drag_start_pos = QPoint()
        self._drag_start_box = (0.08, 0.25, 0.84, 0.50)

    def set_config(self, config: Dict[str, Any]) -> None:
        self._config = dict(config)
        self.update()

    def _frame_rect(self) -> QRect:
        """Retângulo 16:9 centralizado dentro do widget de pré-visualização."""
        avail_w = max(1, self.width() - 16)
        avail_h = max(1, self.height() - 16)
        target_ratio = 16.0 / 9.0
        if avail_w / avail_h > target_ratio:
            fh = avail_h
            fw = int(round(fh * target_ratio))
        else:
            fw = avail_w
            fh = int(round(fw / target_ratio))
        fx = (self.width() - fw) // 2
        fy = (self.height() - fh) // 2
        return QRect(fx, fy, max(1, fw), max(1, fh))

    def _box_pixel_rect(self, frame: QRect) -> QRect:
        bx = float(self._config.get("box_x", 0.08))
        by = float(self._config.get("box_y", 0.25))
        bw = float(self._config.get("box_w", 0.84))
        bh = float(self._config.get("box_h", 0.50))
        return QRect(
            frame.left() + int(round(frame.width() * bx)),
            frame.top() + int(round(frame.height() * by)),
            max(20, int(round(frame.width() * bw))),
            max(20, int(round(frame.height() * bh))),
        )

    def _resize_handle_rect(self, box_rect: QRect) -> QRect:
        hs = self.HANDLE_SIZE
        return QRect(box_rect.right() - hs // 2, box_rect.bottom() - hs // 2, hs, hs)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.TextAntialiasing)

        # Fundo neutro externo ao quadro 16:9
        painter.fillRect(self.rect(), QColor(12, 12, 18))

        frame = self._frame_rect()
        overlay = OverlayContent(
            tipo=OverlayType.NOTICE,
            titulo="Aviso",
            corpo=str(self._config.get("text") or ""),
            notice_config=self._config,
        )

        # Renderiza o aviso exatamente como vai para o telão
        painter.save()
        painter.translate(frame.topLeft())
        painter.setClipRect(0, 0, frame.width(), frame.height())
        render_notice_overlay(painter, frame.width(), frame.height(), overlay)
        painter.restore()

        # Borda do quadro 16:9
        painter.setPen(QPen(QColor(90, 100, 125), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(frame)

        # Guia interativa da caixa de texto (tracejada azul + alça de redimensionamento)
        box_rect = self._box_pixel_rect(frame)
        pen = QPen(QColor("#60a5fa"), 1.5, Qt.DashLine)
        painter.setPen(pen)
        painter.setBrush(QColor(59, 130, 246, 22))
        painter.drawRect(box_rect)

        if not str(self._config.get("text") or "").strip():
            painter.setPen(QColor(220, 230, 255, 160))
            painter.setFont(QFont("Segoe UI", 10))
            painter.drawText(box_rect, Qt.AlignCenter, "Área do texto do aviso\n(arraste para posicionar)")

        # Alça de redimensionamento no canto inferior direito
        handle = self._resize_handle_rect(box_rect)
        painter.setPen(QPen(QColor("#ffffff"), 1.5))
        painter.setBrush(QColor("#2563eb"))
        painter.drawRoundedRect(handle, 3, 3)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.LeftButton:
            return
        pos = event.position().toPoint()
        frame = self._frame_rect()
        box_rect = self._box_pixel_rect(frame)
        handle = self._resize_handle_rect(box_rect)

        self._drag_start_pos = pos
        self._drag_start_box = (
            float(self._config.get("box_x", 0.08)),
            float(self._config.get("box_y", 0.25)),
            float(self._config.get("box_w", 0.84)),
            float(self._config.get("box_h", 0.50)),
        )

        if handle.adjusted(-4, -4, 4, 4).contains(pos):
            self._drag_mode = "resize"
            self.setCursor(Qt.SizeFDiagCursor)
        elif box_rect.contains(pos):
            self._drag_mode = "move"
            self.setCursor(Qt.ClosedHandCursor)
        else:
            self._drag_mode = None

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position().toPoint()
        frame = self._frame_rect()

        if self._drag_mode is None:
            box_rect = self._box_pixel_rect(frame)
            handle = self._resize_handle_rect(box_rect)
            if handle.adjusted(-4, -4, 4, 4).contains(pos):
                self.setCursor(Qt.SizeFDiagCursor)
            elif box_rect.contains(pos):
                self.setCursor(Qt.OpenHandCursor)
            else:
                self.setCursor(Qt.ArrowCursor)
            return

        dx = (pos.x() - self._drag_start_pos.x()) / max(1.0, float(frame.width()))
        dy = (pos.y() - self._drag_start_pos.y()) / max(1.0, float(frame.height()))
        sx, sy, sw, sh = self._drag_start_box

        if self._drag_mode == "move":
            nx = max(0.0, min(1.0 - sw, sx + dx))
            ny = max(0.0, min(1.0 - sh, sy + dy))
            nw, nh = sw, sh
        else:
            nx, ny = sx, sy
            nw = max(0.10, min(1.0 - sx, sw + dx))
            nh = max(0.08, min(1.0 - sy, sh + dy))

        self._config["box_x"] = round(nx, 4)
        self._config["box_y"] = round(ny, 4)
        self._config["box_w"] = round(nw, 4)
        self._config["box_h"] = round(nh, 4)
        self.update()
        self.box_changed.emit(self._config["box_x"], self._config["box_y"], self._config["box_w"], self._config["box_h"])

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_mode is not None:
            self._drag_mode = None
            self.setCursor(Qt.ArrowCursor)


class NoticesPage(QWidget):
    """Aba de Avisos com editor de texto, imagem de fundo, tipografia e posicionamento visual."""

    def __init__(
        self,
        projection_service: ProjectionService,
        settings_repo: Optional[SettingsRepository] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.projection_service = projection_service
        self.settings_repo = settings_repo or SettingsRepository()

        self._config: Dict[str, Any] = self._load_saved_config()
        self._syncing_controls: bool = False

        self._init_ui()
        self._apply_config_to_controls()
        self._connect_signals()

    def _load_saved_config(self) -> Dict[str, Any]:
        cfg = default_notice_config()
        raw = self.settings_repo.get(CONFIG_KEY_NOTICE_LAST, "")
        if raw:
            try:
                loaded = json.loads(raw)
                if isinstance(loaded, dict):
                    cfg.update(loaded)
            except Exception as e:
                logger.debug("Falha ao carregar última configuração de aviso: %s", e)
        return cfg

    def _save_config(self) -> None:
        try:
            self.settings_repo.set(CONFIG_KEY_NOTICE_LAST, json.dumps(self._config, ensure_ascii=False))
        except Exception as e:
            logger.debug("Falha ao salvar configuração de aviso: %s", e)

    def _init_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(10, 10, 10, 10)
        root_layout.setSpacing(8)

        splitter = QSplitter(Qt.Horizontal, self)

        # ----------------- PAINEL ESQUERDO: CONTROLES DO AVISO + AÇÕES FIXAS -----------------
        left_container = QWidget()
        left_container_layout = QVBoxLayout(left_container)
        left_container_layout.setContentsMargins(0, 0, 0, 0)
        left_container_layout.setSpacing(8)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(2, 2, 8, 2)
        left_layout.setSpacing(10)

        # 1. Texto do Aviso
        lbl_text = QLabel("Texto do aviso")
        lbl_text.setStyleSheet("font-weight: bold; font-size: 12px;")
        left_layout.addWidget(lbl_text)

        self.txt_notice = QTextEdit()
        self.txt_notice.setPlaceholderText(
            "Digite aqui o aviso que deseja projetar na tela...\n"
            "Ex.: Culto de Oração nesta quarta-feira às 19h30."
        )
        self.txt_notice.setMinimumHeight(96)
        self.txt_notice.setMaximumHeight(140)
        self.txt_notice.textChanged.connect(self._on_text_changed)
        left_layout.addWidget(self.txt_notice)

        # 2. Tipografia (Fonte, Tamanho, Negrito/Itálico, Alinhamento, Cor)
        grp_font = QGroupBox("Fonte e estilo")
        f_layout = QVBoxLayout(grp_font)
        f_layout.setSpacing(8)

        font_row1 = QHBoxLayout()
        font_row1.setSpacing(6)
        self.combo_font_family = QFontComboBox()
        self.combo_font_family.currentFontChanged.connect(self._on_font_family_changed)
        font_row1.addWidget(self.combo_font_family, stretch=1)

        # Controle agrupado de tamanho (#font_stepper)
        font_stepper = QFrame(self)
        font_stepper.setObjectName("font_stepper")
        stepper_layout = QHBoxLayout(font_stepper)
        stepper_layout.setContentsMargins(2, 0, 2, 0)
        stepper_layout.setSpacing(0)

        self.btn_font_minus = QPushButton("")
        self.btn_font_minus.setToolTip("Diminuir tamanho da fonte (-4 pt)")
        self.btn_font_minus.setAutoRepeat(True)
        self.btn_font_minus.clicked.connect(lambda: self._step_font_size(-4))
        stepper_layout.addWidget(self.btn_font_minus)

        self.lbl_font_size = QLabel(f"{DEFAULT_NOTICE_FONT_SIZE} pt")
        self.lbl_font_size.setAlignment(Qt.AlignCenter)
        stepper_layout.addWidget(self.lbl_font_size)

        self.btn_font_plus = QPushButton("")
        self.btn_font_plus.setToolTip("Aumentar tamanho da fonte (+4 pt)")
        self.btn_font_plus.setAutoRepeat(True)
        self.btn_font_plus.clicked.connect(lambda: self._step_font_size(+4))
        stepper_layout.addWidget(self.btn_font_plus)

        font_row1.addWidget(font_stepper)
        f_layout.addLayout(font_row1)

        font_row2 = QHBoxLayout()
        font_row2.setSpacing(6)

        self.btn_bold = QPushButton("B")
        self.btn_bold.setProperty("tipo", "icone")
        self.btn_bold.setCheckable(True)
        self.btn_bold.setToolTip("Negrito")
        self.btn_bold.setStyleSheet("font-weight: bold;")
        self.btn_bold.toggled.connect(self._on_style_toggled)
        font_row2.addWidget(self.btn_bold)

        self.btn_italic = QPushButton("I")
        self.btn_italic.setProperty("tipo", "icone")
        self.btn_italic.setCheckable(True)
        self.btn_italic.setToolTip("Itálico")
        self.btn_italic.setStyleSheet("font-style: italic;")
        self.btn_italic.toggled.connect(self._on_style_toggled)
        font_row2.addWidget(self.btn_italic)

        self.btn_align_left = QPushButton("")
        self.btn_align_left.setProperty("tipo", "icone")
        self.btn_align_left.setCheckable(True)
        self.btn_align_left.setToolTip("Alinhar à esquerda")
        self.btn_align_left.clicked.connect(lambda: self._set_alignment("left"))
        font_row2.addWidget(self.btn_align_left)

        self.btn_align_center = QPushButton("")
        self.btn_align_center.setProperty("tipo", "icone")
        self.btn_align_center.setCheckable(True)
        self.btn_align_center.setToolTip("Centralizar texto")
        self.btn_align_center.clicked.connect(lambda: self._set_alignment("center"))
        font_row2.addWidget(self.btn_align_center)

        self.btn_align_right = QPushButton("")
        self.btn_align_right.setProperty("tipo", "icone")
        self.btn_align_right.setCheckable(True)
        self.btn_align_right.setToolTip("Alinhar à direita")
        self.btn_align_right.clicked.connect(lambda: self._set_alignment("right"))
        font_row2.addWidget(self.btn_align_right)

        font_row2.addStretch(1)

        self.btn_text_color = QPushButton("Cor da letra")
        self.btn_text_color.setProperty("tipo", "neutro")
        self.btn_text_color.clicked.connect(self._on_pick_text_color)
        font_row2.addWidget(self.btn_text_color)

        self.lbl_text_color_swatch = QLabel()
        self.lbl_text_color_swatch.setFixedSize(22, 22)
        font_row2.addWidget(self.lbl_text_color_swatch)

        f_layout.addLayout(font_row2)
        left_layout.addWidget(grp_font)

        # 3. Plano de Fundo (Imagem ou Cor + Escurecimento)
        grp_bg = QGroupBox("Plano de fundo")
        bg_layout = QVBoxLayout(grp_bg)
        bg_layout.setSpacing(8)

        bg_row1 = QHBoxLayout()
        bg_row1.setSpacing(6)

        self.btn_choose_bg_image = QPushButton("Imagem de fundo...")
        self.btn_choose_bg_image.setProperty("tipo", "neutro")
        self.btn_choose_bg_image.clicked.connect(self._on_choose_bg_image)
        bg_row1.addWidget(self.btn_choose_bg_image)

        self.btn_clear_bg_image = QPushButton("Remover imagem")
        self.btn_clear_bg_image.setProperty("tipo", "perigo")
        self.btn_clear_bg_image.clicked.connect(self._on_clear_bg_image)
        bg_row1.addWidget(self.btn_clear_bg_image)
        bg_row1.addStretch(1)
        bg_layout.addLayout(bg_row1)

        self.lbl_bg_image_name = QLabel("Nenhuma imagem selecionada (usando cor sólida)")
        self.lbl_bg_image_name.setStyleSheet("color: #888899; font-size: 11px;")
        self.lbl_bg_image_name.setWordWrap(True)
        bg_layout.addWidget(self.lbl_bg_image_name)

        bg_row2 = QHBoxLayout()
        bg_row2.setSpacing(6)

        self.btn_bg_color = QPushButton("Cor de fundo")
        self.btn_bg_color.setProperty("tipo", "neutro")
        self.btn_bg_color.clicked.connect(self._on_pick_bg_color)
        bg_row2.addWidget(self.btn_bg_color)

        self.lbl_bg_color_swatch = QLabel()
        self.lbl_bg_color_swatch.setFixedSize(22, 22)
        bg_row2.addWidget(self.lbl_bg_color_swatch)

        bg_row2.addSpacing(8)
        bg_row2.addWidget(QLabel("Ajuste:"))
        self.combo_bg_fit = QComboBox()
        self.combo_bg_fit.addItem("Preencher tela", "cover")
        self.combo_bg_fit.addItem("Ajustar inteira", "fit")
        self.combo_bg_fit.currentIndexChanged.connect(self._on_bg_fit_changed)
        bg_row2.addWidget(self.combo_bg_fit, stretch=1)
        bg_layout.addLayout(bg_row2)

        darken_row = QHBoxLayout()
        darken_row.setSpacing(8)
        darken_row.addWidget(QLabel("Escurecer fundo:"))
        self.slider_darken = QSlider(Qt.Horizontal)
        self.slider_darken.setRange(0, 80)
        self.slider_darken.valueChanged.connect(self._on_darken_changed)
        darken_row.addWidget(self.slider_darken, stretch=1)
        self.lbl_darken_val = QLabel("0%")
        self.lbl_darken_val.setFixedWidth(36)
        darken_row.addWidget(self.lbl_darken_val)
        bg_layout.addLayout(darken_row)

        left_layout.addWidget(grp_bg)

        # 4. Posição e Tamanho Exato do Texto sobre a Imagem
        grp_pos = QGroupBox("Posição exata do texto (% da tela)")
        pos_grid = QGridLayout(grp_pos)
        pos_grid.setSpacing(6)

        self.spin_x = QSpinBox()
        self.spin_x.setRange(0, 90)
        self.spin_x.setSuffix("%")
        self.spin_x.valueChanged.connect(self._on_position_spin_changed)

        self.spin_y = QSpinBox()
        self.spin_y.setRange(0, 90)
        self.spin_y.setSuffix("%")
        self.spin_y.valueChanged.connect(self._on_position_spin_changed)

        self.spin_w = QSpinBox()
        self.spin_w.setRange(10, 100)
        self.spin_w.setSuffix("%")
        self.spin_w.valueChanged.connect(self._on_position_spin_changed)

        self.spin_h = QSpinBox()
        self.spin_h.setRange(8, 100)
        self.spin_h.setSuffix("%")
        self.spin_h.valueChanged.connect(self._on_position_spin_changed)

        pos_grid.addWidget(QLabel("Horizontal (X):"), 0, 0)
        pos_grid.addWidget(self.spin_x, 0, 1)
        pos_grid.addWidget(QLabel("Vertical (Y):"), 0, 2)
        pos_grid.addWidget(self.spin_y, 0, 3)

        pos_grid.addWidget(QLabel("Largura:"), 1, 0)
        pos_grid.addWidget(self.spin_w, 1, 1)
        pos_grid.addWidget(QLabel("Altura:"), 1, 2)
        pos_grid.addWidget(self.spin_h, 1, 3)

        self.btn_center_box = QPushButton("Centralizar área do texto")
        self.btn_center_box.setProperty("tipo", "discreto")
        self.btn_center_box.clicked.connect(self._on_reset_box_position)
        pos_grid.addWidget(self.btn_center_box, 2, 0, 1, 4)

        left_layout.addWidget(grp_pos)
        left_layout.addStretch(1)

        left_scroll.setWidget(left_widget)
        left_container_layout.addWidget(left_scroll, stretch=1)

        # 5. Ações principais fixas no rodapé do painel esquerdo (sempre visíveis sem rolar)
        actions_row = QHBoxLayout()
        actions_row.setContentsMargins(2, 0, 8, 2)
        actions_row.setSpacing(8)

        self.btn_project_notice = QPushButton("Projetar aviso")
        self.btn_project_notice.setProperty("tipo", "navegacao-primario")
        self.btn_project_notice.clicked.connect(self.project_current_notice)
        actions_row.addWidget(self.btn_project_notice, stretch=2)

        self.btn_clear_notice = QPushButton("Limpar")
        self.btn_clear_notice.setProperty("tipo", "perigo")
        self.btn_clear_notice.setToolTip("Limpa o texto do aviso")
        self.btn_clear_notice.clicked.connect(self._on_clear_text)
        actions_row.addWidget(self.btn_clear_notice, stretch=1)

        left_container_layout.addLayout(actions_row)
        splitter.addWidget(left_container)

        # ----------------- PAINEL DIREITO: CANVAS INTERATIVO WYSIWYG -----------------
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(6, 2, 2, 2)
        right_layout.setSpacing(6)

        lbl_preview_title = QLabel("Pré-visualização e posicionamento (arraste o texto sobre a imagem)")
        lbl_preview_title.setStyleSheet("font-weight: bold; font-size: 12px;")
        right_layout.addWidget(lbl_preview_title)

        self.canvas = NoticeCanvasWidget(self)
        self.canvas.box_changed.connect(self._on_canvas_box_changed)
        right_layout.addWidget(self.canvas, stretch=1)

        lbl_tip = QLabel(
            "Dica: arraste a caixa azul tracejada para mover o texto sobre a imagem de fundo, "
            "ou arraste o quadrado azul no canto inferior direito para redimensionar. Pressione Esc para sair do telão."
        )
        lbl_tip.setStyleSheet("color: #888899; font-size: 11px;")
        lbl_tip.setWordWrap(True)
        right_layout.addWidget(lbl_tip)

        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 6)
        splitter.setSizes([430, 650])

        root_layout.addWidget(splitter, stretch=1)

        self.lbl_footer_status = QLabel("● Pronto")
        self.lbl_footer_status.setStyleSheet("color: #888899; font-size: 11px; padding: 2px;")
        root_layout.addWidget(self.lbl_footer_status)

        current_theme = self.settings_repo.get(CONFIG_KEY_THEME_MODE, DEFAULT_THEME_MODE)
        self.update_theme_icons(current_theme)

    def update_theme_icons(self, theme_mode: str) -> None:
        """Atualiza os ícones Lucide SVG da aba Avisos conforme o tema ativo."""
        icon_color = "#e4e4e7" if theme_mode == "dark" else "#334155"
        muted_color = "#a1a1aa" if theme_mode == "dark" else "#475569"
        sz = QSize(15, 15)

        bindings = [
            (self.btn_font_minus, "minus", icon_color),
            (self.btn_font_plus, "plus", icon_color),
            (self.btn_align_left, "align-left", icon_color),
            (self.btn_align_center, "align-center", icon_color),
            (self.btn_align_right, "align-right", icon_color),
            (self.btn_choose_bg_image, "image", icon_color),
            (self.btn_clear_bg_image, "trash", muted_color),
            (self.btn_center_box, "crosshair", muted_color),
            (self.btn_project_notice, "play", "#ffffff"),
            (self.btn_clear_notice, "eraser", muted_color),
        ]
        for btn, name, color in bindings:
            btn.setIcon(lucide_icon(name, color=color, size=15))
            btn.setIconSize(sz)

    def _connect_signals(self) -> None:
        self.projection_service.overlay_changed.connect(self._on_overlay_changed)

    def _on_overlay_changed(self, overlay: Optional[OverlayContent]) -> None:
        if overlay and overlay.tipo == OverlayType.NOTICE:
            self.lbl_footer_status.setText("▶ Projetando aviso no telão (Esc para sair)")
            self.lbl_footer_status.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 11px;")
        else:
            self.lbl_footer_status.setText("● Pronto")
            self.lbl_footer_status.setStyleSheet("color: #888899; font-size: 11px;")

    def _apply_config_to_controls(self) -> None:
        self._syncing_controls = True
        try:
            self.txt_notice.setPlainText(str(self._config.get("text") or ""))
            self.combo_font_family.setCurrentFont(QFont(str(self._config.get("font_family") or "Segoe UI")))
            font_size = int(self._config.get("font_size", DEFAULT_NOTICE_FONT_SIZE) or DEFAULT_NOTICE_FONT_SIZE)
            self.lbl_font_size.setText(f"{font_size} pt")
            self.btn_bold.setChecked(bool(self._config.get("bold", True)))
            self.btn_italic.setChecked(bool(self._config.get("italic", False)))

            align = str(self._config.get("text_align", "center")).lower()
            self.btn_align_left.setChecked(align == "left")
            self.btn_align_center.setChecked(align == "center")
            self.btn_align_right.setChecked(align == "right")

            self._update_color_swatches()

            img_path = str(self._config.get("bg_image_path") or "")
            if self._config.get("bg_mode") == "image" and img_path and Path(img_path).is_file():
                self.lbl_bg_image_name.setText(f"Imagem: {Path(img_path).name}")
                self.btn_clear_bg_image.setEnabled(True)
            else:
                self._config["bg_mode"] = "color"
                self.lbl_bg_image_name.setText("Nenhuma imagem selecionada (usando cor sólida)")
                self.btn_clear_bg_image.setEnabled(False)

            fit_idx = 1 if self._config.get("bg_fit_mode") == "fit" else 0
            self.combo_bg_fit.setCurrentIndex(fit_idx)

            darken = int(self._config.get("darken_percent", 0) or 0)
            self.slider_darken.setValue(darken)
            self.lbl_darken_val.setText(f"{darken}%")

            self.spin_x.setValue(int(round(float(self._config.get("box_x", 0.08)) * 100)))
            self.spin_y.setValue(int(round(float(self._config.get("box_y", 0.25)) * 100)))
            self.spin_w.setValue(int(round(float(self._config.get("box_w", 0.84)) * 100)))
            self.spin_h.setValue(int(round(float(self._config.get("box_h", 0.50)) * 100)))
        finally:
            self._syncing_controls = False

        self.canvas.set_config(self._config)

    def _update_color_swatches(self) -> None:
        tc = str(self._config.get("text_color") or "#ffffff")
        bc = str(self._config.get("bg_color") or "#101420")
        self.lbl_text_color_swatch.setStyleSheet(
            f"background-color: {tc}; border: 1px solid #64748b; border-radius: 4px;"
        )
        self.lbl_bg_color_swatch.setStyleSheet(
            f"background-color: {bc}; border: 1px solid #64748b; border-radius: 4px;"
        )

    def _refresh_preview_and_live(self) -> None:
        self.canvas.set_config(self._config)
        self._save_config()
        # Se o aviso já estiver ao vivo no telão, atualiza em tempo real
        if self.projection_service.overlay and self.projection_service.overlay.tipo == OverlayType.NOTICE:
            self.project_current_notice()

    # ---------------- HANDLERS DE CONTROLES ----------------
    def _on_text_changed(self) -> None:
        if self._syncing_controls:
            return
        self._config["text"] = self.txt_notice.toPlainText()
        self._refresh_preview_and_live()

    def _on_font_family_changed(self, font: QFont) -> None:
        if self._syncing_controls:
            return
        self._config["font_family"] = font.family()
        self._refresh_preview_and_live()

    def _step_font_size(self, delta: int) -> None:
        current = int(self._config.get("font_size", DEFAULT_NOTICE_FONT_SIZE) or DEFAULT_NOTICE_FONT_SIZE)
        new_val = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, current + delta))
        self._config["font_size"] = new_val
        self.lbl_font_size.setText(f"{new_val} pt")
        self._refresh_preview_and_live()

    def _on_style_toggled(self) -> None:
        if self._syncing_controls:
            return
        self._config["bold"] = self.btn_bold.isChecked()
        self._config["italic"] = self.btn_italic.isChecked()
        self._refresh_preview_and_live()

    def _set_alignment(self, align: str) -> None:
        self._config["text_align"] = align
        self.btn_align_left.setChecked(align == "left")
        self.btn_align_center.setChecked(align == "center")
        self.btn_align_right.setChecked(align == "right")
        self._refresh_preview_and_live()

    def _on_pick_text_color(self) -> None:
        initial = QColor(str(self._config.get("text_color") or "#ffffff"))
        color = QColorDialog.getColor(initial, self, "Escolher cor da letra do aviso")
        if color.isValid():
            self._config["text_color"] = color.name()
            self._update_color_swatches()
            self._refresh_preview_and_live()

    def _on_pick_bg_color(self) -> None:
        initial = QColor(str(self._config.get("bg_color") or "#101420"))
        color = QColorDialog.getColor(initial, self, "Escolher cor de fundo do aviso")
        if color.isValid():
            self._config["bg_color"] = color.name()
            self._update_color_swatches()
            self._refresh_preview_and_live()

    def _on_choose_bg_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar imagem de fundo para o aviso",
            "",
            "Imagens (*.png *.jpg *.jpeg *.webp *.bmp)",
        )
        if not path:
            return
        self.set_background_image(path)

    def set_background_image(self, image_path: str) -> None:
        """Define a imagem de fundo do aviso."""
        self._config["bg_image_path"] = image_path
        self._config["bg_mode"] = "image" if image_path else "color"
        if image_path:
            self.lbl_bg_image_name.setText(f"Imagem: {Path(image_path).name}")
            self.btn_clear_bg_image.setEnabled(True)
        else:
            self.lbl_bg_image_name.setText("Nenhuma imagem selecionada (usando cor sólida)")
            self.btn_clear_bg_image.setEnabled(False)
        self._refresh_preview_and_live()

    def _on_clear_bg_image(self) -> None:
        self.set_background_image("")

    def _on_bg_fit_changed(self) -> None:
        if self._syncing_controls:
            return
        self._config["bg_fit_mode"] = self.combo_bg_fit.currentData() or "cover"
        self._refresh_preview_and_live()

    def _on_darken_changed(self, value: int) -> None:
        if self._syncing_controls:
            return
        self._config["darken_percent"] = int(value)
        self.lbl_darken_val.setText(f"{value}%")
        self._refresh_preview_and_live()

    def _on_position_spin_changed(self) -> None:
        if self._syncing_controls:
            return
        bx = self.spin_x.value() / 100.0
        by = self.spin_y.value() / 100.0
        bw = min(1.0 - bx, self.spin_w.value() / 100.0)
        bh = min(1.0 - by, self.spin_h.value() / 100.0)
        self._config["box_x"] = round(bx, 4)
        self._config["box_y"] = round(by, 4)
        self._config["box_w"] = round(max(0.10, bw), 4)
        self._config["box_h"] = round(max(0.08, bh), 4)
        self._refresh_preview_and_live()

    def _on_canvas_box_changed(self, bx: float, by: float, bw: float, bh: float) -> None:
        self._config["box_x"] = bx
        self._config["box_y"] = by
        self._config["box_w"] = bw
        self._config["box_h"] = bh

        self._syncing_controls = True
        try:
            self.spin_x.setValue(int(round(bx * 100)))
            self.spin_y.setValue(int(round(by * 100)))
            self.spin_w.setValue(int(round(bw * 100)))
            self.spin_h.setValue(int(round(bh * 100)))
        finally:
            self._syncing_controls = False

        self._save_config()
        if self.projection_service.overlay and self.projection_service.overlay.tipo == OverlayType.NOTICE:
            self.project_current_notice()

    def _on_reset_box_position(self) -> None:
        self._config["box_x"] = 0.08
        self._config["box_y"] = 0.25
        self._config["box_w"] = 0.84
        self._config["box_h"] = 0.50
        self._apply_config_to_controls()
        self._refresh_preview_and_live()

    def _on_clear_text(self) -> None:
        self.txt_notice.clear()
        self._config["text"] = ""
        self._refresh_preview_and_live()

    def project_current_notice(self) -> None:
        """Envia o aviso configurado para a projeção (telão e espelho)."""
        overlay = OverlayContent(
            tipo=OverlayType.NOTICE,
            titulo="Aviso",
            corpo=str(self._config.get("text") or ""),
            notice_config=dict(self._config),
        )
        self.projection_service.show_overlay(overlay)
