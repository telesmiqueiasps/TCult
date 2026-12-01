"""Diálogo reutilizável para configuração de plano de fundo de Bíblia e Músicas."""
from __future__ import annotations

import os
import shutil
import sys
import uuid
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QIcon, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QButtonGroup,
    QComboBox,
    QSlider,
    QFileDialog,
    QListWidget,
    QListWidgetItem,
    QColorDialog,
    QMessageBox,
    QFrame,
    QGroupBox,
)

from app.core.paths import get_backgrounds_dir, list_builtin_template_files
from app.db.repositories.background_repo import BackgroundRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.models.background import BackgroundTemplate, OverlayBackgroundConfig
from app.models.projection import OverlayContent, OverlayType
from app.services.projection_service import ProjectionService
from app.ui.render_helper import render_overlay_box


class BackgroundPreviewWidget(QWidget):
    """Widget de pré-visualização 16:9 em tempo real da configuração de fundo e texto."""

    def __init__(
        self,
        target_type: str,
        bg_config: OverlayBackgroundConfig,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.target_type = target_type
        self.bg_config = bg_config
        self.setMinimumSize(360, 202)
        self.setStyleSheet("background-color: #0a0a0e; border: 1px solid #333348; border-radius: 4px;")

    def update_config(self, config: OverlayBackgroundConfig) -> None:
        self.bg_config = config
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.TextAntialiasing)

        w = self.width()
        h = self.height()
        painter.fillRect(0, 0, w, h, QColor(10, 10, 14))

        if self.target_type == "bible":
            sample_overlay = OverlayContent(
                tipo=OverlayType.BIBLE,
                titulo="JOÃO 3:16",
                corpo="16 Porque Deus amou ao mundo de tal maneira que deu o seu Filho unigênito...",
                referencia_opcional="ARA",
            )
        else:
            sample_overlay = OverlayContent(
                tipo=OverlayType.SONG,
                titulo="GRAÇA MAIOR",
                corpo="Maravilhosa graça, que perdoa o pecador,\nAmor sem fim que cura a dor...",
            )

        render_overlay_box(
            painter,
            w,
            h,
            sample_overlay,
            bg_config=self.bg_config,
        )


