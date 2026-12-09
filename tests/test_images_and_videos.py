"""Testes automatizados para as abas Imagens e Vídeos, repositórios, modos Ajustar/Preencher,
pilha de camadas com Esc e máquina de estados de reprodução de vídeo (com backend simulado).
"""
from pathlib import Path
from unittest.mock import patch
import pytest

from PySide6.QtCore import QObject, QRect, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QMessageBox

from app.core.constants import (
    CONFIG_KEY_COPY_VIDEOS_ON_IMPORT,
    CONFIG_KEY_IMAGE_FIT_MODE,
    MEDIA_FIT_MODE_CONTAIN,
    MEDIA_FIT_MODE_COVER,
    VIDEO_ON_END_CLOSE,
    VIDEO_ON_END_HOLD,
    VIDEO_ON_END_LOOP,
)
from app.core.paths import get_image_thumbs_cache_dir, get_media_images_dir
from app.db.connection import set_custom_db_path
from app.db.migrations import run_migrations
from app.db.repositories.bible_repo import BibleRepository
from app.db.repositories.image_repo import ImageRepository
from app.db.repositories.presentation_repo import PresentationRepository
from app.db.repositories.settings_repo import SettingsRepository
from app.db.repositories.song_repo import SongRepository
from app.db.repositories.video_repo import VideoRepository
from app.models.media import VideoItem
from app.models.presentation import Presentation, Slide
from app.models.projection import OverlayContent, OverlayType
from app.services.bible_service import BibleService
from app.services.image_service import ImageService
from app.services.presentation_service import PresentationService
from app.services.projection_service import ProjectionService
from app.services.song_service import SongService
from app.services.video_player_controller import VideoPlaybackController
from app.services.video_service import VideoService, validate_video_file
from app.ui.main_window import MainWindow
from app.ui.pages.images_page import ImagesPage
from app.ui.pages.settings_page import SettingsPage
from app.ui.pages.videos_page import VideosPage
from app.ui.render_helper import compute_media_rects, render_overlay_box


# ==============================================================================
# BACKEND SIMULADO PARA TESTES DE VÍDEO SEM TOCAR MÍDIA REAL
# ==============================================================================


class FakeMediaBackend(QObject):
    """Player simulado compatível com VideoPlaybackController para testes determinísticos."""

    position_changed = Signal(int)
    duration_changed = Signal(int)
    playback_state_changed = Signal(str)
    end_of_media = Signal()
    frame_ready = Signal(object)
    error_occurred = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.source: str = ""
        self.state: str = "stopped"
        self.position: int = 0
        self.volume: int = 100
        self.muted: bool = False
        self.audio_device: str = ""
        self.play_calls: int = 0
        self.pause_calls: int = 0
        self.stop_calls: int = 0
        self.seek_calls: list[int] = []

    def set_source(self, file_path: str) -> None:
        self.source = file_path

    def play(self) -> None:
        self.play_calls += 1
        self.state = "playing"
        self.playback_state_changed.emit("playing")

    def pause(self) -> None:
        self.pause_calls += 1
        self.state = "paused"
        self.playback_state_changed.emit("paused")

    def stop(self) -> None:
        self.stop_calls += 1
        self.state = "stopped"
        self.position = 0
        self.playback_state_changed.emit("stopped")

    def seek(self, position_ms: int) -> None:
        self.position = position_ms
        self.seek_calls.append(position_ms)
        self.position_changed.emit(position_ms)

    def set_volume(self, volume_0_100: int) -> None:
        self.volume = volume_0_100

    def set_muted(self, muted: bool) -> None:
        self.muted = muted

    def set_audio_device(self, device_id: str) -> None:
        self.audio_device = device_id


def _make_sample_png(path: Path, w: int = 400, h: int = 200, color: str = "#2244aa") -> Path:
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(QColor(color))
    assert img.save(str(path), "PNG")
    return path


def _make_fake_mp4(path: Path) -> Path:
    """Cria arquivo com cabeçalho MP4 válido (box ftyp) para testes de catálogo/validação."""
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 64)
    return path


