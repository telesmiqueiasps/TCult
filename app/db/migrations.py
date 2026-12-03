"""Sistema de migrações versionadas do banco de dados SQLite."""
from __future__ import annotations

import datetime
import logging
import sqlite3
from typing import Callable, List, Tuple
from app.db.connection import get_connection

logger = logging.getLogger("tcult.migrations")

# Lista de migrações: (versão, descrição, função de migração)
MigrationStep = Tuple[int, str, Callable[[sqlite3.Connection], None]]


def _migration_v1(conn: sqlite3.Connection) -> None:
    """Cria o esquema inicial completo do TeleLy."""
    cursor = conn.cursor()

    # 1. Apresentações e Slides
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS apresentacoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        arquivo_origem TEXT,
        criado_em TEXT NOT NULL,
        total_slides INTEGER DEFAULT 0
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS slides (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        apresentacao_id INTEGER NOT NULL REFERENCES apresentacoes(id) ON DELETE CASCADE,
        ordem INTEGER NOT NULL,
        imagem_path TEXT NOT NULL,
        titulo_opcional TEXT
    );
    """)
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_slides_apresentacao_ordem
    ON slides (apresentacao_id, ordem);
    """)

    # 2. Bíblia (Versões, Livros, Versículos)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS biblia_versoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        sigla TEXT NOT NULL UNIQUE,
        idioma TEXT DEFAULT 'pt-BR'
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS biblia_livros (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        versao_id INTEGER NOT NULL REFERENCES biblia_versoes(id) ON DELETE CASCADE,
        numero INTEGER NOT NULL,
        nome TEXT NOT NULL,
        abreviacao TEXT NOT NULL,
        testamento TEXT NOT NULL
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS biblia_versiculos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        livro_id INTEGER NOT NULL REFERENCES biblia_livros(id) ON DELETE CASCADE,
        capitulo INTEGER NOT NULL,
        versiculo INTEGER NOT NULL,
        texto TEXT NOT NULL
    );
    """)
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_biblia_versiculos
    ON biblia_versiculos (livro_id, capitulo, versiculo);
    """)

    # 3. Músicas e Estrofes
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS musicas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        titulo TEXT NOT NULL,
        autor TEXT,
        tom_opcional TEXT,
        criado_em TEXT NOT NULL
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS musica_estrofes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        musica_id INTEGER NOT NULL REFERENCES musicas(id) ON DELETE CASCADE,
        ordem INTEGER NOT NULL,
        tipo TEXT DEFAULT 'estrofe',
        texto TEXT NOT NULL
    );
    """)
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_musica_estrofes_ordem
    ON musica_estrofes (musica_id, ordem);
    """)

    # 4. Configurações Chave-Valor
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS configuracoes (
        chave TEXT PRIMARY KEY,
        valor TEXT NOT NULL
    );
    """)


def _migration_v2(conn: sqlite3.Connection) -> None:
    """Cria tabelas para repertório do dia e histórico de leituras bíblicas."""
    cursor = conn.cursor()

    # 1. Repertórios de Músicas do Dia
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS repertorios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        data TEXT NOT NULL,
        nome TEXT
    );
    """)
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_repertorios_data
    ON repertorios (data);
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS repertorio_itens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        repertorio_id INTEGER NOT NULL REFERENCES repertorios(id) ON DELETE CASCADE,
        musica_id INTEGER NOT NULL REFERENCES musicas(id) ON DELETE CASCADE,
        ordem INTEGER NOT NULL
    );
    """)
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_repertorio_itens_ordem
    ON repertorio_itens (repertorio_id, ordem);
    """)

    # 2. Histórico de Leituras Bíblicas por Dia
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS biblia_historico (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        data TEXT NOT NULL,
        versao_id INTEGER NOT NULL REFERENCES biblia_versoes(id) ON DELETE CASCADE,
        livro_id INTEGER NOT NULL REFERENCES biblia_livros(id) ON DELETE CASCADE,
        capitulo INTEGER NOT NULL,
        versiculo_inicio INTEGER NOT NULL,
        versiculo_fim INTEGER NOT NULL,
        projetado_em TEXT NOT NULL
    );
    """)
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_biblia_historico_data
    ON biblia_historico (data, projetado_em DESC);
    """)
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_biblia_historico_ref
    ON biblia_historico (data, livro_id, capitulo);
    """)


def _migration_v3(conn: sqlite3.Connection) -> None:
    """Adiciona embutida e licenca em biblia_versoes, tabela de apelidos e FTS5 para busca."""
    cursor = conn.cursor()

    # 1. Novas colunas em biblia_versoes
    cursor.execute("PRAGMA table_info(biblia_versoes);")
    colunas = [r[1] for r in cursor.fetchall()]
    if "embutida" not in colunas:
        cursor.execute("ALTER TABLE biblia_versoes ADD COLUMN embutida INTEGER DEFAULT 0;")
    if "licenca" not in colunas:
        cursor.execute("ALTER TABLE biblia_versoes ADD COLUMN licenca TEXT;")

    # 2. Apelidos de busca para livros bíblicos
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS biblia_livros_apelidos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        livro_numero INTEGER NOT NULL,
        apelido TEXT NOT NULL UNIQUE
    );
    """)
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_biblia_livros_apelidos_apelido
    ON biblia_livros_apelidos (apelido);
    """)

    # 3. FTS5 para busca textual rápida
    cursor.execute("""
    CREATE VIRTUAL TABLE IF NOT EXISTS biblia_versiculos_fts USING fts5(
        texto,
        content='biblia_versiculos',
        content_rowid='id'
    );
    """)

    # Triggers para sincronizar FTS5
    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_biblia_versiculos_ai AFTER INSERT ON biblia_versiculos BEGIN
        INSERT INTO biblia_versiculos_fts(rowid, texto) VALUES (new.id, new.texto);
    END;
    """)
    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_biblia_versiculos_ad AFTER DELETE ON biblia_versiculos BEGIN
        INSERT INTO biblia_versiculos_fts(biblia_versiculos_fts, rowid, texto) VALUES('delete', old.id, old.texto);
    END;
    """)
    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_biblia_versiculos_au AFTER UPDATE ON biblia_versiculos BEGIN
        INSERT INTO biblia_versiculos_fts(biblia_versiculos_fts, rowid, texto) VALUES('delete', old.id, old.texto);
        INSERT INTO biblia_versiculos_fts(rowid, texto) VALUES (new.id, new.texto);
    END;
    """)

    # Sincroniza versículos já existentes se houver
    cursor.execute("""
    INSERT OR IGNORE INTO biblia_versiculos_fts(rowid, texto)
    SELECT id, texto FROM biblia_versiculos;
    """)


