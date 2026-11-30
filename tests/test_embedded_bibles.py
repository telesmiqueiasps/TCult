"""Testes para Bíblias embutidas: importação idempotente, contagens, busca por apelido sem acento e João 3:16."""
import pytest

from app.core.paths import get_bible_seed_path
from app.db.connection import set_custom_db_path, get_connection
from app.db.migrations import run_migrations
from app.db.repositories.bible_repo import BibleRepository
from app.services.bible_seed_installer import install_embedded_bibles, EXPECTED_VERSE_COUNTS


@pytest.fixture
def fresh_db(tmp_path):
    """Configura um banco limpo temporário para testes de importação e integridade."""
    db_file = tmp_path / "test_embedded_bibles.db"
    set_custom_db_path(db_file)
    run_migrations()
    yield db_file


def test_seed_file_exists():
    """Garante que o arquivo de semente compilado existe em resources/bibles_seed.db."""
    seed_path = get_bible_seed_path()
    assert seed_path.exists(), f"Arquivo seed {seed_path} não encontrado."
    assert seed_path.stat().st_size > 10 * 1024 * 1024  # Maior que 10MB


def test_embedded_bibles_import_idempotent(fresh_db):
    """Garante que a importação funciona e executá-la duas vezes é estritamente idempotente."""
    # 1. Primeira importação
    counts_first = install_embedded_bibles()
    assert len(counts_first) == 4
    for sigla in ["ARA", "ACF", "NAA", "NVI"]:
        assert sigla in counts_first
        assert counts_first[sigla]["livros"] == 66
        assert counts_first[sigla]["versiculos"] == EXPECTED_VERSE_COUNTS[sigla]

    repo = BibleRepository()
    versions_first = repo.list_versions()
    assert len(versions_first) == 4

    # 2. Segunda importação (Idempotência)
    counts_second = install_embedded_bibles()
    assert len(counts_second) == 4

    versions_second = repo.list_versions()
    assert len(versions_second) == 4  # Não duplicou versões

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM biblia_versoes;")
        assert cur.fetchone()[0] == 4
        cur.execute("SELECT count(*) FROM biblia_livros;")
        assert cur.fetchone()[0] == 4 * 66  # 264 livros no total
        cur.execute("SELECT count(*) FROM biblia_versiculos;")
        total_verses = cur.fetchone()[0]
        assert total_verses == sum(EXPECTED_VERSE_COUNTS.values())


def test_embedded_bibles_counts_and_metadata(fresh_db):
    """Verifica 66 livros e contagem exata de versículos por versão com licença preenchida."""
    install_embedded_bibles()
    repo = BibleRepository()

    for sigla, expected_verses in EXPECTED_VERSE_COUNTS.items():
        v = repo.get_version_by_sigla(sigla)
        assert v is not None
        assert v.embutida == 1
        assert v.licenca is not None and len(v.licenca) > 5

        books = repo.list_books(v.id)
        assert len(books) == 66
        # Ordem canônica 1 a 66
        for idx, b in enumerate(books, start=1):
            assert b.numero == idx

        # Valida contagem de versículos
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT count(*) 
                FROM biblia_versiculos v
                JOIN biblia_livros l ON l.id = v.livro_id
                WHERE l.versao_id = ?;
                """,
                (v.id,),
            )
            v_count = cur.fetchone()[0]
            assert v_count == expected_verses, f"Discrepância na contagem de versículos da versão {sigla}"


def test_unaccented_alias_search(fresh_db):
    """Verifica a busca flexível de livros por abreviações e nomes sem acento."""
    install_embedded_bibles()
    repo = BibleRepository()
    v = repo.get_version_by_sigla("ARA")
    assert v is not None

    test_queries = [
        ("joao", 43, "João"),
        ("jo", 43, "João"),
        ("1co", 46, "1 Coríntios"),
        ("1 corintios", 46, "1 Coríntios"),
        ("salmos", 19, "Salmos"),
        ("sl", 19, "Salmos"),
        ("genesis", 1, "Gênesis"),
        ("gn", 1, "Gênesis"),
        ("apocalipse", 66, "Apocalipse"),
        ("ap", 66, "Apocalipse"),
        ("exodo", 2, "Êxodo"),
        ("ex", 2, "Êxodo"),
    ]

    for query, expected_num, expected_name in test_queries:
        book = repo.find_book(v.id, query)
        assert book is not None, f"Falha ao encontrar livro com termo '{query}'"
        assert book.numero == expected_num, f"Termo '{query}' retornou livro #{book.numero}, esperado #{expected_num}"
        assert book.nome == expected_name


def test_read_john_3_16_all_versions(fresh_db):
    """Garante que João 3:16 existe, é legível e contém a mensagem esperada nas 4 versões."""
    install_embedded_bibles()
    repo = BibleRepository()

    for sigla in ["ARA", "ACF", "NAA", "NVI"]:
        v = repo.get_version_by_sigla(sigla)
        assert v is not None

        joao = repo.find_book(v.id, "Jo")
        assert joao is not None
        assert joao.numero == 43

        verse = repo.get_single_verse(joao.id, capitulo=3, versiculo=16)
        assert verse is not None, f"João 3:16 não encontrado na versão {sigla}"
        assert "Deus" in verse.texto
        assert "mundo" in verse.texto.lower()
        assert "filho" in verse.texto.lower()
        assert verse.versao_sigla == sigla


def test_fts5_text_search(fresh_db):
    """Testa busca full-text FTS5 nos versículos."""
    install_embedded_bibles()
    repo = BibleRepository()
    v = repo.get_version_by_sigla("NVI")

    # Busca termo específico
    results = repo.search_verses_fts(v.id, "luz das trevas", limit=10)
    assert len(results) > 0
    for r in results:
        assert r.texto is not None