# ==============================================================================
# 1. ORDEM DAS ABAS E TOLERÂNCIA A ÍCONES AUSENTES
# ==============================================================================


def test_tabs_order_and_missing_icons_fallback(qapp, tmp_path):
    """Imagens e Vídeos devem aparecer antes de Configurações, tolerando ícones ausentes sem falhar."""
    set_custom_db_path(tmp_path / "tabs_order.db")
    run_migrations()

    proj = ProjectionService()
    settings = SettingsRepository()

    def build_window():
        return MainWindow(
            pres_service=PresentationService(PresentationRepository()),
            bible_service=BibleService(BibleRepository(), proj),
            song_service=SongService(SongRepository(), proj),
            projection_service=proj,
            settings_repo=settings,
            image_service=ImageService(ImageRepository()),
            video_service=VideoService(VideoRepository(), settings),
        )

    # 1. Com ícones normais
    win = build_window()
    titles = [win.tabs.tabText(i) for i in range(win.tabs.count())]
    assert titles == [
        "Apresentações / Slides",
        "Bíblia Sagrada",
        "Músicas",
        "Imagens",
        "Vídeos",
        "Avisos",
        "Configurações & Telas",
    ]
    win.close()

    # 2. Com ícones de imagem.png e video.png ausentes -> abre sem falhar só com texto
    with patch("app.ui.main_window.get_icon_path", return_value=None):
        win_no_icons = build_window()
        titles2 = [win_no_icons.tabs.tabText(i) for i in range(win_no_icons.tabs.count())]
        assert titles2 == titles
        assert win_no_icons.tabs.tabIcon(3).isNull()
        assert win_no_icons.tabs.tabIcon(4).isNull()
        win_no_icons.close()


# ==============================================================================
# 2. REPOSITÓRIOS DE IMAGENS E VÍDEOS (CRUD + ARQUIVO AUSENTE)
# ==============================================================================


def test_image_and_video_repositories_crud_and_missing_file(qapp, tmp_path):
    """Testa inserir, listar, buscar, remover e detecção de vídeo com arquivo ausente."""
    set_custom_db_path(tmp_path / "media_repos.db")
    run_migrations()

    img_repo = ImageRepository()
    vid_repo = VideoRepository()

    # Imagens CRUD
    img_id = img_repo.add("Fundo Culto", str(tmp_path / "fundo.png"), 1920, 1080)
    assert img_id > 0
    all_imgs = img_repo.list_all()
    assert len(all_imgs) == 1
    assert all_imgs[0].nome == "Fundo Culto"
    assert all_imgs[0].largura == 1920
    assert len(img_repo.list_all("Culto")) == 1
    assert len(img_repo.list_all("Inexistente")) == 0
    img_repo.delete(img_id)
    assert img_repo.get_by_id(img_id) is None

    # Vídeos CRUD + arquivo ausente
    missing_path = str(tmp_path / "video_sumido.mp4")
    vid_id = vid_repo.add("Abertura", missing_path, duracao_ms=125000, thumb_path=None)
    assert vid_id > 0

    vid = vid_repo.get_by_id(vid_id)
    assert vid is not None
    assert vid.exists is False
    assert vid.duration_formatted == "02:05"

    # VideosPage deve listar o item como "[Arquivo não encontrado]" sem falhar
    proj = ProjectionService()
    settings = SettingsRepository()
    vid_service = VideoService(vid_repo, settings)
    fake_backend = FakeMediaBackend()
    controller = VideoPlaybackController(proj, settings, backend=fake_backend)
    page = VideosPage(vid_service, controller, proj, settings)

    assert page.list_videos.count() == 1
    assert "Arquivo não encontrado" in page.list_videos.item(0).text()

    # Localizar vídeo -> atualiza caminho
    real_mp4 = _make_fake_mp4(tmp_path / "abertura_nova.mp4")
    vid_service.relocate_video(vid_id, real_mp4)
    relocated = vid_repo.get_by_id(vid_id)
    assert relocated is not None and relocated.exists is True

    vid_repo.delete(vid_id)
    assert vid_repo.get_by_id(vid_id) is None
    page.shutdown()


