"""Testes automatizados completos para as novidades do TeleLy (QTest + pytest)."""
import pytest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QMessageBox

from app.core.constants import (
    CONFIG_KEY_THEME_MODE,
    CONFIG_KEY_DEFAULT_DPI,
    CONFIG_KEY_ALWAYS_OPEN_TEST_WINDOW,
    THEME_LIGHT,
    THEME_DARK,
    DEFAULT_THEME_MODE,
)
from app.core.paths import get_icon_path
from app.db.migrations import run_migrations
from app.db.connection import get_connection
from app.db.repositories.presentation_repo import PresentationRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.models.presentation import Presentation, Slide
from app.services.presentation_service import PresentationService
from app.services.projection_service import ProjectionService
from app.ui.main_window import MainWindow
from app.ui.pages.settings_page import SettingsPage
from app.ui.pages.slides_page import SlidesPage
from app.ui.styles import (
    TAB_BAR_BG_SOLID,
    TAB_BAR_HOVER_SOLID,
    TAB_BAR_SELECTED_SOLID,
    TAB_BAR_ACCENT_LINE,
    TAB_BAR_TEXT_COLOR,
    LIGHT_THEME_QSS,
    DARK_THEME_QSS,
)


@pytest.fixture
def test_env(tmp_path: Path):
    run_migrations()
    settings_repo = SettingsRepository()
    pres_repo = PresentationRepository()
    proj_service = ProjectionService()
    pres_service = PresentationService(pres_repo)
    return settings_repo, pres_repo, proj_service, pres_service


def test_tab_bar_solid_blue_tokens_and_qss():
    """Valida que os tokens de abas azuis com cores invertidas estão definidos e presentes em ambos os temas."""
    assert TAB_BAR_BG_SOLID == "#172554"
    assert TAB_BAR_HOVER_SOLID == "#1e40af"
    assert TAB_BAR_SELECTED_SOLID == "#2563eb"
    assert TAB_BAR_ACCENT_LINE == "#60a5fa"
    assert TAB_BAR_TEXT_COLOR == "#ffffff"

    # Verifica aplicação no tema claro
    assert "background-color: #172554;" in LIGHT_THEME_QSS
    assert "background-color: #2563eb;" in LIGHT_THEME_QSS
    assert "border-bottom: 2px solid #60a5fa;" in LIGHT_THEME_QSS

    # Verifica aplicação no tema escuro
    assert "background-color: #172554;" in DARK_THEME_QSS
    assert "background-color: #2563eb;" in DARK_THEME_QSS
    assert "border-bottom: 2px solid #60a5fa;" in DARK_THEME_QSS


def test_header_and_credits_logo_theme_switch(test_env):
    """Testa troca de imagem do logotipo no cabeçalho e nos créditos conforme o tema."""
    settings_repo, _, proj_service, _ = test_env
    page_settings = SettingsPage(settings_repo, projection_service=proj_service)

    # 1. Modo Claro
    page_settings.update_theme_logo(THEME_LIGHT)
    assert not page_settings.lbl_credits_logo.pixmap().isNull()

    # 2. Modo Escuro
    page_settings.update_theme_logo(THEME_DARK)
    assert not page_settings.lbl_credits_logo.pixmap().isNull()

    # 3. Fallback seguro se arquivo principal faltar
    with patch("app.ui.pages.settings_page.get_icon_path") as mock_icon:
        def side_effect(name):
            if name == "logo_escuro.png":
                return None
            return get_icon_path("logo.png")
        mock_icon.side_effect = side_effect

        page_settings.update_theme_logo(THEME_DARK)
        assert not page_settings.lbl_credits_logo.pixmap().isNull()