def _migration_v4(conn: sqlite3.Connection) -> None:
    """Cria tabela de fundos (templates de imagem) para Bíblia e Músicas."""
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS fundos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        imagem_path TEXT NOT NULL,
        criado_em TEXT NOT NULL
    );
    """)
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_fundos_criado_em
    ON fundos (criado_em DESC);
    """)


def _migration_v5(conn: sqlite3.Connection) -> None:
    """Cria tabelas de biblioteca de mídia: imagens e videos."""
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS imagens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        caminho TEXT NOT NULL,
        largura INTEGER DEFAULT 0,
        altura INTEGER DEFAULT 0,
        criado_em TEXT NOT NULL
    );
    """)
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_imagens_criado_em
    ON imagens (criado_em DESC);
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS videos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        caminho TEXT NOT NULL,
        duracao_ms INTEGER DEFAULT 0,
        thumb_path TEXT,
        criado_em TEXT NOT NULL
    );
    """)
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_videos_criado_em
    ON videos (criado_em DESC);
    """)


def _migration_v6(conn: sqlite3.Connection) -> None:
    """Adiciona coluna 'apresentado' na tabela slides para marcar slides já exibidos."""
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(slides);")
    colunas = [r[1] for r in cursor.fetchall()]
    if "apresentado" not in colunas:
        cursor.execute("ALTER TABLE slides ADD COLUMN apresentado INTEGER NOT NULL DEFAULT 0;")


def _migration_v7(conn: sqlite3.Connection) -> None:
    """Adiciona coluna 'tocada' na tabela repertorio_itens para rastrear músicas tocadas e estatísticas."""
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(repertorio_itens);")
    colunas = [r[1] for r in cursor.fetchall()]
    if "tocada" not in colunas:
        cursor.execute("ALTER TABLE repertorio_itens ADD COLUMN tocada INTEGER NOT NULL DEFAULT 0;")


MIGRATIONS: List[MigrationStep] = [
    (1, "Esquema inicial com apresentacoes, biblia, musicas e configuracoes", _migration_v1),
    (2, "Tabelas de repertorio de musicas e historico de biblia", _migration_v2),
    (3, "Versoes embutidas, apelidos de busca e FTS5", _migration_v3),
    (4, "Tabela de fundos e templates de imagem", _migration_v4),
    (5, "Tabelas de biblioteca de midia: imagens e videos", _migration_v5),
    (6, "Marca de slide apresentado/exibido na grade de miniaturas", _migration_v6),
    (7, "Marca de musica tocada no repertorio do dia para estatisticas", _migration_v7),
]


def run_migrations(conn: sqlite3.Connection | None = None) -> int:
    """Executa todas as migrações pendentes e retorna a versão atual do schema."""
    close_at_end = False
    if conn is None:
        conn = get_connection()
        close_at_end = True

    try:
        # Garante tabela de versionamento
        conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_version (
            version INTEGER PRIMARY KEY,
            description TEXT NOT NULL,
            applied_at TEXT NOT NULL
        );
        """)

        cursor = conn.cursor()
        cursor.execute("SELECT MAX(version) FROM schema_version;")
        row = cursor.fetchone()
        current_version = row[0] if (row and row[0] is not None) else 0

        for version, desc, migration_fn in MIGRATIONS:
            if version > current_version:
                logger.info("Aplicando migração v%d: %s", version, desc)
                with conn:
                    migration_fn(conn)
                    now_str = datetime.datetime.now().isoformat()
                    conn.execute(
                        "INSERT INTO schema_version (version, description, applied_at) VALUES (?, ?, ?);",
                        (version, desc, now_str),
                    )
                current_version = version

        return current_version
    finally:
        if close_at_end:
            conn.close()
