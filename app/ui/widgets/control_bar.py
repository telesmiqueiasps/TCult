"""Barra de controle de navegação e projeção."""
from __future__ import annotations

from typing import Optional
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QPushButton,
    QSpinBox,
    QLabel,
    QFrame,
)


class ControlBarWidget(QFrame):
    """Controles principais de projeção, navegação e efeitos de tela."""

    prev_clicked = Signal()
    next_clicked = Signal()
    goto_clicked = Signal(int)
    blackout_clicked = Signal()
    whiteout_clicked = Signal()
    toggle_live_clicked = Signal()
    close_overlay_clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setStyleSheet("""
            ControlBarWidget {
                background-color: #242430;
                border: 1px solid #323242;
                border-radius: 6px;
                padding: 6px 12px;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(10)

        # 1. Navegação de slides
        self.btn_prev = QPushButton("◄ Anterior (←)")
        self.btn_prev.setToolTip("Slide anterior (Seta Esquerda / PageUp)")
        self.btn_prev.clicked.connect(self.prev_clicked.emit)
        layout.addWidget(self.btn_prev)

        self.btn_next = QPushButton("Próximo ► (→)")
        self.btn_next.setProperty("class", "btn-primary")
        self.btn_next.setToolTip("Próximo slide (Seta Direita / PageDown / Espaço)")
        self.btn_next.clicked.connect(self.next_clicked.emit)
        layout.addWidget(self.btn_next)

        # Indicador e seletor rápido de slide
        layout.addSpacing(10)
        lbl_slide = QLabel("Slide:")
        layout.addWidget(lbl_slide)

        self.spin_slide = QSpinBox()
        self.spin_slide.setMinimum(1)
        self.spin_slide.setMaximum(1)
        self.spin_slide.setFixedWidth(65)
        layout.addWidget(self.spin_slide)

        self.lbl_total = QLabel("de 0")
        layout.addWidget(self.lbl_total)

        self.btn_goto = QPushButton("Ir")
        self.btn_goto.setFixedWidth(40)
        self.btn_goto.clicked.connect(self._on_goto_clicked)
        layout.addWidget(self.btn_goto)

        layout.addStretch(1)

        # 2. Fechar Overlay (fica visível somente quando houver overlay ativo)
        self.btn_close_overlay = QPushButton("✕ Voltar ao Slide (Esc)")
        self.btn_close_overlay.setStyleSheet("""
            QPushButton {
                background-color: #ff9800;
                color: #000000;
                font-weight: bold;
                padding: 6px 12px;
            }
            QPushButton:hover {
                background-color: #ffa726;
            }
        """)
        self.btn_close_overlay.setToolTip("Fecha o texto sobreposto e volta ao slide em exibição")
        self.btn_close_overlay.clicked.connect(self.close_overlay_clicked.emit)
        self.btn_close_overlay.setVisible(False)
        layout.addWidget(self.btn_close_overlay)

        layout.addSpacing(10)

        # 3. Efeitos de tela
        self.btn_blackout = QPushButton("⬛ Tela Preta (B)")
        self.btn_blackout.setCheckable(True)
        self.btn_blackout.setToolTip("Escurece a tela de projeção temporariamente")
        self.btn_blackout.clicked.connect(self.blackout_clicked.emit)
        layout.addWidget(self.btn_blackout)

        self.btn_whiteout = QPushButton("⬜ Tela Branca (W)")
        self.btn_whiteout.setCheckable(True)
        self.btn_whiteout.setToolTip("Exibe tela branca temporariamente")
        self.btn_whiteout.clicked.connect(self.whiteout_clicked.emit)
        layout.addWidget(self.btn_whiteout)

        layout.addSpacing(15)

        # 4. Projeção ativa (Live)
        self.btn_live = QPushButton("▶ Iniciar Projeção")
        self.btn_live.setProperty("class", "btn-live")
        self.btn_live.setCheckable(True)
        self.btn_live.setToolTip("Abre/Fecha a janela de projeção na segunda tela")
        self.btn_live.clicked.connect(self.toggle_live_clicked.emit)
        layout.addWidget(self.btn_live)

    def _on_goto_clicked(self) -> None:
        target_page = self.spin_slide.value() - 1
        self.goto_clicked.emit(target_page)

    def update_slide_state(self, current_index: int, total_slides: int) -> None:
        """Atualiza estado dos botões e campos de contagem."""
        if total_slides > 0:
            self.spin_slide.setMaximum(total_slides)
            self.spin_slide.setValue(current_index + 1)
            self.lbl_total.setText(f"de {total_slides}")
            self.btn_prev.setEnabled(current_index > 0)
            self.btn_next.setEnabled(current_index < total_slides - 1)
            self.btn_goto.setEnabled(True)
        else:
            self.spin_slide.setMaximum(1)
            self.spin_slide.setValue(1)
            self.lbl_total.setText("de 0")
            self.btn_prev.setEnabled(False)
            self.btn_next.setEnabled(False)
            self.btn_goto.setEnabled(False)

    def update_effects(self, is_blackout: bool, is_whiteout: bool) -> None:
        """Atualiza o estado visual dos botões de efeito."""
        self.btn_blackout.setChecked(is_blackout)
        self.btn_whiteout.setChecked(is_whiteout)

    def update_live_state(self, is_live: bool) -> None:
        """Atualiza texto e estilo do botão de projeção ao vivo."""
        self.btn_live.setChecked(is_live)
        if is_live:
            self.btn_live.setText("⏹ Encerrar Projeção")
            self.btn_live.setProperty("class", "btn-danger")
        else:
            self.btn_live.setText("▶ Iniciar Projeção")
            self.btn_live.setProperty("class", "btn-live")
        # Força atualização do estilo
        self.btn_live.style().unpolish(self.btn_live)
        self.btn_live.style().polish(self.btn_live)

    def update_overlay_state(self, has_overlay: bool) -> None:
        """Mostra/oculta o botão de fechar overlay."""
        self.btn_close_overlay.setVisible(has_overlay)
