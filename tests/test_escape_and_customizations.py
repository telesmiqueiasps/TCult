"""Testes para comportamento do Esc por origem de projeção, referência rápida, fontes e fundos."""
from __future__ import annotations

import re
import pytest
from pathlib import Path

from app.db.connection import set_custom_db_path
from app.db.migrations import run_migrations
from app.db.repositories.background_repo import BackgroundRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.models.background import BackgroundTemplate, OverlayBackgroundConfig
from app.models.presentation import Presentation, Slide
from app.models.projection import OverlayContent, OverlayType
from app.models.song import Song, SongStanza
from app.services.projection_service import ProjectionService
from app.services.song_service import SongService


@pytest.fixture
def temp_db(tmp_path):
    db_file = tmp_path / "test_escape_custom.db"
    set_custom_db_path(db_file)
    run_migrations()
    yield db_file


def test_escape_behavior_by_projection_source():
    """Testa o comportamento do Esc: fecha overlay e encerra projeção se origem for overlay; mantém se for slides."""
    proj = ProjectionService()

    # ---------------- CENÁRIO 1: Projeção iniciada por Slides ----------------
    slide1 = Slide(1, 1, 1, "/path/slide1.png", "Slide 1")
    slide2 = Slide(2, 1, 2, "/path/slide2.png", "Slide 2")
    pres = Presentation(1, "Pregação", "p.pdf", "2026-11-29", 2, [slide1, slide2])
    proj.load_presentation(pres)
    proj.set_live(True, source="slides")

    assert proj.is_live is True
    assert proj.projection_source == "slides"

    # Operador projeta um versículo em overlay
    overlay_bible = OverlayContent(
        tipo=OverlayType.BIBLE,
        titulo="JOÃO 3:16",
        corpo="Porque Deus amou o mundo...",
    )
    proj.show_overlay(overlay_bible)
    assert proj.overlay is not None
    assert proj.is_live is True
    assert proj.projection_source == "slides"

    # Ao apertar Esc com slides na base: fecha SOMENTE o overlay, projeção continua ativa!
    handled = proj.handle_escape()
    assert handled is True
    assert proj.overlay is None
    assert proj.is_live is True
    assert proj.projection_source == "slides"

    # Encerra projeção de slides
    proj.set_live(False)
    assert proj.is_live is False
    assert proj.projection_source == "none"

    # ---------------- CENÁRIO 2: Projeção iniciada por Overlay (Bíblia ou Música) ----------------
    # Sem apresentação de slides na base
    proj_solo = ProjectionService()
    assert proj_solo.has_base_presentation is False

    # Projeta música diretamente
    overlay_song = OverlayContent(
        tipo=OverlayType.SONG,
        titulo="GRAÇA MAIOR",
        corpo="Maravilhosa graça...",
    )
    proj_solo.show_overlay(overlay_song)
    proj_solo.set_live(True, source="overlay")
    assert proj_solo.is_live is True
    assert proj_solo.projection_source == "overlay"

    # Ao apertar Esc sem slides na base: fecha overlay E encerra a projeção por completo!
    handled2 = proj_solo.handle_escape()
    assert handled2 is True
    assert proj_solo.overlay is None
    assert proj_solo.is_live is False
    assert proj_solo.projection_source == "none"


def test_quick_reference_regex_interpretation():
    """Testa a interpretação de referências completas ou parciais (jo 3 16, 1co 13:4, sl 23)."""
    ref_pattern = re.compile(r"^(.*?)(?:\s+(\d+)(?:[:.\s](\d+))?)?$")

    cases = [
        ("jo 3 16", "jo", 3, 16),
        ("jo 3:16", "jo", 3, 16),
        ("joao 3.16", "joao", 3, 16),
        ("1co 13:4", "1co", 13, 4),
        ("1 co 13 4", "1 co", 13, 4),
        ("sl 23", "sl", 23, None),
        ("salmos 23:1", "salmos", 23, 1),
        ("genesis 1", "genesis", 1, None),
        ("ap", "ap", None, None),
    ]

    for raw, expected_book, expected_chap, expected_verse in cases:
        m = ref_pattern.match(raw.strip())
        assert m is not None, f"Falha no regex para {raw}"
        b_str = m.group(1).strip()
        c_str = int(m.group(2)) if m.group(2) else None
        v_str = int(m.group(3)) if m.group(3) else None

        assert b_str.lower() == expected_book.lower()
        assert c_str == expected_chap
        assert v_str == expected_verse


def test_font_size_persistence(temp_db):
    """Testa salvamento e recuperação dos tamanhos de fonte bíblica e musical."""
    repo = SettingsRepository()

    # Padrões iniciais
    assert repo.get_bible_font_size() == 42
    assert repo.get_song_font_size() == 46

    # Altera tamanhos
    repo.set_bible_font_size(54)
    repo.set_song_font_size(60)

    assert repo.get_bible_font_size() == 54
    assert repo.get_song_font_size() == 60


