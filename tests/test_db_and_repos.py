"""Testes para o banco de dados e repositórios."""
import os
import tempfile
from pathlib import Path
import pytest

from app.db.connection import set_custom_db_path, get_connection
from app.db.migrations import run_migrations
from app.db.repositories.presentation_repo import PresentationRepository
from app.db.repositories.bible_repo import BibleRepository
from app.db.repositories.song_repo import SongRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.db.repositories.repertoire_repo import RepertoireRepository
from app.db.repositories.bible_history_repo import BibleHistoryRepository
from app.models.presentation import Slide
from app.models.bible import BibleBook, BibleVerse
from app.models.song import SongStanza


@pytest.fixture
def temp_db(tmp_path):
    """Configura um banco de dados temporário para testes isolados."""
    db_file = tmp_path / "test_telely.db"
    set_custom_db_path(db_file)
    run_migrations()
    yield db_file


def test_migrations_applied(temp_db):
    version = run_migrations()
    assert version == 4


def test_presentation_and_slides_crud(temp_db):
    repo = PresentationRepository()
    
    # Criar
    pres_id = repo.create("Culto de Domingo", "slides_domingo.pdf", total_slides=2)
    assert pres_id > 0
    
    # Inserir slides
    s1 = Slide(id=None, apresentacao_id=pres_id, ordem=1, imagem_path="/path/img1.png", titulo_opcional="Abertura")
    s2 = Slide(id=None, apresentacao_id=pres_id, ordem=2, imagem_path="/path/img2.png", titulo_opcional="Louvor")
    repo.add_slides([s1, s2])
    
    # Buscar
    pres = repo.get_by_id(pres_id)
    assert pres is not None
    assert pres.nome == "Culto de Domingo"
    assert len(pres.slides) == 2
    assert pres.slides[0].titulo_opcional == "Abertura"
    
    # Reordenar
    slides = pres.slides
    repo.reorder_slides(pres_id, [slides[1].id, slides[0].id])
    pres_reordered = repo.get_by_id(pres_id)
    assert pres_reordered.slides[0].id == slides[1].id
    assert pres_reordered.slides[0].ordem == 1
    
    # Deletar um slide
    repo.delete_slide(slides[1].id)
    pres_after_del = repo.get_by_id(pres_id)
    assert len(pres_after_del.slides) == 1
    assert pres_after_del.total_slides == 1
    
    # Deletar apresentação (cascata)
    repo.delete(pres_id)
    assert repo.get_by_id(pres_id) is None


def test_bible_repository(temp_db):
    repo = BibleRepository()
    v_id = repo.add_version("Almeida Revista e Atualizada", "ARA")
    assert v_id > 0
    
    version = repo.get_version_by_sigla("ara")
    assert version is not None
    assert version.nome == "Almeida Revista e Atualizada"
    
    book = BibleBook(id=None, versao_id=v_id, numero=1, nome="Gênesis", abreviacao="Gn", testamento="VT")
    repo.add_books([book])
    
    books = repo.list_books(v_id)
    assert len(books) == 1
    b_id = books[0].id
    
    found_book = repo.find_book(v_id, "gn")
    assert found_book is not None
    assert found_book.nome == "Gênesis"
    
    v1 = BibleVerse(id=None, livro_id=b_id, capitulo=1, versiculo=1, texto="No princípio criou Deus os céus e a terra.")
    repo.add_verses([v1])
    
    verses = repo.get_verses(b_id, 1)
    assert len(verses) == 1
    assert verses[0].texto == "No princípio criou Deus os céus e a terra."
    assert verses[0].livro_nome == "Gênesis"
    assert verses[0].versao_sigla == "ARA"


def test_song_and_settings_repository(temp_db):
    song_repo = SongRepository()
    song_id = song_repo.create("Porque Ele Vive", autor="Bill Gaither", tom="G")
    assert song_id > 0
    
    stanzas = [
        SongStanza(id=None, musica_id=song_id, ordem=1, tipo="estrofe", texto="Deus enviou seu Filho amado..."),
        SongStanza(id=None, musica_id=song_id, ordem=2, tipo="refrão", texto="Porque Ele vive, posso crer no amanhã..."),
    ]
    song_repo.add_stanzas(stanzas)
    
    song = song_repo.get_by_id(song_id)
    assert song is not None
    assert len(song.estrofes) == 2
    
    # Configurações
    settings_repo = SettingsRepository()
    settings_repo.set("projector_screen", "Display 2")
    assert settings_repo.get("projector_screen") == "Display 2"
    assert settings_repo.get("inexistente", "default_val") == "default_val"


def test_repertoire_crud_and_copy(temp_db):
    song_repo = SongRepository()
    m1 = song_repo.create("Música 1", "Autor 1")
    m2 = song_repo.create("Música 2", "Autor 2")

    rep_repo = RepertoireRepository()
    rep = rep_repo.get_or_create_for_date("2026-11-20")
    assert rep.id is not None
    assert rep.data == "2026-11-20"

    # Adicionar itens
    i1 = rep_repo.add_song(rep.id, m1)
    i2 = rep_repo.add_song(rep.id, m2)
    rep_loaded = rep_repo.get_by_date("2026-11-20")
    assert len(rep_loaded.itens) == 2
    assert rep_loaded.itens[0].musica.titulo == "Música 1"

    # Reordenar itens
    rep_repo.reorder_items(rep.id, [i2, i1])
    rep_reordered = rep_repo.get_by_date("2026-11-20")
    assert rep_reordered.itens[0].id == i2
    assert rep_reordered.itens[0].ordem == 1

    # Copiar para outra data
    rep_copied = rep_repo.copy_repertoire("2026-11-20", "2026-11-21")
    assert rep_copied.data == "2026-11-21"
    assert len(rep_copied.itens) == 2
    assert rep_copied.itens[0].musica.titulo == "Música 2"

    # Remover item
    rep_repo.remove_item(rep_copied.itens[0].id)
    rep_after_del = rep_repo.get_by_date("2026-11-21")
    assert len(rep_after_del.itens) == 1


def test_bible_history_no_duplicate(temp_db):
    bible_repo = BibleRepository()
    v_id = bible_repo.add_version("Almeida", "ARA")
    book = BibleBook(id=None, versao_id=v_id, numero=19, nome="Salmos", abreviacao="Sl", testamento="VT")
    bible_repo.add_books([book])
    b_id = bible_repo.find_book(v_id, "sl").id

    history_repo = BibleHistoryRepository()

    # Registra versículo 1
    id1 = history_repo.record_projection(
        data="2026-11-20",
        versao_id=v_id,
        livro_id=b_id,
        capitulo=23,
        versiculo_inicio=1,
        versiculo_fim=1,
    )

    entries = history_repo.list_for_date("2026-11-20")
    assert len(entries) == 1
    assert entries[0].versiculo_fim == 1

    # Registra versículo 2 do mesmo livro/capítulo -> NÃO duplica, apenas atualiza e move pro topo
    id2 = history_repo.record_projection(
        data="2026-11-20",
        versao_id=v_id,
        livro_id=b_id,
        capitulo=23,
        versiculo_inicio=1,
        versiculo_fim=2,
    )
    assert id1 == id2  # Mesmo registro atualizado

    entries2 = history_repo.list_for_date("2026-11-20")
    assert len(entries2) == 1
    assert entries2[0].versiculo_fim == 2