class BackgroundDialog(QDialog):
    """Diálogo completo de configuração de fundo (cor sólida ou templates) com pré-visualização."""

    def __init__(
        self,
        target_type: str,  # "bible" ou "song"
        settings_repo: SettingsRepository,
        bg_repo: BackgroundRepository,
        projection_service: Optional[ProjectionService] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.target_type = target_type
        self.settings_repo = settings_repo
        self.bg_repo = bg_repo
        self.projection_service = projection_service

        title_ctx = "Bíblia Sagrada" if target_type == "bible" else "Músicas & Louvores"
        self.setWindowTitle(f"Configurar Plano de Fundo — {title_ctx}")
        self.resize(800, 520)

        # Carrega configuração atual
        if target_type == "bible":
            self.config = self.settings_repo.get_bible_background()
        else:
            self.config = self.settings_repo.get_song_background()

        self._init_ui()
        self._load_templates()
        self._sync_ui_from_config()

    def _init_ui(self) -> None:
        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(14, 14, 14, 14)
        root_layout.setSpacing(16)

        # Painel Esquerdo: Opções
        left_panel = QWidget()
        l_layout = QVBoxLayout(left_panel)
        l_layout.setContentsMargins(0, 0, 0, 0)
        l_layout.setSpacing(10)

        # 1. Tipo de Fundo (Cor Sólida vs Imagem)
        grp_mode = QGroupBox("Tipo de Plano de Fundo")
        mode_layout = QHBoxLayout(grp_mode)
        self.rb_color = QRadioButton("🎨 Cor Sólida")
        self.rb_image = QRadioButton("🖼️ Imagem / Template")
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.rb_color)
        self.mode_group.addButton(self.rb_image)
        mode_layout.addWidget(self.rb_color)
        mode_layout.addWidget(self.rb_image)
        self.rb_color.toggled.connect(self._on_mode_toggled)
        l_layout.addWidget(grp_mode)

        # 2. Seção de Cor Sólida
        self.grp_color_opts = QGroupBox("Cores Sólidas Pré-definidas")
        c_layout = QVBoxLayout(self.grp_color_opts)
        quick_colors_layout = QHBoxLayout()

        btn_black = QPushButton("Preto")
        btn_black.clicked.connect(lambda: self._set_solid_color("#0f0f16"))
        quick_colors_layout.addWidget(btn_black)

        btn_blue = QPushButton("Azul Escuro")
        btn_blue.clicked.connect(lambda: self._set_solid_color("#0d1b2a"))
        quick_colors_layout.addWidget(btn_blue)

        btn_navy = QPushButton("Azul Royal")
        btn_navy.clicked.connect(lambda: self._set_solid_color("#1a237e"))
        quick_colors_layout.addWidget(btn_navy)

        btn_white = QPushButton("Branco")
        btn_white.clicked.connect(lambda: self._set_solid_color("#f0f0f5"))
        quick_colors_layout.addWidget(btn_white)

        c_layout.addLayout(quick_colors_layout)

        color_picker_layout = QHBoxLayout()
        self.btn_pick_color = QPushButton("Seletor de Cor Livre...")
        self.btn_pick_color.clicked.connect(self._on_pick_color_clicked)
        color_picker_layout.addWidget(self.btn_pick_color)

        self.lbl_color_indicator = QLabel("   ")
        self.lbl_color_indicator.setFixedSize(30, 24)
        color_picker_layout.addWidget(self.lbl_color_indicator)
        color_picker_layout.addStretch(1)
        c_layout.addLayout(color_picker_layout)

        l_layout.addWidget(self.grp_color_opts)

        # 3. Seção de Imagem / Template
        self.grp_image_opts = QGroupBox("Biblioteca de Templates de Imagem")
        i_layout = QVBoxLayout(self.grp_image_opts)

        self.list_templates = QListWidget()
        self.list_templates.setIconSize(QSize(64, 36))
        self.list_templates.setMinimumHeight(130)
        self.list_templates.itemClicked.connect(self._on_template_selected)
        self.list_templates.currentItemChanged.connect(self._on_current_template_changed)
        i_layout.addWidget(self.list_templates)

        btn_img_tools = QHBoxLayout()
        self.btn_add_img = QPushButton("➕ Carregar Imagem...")
        self.btn_add_img.clicked.connect(self._on_add_image_clicked)
        btn_img_tools.addWidget(self.btn_add_img)

        self.btn_del_img = QPushButton("🗑️ Excluir Imagem")
        self.btn_del_img.clicked.connect(self._on_del_image_clicked)
        btn_img_tools.addWidget(self.btn_del_img)
        i_layout.addLayout(btn_img_tools)

        # Modo de Ajuste
        fit_layout = QHBoxLayout()
        fit_layout.addWidget(QLabel("Modo de Ajuste:"))
        self.combo_fit = QComboBox()
        self.combo_fit.addItem("Preencher (Cover / Sem Bordas)", "fill")
        self.combo_fit.addItem("Ajustar (Contain / Proporção Total)", "fit")
        self.combo_fit.currentIndexChanged.connect(self._on_fit_changed)
        fit_layout.addWidget(self.combo_fit)
        i_layout.addLayout(fit_layout)

        # Escurecimento (Darken)
        dark_layout = QHBoxLayout()
        self.lbl_darken = QLabel("Escurecer: 35%")
        dark_layout.addWidget(self.lbl_darken)
        self.slider_darken = QSlider(Qt.Horizontal)
        self.slider_darken.setRange(0, 80)
        self.slider_darken.setValue(35)
        self.slider_darken.valueChanged.connect(self._on_darken_changed)
        dark_layout.addWidget(self.slider_darken)
        i_layout.addLayout(dark_layout)

        l_layout.addWidget(self.grp_image_opts)

        # 4. Cor do Texto (Automático vs Manual)
        grp_text = QGroupBox("Cor do Texto")
        t_layout = QVBoxLayout(grp_text)

        text_mode_layout = QHBoxLayout()
        self.rb_text_auto = QRadioButton("✨ Automática (Contraste)")
        self.rb_text_custom = QRadioButton("Manual:")
        self.text_group = QButtonGroup(self)
        self.text_group.addButton(self.rb_text_auto)
        self.text_group.addButton(self.rb_text_custom)
        text_mode_layout.addWidget(self.rb_text_auto)
        text_mode_layout.addWidget(self.rb_text_custom)

        self.btn_pick_text_color = QPushButton("Escolher...")
        self.btn_pick_text_color.clicked.connect(self._on_pick_text_color_clicked)
        text_mode_layout.addWidget(self.btn_pick_text_color)

        self.lbl_text_indicator = QLabel("   ")
        self.lbl_text_indicator.setFixedSize(30, 24)
        text_mode_layout.addWidget(self.lbl_text_indicator)
        text_mode_layout.addStretch(1)

        t_layout.addLayout(text_mode_layout)
        self.rb_text_auto.toggled.connect(self._on_text_mode_toggled)
        l_layout.addWidget(grp_text)

        l_layout.addStretch(1)

        root_layout.addWidget(left_panel, stretch=3)

        # Painel Direito: Pré-visualização e Ações
        right_panel = QWidget()
        r_layout = QVBoxLayout(right_panel)
        r_layout.setContentsMargins(0, 0, 0, 0)
        r_layout.setSpacing(10)

        r_layout.addWidget(QLabel("<b>Pré-visualização em Tempo Real:</b>"))
        self.preview_widget = BackgroundPreviewWidget(self.target_type, self.config, parent=self)
        r_layout.addWidget(self.preview_widget, stretch=1)

        # Botões de Ação
        actions = QHBoxLayout()
        actions.addStretch(1)

        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        actions.addWidget(btn_cancel)

        btn_save = QPushButton("Salvar e Aplicar")
        btn_save.setProperty("class", "btn-primary")
        btn_save.clicked.connect(self._on_save_and_apply)
        actions.addWidget(btn_save)

        r_layout.addLayout(actions)

        root_layout.addWidget(right_panel, stretch=4)

    def _sync_ui_from_config(self) -> None:
        if self.config.mode == "image":
            self.rb_image.setChecked(True)
        else:
            self.rb_color.setChecked(True)

        self._update_color_indicator()

        # Fit
        idx = self.combo_fit.findData(self.config.image_fit_mode)
        if idx >= 0:
            self.combo_fit.setCurrentIndex(idx)

        # Darken
        self.slider_darken.setValue(self.config.darken_percent)
        self.lbl_darken.setText(f"Escurecer: {self.config.darken_percent}%")

        # Texto
        if self.config.text_color_mode == "custom":
            self.rb_text_custom.setChecked(True)
        else:
            self.rb_text_auto.setChecked(True)
        self._update_text_color_indicator()

        self._update_visibility()
        self.preview_widget.update_config(self.config)

    def _update_visibility(self) -> None:
        is_color = self.rb_color.isChecked()
        self.grp_color_opts.setEnabled(is_color)
        self.grp_image_opts.setEnabled(not is_color)
        self.btn_pick_text_color.setEnabled(self.rb_text_custom.isChecked())

    def _on_mode_toggled(self) -> None:
        self.config.mode = "color" if self.rb_color.isChecked() else "image"
        self._update_visibility()
        self.preview_widget.update_config(self.config)

    def _on_text_mode_toggled(self) -> None:
        self.config.text_color_mode = "auto" if self.rb_text_auto.isChecked() else "custom"
        self._update_visibility()
        self.preview_widget.update_config(self.config)

    def _set_solid_color(self, hex_color: str) -> None:
        self.config.color = hex_color
        self._update_color_indicator()
        self.preview_widget.update_config(self.config)

    def _on_pick_color_clicked(self) -> None:
        color = QColorDialog.getColor(QColor(self.config.color), self, "Escolher Cor de Fundo")
        if color.isValid():
            self._set_solid_color(color.name())

    def _update_color_indicator(self) -> None:
        self.lbl_color_indicator.setStyleSheet(
            f"background-color: {self.config.color}; border: 1px solid #777; border-radius: 3px;"
        )

    def _on_pick_text_color_clicked(self) -> None:
        color = QColorDialog.getColor(QColor(self.config.text_color), self, "Escolher Cor do Texto")
        if color.isValid():
            self.config.text_color = color.name()
            self._update_text_color_indicator()
            self.preview_widget.update_config(self.config)

    def _update_text_color_indicator(self) -> None:
        self.lbl_text_indicator.setStyleSheet(
            f"background-color: {self.config.text_color}; border: 1px solid #777; border-radius: 3px;"
        )

    def _on_fit_changed(self) -> None:
        self.config.image_fit_mode = self.combo_fit.currentData()
        self.preview_widget.update_config(self.config)

    def _on_darken_changed(self, val: int) -> None:
        self.config.darken_percent = val
        self.lbl_darken.setText(f"Escurecer: {val}%")
        self.preview_widget.update_config(self.config)

    @staticmethod
    def _build_template_icon(image_path: str) -> QIcon:
        """Carrega miniatura 16:9 rápida usando QImageReader escalado."""
        reader = QImageReader(image_path)
        reader.setAutoTransform(True)
        orig_size = reader.size()
        target = QSize(64, 36)
        if orig_size.isValid() and orig_size.width() > 0 and orig_size.height() > 0:
            reader.setScaledSize(orig_size.scaled(target, Qt.KeepAspectRatio))
        img = reader.read()
        if not img.isNull():
            return QIcon(QPixmap.fromImage(img))
        return QIcon()

    def _build_builtin_templates(self) -> list[BackgroundTemplate]:
        """Monta a lista de templates embutidos de resources/templates (id=None)."""
        builtin: list[BackgroundTemplate] = []
        for path in list_builtin_template_files():
            stem = path.stem
            nome = f"Template {stem}" if stem.isdigit() else stem.replace("_", " ").title()
            builtin.append(BackgroundTemplate(id=None, nome=nome, imagem_path=str(path)))
        return builtin

    def _load_templates(self) -> None:
        self.list_templates.clear()
        builtin_templates = self._build_builtin_templates()
        user_templates = self.bg_repo.list_all()
        templates = builtin_templates + user_templates

        selected_row = -1
        current_path = self.config.image_path or ""
        current_name = Path(current_path).name if current_path else ""

        for i, t in enumerate(templates):
            label = f"{t.nome} (Padrão)" if t.id is None else t.nome
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, t)
            if t.imagem_path and Path(t.imagem_path).exists():
                icon = self._build_template_icon(t.imagem_path)
                if not icon.isNull():
                    item.setIcon(icon)
            self.list_templates.addItem(item)

            if current_path and t.imagem_path == current_path:
                selected_row = i
            elif (
                selected_row < 0
                and t.id is None
                and current_name
                and current_name == f"builtin_{Path(t.imagem_path).name}"
            ):
                selected_row = i

        if selected_row >= 0:
            self.list_templates.setCurrentRow(selected_row)
        elif self.list_templates.count() > 0:
            self.list_templates.setCurrentRow(0)
            self._on_template_selected(self.list_templates.item(0))

        self._update_delete_button_state()

    def _update_delete_button_state(self) -> None:
        item = self.list_templates.currentItem()
        t: Optional[BackgroundTemplate] = item.data(Qt.UserRole) if item else None
        is_user_template = bool(t and t.id is not None)
        self.btn_del_img.setEnabled(is_user_template)
        if not is_user_template and t is not None:
            self.btn_del_img.setToolTip("Templates padrão do TeleLy não podem ser excluídos.")
        else:
            self.btn_del_img.setToolTip("Excluir imagem selecionada da biblioteca")

    def _on_current_template_changed(self, current: Optional[QListWidgetItem], _previous) -> None:
        self._update_delete_button_state()

    def _on_template_selected(self, item: QListWidgetItem) -> None:
        t: BackgroundTemplate = item.data(Qt.UserRole)
        self._update_delete_button_state()
        if t and t.imagem_path:
            self.config.image_path = t.imagem_path
            self.preview_widget.update_config(self.config)

    def _on_add_image_clicked(self) -> None:
        filepath, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar Imagem de Fundo",
            "",
            "Imagens (*.png *.jpg *.jpeg *.bmp *.webp)",
        )
        if not filepath:
            return

        source = Path(filepath)
        if not source.exists():
            return

        dest_dir = get_backgrounds_dir()
        dest_filename = f"bg_{uuid.uuid4().hex[:8]}_{source.name}"
        dest_path = dest_dir / dest_filename
        try:
            shutil.copy2(source, dest_path)
            self.bg_repo.add(source.stem.replace("_", " ").title(), str(dest_path))
            self.config.image_path = str(dest_path)
            self._load_templates()
            self.preview_widget.update_config(self.config)
        except Exception as e:
            QMessageBox.critical(self, "Erro", f"Falha ao carregar imagem: {e}")

    def _on_del_image_clicked(self) -> None:
        item = self.list_templates.currentItem()
        if not item:
            return
        t: BackgroundTemplate = item.data(Qt.UserRole)
        if not t or not t.id:
            return

        res = QMessageBox.question(
            self,
            "Confirmar Exclusão",
            f"Deseja realmente remover o template '{t.nome}'?",
        )
        if res == QMessageBox.Yes:
            self.bg_repo.delete(t.id)
            if self.config.image_path == t.imagem_path:
                self.config.image_path = None
            self._load_templates()
            self.preview_widget.update_config(self.config)

    def _on_save_and_apply(self) -> None:
        # No executável empacotado (PyInstaller onefile), _MEIPASS é temporário entre execuções:
        # copia o template padrão escolhido para a pasta persistente de fundos antes de salvar.
        if (
            self.config.mode == "image"
            and self.config.image_path
            and hasattr(sys, "_MEIPASS")
            and str(Path(self.config.image_path)).startswith(str(Path(sys._MEIPASS)))
        ):
            src = Path(self.config.image_path)
            if src.is_file():
                dest = get_backgrounds_dir() / f"builtin_{src.name}"
                try:
                    if not dest.exists():
                        shutil.copy2(src, dest)
                    self.config.image_path = str(dest)
                except Exception:
                    pass

        if self.target_type == "bible":
            self.settings_repo.set_bible_background(self.config)
        else:
            self.settings_repo.set_song_background(self.config)

        if self.projection_service:
            self.projection_service.refresh_projection()

        self.accept()
