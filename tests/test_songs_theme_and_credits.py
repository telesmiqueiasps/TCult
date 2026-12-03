"""Testes automatizados cobrindo os novos recursos de Músicas, Drag-and-Drop, Menus, Tema Claro e Créditos."""
from __future__ import annotations

import datetime
from pathlib import Path
import pytest
from PySide6.QtCore import Qt, QDate
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.core.constants import (
    APP_AUTHOR,
    APP_YEAR,
    APP_VERSION,
    CONFIG_KEY_THEME_MODE,
    THEME_LIGHT,
    THEME_DARK,
    DEFAULT_THEME_MODE,
)
from app.core.paths import get_icon_path
from app.db.repositories.song_repo import SongRepository
from app.db.repositories.repertoire_repo import RepertoireRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.models.projection import OverlayContent, OverlayType
from app.models.song import Song, RepertoireItem
from app.services.projection_service import ProjectionService
from app.services.song_service import SongService
from app.ui.pages.songs_page import SongsPage, SongDialog
from app.ui.pages.settings_page import SettingsPage
from app.ui.styles import get_theme_qss, LIGHT_THEME_QSS, DARK_THEME_QSS


@pytest.fixture
def app_instance():
    app = QApplication.instance()
    if not app:
        app = QApplication([])
    return app


@pytest.fixture
def clean_services(tmp_path):
    from app.db.connection import set_custom_db_path
    from app.db.migrations import run_migrations

    set_custom_db_path(tmp_path / "test_songs_theme.db")
    run_migrations()
    song_repo = SongRepository()
    repertoire_repo = RepertoireRepository()
    settings_repo = SettingsRepository()
    projection_service = ProjectionService()
    song_service = SongService(song_repo, projection_service, repertoire_repo)
    return song_service, projection_service, settings_repo


def test_delete_key_removes_from_repertoire_only(app_instance, clean_services):
    """Testa que a remoção do repertório exclui apenas do dia, mantendo a música no catálogo."""
    song_service, projection_service, settings_repo = clean_services
    test_date_str = "2099-01-01"

    # Cria músicas no catálogo
    s1_id = song_service.create_song("Música 1 Teste", "Autor 1", "C", [("estrofe", "Linha 1"), ("refrão", "Refrão 1")])
    s2_id = song_service.create_song("Música 2 Teste", "Autor 2", "D", [("estrofe", "Linha 2")])

    # Adiciona ao repertório de data isolada
    rep = song_service.get_repertoire_for_date(test_date_str)
    song_service.clear_repertoire(rep.id)
    song_service.add_song_to_repertoire(rep.id, s1_id)
    song_service.add_song_to_repertoire(rep.id, s2_id)

    page = SongsPage(song_service, projection_service, settings_repo)
    page.date_picker.setDate(QDate.fromString(test_date_str, "yyyy-MM-dd"))
    assert page.list_repertoire.count() == 2

    # Seleciona o primeiro item e simula tecla Delete
    page.list_repertoire.setCurrentRow(0)
    QTest.keyClick(page.list_repertoire, Qt.Key_Delete)

    # Verifica que restou 1 música no repertório
    assert page.list_repertoire.count() == 1
    # Verifica que ambas continuam no catálogo geral
    catalog_songs = song_service.list_songs()
    catalog_ids = [s.id for s in catalog_songs]
    assert s1_id in catalog_ids
    assert s2_id in catalog_ids


def test_song_update_and_stanza_parsing(clean_services):
    """Testa edição de música, autor, tom e redivisão de estrofes por linha em branco."""
    song_service, _, _ = clean_services

    song_id = song_service.create_song(
        "Título Original",
        "Autor Original",
        "A",
        [("estrofe", "Primeira estrofe")],
    )

    new_stanzas = [
        ("estrofe", "Nova estrofe 1 linha A"),
        ("refrão", "Novo refrão lindo"),
        ("ponte", "Ponte emocionante"),
    ]

    song_service.update_song(
        song_id,
        "Título Atualizado",
        "Autor Atualizado",
        "E",
        new_stanzas,
    )

    updated = song_service.get_song(song_id)
    assert updated.titulo == "Título Atualizado"
    assert updated.autor == "Autor Atualizado"
    assert updated.tom_opcional == "E"
    assert len(updated.estrofes) == 3
    assert updated.estrofes[0].tipo == "estrofe"
    assert updated.estrofes[1].tipo == "refrão"
    assert updated.estrofes[2].tipo == "ponte"