# ==============================================================================
# 3. IMPORTAÇÃO DE IMAGENS COM CÓPIA, MINIATURA E PRESERVAÇÃO DO ORIGINAL
# ==============================================================================


def test_image_import_copies_file_creates_thumbnail_and_preserves_original(qapp, tmp_path):
    """Importar imagem copia para media/images, gera miniatura em cache e remoção não apaga o original."""
    set_custom_db_path(tmp_path / "img_import.db")
    run_migrations()

    src_img = _make_sample_png(tmp_path / "foto_original.png", 800, 600, "#cc3344")
    service = ImageService(ImageRepository())

    imported = service.import_image(src_img)
    assert imported.id is not None
    assert imported.nome == "foto_original"
    assert imported.largura == 800
    assert imported.altura == 600

    copied_path = Path(imported.caminho)
    assert copied_path.is_file()
    assert get_media_images_dir().resolve() in copied_path.resolve().parents
    assert copied_path.resolve() != src_img.resolve()

    thumb_path = service.get_thumbnail_path(imported.id)
    assert thumb_path.is_file()
    assert get_image_thumbs_cache_dir().resolve() in thumb_path.resolve().parents

    # Remover da biblioteca apaga cópia interna e miniatura, mas preserva original!
    service.delete_image(imported.id)
    assert service.get_image(imported.id) is None
    assert not copied_path.exists()
    assert not thumb_path.exists()
    assert src_img.is_file()  # Original intacto!


def test_video_import_validation_rejects_corrupted_file(tmp_path):
    """Validação de vídeo rejeita arquivo vazio ou corrompido com mensagem amigável."""
    bad_file = tmp_path / "corrompido.mp4"
    bad_file.write_bytes(b"NOT_A_VALID_VIDEO_FILE_AT_ALL_1234567890")
    with pytest.raises(ValueError, match="não parece ser um vídeo MP4/MOV válido"):
        validate_video_file(bad_file)


# ==============================================================================
# 4. CÁLCULO DOS MODOS AJUSTAR E PREENCHER EM MÚLTIPLAS RESOLUÇÕES
# ==============================================================================


SCREEN_RESOLUTIONS = [
    (1024, 768),   # 4:3
    (1280, 720),   # 16:9 HD
    (1920, 1080),  # 16:9 Full HD
    (3840, 2160),  # 16:9 4K
]

MEDIA_SIZES = [
    (1920, 1080),  # 16:9 landscape
    (1200, 900),   # 4:3 classic
    (1080, 1920),  # 9:16 portrait
]


