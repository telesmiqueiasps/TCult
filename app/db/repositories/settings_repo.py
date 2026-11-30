"""Repositório de dados para configurações do sistema."""
from __future__ import annotations

from typing import Optional
from app.db.connection import get_connection
from app.core.constants import (
    CONFIG_KEY_BIBLE_FONT_SIZE,
    CONFIG_KEY_SONG_FONT_SIZE,
    CONFIG_KEY_BIBLE_BACKGROUND,
    CONFIG_KEY_SONG_BACKGROUND,
    DEFAULT_BIBLE_FONT_SIZE,
    DEFAULT_SONG_FONT_SIZE,
    MIN_FONT_SIZE,
    MAX_FONT_SIZE,
)
from app.models.background import OverlayBackgroundConfig


class SettingsRepository:
    """Gerenciamento de configurações chave-valor."""

    def get(self, chave: str, default: str = "") -> str:
        """Obtém o valor de uma configuração ou o valor padrão se não existir."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT valor FROM configuracoes WHERE chave = ?;", (chave,))
            row = cursor.fetchone()
            if row:
                return row["valor"]
            return default

    def set(self, chave: str, valor: str) -> None:
        """Salva ou atualiza uma configuração."""
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO configuracoes (chave, valor) VALUES (?, ?) "
                "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor;",
                (chave, valor),
            )

    def get_bible_font_size(self) -> int:
        val = self.get(CONFIG_KEY_BIBLE_FONT_SIZE, str(DEFAULT_BIBLE_FONT_SIZE))
        try:
            return max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, int(val)))
        except ValueError:
            return DEFAULT_BIBLE_FONT_SIZE

    def set_bible_font_size(self, size: int) -> None:
        clamped = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, size))
        self.set(CONFIG_KEY_BIBLE_FONT_SIZE, str(clamped))

    def get_song_font_size(self) -> int:
        val = self.get(CONFIG_KEY_SONG_FONT_SIZE, str(DEFAULT_SONG_FONT_SIZE))
        try:
            return max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, int(val)))
        except ValueError:
            return DEFAULT_SONG_FONT_SIZE

    def set_song_font_size(self, size: int) -> None:
        clamped = max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, size))
        self.set(CONFIG_KEY_SONG_FONT_SIZE, str(clamped))

    def get_bible_background(self) -> OverlayBackgroundConfig:
        raw = self.get(CONFIG_KEY_BIBLE_BACKGROUND, "")
        return OverlayBackgroundConfig.from_json(raw)

    def set_bible_background(self, config: OverlayBackgroundConfig) -> None:
        self.set(CONFIG_KEY_BIBLE_BACKGROUND, config.to_json())

    def get_song_background(self) -> OverlayBackgroundConfig:
        raw = self.get(CONFIG_KEY_SONG_BACKGROUND, "")
        return OverlayBackgroundConfig.from_json(raw)

    def set_song_background(self, config: OverlayBackgroundConfig) -> None:
        self.set(CONFIG_KEY_SONG_BACKGROUND, config.to_json())