def test_delete_song_from_catalog_cascades(clean_services):
    """Testa exclusão do catálogo com contagem e remoção em cascata dos repertórios."""
    song_service, projection_service, _ = clean_services
    today_str = datetime.date.today().isoformat()

    s_id = song_service.create_song("Música Para Deletar", "Autor", "G", [("estrofe", "Letra")])
    rep = song_service.get_repertoire_for_date(today_str)
    song_service.add_song_to_repertoire(rep.id, s_id)

    # Conta aparições em repertórios
    appearances = song_service.count_repertoire_appearances(s_id)
    assert appearances >= 1

    # Exclui do catálogo
    deleted = song_service.delete_song(s_id)
    assert deleted is True

    # Verifica que não existe mais no catálogo nem nos repertórios
    assert song_service.get_song(s_id) is None
    rep_updated = song_service.get_repertoire_for_date(today_str)
    rep_song_ids = [it.musica_id for it in (rep_updated.itens or [])]
    assert s_id not in rep_song_ids


def test_projected_song_deletion_blocked(clean_services):
    """Garante que música em projeção ativa não pode ser excluída."""
    song_service, projection_service, _ = clean_services

    s_id = song_service.create_song("Música No Ar", "Autor", "D", [("estrofe", "Letra no telão")])
    song = song_service.get_song(s_id)

    # Simula projeção da música
    overlay = OverlayContent(
        tipo=OverlayType.SONG,
        titulo=f"♫ {song.titulo.upper()}",
        corpo="Letra no telão",
    )
    projection_service.show_overlay(overlay)

    # Verifica que a proteção detecta a projeção ativa
    is_projected = song_service.is_song_projected(s_id)
    assert is_projected is True

    # Tentativa de exclusão deve falhar
    deleted = song_service.delete_song(s_id)
    assert deleted is False

    # Fecha overlay e agora deve permitir exclusão
    projection_service.hide_overlay()
    assert song_service.is_song_projected(s_id) is False
    deleted_after = song_service.delete_song(s_id)
    assert deleted_after is True


def test_project_card_creates_overlay_content_without_error(clean_services):
    """Testa que project_card cria OverlayContent com os argumentos corretos e projeta no serviço."""
    song_service, projection_service, _ = clean_services

    s_id = song_service.create_song("Grandioso És Tu", "Stuart K. Hine", "Bb", [
        ("estrofe", "Senhor meu Deus quando eu maravilhado"),
        ("refrão", "Então minh'alma canta a Ti Senhor"),
    ])
    song = song_service.get_song(s_id)
    cards = song_service.generate_song_cards(song)
    assert len(cards) >= 2

    # Projeta o slide de título
    song_service.project_card(song, cards[0])
    assert projection_service.overlay is not None
    assert projection_service.overlay.tipo == OverlayType.SONG
    assert projection_service.overlay.titulo == song.titulo.upper()

    # Projeta a primeira estrofe
    song_service.project_card(song, cards[1])
    assert projection_service.overlay is not None
    assert projection_service.overlay.tipo == OverlayType.SONG
    assert projection_service.overlay.corpo == "Senhor meu Deus quando eu maravilhado"


def test_repertoire_drag_and_drop_reordering(clean_services):
    """Testa reordenação de itens do repertório e persistência das ordens."""
    song_service, _, _ = clean_services
    test_date_str = "2099-02-02"

    s1_id = song_service.create_song("Música A", "Autor A", "C", [("estrofe", "A")])
    s2_id = song_service.create_song("Música B", "Autor B", "D", [("estrofe", "B")])
    s3_id = song_service.create_song("Música C", "Autor C", "E", [("estrofe", "C")])

    rep = song_service.get_repertoire_for_date(test_date_str)
    song_service.clear_repertoire(rep.id)
    it1_id = song_service.add_song_to_repertoire(rep.id, s1_id)
    it2_id = song_service.add_song_to_repertoire(rep.id, s2_id)
    it3_id = song_service.add_song_to_repertoire(rep.id, s3_id)

    # Reordena para [it3_id, it1_id, it2_id]
    new_order_ids = [it3_id, it1_id, it2_id]
    song_service.reorder_repertoire(rep.id, new_order_ids)

    rep_after = song_service.get_repertoire_for_date(test_date_str)
    items_after = rep_after.itens or []
    assert len(items_after) == 3
    assert items_after[0].id == it3_id and items_after[0].ordem == 1
    assert items_after[1].id == it1_id and items_after[1].ordem == 2
    assert items_after[2].id == it2_id and items_after[2].ordem == 3