def test_background_config_persistence_and_contrast(temp_db):
    """Testa persistência das configurações de fundo e cálculo automático de contraste de cor de texto."""
    repo = SettingsRepository()

    # 1. Configuração padrão
    cfg_bible = repo.get_bible_background()
    assert cfg_bible.mode == "color"
    assert cfg_bible.color == "#0f0f16"
    # Fundo escuro -> texto branco
    assert cfg_bible.get_effective_text_color() == "#ffffff"

    # 2. Fundo claro -> texto escuro
    cfg_white = OverlayBackgroundConfig(mode="color", color="#f0f0f5")
    assert cfg_white.get_effective_text_color() == "#14141c"

    # 3. Cor manual customizada
    cfg_custom = OverlayBackgroundConfig(
        mode="color",
        color="#0f0f16",
        text_color_mode="custom",
        text_color="#ffff00",
    )
    assert cfg_custom.get_effective_text_color() == "#ffff00"

    # 4. Salva e recupera para Músicas
    cfg_song = OverlayBackgroundConfig(
        mode="image",
        image_path="/data/bg_church.jpg",
        image_fit_mode="fill",
        darken_percent=45,
    )
    repo.set_song_background(cfg_song)

    loaded = repo.get_song_background()
    assert loaded.mode == "image"
    assert loaded.image_path == "/data/bg_church.jpg"
    assert loaded.image_fit_mode == "fill"
    assert loaded.darken_percent == 45
    assert loaded.get_effective_text_color() == "#ffffff"


def test_background_templates_repository(temp_db, tmp_path):
    """Testa inclusão, listagem e remoção de templates na biblioteca de fundos."""
    bg_repo = BackgroundRepository()

    fake_img = tmp_path / "fundo_teste.png"
    fake_img.write_text("fake image content")

    fundo_id = bg_repo.add("Vitral da Igreja", str(fake_img))
    assert fundo_id > 0

    templates = bg_repo.list_all()
    assert len(templates) == 1
    assert templates[0].nome == "Vitral da Igreja"
    assert templates[0].imagem_path == str(fake_img)

    # Exclusão
    bg_repo.delete(fundo_id)
    assert len(bg_repo.list_all()) == 0
    assert not fake_img.exists()  # Arquivo deve ser limpo ao excluir


def test_clean_song_cards_and_projection():
    """Testa se os cards e a projeção de músicas não mostram rótulos 'Estrofe' ou 'Refrão'."""
    song_service = SongService(projection_service=ProjectionService())

    stanzas = [
        SongStanza(id=1, musica_id=1, ordem=1, tipo="estrofe", texto="Primeira estrofe louvor"),
        SongStanza(id=2, musica_id=1, ordem=2, tipo="refrão", texto="Refrão grandioso"),
    ]
    song = Song(id=1, titulo="Hino da Graça", autor="Autor Cristão", estrofes=stanzas)

    cards = song_service.generate_song_cards(song)
    assert len(cards) == 3

    # Card 0 é Título
    assert cards[0].tipo == "titulo"
    assert cards[0].titulo == "HINO DA GRAÇA"
    assert "Autor Cristão" in cards[0].corpo

    # Cards 1 e 2 são estrofes, sem rótulos de estrofe/refrão na referência projetada
    assert cards[1].referencia_opcional is None
    assert cards[2].referencia_opcional is None


def test_builtin_background_templates_available_for_bible_and_songs(qapp, temp_db):
    """Garante que os 4 templates em resources/templates aparecem para Bíblia e Músicas."""
    from app.core.paths import list_builtin_template_files
    from app.ui.widgets.background_dialog import BackgroundDialog

    files = list_builtin_template_files()
    assert [f.name for f in files[:4]] == ["1.png", "2.png", "3.png", "4.png"]

    settings_repo = SettingsRepository()
    bg_repo = BackgroundRepository()

    for target in ("bible", "song"):
        dlg = BackgroundDialog(target, settings_repo, bg_repo)
        labels = [dlg.list_templates.item(i).text() for i in range(dlg.list_templates.count())]
        assert labels[:4] == [
            "Template 1 (Padrão)",
            "Template 2 (Padrão)",
            "Template 3 (Padrão)",
            "Template 4 (Padrão)",
        ]

        # Template padrão não pode ser excluído pelo botão de exclusão
        dlg.list_templates.setCurrentRow(0)
        assert dlg.btn_del_img.isEnabled() is False

        # Seleciona Template 2 no modo Imagem e salva
        dlg.rb_image.setChecked(True)
        dlg.list_templates.setCurrentRow(1)
        dlg._on_template_selected(dlg.list_templates.item(1))
        dlg._on_save_and_apply()

        saved = (
            settings_repo.get_bible_background()
            if target == "bible"
            else settings_repo.get_song_background()
        )
        assert saved.mode == "image"
        assert saved.image_path is not None
        assert saved.image_path.endswith("2.png")
