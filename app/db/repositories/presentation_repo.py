"""Repositório de dados para Apresentações e Slides."""
from __future__ import annotations

import datetime
from typing import List, Optional
from app.db.connection import get_connection
from app.models.presentation import Presentation, Slide


class PresentationRepository:
    """Acesso e persistência de apresentações e seus respectivos slides."""

    def create(self, nome: str, arquivo_origem: Optional[str] = None, total_slides: int = 0) -> int:
        """Cria uma nova apresentação e retorna seu ID."""
        criado_em = datetime.datetime.now().isoformat()
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO apresentacoes (nome, arquivo_origem, criado_em, total_slides) VALUES (?, ?, ?, ?);",
                (nome, arquivo_origem, criado_em, total_slides),
            )
            return cursor.lastrowid  # type: ignore

    def get_by_id(self, pres_id: int) -> Optional[Presentation]:
        """Recupera uma apresentação por ID, incluindo a lista de slides."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM apresentacoes WHERE id = ?;", (pres_id,))
            row = cursor.fetchone()
            if not row:
                return None

            presentation = Presentation(
                id=row["id"],
                nome=row["nome"],
                arquivo_origem=row["arquivo_origem"],
                criado_em=row["criado_em"],
                total_slides=row["total_slides"],
            )
            presentation.slides = self.get_slides_by_presentation_id(pres_id)
            return presentation

    def list_all(self, search: str = "") -> List[Presentation]:
        """Lista todas as apresentações com suporte a filtro por nome."""
        with get_connection() as conn:
            cursor = conn.cursor()
            if search.strip():
                query = "SELECT * FROM apresentacoes WHERE nome LIKE ? ORDER BY id DESC;"
                cursor.execute(query, (f"%{search.strip()}%",))
            else:
                cursor.execute("SELECT * FROM apresentacoes ORDER BY id DESC;")

            rows = cursor.fetchall()
            return [
                Presentation(
                    id=r["id"],
                    nome=r["nome"],
                    arquivo_origem=r["arquivo_origem"],
                    criado_em=r["criado_em"],
                    total_slides=r["total_slides"],
                )
                for r in rows
            ]

    def update_name(self, pres_id: int, new_name: str) -> None:
        """Atualiza o nome da apresentação."""
        with get_connection() as conn:
            conn.execute("UPDATE apresentacoes SET nome = ? WHERE id = ?;", (new_name, pres_id))

    def update_total_slides(self, pres_id: int, total: int) -> None:
        """Atualiza a contagem total de slides da apresentação."""
        with get_connection() as conn:
            conn.execute("UPDATE apresentacoes SET total_slides = ? WHERE id = ?;", (total, pres_id))

    def delete(self, pres_id: int) -> None:
        """Remove a apresentação e todos os seus slides em cascata."""
        with get_connection() as conn:
            conn.execute("DELETE FROM apresentacoes WHERE id = ?;", (pres_id,))

    def add_slides(self, slides: List[Slide]) -> None:
        """Insere múltiplos slides em lote."""
        if not slides:
            return
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany(
                "INSERT INTO slides (apresentacao_id, ordem, imagem_path, titulo_opcional) VALUES (?, ?, ?, ?);",
                [(s.apresentacao_id, s.ordem, s.imagem_path, s.titulo_opcional) for s in slides],
            )

    def get_slides_by_presentation_id(self, pres_id: int) -> List[Slide]:
        """Recupera todos os slides de uma apresentação ordenados por ordem."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM slides WHERE apresentacao_id = ? ORDER BY ordem ASC;",
                (pres_id,),
            )
            rows = cursor.fetchall()
            return [
                Slide(
                    id=r["id"],
                    apresentacao_id=r["apresentacao_id"],
                    ordem=r["ordem"],
                    imagem_path=r["imagem_path"],
                    titulo_opcional=r["titulo_opcional"],
                    apresentado=bool(r["apresentado"]) if "apresentado" in r.keys() else False,
                )
                for r in rows
            ]

    def set_slide_presented(self, slide_id: int, presented: bool) -> None:
        """Marca ou desmarca um slide como já apresentado/exibido."""
        with get_connection() as conn:
            conn.execute(
                "UPDATE slides SET apresentado = ? WHERE id = ?;",
                (1 if presented else 0, slide_id),
            )

    def clear_presentation_presented(self, pres_id: int) -> None:
        """Limpa todas as marcações de slide apresentado de uma apresentação."""
        with get_connection() as conn:
            conn.execute(
                "UPDATE slides SET apresentado = 0 WHERE apresentacao_id = ?;",
                (pres_id,),
            )

    def reorder_slides(self, pres_id: int, slide_ids_in_order: List[int]) -> None:
        """Atualiza a ordem de uma lista de slides para uma apresentação."""
        with get_connection() as conn:
            for new_ordem, slide_id in enumerate(slide_ids_in_order, start=1):
                conn.execute(
                    "UPDATE slides SET ordem = ? WHERE id = ? AND apresentacao_id = ?;",
                    (new_ordem, slide_id, pres_id),
                )

    def delete_slide(self, slide_id: int) -> None:
        """Remove um slide específico e renumera a ordem dos restantes."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT apresentacao_id FROM slides WHERE id = ?;", (slide_id,))
            row = cursor.fetchone()
            if not row:
                return
            pres_id = row["apresentacao_id"]

            conn.execute("DELETE FROM slides WHERE id = ?;", (slide_id,))

            # Atualiza contagem total e reordena
            cursor.execute(
                "SELECT id FROM slides WHERE apresentacao_id = ? ORDER BY ordem ASC;",
                (pres_id,),
            )
            remaining_ids = [r["id"] for r in cursor.fetchall()]
            for new_ordem, sid in enumerate(remaining_ids, start=1):
                conn.execute(
                    "UPDATE slides SET ordem = ? WHERE id = ?;",
                    (new_ordem, sid),
                )
            conn.execute(
                "UPDATE apresentacoes SET total_slides = ? WHERE id = ?;",
                (len(remaining_ids), pres_id),
            )
