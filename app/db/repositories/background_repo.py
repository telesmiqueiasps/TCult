"""Repositório de dados para a biblioteca de fundos e templates de imagem."""
from __future__ import annotations

import datetime
from pathlib import Path
from typing import List, Optional

from app.db.connection import get_connection
from app.models.background import BackgroundTemplate


class BackgroundRepository:
    """Acesso ao banco para templates de imagem salvos pelo usuário."""

    def list_all(self) -> List[BackgroundTemplate]:
        """Lista todos os templates cadastrados."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, nome, imagem_path, criado_em FROM fundos ORDER BY id DESC;")
            rows = cursor.fetchall()
            return [
                BackgroundTemplate(
                    id=r["id"],
                    nome=r["nome"],
                    imagem_path=r["imagem_path"],
                    criado_em=r["criado_em"],
                )
                for r in rows
            ]

    def get(self, fundo_id: int) -> Optional[BackgroundTemplate]:
        """Recupera um template pelo ID."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, nome, imagem_path, criado_em FROM fundos WHERE id = ?;",
                (fundo_id,),
            )
            r = cursor.fetchone()
            if not r:
                return None
            return BackgroundTemplate(
                id=r["id"],
                nome=r["nome"],
                imagem_path=r["imagem_path"],
                criado_em=r["criado_em"],
            )

    def add(self, nome: str, imagem_path: str) -> int:
        """Adiciona um novo template à biblioteca."""
        agora = datetime.datetime.now().isoformat()
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO fundos (nome, imagem_path, criado_em) VALUES (?, ?, ?);",
                (nome, imagem_path, agora),
            )
            return cursor.lastrowid

    def delete(self, fundo_id: int) -> None:
        """Remove o template do banco e apaga o arquivo se existir."""
        item = self.get(fundo_id)
        if item and item.imagem_path:
            p = Path(item.imagem_path)
            if p.exists():
                try:
                    p.unlink()
                except Exception:
                    pass

        with get_connection() as conn:
            conn.execute("DELETE FROM fundos WHERE id = ?;", (fundo_id,))