def test_icons_loading_resilience():
    """Testa que get_icon_path localiza ícones existentes e é tolerante a inexistentes."""
    # Ícones que existem na pasta
    for icon_name in ("logo.ico", "logo.png", "slide.png", "biblia.png", "musicas.png", "config.png", "importar.png", "buscar.png"):
        p = get_icon_path(icon_name)
        assert p is not None
        assert p.exists()

    # Ícone inexistente retorna None com segurança
    p_nonexistent = get_icon_path("icone_inexistente_xyz.png")
    assert p_nonexistent is None


def test_settings_page_credits_and_theme_toggle(app_instance, clean_services):
    """Testa que a SettingsPage exibe os créditos com dados de constants.py e permite alternar temas."""
    _, projection_service, settings_repo = clean_services
    page = SettingsPage(settings_repo, projection_service=projection_service)

    # Verifica se os créditos estão presentes nos labels
    text_content = ""
    for label in page.findChildren(object):
        if hasattr(label, "text"):
            text_content += " " + label.text()

    assert APP_AUTHOR in text_content
    assert APP_YEAR in text_content
    assert APP_VERSION in text_content
    assert "Todos os direitos reservados" in text_content

    # Testa alternância de tema
    page.combo_theme.setCurrentIndex(page.combo_theme.findData(THEME_DARK))
    assert settings_repo.get(CONFIG_KEY_THEME_MODE) == THEME_DARK

    page.combo_theme.setCurrentIndex(page.combo_theme.findData(THEME_LIGHT))
    assert settings_repo.get(CONFIG_KEY_THEME_MODE) == THEME_LIGHT


def test_theme_qss_strings():
    """Valida que get_theme_qss retorna CSS válido contendo as classes dos botões."""
    light_qss = get_theme_qss(THEME_LIGHT)
    dark_qss = get_theme_qss(THEME_DARK)

    assert ".btn-success" in light_qss
    assert ".btn-danger" in light_qss
    assert ".btn-warning" in light_qss
    assert ".btn-edit" in light_qss

    assert ".btn-success" in dark_qss
    assert ".btn-danger" in dark_qss
    assert ".btn-warning" in dark_qss
    assert ".btn-edit" in dark_qss


def test_catalog_artist_filter_general_and_specific(app_instance, clean_services):
    """Testa filtro de catálogo por Geral, por artista específico, Sem artista e busca combinada."""
    from app.ui.pages.songs_page import SongsPage

    song_service, projection_service, settings_repo = clean_services
    song_service.create_song("Alfa", "Aline Barros", "C", [("estrofe", "A")])
    song_service.create_song("Beta", "Aline Barros", "D", [("estrofe", "B")])
    song_service.create_song("Gama", "Fernandinho", "G", [("estrofe", "G")])
    song_service.create_song("Hino Anônimo", None, None, [("estrofe", "H")])

    page = SongsPage(song_service, projection_service, settings_repo)

    # Geral mostra todas as músicas cadastradas (4)
    assert page.combo_artist_filter.currentData() == ""
    assert page.list_catalog.count() == 4

    # Filtra por Aline Barros -> 2 músicas
    idx_aline = page.combo_artist_filter.findData("Aline Barros")
    assert idx_aline >= 0
    page.combo_artist_filter.setCurrentIndex(idx_aline)
    assert page.list_catalog.count() == 2

    # Combina filtro de artista com busca textual
    page.txt_search.setText("Beta")
    assert page.list_catalog.count() == 1
    assert "Beta" in page.list_catalog.item(0).text()

    # Limpa busca e filtra por Fernandinho -> 1 música
    page.txt_search.setText("")
    idx_fern = page.combo_artist_filter.findData("Fernandinho")
    assert idx_fern >= 0
    page.combo_artist_filter.setCurrentIndex(idx_fern)
    assert page.list_catalog.count() == 1
    assert "Gama" in page.list_catalog.item(0).text()

    # Filtra por Sem artista -> 1 música
    idx_no_artist = page.combo_artist_filter.findData("__NO_ARTIST__")
    assert idx_no_artist >= 0
    page.combo_artist_filter.setCurrentIndex(idx_no_artist)
    assert page.list_catalog.count() == 1
    assert "Hino Anônimo" in page.list_catalog.item(0).text()

    # Volta para Geral -> todas as 4
    page.combo_artist_filter.setCurrentIndex(0)
    assert page.list_catalog.count() == 4


