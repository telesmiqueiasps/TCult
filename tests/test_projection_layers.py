"""Testes rigorosos para o sistema de camadas e regras de overlay do ProjectionService."""
import pytest
from app.models.presentation import Presentation, Slide
from app.models.projection import OverlayContent, OverlayType
from app.services.projection_service import ProjectionService


def make_dummy_presentation(num_slides: int = 5) -> Presentation:
    """Cria uma apresentação fictícia em memória."""
    slides = [
        Slide(id=i + 1, apresentacao_id=1, ordem=i + 1, imagem_path=f"/fake/slide_{i+1}.png", titulo_opcional=f"Slide {i+1}")
        for i in range(num_slides)
    ]
    return Presentation(
        id=1,
        nome="Apresentação de Teste",
        arquivo_origem="teste.pdf",
        criado_em="2026-11-29T00:00:00",
        total_slides=num_slides,
        slides=slides,
    )


def test_initial_projection_state():
    service = ProjectionService()
    pres = make_dummy_presentation(5)
    service.load_presentation(pres, start_index=0)

    state = service.get_state()
    assert state.current_slide_index == 0
    assert state.current_slide.id == 1
    assert state.next_slide.id == 2
    assert not state.has_overlay
    assert not state.is_blackout
    assert not state.is_whiteout


def test_overlay_display_and_dismissal():
    service = ProjectionService()
    pres = make_dummy_presentation(5)
    service.load_presentation(pres, start_index=0)

    # 1. Ativa overlay
    overlay = OverlayContent(
        tipo=OverlayType.BIBLE,
        titulo="JOÃO 3:16",
        corpo="Porque Deus amou o mundo...",
        referencia_opcional="ARA",
    )
    service.show_overlay(overlay)

    state = service.get_state()
    assert state.has_overlay
    assert state.overlay.titulo == "JOÃO 3:16"
    # O slide base permanece intacto por baixo
    assert state.current_slide.id == 1

    # 2. Fecha overlay
    service.hide_overlay()
    state_after = service.get_state()
    assert not state_after.has_overlay
    assert state_after.overlay is None
    # Permanece exatamente no mesmo slide base
    assert state_after.current_slide.id == 1


def test_navigate_base_slide_while_overlay_active():
    """Regra Crítica:
    Mesmo com overlay ativo, o operador pode avançar/voltar slides da base;
    o overlay permanece ativo, e quando for fechado, o novo slide fica visível.
    """
    service = ProjectionService()
    pres = make_dummy_presentation(5)
    service.load_presentation(pres, start_index=1)  # Começa no slide 2 (índice 1)

    assert service.current_slide_index == 1

    # Ativa overlay
    overlay = OverlayContent(
        tipo=OverlayType.SONG,
        titulo="♫ PORQUE ELE VIVE",
        corpo="Deus enviou seu Filho amado...",
    )
    service.show_overlay(overlay)
    assert service.get_state().has_overlay

    # Avança dois slides na base por baixo do overlay
    advanced_1 = service.next_slide()
    assert advanced_1 is True
    assert service.current_slide_index == 2
    # Overlay continua visível!
    assert service.get_state().has_overlay

    advanced_2 = service.next_slide()
    assert advanced_2 is True
    assert service.current_slide_index == 3
    assert service.get_state().has_overlay

    # Agora fecha o overlay: o projetor deve revelar exatamente o slide 4 (índice 3)
    service.hide_overlay()
    state = service.get_state()
    assert not state.has_overlay
    assert state.current_slide_index == 3
    assert state.current_slide.id == 4
    assert state.current_slide.titulo_opcional == "Slide 4"


def test_blackout_and_whiteout_toggles():
    service = ProjectionService()
    assert not service.is_blackout
    assert not service.is_whiteout

    # Ativa blackout
    service.toggle_blackout()
    assert service.is_blackout
    assert not service.is_whiteout

    # Ao ativar whiteout, desativa blackout automaticamente
    service.toggle_whiteout()
    assert not service.is_blackout
    assert service.is_whiteout

    # Limpa efeitos
    service.clear_screen_effects()
    assert not service.is_blackout
    assert not service.is_whiteout
