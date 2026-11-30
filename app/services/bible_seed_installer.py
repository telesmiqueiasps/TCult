"""Módulo responsável por instalar e sincronizar as Bíblias embutidas a partir de resources/bibles_seed.db."""
from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Callable, Dict, Optional

from app.core.paths import get_bible_seed_path
from app.db.connection import get_connection

logger = logging.getLogger("tcult.bible_seed_installer")

EXPECTED_VERSE_COUNTS = {
    "ARA": 31104,
    "ACF": 31102,
    "NAA": 31105,
    "NVI": 31105,
}


def install_embedded_bibles(
    seed_path: Optional[Path] = None,
    target_conn: Optional[sqlite3.Connection] = None,
    progress_callback: Optional[Callable[[str, int, int], None]] = None,
) -> Dict[str, Dict[str, int]]:
    """Garante que as 4 versões da Bíblia (ARA, ACF, NAA, NVI) estejam instaladas no banco de forma idempotente.
    
    Usa ATTACH DATABASE do SQLite para cópia ultrarrápida direta entre bancos em menos de 1 segundo.
    
    Returns:
        Dicionário com o resumo de contagens de cada versão: {'ARA': {'livros': 66, 'versiculos': 31104}, ...}
    """
    path = seed_path or get_bible_seed_path()
    if not path.exists():
        logger.warning("Arquivo de semente bíblica não encontrado em: %s", path)
        return {}

    close_target = False
    conn = target_conn
    if conn is None:
        conn = get_connection()
        close_target = True

    try:
        cur = conn.cursor()

        # 1. Verifica quais versões já estão completamente instaladas (devem ter 66 livros)
        cur.execute("""
            SELECT v.sigla, count(l.id) as total_livros
            FROM biblia_versoes v
            LEFT JOIN biblia_livros l ON l.versao_id = v.id
            WHERE v.embutida = 1
            GROUP BY v.sigla;
        """)
        installed = {row["sigla"]: row["total_livros"] for row in cur.fetchall()}

        missing_versions = [
            sigla for sigla in EXPECTED_VERSE_COUNTS.keys()
            if installed.get(sigla, 0) < 66
        ]

        # 2. Se todas as 4 versões já estiverem com os 66 livros, nada precisa ser importado
        if not missing_versions:
            logger.info("Todas as versões bíblicas embutidas já estão instaladas.")
            return _verify_installed_counts(conn)

        logger.info("Importando versões bíblicas ausentes da semente: %s", missing_versions)
        if progress_callback:
            progress_callback("Instalando versões bíblicas embutidas...", 0, len(missing_versions))

        # 3. Anexa o banco seed como 'seed'
        cur.execute("PRAGMA foreign_keys = ON;")
        cur.execute("ATTACH DATABASE ? AS seed;", (str(path.resolve()),))

        with conn:
            # Garante cópia de todos os apelidos canônicos
            cur.execute("""
                INSERT OR IGNORE INTO biblia_livros_apelidos (livro_numero, apelido)
                SELECT livro_numero, apelido FROM seed.biblia_livros_apelidos;
            """)

            for idx, sigla in enumerate(missing_versions, start=1):
                if progress_callback:
                    progress_callback(f"Importando versão {sigla}...", idx, len(missing_versions))

                # Se a versão existia incompleta, remove para garantir integridade
                cur.execute("DELETE FROM biblia_versoes WHERE UPPER(sigla) = ?;", (sigla.upper(),))

                # Copia metadados da versão
                cur.execute("""
                    INSERT INTO biblia_versoes (nome, sigla, idioma, embutida, licenca)
                    SELECT nome, sigla, idioma, embutida, licenca
                    FROM seed.biblia_versoes
                    WHERE UPPER(sigla) = ?;
                """, (sigla.upper(),))
                new_versao_id = cur.lastrowid

                # Obtém ID original no seed
                cur.execute("SELECT id FROM seed.biblia_versoes WHERE UPPER(sigla) = ?;", (sigla.upper(),))
                seed_versao_id = cur.fetchone()[0]

                # Copia os 66 livros
                cur.execute("""
                    SELECT id, numero, nome, abreviacao, testamento
                    FROM seed.biblia_livros
                    WHERE versao_id = ?
                    ORDER BY numero ASC;
                """, (seed_versao_id,))
                seed_books = cur.fetchall()

                for b in seed_books:
                    seed_book_id = b["id"]
                    numero = b["numero"]
                    nome = b["nome"]
                    abbrev = b["abreviacao"]
                    testamento = b["testamento"]

                    cur.execute("""
                        INSERT INTO biblia_livros (versao_id, numero, nome, abreviacao, testamento)
                        VALUES (?, ?, ?, ?, ?);
                    """, (new_versao_id, numero, nome, abbrev, testamento))
                    new_book_id = cur.lastrowid

                    # Copia todos os versículos desse livro diretamente do seed
                    cur.execute("""
                        INSERT INTO biblia_versiculos (livro_id, capitulo, versiculo, texto)
                        SELECT ?, capitulo, versiculo, texto
                        FROM seed.biblia_versiculos
                        WHERE livro_id = ?;
                    """, (new_book_id, seed_book_id))

            # Sincroniza tabela FTS5 com os novos versículos
            cur.execute("""
                INSERT OR IGNORE INTO biblia_versiculos_fts (rowid, texto)
                SELECT id, texto FROM biblia_versiculos;
            """)

        cur.execute("DETACH DATABASE seed;")
        logger.info("Importação de Bíblias da semente concluída com sucesso.")

        return _verify_installed_counts(conn)

    finally:
        if close_target:
            conn.close()


def _verify_installed_counts(conn: sqlite3.Connection) -> Dict[str, Dict[str, int]]:
    """Verifica a integridade de todas as 4 versões instaladas e falha se houver discrepância."""
    cur = conn.cursor()
    summary: Dict[str, Dict[str, int]] = {}

    for sigla, expected_verses in EXPECTED_VERSE_COUNTS.items():
        cur.execute("SELECT id, nome FROM biblia_versoes WHERE UPPER(sigla) = ?;", (sigla.upper(),))
        row = cur.fetchone()
        if not row:
            raise ValueError(f"Versão bíblica {sigla} não encontrada no banco após importação.")

        versao_id = row["id"]

        # 1. Contagem de Livros
        cur.execute("SELECT count(*) FROM biblia_livros WHERE versao_id = ?;", (versao_id,))
        livros_cnt = cur.fetchone()[0]
        if livros_cnt != 66:
            raise ValueError(
                f"Contagem incorreta de livros para a versão {sigla}: encontrado {livros_cnt}, esperado 66."
            )

        # 2. Contagem de Versículos
        cur.execute("""
            SELECT count(*) 
            FROM biblia_versiculos v
            JOIN biblia_livros l ON l.id = v.livro_id
            WHERE l.versao_id = ?;
        """, (versao_id,))
        verses_cnt = cur.fetchone()[0]
        if verses_cnt != expected_verses:
            raise ValueError(
                f"Contagem incorreta de versículos para {sigla}: encontrado {verses_cnt}, esperado {expected_verses}."
            )

        summary[sigla] = {
            "livros": livros_cnt,
            "versiculos": verses_cnt,
        }

    return summary
