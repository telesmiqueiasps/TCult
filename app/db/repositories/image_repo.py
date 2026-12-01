"""Repositório SQLite para a biblioteca de imagens."""
from __future__ import annotations

import datetime
from typing import List, Optional

from app.db.connection import get_connection
from app.models.media import ImageItem


class ImageRepository:
    """CRUD da tabela 'imagens'."""

    def add(self, nome: str, caminho: str, largura: int = 0, altura: int = 0) -> int:
        """Insere uma nova imagem na biblioteca e retorna o ID."""
        criado_em = datetime.datetime.now().isoformat()
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO imagens (nome, caminho, largura, altura, criado_em) VALUES (?, ?, ?, ?, ?);",
                (nome, caminho, largura, altura, criado_em),
            )
            return int(cursor.lastrowid)

    def list_all(self, search: str = "") -> List[ImageItem]:
        """Lista todas as imagens cadastradas, com filtro opcional por nome."""
        with get_connection() as conn:
            cursor = conn.cursor()
            if search.strip():
                like = f"%{search.strip()}%"
                cursor.execute(
                    "SELECT * FROM imagens WHERE nome LIKE ? ORDER BY criado_em DESC, id DESC;",
                    (like,),
                )
            else:
                cursor.execute("SELECT * FROM imagens ORDER BY criado_em DESC, id DESC;")

            return [
                ImageItem(
                    id=row["id"],
                    nome=row["nome"],
                    caminho=row["caminho"],
                    largura=row["largura"],
                    altura=row["altura"],
                    criado_em=row["criado_em"],
                )
                for row in cursor.fetchall()
            ]

    def get_by_id(self, image_id: int) -> Optional[ImageItem]:
        """Retorna uma imagem pelo ID."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM imagens WHERE id = ?;", (image_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return ImageItem(
                id=row["id"],
                nome=row["nome"],
                caminho=row["caminho"],
                largura=row["largura"],
                altura=row["altura"],
                criado_em=row["criado_em"],
            )

    def delete(self, image_id: int) -> None:
        """Remove o registro da imagem do banco de dados."""
        with get_connection() as conn:
            conn.execute("DELETE FROM imagens WHERE id = ?;", (image_id,))
