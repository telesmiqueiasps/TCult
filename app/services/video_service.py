"""Serviço de gerenciamento da biblioteca de vídeos, validação e extração assíncrona de miniaturas."""
from __future__ import annotations

import logging
import shutil
import uuid
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, QObject, QSize, QTimer, QUrl, Signal
from PySide6.QtGui import QImage

from app.core.constants import CONFIG_KEY_COPY_VIDEOS_ON_IMPORT
from app.core.paths import get_media_videos_dir, get_video_thumbs_cache_dir
from app.db.repositories.settings_repo import SettingsRepository
from app.db.repositories.video_repo import VideoRepository
from app.models.media import VideoItem

logger = logging.getLogger("telely.video_service")

SUPPORTED_VIDEO_EXTENSIONS = {".mp4", ".mov"}
_MP4_MOV_ATOMS = (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip", b"pnot")


def validate_video_file(path: str | Path) -> None:
    """Valida existência, extensão suportada e cabeçalho básico do container MP4/MOV."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Arquivo de vídeo não encontrado: {p}")
    if p.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
        raise ValueError(
            f"Formato de vídeo não suportado: '{p.suffix}'. Use MP4 (H.264 + AAC recomendado) ou MOV."
        )
    size = p.stat().st_size
    if size < 16:
        raise ValueError(f"O arquivo '{p.name}' está vazio ou corrompido.")
    try:
        with open(p, "rb") as f:
            header = f.read(64)
        if not any(atom in header for atom in _MP4_MOV_ATOMS):
            raise ValueError(
                f"O arquivo '{p.name}' não parece ser um vídeo MP4/MOV válido ou está corrompido."
            )
    except OSError as e:
        raise ValueError(f"Não foi possível ler o arquivo '{p.name}': {e}") from e


class VideoService:
    """Regras de negócio para a biblioteca de vídeos."""

    def __init__(
        self,
        repo: Optional[VideoRepository] = None,
        settings_repo: Optional[SettingsRepository] = None,
    ):
        self.repo = repo or VideoRepository()
        self.settings_repo = settings_repo or SettingsRepository()

    @staticmethod
    def is_supported_file(path: str | Path) -> bool:
        p = Path(path)
        return p.is_file() and p.suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS

    def should_copy_on_import(self) -> bool:
        return self.settings_repo.get(CONFIG_KEY_COPY_VIDEOS_ON_IMPORT, "false").lower() == "true"

    def list_videos(self, search: str = "") -> List[VideoItem]:
        return self.repo.list_all(search)

    def get_video(self, video_id: int) -> Optional[VideoItem]:
        return self.repo.get_by_id(video_id)

    def get_thumbnail_path(self, video_id: int) -> Path:
        return get_video_thumbs_cache_dir() / f"vthumb_{video_id}.jpg"

    def import_video(self, source_path: str | Path, copy_override: Optional[bool] = None) -> VideoItem:
        """Valida e cadastra um vídeo na biblioteca (sem copiar por padrão, salvo opção em Configurações)."""
        src = Path(source_path)
        validate_video_file(src)

        do_copy = self.should_copy_on_import() if copy_override is None else copy_override
        stored_path = src

        if do_copy:
            dest_dir = get_media_videos_dir()
            safe_name = f"vid_{uuid.uuid4().hex[:8]}_{src.name}"
            dest_path = dest_dir / safe_name
            shutil.copy2(src, dest_path)
            stored_path = dest_path

        display_name = src.stem
        vid_id = self.repo.add(
            nome=display_name,
            caminho=str(stored_path),
            duracao_ms=0,
            thumb_path=None,
        )
        created = self.repo.get_by_id(vid_id)
        logger.info("Vídeo importado: ID=%d, nome='%s', caminho='%s' (copiado=%s)", vid_id, display_name, stored_path, do_copy)
        return created or VideoItem(id=vid_id, nome=display_name, caminho=str(stored_path))

    def relocate_video(self, video_id: int, new_path: str | Path) -> VideoItem:
        """Atualiza o caminho de um vídeo cujo arquivo original foi movido/removido."""
        src = Path(new_path)
        validate_video_file(src)
        self.repo.update_path(video_id, str(src))
        updated = self.repo.get_by_id(video_id)
        if not updated:
            raise ValueError("Vídeo não encontrado no banco de dados.")
        return updated

    def update_metadata(self, video_id: int, duracao_ms: int, thumb_path: Optional[str] = None) -> None:
        self.repo.update_metadata(video_id, duracao_ms, thumb_path)

    def delete_video(self, video_id: int) -> None:
        """Remove vídeo da biblioteca e sua miniatura em cache.
        Apaga o arquivo de vídeo APENAS se for uma cópia interna dentro de media/videos.
        """
        item = self.repo.get_by_id(video_id)
        if item and item.caminho:
            p = Path(item.caminho)
            try:
                media_dir = get_media_videos_dir().resolve()
                if p.exists() and p.is_file() and media_dir in p.resolve().parents:
                    p.unlink()
            except Exception as e:
                logger.warning("Não foi possível apagar cópia interna do vídeo %s: %s", p, e)

        thumb_file = Path(item.thumb_path) if (item and item.thumb_path) else self.get_thumbnail_path(video_id)
        if thumb_file.is_file():
            try:
                thumb_file.unlink()
            except Exception as e:
                logger.warning("Não foi possível apagar miniatura de vídeo %s: %s", thumb_file, e)

        self.repo.delete(video_id)
        logger.info("Vídeo ID=%d removido da biblioteca.", video_id)


class VideoThumbnailExtractor(QObject):
    """Extrai miniatura (~1s ou primeiro quadro) e duração em segundo plano via QMediaPlayer silencioso."""

    thumbnail_ready = Signal(int, int, str)  # (video_id, duration_ms, thumb_path)

    def __init__(self, video_service: VideoService, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.video_service = video_service
        self._queue: List[VideoItem] = []
        self._current_item: Optional[VideoItem] = None
        self._captured: bool = False
        self._duration_ms: int = 0
        self._seek_done: bool = False

        self._player = None
        self._sink = None
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.timeout.connect(self._on_timeout)

    def _ensure_player(self) -> bool:
        if self._player is not None:
            return True
        try:
            from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
            self._player = QMediaPlayer(self)
            self._sink = QVideoSink(self)
            self._player.setVideoSink(self._sink)
            # Sem QAudioOutput -> 100% silencioso!
            self._player.durationChanged.connect(self._on_duration_changed)
            self._player.mediaStatusChanged.connect(self._on_media_status_changed)
            self._player.errorOccurred.connect(self._on_error)
            self._sink.videoFrameChanged.connect(self._on_frame)
            return True
        except Exception as e:
            logger.warning("QtMultimedia indisponível para extração de miniaturas: %s", e)
            return False

    def enqueue(self, item: VideoItem) -> None:
        if not item.exists or item.id is None:
            return
        if any(q.id == item.id for q in self._queue):
            return
        if self._current_item and self._current_item.id == item.id:
            return
        self._queue.append(item)
        if self._current_item is None:
            self._process_next()

    def _process_next(self) -> None:
        if not self._queue:
            self._current_item = None
            return
        if not self._ensure_player():
            self._queue.clear()
            self._current_item = None
            return

        self._current_item = self._queue.pop(0)
        self._captured = False
        self._duration_ms = self._current_item.duracao_ms or 0
        self._seek_done = False

        self._player.stop()
        self._player.setSource(QUrl.fromLocalFile(self._current_item.caminho))
        self._player.play()
        self._timeout.start(4000)

    def _on_duration_changed(self, duration: int) -> None:
        if duration > 0:
            self._duration_ms = duration

    def _on_media_status_changed(self, status) -> None:
        from PySide6.QtMultimedia import QMediaPlayer
        if status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia) and not self._seek_done:
            self._seek_done = True
            if self._duration_ms > 1500:
                self._player.setPosition(1000)

    def _on_frame(self, frame) -> None:
        if self._captured or self._current_item is None:
            return
        if not frame or not frame.isValid():
            return
        img: QImage = frame.toImage()
        if img.isNull():
            return

        self._captured = True
        self._timeout.stop()
        scaled = img.scaled(QSize(220, 140), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        thumb_path = self.video_service.get_thumbnail_path(self._current_item.id)
        thumb_path.parent.mkdir(parents=True, exist_ok=True)
        saved_path = str(thumb_path) if scaled.save(str(thumb_path), "JPG", 85) else ""

        vid_id = self._current_item.id
        dur = self._duration_ms
        self._player.stop()
        if vid_id is not None:
            self.video_service.update_metadata(vid_id, dur, saved_path or None)
            self.thumbnail_ready.emit(vid_id, dur, saved_path)

        QTimer.singleShot(50, self._process_next)

    def _on_error(self, *args) -> None:
        self._timeout.stop()
        if self._player:
            self._player.stop()
        QTimer.singleShot(50, self._process_next)

    def _on_timeout(self) -> None:
        if self._current_item and self._current_item.id is not None and self._duration_ms > 0:
            self.video_service.update_metadata(self._current_item.id, self._duration_ms)
            self.thumbnail_ready.emit(self._current_item.id, self._duration_ms, "")
        if self._player:
            self._player.stop()
        QTimer.singleShot(50, self._process_next)

    def stop(self) -> None:
        self._timeout.stop()
        self._queue.clear()
        self._current_item = None
        if self._player:
            self._player.stop()