def test_settings_page_locked_by_default_and_edit_save_cancel(test_env):
    """Testa que a SettingsPage abre travada, e que Editar -> Salvar persiste e Cancelar restaura."""
    settings_repo, _, proj_service, _ = test_env
    settings_repo.set(CONFIG_KEY_DEFAULT_DPI, "150")
    settings_repo.set(CONFIG_KEY_ALWAYS_OPEN_TEST_WINDOW, "false")
    settings_repo.set(CONFIG_KEY_THEME_MODE, THEME_LIGHT)

    page = SettingsPage(settings_repo, projection_service=proj_service)

    # 1. Por padrão, campos travados
    assert page._is_editing is False
    assert not page.btn_edit.isHidden()
    assert page.btn_save.isHidden()
    assert page.btn_cancel.isHidden()

    assert page.combo_theme.isEnabled() is False
    assert page.combo_screens.isEnabled() is False
    assert page.btn_refresh_screens.isEnabled() is False
    assert page.chk_always_test_window.isEnabled() is False
    assert page.combo_dpi.isEnabled() is False
    assert page.btn_cfg_bible_bg.isEnabled() is False
    assert page.btn_cfg_song_bg.isEnabled() is False
    assert page.btn_open_data_folder.isEnabled() is True  # Sempre ativo!

    # 2. Clicar em Editar destrava os campos
    page.btn_edit.click()
    assert page._is_editing is True
    assert page.btn_edit.isHidden()
    assert not page.btn_save.isHidden()
    assert not page.btn_cancel.isHidden()
    assert page.combo_dpi.isEnabled() is True

    # 3. Altera valores e testa Cancelar
    page.combo_dpi.setCurrentIndex(page.combo_dpi.findData("300"))
    page.chk_always_test_window.setChecked(True)
    assert page.has_unsaved_changes() is True

    page.btn_cancel.click()
    assert page._is_editing is False
    assert not page.btn_edit.isHidden()
    assert page.combo_dpi.currentData() == "150"  # Restaurado!
    assert page.chk_always_test_window.isChecked() is False  # Restaurado!
    assert page.combo_dpi.isEnabled() is False

    # 4. Altera valores e testa Salvar
    page.btn_edit.click()
    page.combo_dpi.setCurrentIndex(page.combo_dpi.findData("200"))
    page.chk_always_test_window.setChecked(True)

    with patch.object(QMessageBox, "information"):
        page.btn_save.click()

    assert page._is_editing is False
    assert not page.btn_edit.isHidden()
    assert page.combo_dpi.isEnabled() is False
    assert settings_repo.get(CONFIG_KEY_DEFAULT_DPI) == "200"
    assert settings_repo.get(CONFIG_KEY_ALWAYS_OPEN_TEST_WINDOW) == "true"


def test_settings_wheel_event_blocked_when_unfocused(test_env):
    """Testa que a rolagem do mouse é bloqueada nos combos de configurações sem foco."""
    settings_repo, _, proj_service, _ = test_env
    page = SettingsPage(settings_repo, projection_service=proj_service)
    page.btn_edit.click()

    initial_index = page.combo_dpi.currentIndex()

    # Cria evento de roda do mouse
    wheel_event = QWheelEvent(
        QPoint(10, 10),
        QPoint(10, 10),
        QPoint(0, 0),
        QPoint(0, 120),
        Qt.NoButton,
        Qt.NoModifier,
        Qt.ScrollUpdate,
        False,
    )

    page.combo_dpi.clearFocus()
    filtered = page._wheel_blocker.eventFilter(page.combo_dpi, wheel_event)

    assert filtered is True
    assert page.combo_dpi.currentIndex() == initial_index


def test_presentation_removal_cleans_grid_panels_and_controls(test_env, tmp_path):
    """Testa que remover uma apresentação limpa grade, painéis, controles e banco."""
    settings_repo, pres_repo, proj_service, pres_service = test_env

    # Cria apresentação e slides de teste
    pres_id = pres_repo.create("Apresentacao Teste Remocao", str(tmp_path / "test.pdf"), 2)
    slide1 = Slide(id=None, apresentacao_id=pres_id, ordem=1, imagem_path=str(tmp_path / "s1.jpg"))
    slide2 = Slide(id=None, apresentacao_id=pres_id, ordem=2, imagem_path=str(tmp_path / "s2.jpg"))
    pres_repo.add_slides([slide1, slide2])

    page = SlidesPage(pres_service, proj_service)
    page.refresh_presentations(select_id=pres_id)

    assert proj_service.current_presentation is not None
    assert proj_service.current_presentation.id == pres_id
    assert page.thumbnail_grid.list_widget.count() == 2
    assert page.control_bar.lbl_total.text() == "de 2"

    # Simula remoção com confirmação 'Yes'
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        page._on_delete_presentation_clicked()

    # Valida que foi removida do banco
    assert pres_service.get_presentation(pres_id) is None
    # Valida que os controles foram zerados e a grade limpa
    assert proj_service.current_presentation is None
    assert page.thumbnail_grid.list_widget.count() == 0
    assert page.control_bar.lbl_total.text() == "de 0"


def test_presentation_removal_blocked_during_live_projection(test_env, tmp_path):
    """Testa que a remoção de apresentação ativa em projeção pergunta se para e cancela se recusado."""
    settings_repo, pres_repo, proj_service, pres_service = test_env

    pres_id = pres_repo.create("Apresentacao Projecao Ao Vivo", str(tmp_path / "live.pdf"), 1)
    slide = Slide(id=None, apresentacao_id=pres_id, ordem=1, imagem_path=str(tmp_path / "s.jpg"))
    pres_repo.add_slides([slide])

    page = SlidesPage(pres_service, proj_service)
    page.refresh_presentations(select_id=pres_id)

    # Inicia projeção
    proj_service.set_live(True, source="slides")
    assert proj_service.is_live is True

    # 1. Usuário cancela quando avisado da projeção ativa
    with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
        page._on_delete_presentation_clicked()

    # Não deve ter sido excluída nem a projeção parada
    assert pres_service.get_presentation(pres_id) is not None
    assert proj_service.is_live is True

    # 2. Usuário aceita parar projeção e confirmar exclusão
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        page._on_delete_presentation_clicked()

    # Deve ter encerrado projeção e excluído
    assert proj_service.is_live is False
    assert pres_service.get_presentation(pres_id) is None
