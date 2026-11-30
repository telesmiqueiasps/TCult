"""Módulo de repositórios do banco de dados."""
from app.db.repositories.presentation_repo import PresentationRepository
from app.db.repositories.bible_repo import BibleRepository
from app.db.repositories.song_repo import SongRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.db.repositories.repertoire_repo import RepertoireRepository
from app.db.repositories.bible_history_repo import BibleHistoryRepository

__all__ = [
    "PresentationRepository",
    "BibleRepository",
    "SongRepository",
    "SettingsRepository",
    "RepertoireRepository",
    "BibleHistoryRepository",
]
