"""Repositório de dados para a Bíblia com suporte a versões embutidas, apelidos e busca FTS5."""
from __future__ import annotations

import unicodedata
from typing import List, Optional, Tuple
from app.db.connection import get_connection
from app.models.bible import BibleVersion, BibleBook, BibleVerse


def normalize_search_text(text: str) -> str:
    """Remove acentos, espaços extras e converte para minúsculas para busca flexível."""
    if not text:
        return ""
    text = text.strip().lower()
    # Remove acentos
    nfkd = unicodedata.normalize("NFKD", text)
    without_accents = "".join(c for c in nfkd if not unicodedata.combining(c))
    # Remove pontuações comuns
    for char in [".", ",", "-", ":", ";", "_"]:
        without_accents = without_accents.replace(char, "")
    return "".join(without_accents.split())


class BibleRepository:
    """Acesso a versões, livros, versículos bíblicos e índices de busca."""

    def add_version(
        self,
        nome: str,
        sigla: str,
        idioma: str = "pt-BR",
        embutida: int = 0,
        licenca: Optional[str] = None,
    ) -> int:
        """Cadastra uma versão bíblica."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO biblia_versoes (nome, sigla, idioma, embutida, licenca)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(sigla) DO UPDATE SET
                    nome = excluded.nome,
                    idioma = excluded.idioma,
                    embutida = excluded.embutida,
                    licenca = excluded.licenca;
                """,
                (nome, sigla.upper(), idioma, embutida, licenca),
            )
            if cursor.lastrowid:
                return cursor.lastrowid
            # Se deu update em conflito:
            cursor.execute("SELECT id FROM biblia_versoes WHERE UPPER(sigla) = ?;", (sigla.upper(),))
            return cursor.fetchone()[0]

    def list_versions(self) -> List[BibleVersion]:
        """Lista todas as versões bíblicas cadastradas."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM biblia_versoes ORDER BY id ASC;")
            rows = cursor.fetchall()
            return [
                BibleVersion(
                    id=r["id"],
                    nome=r["nome"],
                    sigla=r["sigla"],
                    idioma=r["idioma"],
                    embutida=r["embutida"] if "embutida" in r.keys() else 0,
                    licenca=r["licenca"] if "licenca" in r.keys() else None,
                )
                for r in rows
            ]

    def get_version_by_sigla(self, sigla: str) -> Optional[BibleVersion]:
        """Busca versão por sigla (ex: ARA, NVI)."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM biblia_versoes WHERE UPPER(sigla) = ?;", (sigla.upper(),))
            row = cursor.fetchone()
            if not row:
                return None
            return BibleVersion(
                id=row["id"],
                nome=row["nome"],
                sigla=row["sigla"],
                idioma=row["idioma"],
                embutida=row["embutida"] if "embutida" in row.keys() else 0,
                licenca=row["licenca"] if "licenca" in row.keys() else None,
            )

    def add_books(self, books: List[BibleBook]) -> None:
        """Insere livros em lote."""
        if not books:
            return
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany(
                "INSERT INTO biblia_livros (versao_id, numero, nome, abreviacao, testamento) VALUES (?, ?, ?, ?, ?);",
                [(b.versao_id, b.numero, b.nome, b.abreviacao, b.testamento) for b in books],
            )

    def list_books(self, versao_id: int) -> List[BibleBook]:
        """Lista todos os livros de uma versão ordenados pelo número canônico."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM biblia_livros WHERE versao_id = ? ORDER BY numero ASC;",
                (versao_id,),
            )
            return [
                BibleBook(
                    id=r["id"],
                    versao_id=r["versao_id"],
                    numero=r["numero"],
                    nome=r["nome"],
                    abreviacao=r["abreviacao"],
                    testamento=r["testamento"],
                )
                for r in cursor.fetchall()
            ]

    def find_book(self, versao_id: int, query: str) -> Optional[BibleBook]:
        """Encontra livro por nome exato, abreviação ou apelido sem acento."""
        raw_q = query.strip()
        if not raw_q:
            return None

        with get_connection() as conn:
            cursor = conn.cursor()
            # 1. Correspondência direta e exata por abreviação ou nome
            cursor.execute(
                """
                SELECT * FROM biblia_livros 
                WHERE versao_id = ? AND (abreviacao = ? OR nome = ?)
                LIMIT 1;
                """,
                (versao_id, raw_q, raw_q),
            )
            row = cursor.fetchone()
            if row:
                return BibleBook(
                    id=row["id"],
                    versao_id=row["versao_id"],
                    numero=row["numero"],
                    nome=row["nome"],
                    abreviacao=row["abreviacao"],
                    testamento=row["testamento"],
                )

            # 2. Busca por apelido na tabela de apelidos
            clean_q = normalize_search_text(query)
            cursor.execute(
                """
                SELECT l.* 
                FROM biblia_livros_apelidos a
                JOIN biblia_livros l ON l.numero = a.livro_numero AND l.versao_id = ?
                WHERE a.apelido = ?
                LIMIT 1;
                """,
                (versao_id, clean_q),
            )
            row = cursor.fetchone()
            if row:
                return BibleBook(
                    id=row["id"],
                    versao_id=row["versao_id"],
                    numero=row["numero"],
                    nome=row["nome"],
                    abreviacao=row["abreviacao"],
                    testamento=row["testamento"],
                )

            # 3. Fallback: busca por nome ou abreviação diretamente
            cursor.execute(
                """
                SELECT * FROM biblia_livros 
                WHERE versao_id = ? AND (
                    LOWER(abreviacao) = LOWER(?) OR 
                    LOWER(nome) = LOWER(?) OR 
                    LOWER(nome) LIKE LOWER(?)
                )
                ORDER BY CASE 
                    WHEN LOWER(abreviacao) = LOWER(?) THEN 1 
                    WHEN LOWER(nome) = LOWER(?) THEN 2 
                    ELSE 3 END
                LIMIT 1;
                """,
                (versao_id, raw_q, raw_q, f"{raw_q}%", raw_q, raw_q),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return BibleBook(
                id=row["id"],
                versao_id=row["versao_id"],
                numero=row["numero"],
                nome=row["nome"],
                abreviacao=row["abreviacao"],
                testamento=row["testamento"],
            )

    def add_aliases(self, aliases: List[Tuple[int, str]]) -> None:
        """Cadastra apelidos de livros em lote (ex: [(1, 'genesis'), (1, 'gn'), ...])."""
        if not aliases:
            return
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany(
                "INSERT OR IGNORE INTO biblia_livros_apelidos (livro_numero, apelido) VALUES (?, ?);",
                aliases,
            )

    def get_chapters(self, livro_id: int) -> List[int]:
        """Retorna a lista de capítulos disponíveis para um livro."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT DISTINCT capitulo FROM biblia_versiculos WHERE livro_id = ? ORDER BY capitulo ASC;",
                (livro_id,),
            )
            return [r[0] for r in cursor.fetchall()]

    def get_book_chapters_count(self, livro_id: int) -> int:
        """Retorna o total de capítulos disponíveis para um livro."""
        chaps = self.get_chapters(livro_id)
        return len(chaps) if chaps else 0

    def get_book_by_id(self, livro_id: int) -> Optional[BibleBook]:
        """Recupera um livro bíblico pelo ID."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM biblia_livros WHERE id = ?;", (livro_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return BibleBook(
                id=row["id"],
                versao_id=row["versao_id"],
                numero=row["numero"],
                nome=row["nome"],
                abreviacao=row["abreviacao"],
                testamento=row["testamento"],
            )

    def get_book_by_number(self, versao_id: int, numero: int) -> Optional[BibleBook]:
        """Recupera um livro bíblico pelo número canônico (1..66) em uma versão específica."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM biblia_livros WHERE versao_id = ? AND numero = ? LIMIT 1;",
                (versao_id, numero),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return BibleBook(
                id=row["id"],
                versao_id=row["versao_id"],
                numero=row["numero"],
                nome=row["nome"],
                abreviacao=row["abreviacao"],
                testamento=row["testamento"],
            )

    def add_verses(self, verses: List[BibleVerse]) -> None:
        """Insere versículos em lote."""
        if not verses:
            return
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany(
                "INSERT INTO biblia_versiculos (livro_id, capitulo, versiculo, texto) VALUES (?, ?, ?, ?);",
                [(v.livro_id, v.capitulo, v.versiculo, v.texto) for v in verses],
            )

    def get_verses(self, livro_id: int, capitulo: int) -> List[BibleVerse]:
        """Busca todos os versículos de um capítulo."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT v.*, l.nome AS livro_nome, ver.sigla AS versao_sigla
                FROM biblia_versiculos v
                JOIN biblia_livros l ON l.id = v.livro_id
                JOIN biblia_versoes ver ON ver.id = l.versao_id
                WHERE v.livro_id = ? AND v.capitulo = ?
                ORDER BY v.versiculo ASC;
                """,
                (livro_id, capitulo),
            )
            return [
                BibleVerse(
                    id=r["id"],
                    livro_id=r["livro_id"],
                    capitulo=r["capitulo"],
                    versiculo=r["versiculo"],
                    texto=r["texto"],
                    livro_nome=r["livro_nome"],
                    versao_sigla=r["versao_sigla"],
                )
                for r in cursor.fetchall()
            ]

    def get_single_verse(self, livro_id: int, capitulo: int, versiculo: int) -> Optional[BibleVerse]:
        """Busca um versículo específico."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT v.*, l.nome AS livro_nome, ver.sigla AS versao_sigla
                FROM biblia_versiculos v
                JOIN biblia_livros l ON l.id = v.livro_id
                JOIN biblia_versoes ver ON ver.id = l.versao_id
                WHERE v.livro_id = ? AND v.capitulo = ? AND v.versiculo = ?
                LIMIT 1;
                """,
                (livro_id, capitulo, versiculo),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return BibleVerse(
                id=row["id"],
                livro_id=row["livro_id"],
                capitulo=row["capitulo"],
                versiculo=row["versiculo"],
                texto=row["texto"],
                livro_nome=row["livro_nome"],
                versao_sigla=row["versao_sigla"],
            )

    def search_verses_fts(self, versao_id: int, query_text: str, limit: int = 50) -> List[BibleVerse]:
        """Realiza busca textual full-text via FTS5 em uma versão bíblica."""
        # Sanitiza a query para syntax FTS5
        clean_words = [w for w in query_text.replace('"', "").replace("'", "").split() if w]
        if not clean_words:
            return []
        match_query = " ".join(f'"{w}"' for w in clean_words)

        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT v.*, l.nome AS livro_nome, ver.sigla AS versao_sigla
                FROM biblia_versiculos_fts fts
                JOIN biblia_versiculos v ON v.id = fts.rowid
                JOIN biblia_livros l ON l.id = v.livro_id
                JOIN biblia_versoes ver ON ver.id = l.versao_id
                WHERE ver.id = ? AND biblia_versiculos_fts MATCH ?
                ORDER BY l.numero ASC, v.capitulo ASC, v.versiculo ASC
                LIMIT ?;
                """,
                (versao_id, match_query, limit),
            )
            return [
                BibleVerse(
                    id=r["id"],
                    livro_id=r["livro_id"],
                    capitulo=r["capitulo"],
                    versiculo=r["versiculo"],
                    texto=r["texto"],
                    livro_nome=r["livro_nome"],
                    versao_sigla=r["versao_sigla"],
                )
                for r in cursor.fetchall()
            ]
