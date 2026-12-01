"""Ponto de entrada principal do TeleLy."""
from __future__ import annotations

import sys
import logging
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon

from app.core.logger import setup_logger
from app.core.constants import APP_TITLE
from app.core.paths import get_icon_path, migrate_legacy_data_if_needed
from app.db.connection import get_connection
from app.db.migrations import run_migrations
from app.db.repositories.presentation_repo import PresentationRepository
from app.db.repositories.bible_repo import BibleRepository
from app.db.repositories.song_repo import SongRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.db.repositories.repertoire_repo import RepertoireRepository
from app.db.repositories.bible_history_repo import BibleHistoryRepository
from app.services.presentation_service import PresentationService
from app.services.bible_service import BibleService
from app.services.song_service import SongService
from app.services.image_service import ImageService
from app.services.video_service import VideoService
from app.services.projection_service import ProjectionService
from app.services.bible_seed_installer import install_embedded_bibles
from app.ui.main_window import MainWindow


def main() -> int:
    """Inicializa banco, serviços, interface gráfica e executa a aplicação."""
    # 0. Migração segura de dados da pasta legada (%APPDATA%/T-Cult -> %APPDATA%/TeleLy)
    try:
        migrate_legacy_data_if_needed()
    except Exception as e:
        print(f"Aviso durante verificação de migração: {e}")

    # 1. Configura logging
    logger = setup_logger(logging.INFO)
    logger.info("Iniciando %s...", APP_TITLE)

    # 2. Executa migrações do banco de dados local
    try:
        current_version = run_migrations()
        logger.info("Banco de dados SQLite pronto na versão de esquema %d.", current_version)
    except Exception as e:
        logger.exception("Falha crítica ao aplicar migrações do banco de dados: %s", e)
        return 1

    # 3. Garante versões bíblicas embutidas instaladas
    try:
        counts = install_embedded_bibles()
        if counts:
            for sigla, info in counts.items():
                logger.info("Bíblia %s pronta: %d livros, %d versículos.", sigla, info["livros"], info["versiculos"])
    except Exception as e:
        logger.warning("Aviso na sincronização de Bíblias embutidas: %s", e)

    # 4. Configura atributos Qt para telas HiDPI e AppUserModelID no Windows
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TeleLy.App")
        except Exception:
            pass

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("TeleLy")
    app.setOrganizationName("TeleLy")

    ico_path = get_icon_path("logo.ico")
    if ico_path and ico_path.exists():
        app.setWindowIcon(QIcon(str(ico_path)))

    # 4. Instancia Repositórios e Serviços (Injeção de dependência desacoplada)
    pres_repo = PresentationRepository()
    bible_repo = BibleRepository()
    song_repo = SongRepository()
    settings_repo = SettingsRepository()
    repertoire_repo = RepertoireRepository()
    bible_history_repo = BibleHistoryRepository()

    projection_service = ProjectionService()
    pres_service = PresentationService(pres_repo)
    bible_service = BibleService(bible_repo, projection_service, bible_history_repo)
    song_service = SongService(song_repo, projection_service, repertoire_repo)
    image_service = ImageService()
    video_service = VideoService(settings_repo=settings_repo)

    # 5. Cria Janela Principal do Operador (Abrindo maximizada respeitando barra de tarefas)
    window = MainWindow(
        pres_service=pres_service,
        bible_service=bible_service,
        song_service=song_service,
        projection_service=projection_service,
        settings_repo=settings_repo,
        image_service=image_service,
        video_service=video_service,
    )
    window.showMaximized()

    logger.info("Interface inicializada com sucesso.")
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
