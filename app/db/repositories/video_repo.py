"""Repositório SQLite para a biblioteca de vídeos."""
from __future__ import annotations

import datetime
from typing import List, Optional

from app.db.connection import get_connection
from app.models.media import VideoItem


class VideoRepository:
    """CRUD da tabela 'videos'."""

    def add(
        self,
        nome: str,
        caminho: str,
        duracao_ms: int = 0,
        thumb_path: Optional[str] = None,
    ) -> int:
        """Insere um novo vídeo na biblioteca e retorna o ID."""
        criado_em = datetime.datetime.now().isoformat()
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO videos (nome, caminho, duracao_ms, thumb_path, criado_em) VALUES (?, ?, ?, ?, ?);",
                (nome, caminho, duracao_ms, thumb_path, criado_em),
            )
            return int(cursor.lastrowid)

    def list_all(self, search: str = "") -> List[VideoItem]:
        """Lista todos os vídeos cadastrados, com filtro opcional por nome."""
        with get_connection() as conn:
            cursor = conn.cursor()
            if search.strip():
                like = f"%{search.strip()}%"
                cursor.execute(
                    "SELECT * FROM videos WHERE nome LIKE ? ORDER BY criado_em DESC, id DESC;",
                    (like,),
                )
            else:
                cursor.execute("SELECT * FROM videos ORDER BY criado_em DESC, id DESC;")

            return [
                VideoItem(
                    id=row["id"],
                    nome=row["nome"],
                    caminho=row["caminho"],
                    duracao_ms=row["duracao_ms"],
                    thumb_path=row["thumb_path"],
                    criado_em=row["criado_em"],
                )
                for row in cursor.fetchall()
            ]

    def get_by_id(self, video_id: int) -> Optional[VideoItem]:
        """Retorna um vídeo pelo ID."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM videos WHERE id = ?;", (video_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return VideoItem(
                id=row["id"],
                nome=row["nome"],
                caminho=row["caminho"],
                duracao_ms=row["duracao_ms"],
                thumb_path=row["thumb_path"],
                criado_em=row["criado_em"],
            )

    def update_path(
        self,
        video_id: int,
        new_path: str,
        duracao_ms: Optional[int] = None,
        thumb_path: Optional[str] = None,
    ) -> None:
        """Atualiza o caminho de um vídeo (usado em 'Localizar...')."""
        with get_connection() as conn:
            if duracao_ms is not None and thumb_path is not None:
                conn.execute(
                    "UPDATE videos SET caminho = ?, duracao_ms = ?, thumb_path = ? WHERE id = ?;",
                    (new_path, duracao_ms, thumb_path, video_id),
                )
            elif duracao_ms is not None:
                conn.execute(
                    "UPDATE videos SET caminho = ?, duracao_ms = ? WHERE id = ?;",
                    (new_path, duracao_ms, video_id),
                )
            elif thumb_path is not None:
                conn.execute(
                    "UPDATE videos SET caminho = ?, thumb_path = ? WHERE id = ?;",
                    (new_path, thumb_path, video_id),
                )
            else:
                conn.execute(
                    "UPDATE videos SET caminho = ? WHERE id = ?;",
                    (new_path, video_id),
                )

    def update_metadata(
        self,
        video_id: int,
        duracao_ms: int,
        thumb_path: Optional[str] = None,
    ) -> None:
        """Atualiza duração e/ou caminho da miniatura após análise assíncrona."""
        with get_connection() as conn:
            if thumb_path is not None:
                conn.execute(
                    "UPDATE videos SET duracao_ms = ?, thumb_path = ? WHERE id = ?;",
                    (duracao_ms, thumb_path, video_id),
                )
            else:
                conn.execute(
                    "UPDATE videos SET duracao_ms = ? WHERE id = ?;",
                    (duracao_ms, video_id),
                )

    def delete(self, video_id: int) -> None:
        """Remove o registro do vídeo do banco de dados."""
        with get_connection() as conn:
            conn.execute("DELETE FROM videos WHERE id = ?;", (video_id,))
