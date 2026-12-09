"""Smoke test para instanciar a interface gráfica do operador e projeção."""
import pytest
from PySide6.QtWidgets import QApplication

from app.db.connection import set_custom_db_path
from app.db.migrations import run_migrations
from app.db.repositories.presentation_repo import PresentationRepository
from app.db.repositories.bible_repo import BibleRepository
from app.db.repositories.song_repo import SongRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.services.presentation_service import PresentationService
from app.services.bible_service import BibleService
from app.services.song_service import SongService
from app.services.projection_service import ProjectionService
from app.ui.main_window import MainWindow
from app.ui.projection_window import ProjectionWindow


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_main_window_and_projection_window_smoke(qapp, tmp_path):
    db_file = tmp_path / "smoke.db"
    set_custom_db_path(db_file)
    run_migrations()

    pres_repo = PresentationRepository()
    bible_repo = BibleRepository()
    song_repo = SongRepository()
    settings_repo = SettingsRepository()

    projection_service = ProjectionService()
    pres_service = PresentationService(pres_repo)
    bible_service = BibleService(bible_repo, projection_service)
    song_service = SongService(song_repo, projection_service)

    window = MainWindow(
        pres_service=pres_service,
        bible_service=bible_service,
        song_service=song_service,
        projection_service=projection_service,
        settings_repo=settings_repo,
    )
    assert window is not None
    assert window.tabs.count() == 7

    # Testa abertura e fechamento da janela de projeção
    window._open_projection_window()
    assert window.projection_window is not None
    assert projection_service.is_live is True

    window._close_projection_window()
    assert window.projection_window is None
    assert projection_service.is_live is False

    window.close()
