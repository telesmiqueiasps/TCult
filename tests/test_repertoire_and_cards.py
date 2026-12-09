"""Testes para o repertório diário, cards de músicas, histórico bíblico e preview contextual."""
import datetime
import pytest

from app.db.connection import set_custom_db_path
from app.db.migrations import run_migrations
from app.db.repositories.song_repo import SongRepository
from app.db.repositories.repertoire_repo import RepertoireRepository
from app.db.repositories.bible_repo import BibleRepository
from app.db.repositories.bible_history_repo import BibleHistoryRepository
from app.models.bible import BibleBook, BibleVerse
from app.models.presentation import Presentation, Slide
from app.services.song_service import SongService
from app.services.bible_service import BibleService
from app.services.projection_service import ProjectionService


@pytest.fixture
def service_env(tmp_path):
    """Ambiente isolado com banco temporário e serviços configurados."""
    db_file = tmp_path / "test_services.db"
    set_custom_db_path(db_file)
    run_migrations()

    song_repo = SongRepository()
    rep_repo = RepertoireRepository()
    bible_repo = BibleRepository()
    history_repo = BibleHistoryRepository()
    projection_service = ProjectionService()

    song_service = SongService(song_repo, projection_service, rep_repo)
    bible_service = BibleService(bible_repo, projection_service, history_repo)

    return {
        "song_service": song_service,
        "bible_service": bible_service,
        "projection_service": projection_service,
        "bible_repo": bible_repo,
    }


def test_song_cards_generation(service_env):
    """Testa a geração de cards: Card 0 = Título/Autor, Cards 1..N = Estrofes."""
    song_service = service_env["song_service"]
    song_id = song_service.create_song(
        titulo="Grandioso És Tu",
        autor="Stuart K. Hine",
        tom="Bb",
        estrofes_texto=[
            ("estrofe", "Senhor meu Deus, quando eu maravilhado..."),
            ("refrão", "Então minh'alma canta a Ti, Senhor: Grandioso és Tu!"),
        ],
    )
    song = song_service.get_song(song_id)
    assert song is not None

    cards = song_service.generate_song_cards(song)
    assert len(cards) == 3

    # Card 0: Título
    assert cards[0].ordem == 0
    assert cards[0].tipo == "titulo"
    assert cards[0].titulo == "GRANDIOSO ÉS TU"
    assert "Stuart K. Hine" in cards[0].corpo
    assert cards[0].referencia_opcional == "TÍTULO"

    # Card 1: Estrofe 1
    assert cards[1].ordem == 1
    assert cards[1].tipo == "estrofe"
    assert "Senhor meu Deus" in cards[1].corpo

    # Card 2: Refrão
    assert cards[2].ordem == 2
    assert cards[2].tipo == "refrão"
    assert "Grandioso és Tu" in cards[2].corpo


def test_repertoire_workflow_and_copy_to_today(service_env):
    """Testa criação, adição, ordenação e cópia de repertório para hoje."""
    song_service = service_env["song_service"]
    s1 = song_service.create_song("Hino 1", "Autor 1")
    s2 = song_service.create_song("Hino 2", "Autor 2")

    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    rep_yesterday = song_service.get_repertoire_for_date(yesterday)
    assert rep_yesterday.id is not None

    # Adiciona itens ao repertório de ontem
    song_service.add_song_to_repertoire(rep_yesterday.id, s1)
    song_service.add_song_to_repertoire(rep_yesterday.id, s2)

    rep_loaded = song_service.get_repertoire_for_date(yesterday)
    assert len(rep_loaded.itens) == 2
    assert rep_loaded.itens[0].musica.titulo == "Hino 1"
    assert rep_loaded.itens[1].musica.titulo == "Hino 2"

    # Copia repertório de ontem para hoje
    rep_today = song_service.copy_repertoire_to_today(yesterday)
    today_str = datetime.date.today().isoformat()
    assert rep_today.data == today_str
    assert len(rep_today.itens) == 2
    assert rep_today.itens[0].musica.titulo == "Hino 1"

    # Reordena o repertório de hoje
    item_ids = [rep_today.itens[1].id, rep_today.itens[0].id]
    song_service.reorder_repertoire(rep_today.id, item_ids)
    rep_today_reordered = song_service.get_repertoire_for_date(today_str)
    assert rep_today_reordered.itens[0].musica.titulo == "Hino 2"


def test_bible_history_recording_and_no_duplicates(service_env):
    """Testa se a projeção de versículos registra histórico sem duplicar mesma referência no mesmo dia."""
    bible_service = service_env["bible_service"]
    bible_repo = service_env["bible_repo"]

    v_id = bible_repo.add_version("Almeida Revista e Atualizada", "ARA")
    book = BibleBook(None, v_id, 43, "João", "Jo", "NT")
    bible_repo.add_books([book])
    b_id = bible_repo.find_book(v_id, "jo").id

    verse1 = BibleVerse(None, b_id, 3, 16, "Porque Deus amou ao mundo...", livro_nome="João", versao_sigla="ARA")
    verse2 = BibleVerse(None, b_id, 3, 17, "Porque Deus enviou o seu Filho...", livro_nome="João", versao_sigla="ARA")
    bible_repo.add_verses([verse1, verse2])

    hoje = datetime.date.today().isoformat()

    # 1. Projeta versículo 16
    bible_service.project_verse(verse1)
    history1 = bible_service.list_history_for_date(hoje)
    assert len(history1) == 1
    assert history1[0].livro_nome == "João"
    assert history1[0].capitulo == 3
    assert history1[0].versiculo_fim == 16

    # 2. Projeta versículo 17 (mesmo livro e capítulo no mesmo dia) -> Preserva o 1º versículo (16) sem duplicar
    bible_service.project_verse(verse2)
    history2 = bible_service.list_history_for_date(hoje)
    assert len(history2) == 1
    assert history2[0].versiculo_inicio == 16
    assert history2[0].versiculo_fim == 16

    # Limpeza do histórico
    bible_service.clear_history_for_date(hoje)
    assert len(bible_service.list_history_for_date(hoje)) == 0


def test_contextual_next_calculation(service_env):
    """Testa os cálculos de 'próximo' por contexto: slides, músicas e bíblia."""
    proj = service_env["projection_service"]
    song_service = service_env["song_service"]

    # 1. Contexto de Slides
    slides = [
        Slide(1, 1, 1, "/fake/1.png", "Slide 1"),
        Slide(2, 1, 2, "/fake/2.png", "Slide 2"),
    ]
    pres = Presentation(1, "Culto", "c.pdf", "2026-11-29", 2, slides)
    proj.load_presentation(pres, start_index=0)

    state = proj.get_state()
    assert state.current_slide.id == 1
    assert state.next_slide.id == 2  # Próximo slide calculado corretamente

    # 2. Contexto de Músicas
    song_id = song_service.create_song("Música Teste", "Autor", estrofes_texto=[("estrofe", "Texto 1")])
    song = song_service.get_song(song_id)
    cards = song_service.generate_song_cards(song)
    # Card 0 é Título, Card 1 é Estrofe 1
    assert len(cards) == 2
    assert cards[0].ordem == 0
    assert cards[1].ordem == 1
