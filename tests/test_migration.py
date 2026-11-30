"""Testes para a migração segura da pasta de dados de T-Cult para TeleLy."""
import pytest
import sqlite3
from pathlib import Path
from app.core.paths import migrate_legacy_data_if_needed, get_db_path


def test_migrate_legacy_data_to_telely(tmp_path: Path, monkeypatch):
    """Testa a migração segura de dados da pasta antiga T-Cult para TeleLy."""
    legacy_dir = tmp_path / "T-Cult"
    new_dir = tmp_path / "TeleLy"

    # Cria estrutura simulada legada
    data_dir = legacy_dir / "data"
    data_dir.mkdir(parents=True)
    db_file = data_dir / "tcult.db"
    
    # Inicializa um banco SQLite de teste na pasta legada
    conn = sqlite3.connect(str(db_file))
    cur = conn.cursor()
    cur.execute("CREATE TABLE test_data (id INTEGER PRIMARY KEY, valor TEXT);")
    cur.execute("INSERT INTO test_data (valor) VALUES ('apresentacao_salva');")
    conn.commit()
    conn.close()

    cache_dir = legacy_dir / "cache" / "slides" / "1"
    cache_dir.mkdir(parents=True)
    (cache_dir / "slide_1.jpg").write_text("fake_image_bytes")

    bg_dir = legacy_dir / "data" / "backgrounds"
    bg_dir.mkdir(parents=True)
    (bg_dir / "custom_bg.png").write_text("fake_bg_bytes")

    # Executa a migração
    migrated = migrate_legacy_data_if_needed(source_dir=legacy_dir, dest_dir=new_dir)
    assert migrated is True

    # Valida que todos os arquivos foram copiados para new_dir
    assert (new_dir / "data" / "telely.db").exists()
    assert (new_dir / "cache" / "slides" / "1" / "slide_1.jpg").exists()
    assert (new_dir / "data" / "backgrounds" / "custom_bg.png").exists()
    assert (new_dir / ".migrated_from_legacy").exists()

    # Valida integridade do banco migrado
    new_conn = sqlite3.connect(str(new_dir / "data" / "telely.db"))
    new_cur = new_conn.cursor()
    new_cur.execute("SELECT valor FROM test_data WHERE id=1;")
    row = new_cur.fetchone()
    new_conn.close()
    assert row is not None
    assert row[0] == "apresentacao_salva"

    # Valida que a pasta de origem NÃO foi excluída
    assert legacy_dir.exists()
    assert db_file.exists()


def test_migration_skips_if_destination_already_exists(tmp_path: Path):
    """Testa que a migração não sobrescreve a pasta TeleLy se ela já tiver dados."""
    legacy_dir = tmp_path / "T-Cult"
    legacy_dir.mkdir(parents=True)
    (legacy_dir / "data").mkdir()
    (legacy_dir / "data" / "tcult.db").write_text("old_db")

    new_dir = tmp_path / "TeleLy"
    new_dir.mkdir(parents=True)
    (new_dir / "data").mkdir()
    (new_dir / "data" / "telely.db").write_text("new_db")

    migrated = migrate_legacy_data_if_needed(source_dir=legacy_dir, dest_dir=new_dir)
    assert migrated is False
    assert (new_dir / "data" / "telely.db").read_text() == "new_db"


def test_migration_returns_false_if_source_not_exists(tmp_path: Path):
    """Testa que se a pasta antiga não existir, nada acontece."""
    legacy_dir = tmp_path / "NonExistentTCult"
    new_dir = tmp_path / "TeleLy"

    migrated = migrate_legacy_data_if_needed(source_dir=legacy_dir, dest_dir=new_dir)
    assert migrated is False
    assert not new_dir.exists()
