"""Modelos de dados para a biblioteca de mídia (Imagens e Vídeos)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class ImageItem:
    """Representa uma imagem cadastrada na biblioteca de mídia do TeleLy."""
    id: Optional[int]
    nome: str
    caminho: str
    largura: int = 0
    altura: int = 0
    criado_em: str = ""

    @property
    def exists(self) -> bool:
        return bool(self.caminho) and Path(self.caminho).is_file()


@dataclass
class VideoItem:
    """Representa um vídeo cadastrado na biblioteca de mídia do TeleLy."""
    id: Optional[int]
    nome: str
    caminho: str
    duracao_ms: int = 0
    thumb_path: Optional[str] = None
    criado_em: str = ""

    @property
    def exists(self) -> bool:
        return bool(self.caminho) and Path(self.caminho).is_file()

    @property
    def duration_formatted(self) -> str:
        """Retorna a duração formatada como mm:ss ou hh:mm:ss."""
        if not self.duracao_ms or self.duracao_ms <= 0:
            return "--:--"
        total_sec = int(self.duracao_ms // 1000)
        hours = total_sec // 3600
        minutes = (total_sec % 3600) // 60
        seconds = total_sec % 60
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"
