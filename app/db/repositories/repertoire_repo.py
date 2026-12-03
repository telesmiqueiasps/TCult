"""Repositório de dados para Repertório de Músicas do Dia."""
from __future__ import annotations

from typing import List, Optional
from app.db.connection import get_connection
from app.models.song import Repertoire, RepertoireItem, Song, SongPlayStat, SongStanza


class RepertoireRepository:
    """Gerenciamento de repertórios diários de louvor e adoração."""

    def get_or_create_for_date(self, data: str, nome: Optional[str] = None) -> Repertoire:
        """Busca o repertório da data ou cria um novo caso ainda não exista."""
        existing = self.get_by_date(data)
        if existing:
            return existing

        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO repertorios (data, nome) VALUES (?, ?);",
                (data, nome or f"Repertório {data}"),
            )
            rep_id = cursor.lastrowid
            return Repertoire(id=rep_id, data=data, nome=nome or f"Repertório {data}", itens=[])

    def get_by_date(self, data: str) -> Optional[Repertoire]:
        """Retorna o repertório de uma data específica incluindo suas músicas completas."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM repertorios WHERE data = ? LIMIT 1;", (data,))
            row = cursor.fetchone()
            if not row:
                return None

            rep = Repertoire(id=row["id"], data=row["data"], nome=row["nome"])
            rep.itens = self.get_items(row["id"])
            return rep

    def get_by_id(self, repertorio_id: int) -> Optional[Repertoire]:
        """Busca repertório pelo ID."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM repertorios WHERE id = ?;", (repertorio_id,))
            row = cursor.fetchone()
            if not row:
                return None
            rep = Repertoire(id=row["id"], data=row["data"], nome=row["nome"])
            rep.itens = self.get_items(row["id"])
            return rep

    def list_all_dates(self) -> List[str]:
        """Lista todas as datas que possuem repertório cadastrado, da mais recente para a mais antiga."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT data FROM repertorios ORDER BY data DESC;")
            return [r["data"] for r in cursor.fetchall()]

    def get_items(self, repertorio_id: int) -> List[RepertoireItem]:
        """Retorna todos os itens do repertório ordenados por 'ordem' com os dados da música."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT ri.id AS item_id, ri.repertorio_id, ri.musica_id, ri.ordem,
                       COALESCE(ri.tocada, 0) AS tocada,
                       m.id AS m_id, m.titulo, m.autor, m.tom_opcional, m.criado_em
                FROM repertorio_itens ri
                JOIN musicas m ON m.id = ri.musica_id
                WHERE ri.repertorio_id = ?
                ORDER BY ri.ordem ASC;
                """,
                (repertorio_id,),
            )
            rows = cursor.fetchall()

            itens: List[RepertoireItem] = []
            for r in rows:
                # Busca estrofes da música
                cursor.execute(
                    "SELECT * FROM musica_estrofes WHERE musica_id = ? ORDER BY ordem ASC;",
                    (r["m_id"],),
                )
                estrofes = [
                    SongStanza(
                        id=st["id"],
                        musica_id=st["musica_id"],
                        ordem=st["ordem"],
                        tipo=st["tipo"],
                        texto=st["texto"],
                    )
                    for st in cursor.fetchall()
                ]

                song = Song(
                    id=r["m_id"],
                    titulo=r["titulo"],
                    autor=r["autor"],
                    tom_opcional=r["tom_opcional"],
                    criado_em=r["criado_em"],
                    estrofes=estrofes,
                )
                itens.append(
                    RepertoireItem(
                        id=r["item_id"],
                        repertorio_id=r["repertorio_id"],
                        musica_id=r["musica_id"],
                        ordem=r["ordem"],
                        musica=song,
                        tocada=bool(r["tocada"]),
                    )
                )
            return itens

    def set_item_played(self, item_id: int, played: bool) -> None:
        """Marca ou desmarca um item do repertório como tocado."""
        with get_connection() as conn:
            conn.execute(
                "UPDATE repertorio_itens SET tocada = ? WHERE id = ?;",
                (1 if played else 0, item_id),
            )

    def get_played_stats(self, year: int, month: Optional[int] = None) -> List[SongPlayStat]:
        """Retorna o ranking das músicas mais tocadas no ano ou no mês/ano informado."""
        prefix = f"{year:04d}-{month:02d}-%" if month is not None else f"{year:04d}-%"
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT m.id AS musica_id,
                       m.titulo,
                       m.autor,
                       COUNT(ri.id) AS vezes_tocada,
                       MAX(r.data) AS ultima_data
                FROM repertorio_itens ri
                JOIN repertorios r ON r.id = ri.repertorio_id
                JOIN musicas m ON m.id = ri.musica_id
                WHERE COALESCE(ri.tocada, 0) = 1
                  AND r.data LIKE ?
                GROUP BY m.id, m.titulo, m.autor
                ORDER BY vezes_tocada DESC, ultima_data DESC, m.titulo COLLATE NOCASE ASC;
                """,
                (prefix,),
            )
            return [
                SongPlayStat(
                    musica_id=r["musica_id"],
                    titulo=r["titulo"],
                    autor=r["autor"],
                    vezes_tocada=r["vezes_tocada"],
                    ultima_data=r["ultima_data"],
                )
                for r in cursor.fetchall()
            ]

    def list_played_years(self) -> List[int]:
        """Retorna os anos distintos que possuem músicas marcadas como tocadas (ordem decrescente)."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT DISTINCT SUBSTR(r.data, 1, 4) AS ano
                FROM repertorio_itens ri
                JOIN repertorios r ON r.id = ri.repertorio_id
                WHERE COALESCE(ri.tocada, 0) = 1
                  AND LENGTH(r.data) >= 4
                ORDER BY ano DESC;
                """
            )
            years: List[int] = []
            for row in cursor.fetchall():
                try:
                    years.append(int(row["ano"]))
                except (TypeError, ValueError):
                    pass
            return years

    def add_song(self, repertorio_id: int, musica_id: int) -> int:
        """Adiciona uma música ao final do repertório."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT COALESCE(MAX(ordem), 0) + 1 FROM repertorio_itens WHERE repertorio_id = ?;",
                (repertorio_id,),
            )
            next_ordem = cursor.fetchone()[0]

            cursor.execute(
                "INSERT INTO repertorio_itens (repertorio_id, musica_id, ordem) VALUES (?, ?, ?);",
                (repertorio_id, musica_id, next_ordem),
            )
            return cursor.lastrowid  # type: ignore

    def remove_item(self, item_id: int) -> None:
        """Remove uma música do repertório e reordena os itens restantes."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT repertorio_id FROM repertorio_itens WHERE id = ?;", (item_id,))
            row = cursor.fetchone()
            if not row:
                return
            rep_id = row["repertorio_id"]

            conn.execute("DELETE FROM repertorio_itens WHERE id = ?;", (item_id,))

            # Reordena
            cursor.execute(
                "SELECT id FROM repertorio_itens WHERE repertorio_id = ? ORDER BY ordem ASC;",
                (rep_id,),
            )
            remaining_ids = [r["id"] for r in cursor.fetchall()]
            for new_ordem, iid in enumerate(remaining_ids, start=1):
                conn.execute(
                    "UPDATE repertorio_itens SET ordem = ? WHERE id = ?;",
                    (new_ordem, iid),
                )

    def reorder_items(self, repertorio_id: int, item_ids_in_order: List[int]) -> None:
        """Ajusta a sequência das músicas do repertório."""
        with get_connection() as conn:
            for new_ordem, item_id in enumerate(item_ids_in_order, start=1):
                conn.execute(
                    "UPDATE repertorio_itens SET ordem = ? WHERE id = ? AND repertorio_id = ?;",
                    (new_ordem, item_id, repertorio_id),
                )

    def clear_repertoire(self, repertorio_id: int) -> None:
        """Remove todos os itens de um repertório."""
        with get_connection() as conn:
            conn.execute("DELETE FROM repertorio_itens WHERE repertorio_id = ?;", (repertorio_id,))

    def copy_repertoire(self, source_date: str, target_date: str) -> Repertoire:
        """Copia as músicas de um repertório anterior para o repertório da data alvo."""
        source_rep = self.get_by_date(source_date)
        if not source_rep:
            raise ValueError(f"Não há repertório cadastrado para a data {source_date}.")

        target_rep = self.get_or_create_for_date(target_date)
        if target_rep.id is None:
            raise ValueError("ID do repertório de destino inválido.")

        # Limpa o destino antes de copiar
        self.clear_repertoire(target_rep.id)

        # Insere os itens na mesma ordem
        with get_connection() as conn:
            for item in (source_rep.itens or []):
                conn.execute(
                    "INSERT INTO repertorio_itens (repertorio_id, musica_id, ordem) VALUES (?, ?, ?);",
                    (target_rep.id, item.musica_id, item.ordem),
                )

        return self.get_by_date(target_date) or target_rep