@pytest.mark.parametrize("dst_w,dst_h", SCREEN_RESOLUTIONS)
@pytest.mark.parametrize("src_w,src_h", MEDIA_SIZES)
def test_compute_media_rects_fit_and_fill(dst_w, dst_h, src_w, src_h):
    """Valida geometria dos modos Ajustar (fit) e Preencher (fill) para todas as proporções."""
    # 1. Modo Ajustar (fit): mídia inteira centralizada mantendo proporção
    s_fit, d_fit = compute_media_rects(src_w, src_h, dst_w, dst_h, MEDIA_FIT_MODE_CONTAIN)
    assert s_fit == QRect(0, 0, src_w, src_h)
    assert d_fit.left() >= 0 and d_fit.top() >= 0
    assert d_fit.right() < dst_w and d_fit.bottom() < dst_h
    assert d_fit.width() == dst_w or d_fit.height() == dst_h
    # Proporção preservada (tolerância de arredondamento de 1px)
    assert abs((d_fit.width() / d_fit.height()) - (src_w / src_h)) < 0.02
    # Centralizado
    assert abs((dst_w - d_fit.width()) // 2 - d_fit.left()) <= 1
    assert abs((dst_h - d_fit.height()) // 2 - d_fit.top()) <= 1

    # 2. Modo Preencher (fill): cobre 100% da tela cortando bordas centralizadas
    s_fill, d_fill = compute_media_rects(src_w, src_h, dst_w, dst_h, MEDIA_FIT_MODE_COVER)
    assert d_fill == QRect(0, 0, dst_w, dst_h)
    assert s_fill.left() >= 0 and s_fill.top() >= 0
    assert s_fill.right() < src_w and s_fill.bottom() < src_h
    assert s_fill.width() == src_w or s_fill.height() == src_h
    assert abs((s_fill.width() / s_fill.height()) - (dst_w / dst_h)) < 0.02


def test_render_media_overlay_fit_has_black_bars_and_fill_covers_corners(qapp):
    """Renderização de imagem 16:9 em tela 4:3: Ajustar tem faixas pretas e Preencher cobre 100%."""
    src_img = QImage(1600, 900, QImage.Format_ARGB32)
    src_img.fill(QColor("#22aa44"))
    w, h = 1024, 768

    # Ajustar -> topo (0,0) é faixa preta; centro é verde
    canvas_fit = QImage(w, h, QImage.Format_ARGB32)
    painter = QPainter(canvas_fit)
    render_overlay_box(
        painter, w, h,
        OverlayContent(tipo=OverlayType.IMAGE, titulo="teste", fit_mode="fit", media_pixmap=src_img),
    )
    painter.end()
    assert QColor(canvas_fit.pixel(0, 0)) == QColor(0, 0, 0)
    assert QColor(canvas_fit.pixel(w // 2, h // 2)) == QColor("#22aa44")

    # Preencher -> topo (0,0) e centro são verdes (cobre 100%)
    canvas_fill = QImage(w, h, QImage.Format_ARGB32)
    painter2 = QPainter(canvas_fill)
    render_overlay_box(
        painter2, w, h,
        OverlayContent(tipo=OverlayType.IMAGE, titulo="teste", fit_mode="fill", media_pixmap=src_img),
    )
    painter2.end()
    assert QColor(canvas_fill.pixel(0, 0)) == QColor("#22aa44")
    assert QColor(canvas_fill.pixel(w - 1, h - 1)) == QColor("#22aa44")


# ==============================================================================
# 5. OVERLAYS DE IMAGEM E VÍDEO NA PILHA DE CAMADAS E REGRAS DE ESC
# ==============================================================================


@pytest.mark.parametrize("overlay_type", [OverlayType.IMAGE, OverlayType.VIDEO])
def test_media_overlay_layer_stack_and_escape_rules(overlay_type):
    """Verifica regras de ESC para overlays de imagem e vídeo nas origens 'slides' e 'overlay'."""
    proj = ProjectionService()

    # Origem 1: 'overlay' (sem slide de base) -> ESC fecha overlay E encerra projeção
    proj.set_live(True, source="overlay")
    proj.show_overlay(OverlayContent(tipo=overlay_type, titulo="Mídia Teste"))
    assert proj.is_live is True
    assert proj.has_overlay is True

    handled = proj.handle_escape()
    assert handled is True
    assert proj.has_overlay is False
    assert proj.is_live is False

    # Origem 2: 'slides' (com apresentação na base) -> ESC fecha só overlay e volta ao slide!
    pres = Presentation(
        id=1, nome="Culto", arquivo_origem="c.pdf", criado_em="2026-12-01", total_slides=1,
        slides=[Slide(id=1, apresentacao_id=1, ordem=1, imagem_path="s1.jpg")],
    )
    proj.load_presentation(pres, start_index=0)
    proj.set_live(True, source="slides")
    proj.show_overlay(OverlayContent(tipo=overlay_type, titulo="Mídia Sobre Slide"))
    assert proj.has_overlay is True
    assert proj.projection_source == "slides"

    handled2 = proj.handle_escape()
    assert handled2 is True
    assert proj.has_overlay is False
    assert proj.is_live is True  # Continua ao vivo exibindo o slide de base!
    assert proj.get_current_slide() is not None


# ==============================================================================
# 6. MÁQUINA DE ESTADOS DO VÍDEO (BACKEND SIMULADO)
# ==============================================================================


def test_video_state_machine_play_pause_end_repeat_and_blackout_whiteout(qapp, tmp_path):
    """Testa play, pause, fim (hold/close/loop), repetir e tela preta/branca pausando e retomando."""
    set_custom_db_path(tmp_path / "video_fsm.db")
    run_migrations()

    proj = ProjectionService()
    settings = SettingsRepository()
    backend = FakeMediaBackend()
    ctrl = VideoPlaybackController(proj, settings, backend=backend)

    mp4 = _make_fake_mp4(tmp_path / "louvor.mp4")
    vid = VideoItem(id=1, nome="louvor", caminho=str(mp4), duracao_ms=60000)

    # 1. Play
    proj.set_live(True, source="overlay")
    assert ctrl.play_video(vid) is True
    assert ctrl.state == "playing"
    assert backend.state == "playing"
    assert proj.overlay is not None and proj.overlay.tipo == OverlayType.VIDEO

    # 2. Pause / Toggle
    ctrl.toggle_play_pause()
    assert ctrl.state == "paused"
    ctrl.toggle_play_pause()
    assert ctrl.state == "playing"

    # 3. Tela Preta (B) pausa e silencia; sair da tela preta retoma e desmuta
    proj.toggle_blackout()
    assert proj.is_blackout is True
    assert ctrl.paused_by_screen_effect is True
    assert backend.state == "paused"
    assert backend.muted is True

    proj.toggle_blackout()
    assert proj.is_blackout is False
    assert ctrl.paused_by_screen_effect is False
    assert backend.state == "playing"
    assert backend.muted is False

    # 4. Tela Branca (W) respeita mudo manual do usuário ao retomar
    ctrl.set_muted(True)
    proj.toggle_whiteout()
    assert backend.state == "paused"
    assert backend.muted is True
    proj.toggle_whiteout()
    assert backend.state == "playing"
    assert backend.muted is True  # Mudo manual do usuário preservado!
    ctrl.set_muted(False)

    # 5. Ao terminar: "hold" (padrão) mantém último quadro pausado
    ctrl.set_on_end_action(VIDEO_ON_END_HOLD)
    backend.end_of_media.emit()
    assert backend.state == "paused"
    assert proj.has_overlay is True

    # 6. Ao terminar: "loop" / Repetir volta para 0 e toca de novo
    ctrl.play()
    ctrl.set_repeat(True)
    backend.end_of_media.emit()
    assert 0 in backend.seek_calls
    assert backend.state == "playing"

    # 7. Ao terminar: "close" para o vídeo e fecha overlay (origem overlay encerra projeção)
    ctrl.set_repeat(False)
    ctrl.set_on_end_action(VIDEO_ON_END_CLOSE)
    backend.end_of_media.emit()
    assert backend.state == "stopped"
    assert proj.has_overlay is False
    assert proj.is_live is False


def test_settings_page_copy_videos_and_audio_device_locked_edit_save(qapp, tmp_path):
    """Novos campos de mídia/áudio em Configurações respeitam travamento, Editar, Salvar e Cancelar."""
    set_custom_db_path(tmp_path / "settings_media.db")
    run_migrations()
    settings = SettingsRepository()
    page = SettingsPage(settings)

    assert page.chk_copy_videos.isEnabled() is False
    assert page.combo_audio_output.isEnabled() is False
    assert page.chk_copy_videos.isChecked() is False

    # Editar -> alterar -> Cancelar restaura
    page.btn_edit.click()
    assert page.chk_copy_videos.isEnabled() is True
    assert page.combo_audio_output.isEnabled() is True
    page.chk_copy_videos.setChecked(True)
    assert page.has_unsaved_changes() is True
    page.btn_cancel.click()
    assert page.chk_copy_videos.isChecked() is False
    assert page.chk_copy_videos.isEnabled() is False

    # Editar -> alterar -> Salvar persiste
    page.btn_edit.click()
    page.chk_copy_videos.setChecked(True)
    with patch.object(QMessageBox, "information"):
        page.btn_save.click()
    assert settings.get(CONFIG_KEY_COPY_VIDEOS_ON_IMPORT) == "true"
    assert page.chk_copy_videos.isEnabled() is False