def test_repertoire_played_toggle_and_monthly_yearly_stats(app_instance, clean_services):
    """Testa marcação de música tocada no repertório e estatísticas por mês e por ano."""
    from app.ui.pages.songs_page import SongsPage, PLAYED_REPERTOIRE_BG_COLOR
    from app.ui.widgets.song_stats_dialog import SongStatsDialog

    song_service, projection_service, settings_repo = clean_services
    s1 = song_service.create_song("Porque Ele Vive", "Harpa Cristã", "G", [("estrofe", "Deus enviou")])
    s2 = song_service.create_song("Quão Grande É o Meu Deus", "Soraya Moraes", "C", [("estrofe", "Com esplendor")])
    s3 = song_service.create_song("Não Tocada", "Autor X", "D", [("estrofe", "Texto")])

    # Repertórios em meses diferentes de 2026
    r_jan1 = song_service.get_repertoire_for_date("2026-01-04")
    r_jan2 = song_service.get_repertoire_for_date("2026-01-18")
    r_fev1 = song_service.get_repertoire_for_date("2026-02-08")

    it_jan1_s1 = song_service.add_song_to_repertoire(r_jan1.id, s1)
    it_jan1_s2 = song_service.add_song_to_repertoire(r_jan1.id, s2)
    it_jan1_s3 = song_service.add_song_to_repertoire(r_jan1.id, s3)
    it_jan2_s1 = song_service.add_song_to_repertoire(r_jan2.id, s1)
    it_fev1_s2 = song_service.add_song_to_repertoire(r_fev1.id, s2)
    it_fev1_s1 = song_service.add_song_to_repertoire(r_fev1.id, s1)

    # Marca via UI em 2026-01-04
    page = SongsPage(song_service, projection_service, settings_repo)
    page.load_repertoire_for_date("2026-01-04")
    page.list_repertoire.setCurrentRow(0)
    assert page.btn_toggle_played.isEnabled() is True
    assert page.btn_toggle_played.text() == "✓ Marcar como tocada"

    page.btn_toggle_played.click()
    assert page.list_repertoire.item(0).text().startswith("✓ 1.")
    assert page.list_repertoire.item(0).background().color() == PLAYED_REPERTOIRE_BG_COLOR
    assert page.btn_toggle_played.text() == "Desmarcar tocada"

    # Marca demais execuções (s3 permanece não tocada)
    song_service.set_repertoire_item_played(it_jan1_s2, True)
    song_service.set_repertoire_item_played(it_jan2_s1, True)
    song_service.set_repertoire_item_played(it_fev1_s2, True)
    song_service.set_repertoire_item_played(it_fev1_s1, True)
    assert it_jan1_s1 > 0 and it_jan1_s3 > 0

    # Estatísticas de Janeiro/2026: s1=2x, s2=1x (s3 não aparece)
    jan_stats = song_service.get_played_stats(2026, month=1)
    assert [(st.titulo, st.vezes_tocada) for st in jan_stats] == [
        ("Porque Ele Vive", 2),
        ("Quão Grande É o Meu Deus", 1),
    ]

    # Estatísticas do Ano 2026: s1=3x, s2=2x
    year_stats = song_service.get_played_stats(2026, month=None)
    assert [(st.titulo, st.vezes_tocada) for st in year_stats] == [
        ("Porque Ele Vive", 3),
        ("Quão Grande É o Meu Deus", 2),
    ]

    # Valida o diálogo de estatísticas nos modos Por Mês e Por Ano
    dlg = SongStatsDialog(song_service)
    dlg.combo_year.setCurrentIndex(dlg.combo_year.findData(2026))
    dlg.rb_month.setChecked(True)
    dlg.combo_month.setCurrentIndex(dlg.combo_month.findData(1))
    assert dlg.table.rowCount() == 2
    assert dlg.table.item(0, 1).text() == "Porque Ele Vive"
    assert dlg.table.item(0, 3).text() == "2"

    dlg.rb_year.setChecked(True)
    assert dlg.combo_month.isHidden() is True
    assert dlg.table.rowCount() == 2
    assert dlg.table.item(0, 3).text() == "3"
    assert dlg.table.item(1, 3).text() == "2"
