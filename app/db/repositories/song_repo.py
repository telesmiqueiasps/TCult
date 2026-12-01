"""Repositório de dados para Músicas e Letras."""
from __future__ import annotations

import datetime
from typing import List, Optional
from app.db.connection import get_connection
from app.models.song import Song, SongStanza


class SongRepository:
    """Acesso e persistência de músicas e estrofes."""

    def create(self, titulo: str, autor: Optional[str] = None, tom: Optional[str] = None) -> int:
        """Cadastra uma música e retorna seu ID."""
        criado_em = datetime.datetime.now().isoformat()
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO musicas (titulo, autor, tom_opcional, criado_em) VALUES (?, ?, ?, ?);",
                (titulo, autor, tom, criado_em),
            )
            return cursor.lastrowid  # type: ignore

    def update(
        self,
        song_id: int,
        titulo: str,
        autor: Optional[str] = None,
        tom: Optional[str] = None,
    ) -> None:
        """Atualiza os dados cadastrais da música."""
        with get_connection() as conn:
            conn.execute(
                "UPDATE musicas SET titulo = ?, autor = ?, tom_opcional = ? WHERE id = ?;",
                (titulo, autor, tom, song_id),
            )

    def replace_stanzas(self, song_id: int, stanzas: List[SongStanza]) -> None:
        """Substitui todas as estrofes de uma música pelas novas informadas."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM musica_estrofes WHERE musica_id = ?;", (song_id,))
            if stanzas:
                cursor.executemany(
                    "INSERT INTO musica_estrofes (musica_id, ordem, tipo, texto) VALUES (?, ?, ?, ?);",
                    [(song_id, s.ordem, s.tipo, s.texto) for s in stanzas],
                )

    def count_repertoire_appearances(self, song_id: int) -> int:
        """Retorna em quantos repertórios distintos a música está incluída."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT COUNT(DISTINCT repertorio_id) FROM repertorio_itens WHERE musica_id = ?;",
                (song_id,),
            )
            row = cursor.fetchone()
            return row[0] if row else 0

    def get_by_id(self, song_id: int) -> Optional[Song]:
        """Recupera uma música com todas as suas estrofes."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM musicas WHERE id = ?;", (song_id,))
            row = cursor.fetchone()
            if not row:
                return None
            song = Song(
                id=row["id"],
                titulo=row["titulo"],
                autor=row["autor"],
                tom_opcional=row["tom_opcional"],
                criado_em=row["criado_em"],
            )
            song.estrofes = self.get_stanzas(song_id)
            return song

    def list_all(self, search: str = "") -> List[Song]:
        """Lista todas as músicas com suporte a busca por título ou autor."""
        with get_connection() as conn:
            cursor = conn.cursor()
            if search.strip():
                term = f"%{search.strip()}%"
                cursor.execute(
                    "SELECT * FROM musicas WHERE titulo LIKE ? OR autor LIKE ? ORDER BY titulo ASC;",
                    (term, term),
                )
            else:
                cursor.execute("SELECT * FROM musicas ORDER BY titulo ASC;")

            return [
                Song(
                    id=r["id"],
                    titulo=r["titulo"],
                    autor=r["autor"],
                    tom_opcional=r["tom_opcional"],
                    criado_em=r["criado_em"],
                )
                for r in cursor.fetchall()
            ]

    def add_stanzas(self, stanzas: List[SongStanza]) -> None:
        """Insere estrofes de uma música em lote."""
        if not stanzas:
            return
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany(
                "INSERT INTO musica_estrofes (musica_id, ordem, tipo, texto) VALUES (?, ?, ?, ?);",
                [(s.musica_id, s.ordem, s.tipo, s.texto) for s in stanzas],
            )

    def get_stanzas(self, song_id: int) -> List[SongStanza]:
        """Busca todas as estrofes de uma música ordenadas."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM musica_estrofes WHERE musica_id = ? ORDER BY ordem ASC;",
                (song_id,),
            )
            return [
                SongStanza(
                    id=r["id"],
                    musica_id=r["musica_id"],
                    ordem=r["ordem"],
                    tipo=r["tipo"],
                    texto=r["texto"],
                )
                for r in cursor.fetchall()
            ]

    def find_by_title_and_author(self, titulo: str, autor: Optional[str] = None) -> Optional[Song]:
        """Localiza uma música existente pelo mesmo título e autor (case-insensitive)."""
        norm_title = titulo.strip().casefold()
        norm_author = (autor or "").strip().casefold()
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM musicas;")
            for row in cursor.fetchall():
                r_title = (row["titulo"] or "").strip().casefold()
                r_author = (row["autor"] or "").strip().casefold()
                if r_title == norm_title and r_author == norm_author:
                    song = Song(
                        id=row["id"],
                        titulo=row["titulo"],
                        autor=row["autor"],
                        tom_opcional=row["tom_opcional"],
                        criado_em=row["criado_em"],
                    )
                    song.estrofes = self.get_stanzas(row["id"])
                    return song
        return None

    def delete(self, song_id: int) -> None:
        """Remove a música e garante exclusão em cascata em repertórios e estrofes."""
        with get_connection() as conn:
            conn.execute("DELETE FROM repertorio_itens WHERE musica_id = ?;", (song_id,))
            conn.execute("DELETE FROM musica_estrofes WHERE musica_id = ?;", (song_id,))
            conn.execute("DELETE FROM musicas WHERE id = ?;", (song_id,))
