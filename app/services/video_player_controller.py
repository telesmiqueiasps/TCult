"""Controlador de reprodução de vídeo (player único via Qt Multimedia + máquina de estados testável)."""
from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import QObject, QUrl, Signal

from app.core.constants import (
    CONFIG_KEY_AUDIO_OUTPUT_DEVICE,
    CONFIG_KEY_VIDEO_FIT_MODE,
    CONFIG_KEY_VIDEO_ON_END,
    CONFIG_KEY_VIDEO_VOLUME,
    MEDIA_FIT_MODE_CONTAIN,
    VIDEO_ON_END_CLOSE,
    VIDEO_ON_END_HOLD,
    VIDEO_ON_END_LOOP,
)
from app.db.repositories.settings_repo import SettingsRepository
from app.models.media import VideoItem
from app.models.projection import OverlayContent, OverlayType
from app.services.projection_service import ProjectionService

logger = logging.getLogger("telely.video_controller")


class QtMultimediaBackend(QObject):
    """Backend real baseado em Qt Multimedia: um único QMediaPlayer + QAudioOutput + QVideoSink."""

    position_changed = Signal(int)
    duration_changed = Signal(int)
    playback_state_changed = Signal(str)  # "stopped" | "playing" | "paused"
    end_of_media = Signal()
    frame_ready = Signal(object)          # QImage
    error_occurred = Signal(str)

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self._player = None
        self._audio_output = None
        self._video_sink = None
        self._available = False
        self._init_multimedia()

    def _init_multimedia(self) -> None:
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink

            self._player = QMediaPlayer(self)
            self._audio_output = QAudioOutput(self)
            self._video_sink = QVideoSink(self)

            self._player.setAudioOutput(self._audio_output)
            self._player.setVideoSink(self._video_sink)

            self._player.positionChanged.connect(self.position_changed.emit)
            self._player.durationChanged.connect(self.duration_changed.emit)
            self._player.playbackStateChanged.connect(self._on_qt_state_changed)
            self._player.mediaStatusChanged.connect(self._on_qt_media_status)
            self._player.errorOccurred.connect(self._on_qt_error)
            self._video_sink.videoFrameChanged.connect(self._on_qt_video_frame)
            self._available = True
        except Exception as e:
            logger.error("Falha ao inicializar Qt Multimedia: %s", e)
            self._available = False

    def _on_qt_state_changed(self, state) -> None:
        from PySide6.QtMultimedia import QMediaPlayer
        if state == QMediaPlayer.PlayingState:
            self.playback_state_changed.emit("playing")
        elif state == QMediaPlayer.PausedState:
            self.playback_state_changed.emit("paused")
        else:
            self.playback_state_changed.emit("stopped")

    def _on_qt_media_status(self, status) -> None:
        from PySide6.QtMultimedia import QMediaPlayer
        if status == QMediaPlayer.EndOfMedia:
            self.end_of_media.emit()

    def _on_qt_video_frame(self, frame) -> None:
        if frame and frame.isValid():
            img = frame.toImage()
            if not img.isNull():
                self.frame_ready.emit(img)

    def _on_qt_error(self, error, error_string: str) -> None:
        logger.warning("Erro QtMultimedia (%s): %s", error, error_string)
        self.error_occurred.emit(
            "Não foi possível reproduzir este vídeo. Verifique se o arquivo não está corrompido "
            "e se utiliza um codec suportado (recomendado: MP4 com vídeo H.264 e áudio AAC).\n"
            f"Detalhes técnicos: {error_string}"
        )

    def set_source(self, file_path: str) -> None:
        if self._available and self._player:
            self._player.setSource(QUrl.fromLocalFile(file_path))

    def play(self) -> None:
        if self._available and self._player:
            self._player.play()

    def pause(self) -> None:
        if self._available and self._player:
            self._player.pause()

    def stop(self) -> None:
        if self._available and self._player:
            self._player.stop()

    def seek(self, position_ms: int) -> None:
        if self._available and self._player:
            self._player.setPosition(max(0, int(position_ms)))

    def set_volume(self, volume_0_100: int) -> None:
        if self._available and self._audio_output:
            clamped = max(0, min(100, int(volume_0_100)))
            self._audio_output.setVolume(clamped / 100.0)

    def set_muted(self, muted: bool) -> None:
        if self._available and self._audio_output:
            self._audio_output.setMuted(bool(muted))

    def set_audio_device(self, device_id: str) -> None:
        if not (self._available and self._audio_output):
            return
        try:
            from PySide6.QtMultimedia import QMediaDevices

            if not device_id:
                self._audio_output.setDevice(QMediaDevices.defaultAudioOutput())
                return

            for dev in QMediaDevices.audioOutputs():
                if bytes(dev.id()).decode("utf-8", errors="ignore") == device_id:
                    self._audio_output.setDevice(dev)
                    return

            self._audio_output.setDevice(QMediaDevices.defaultAudioOutput())
        except Exception as e:
            logger.warning("Não foi possível trocar dispositivo de áudio: %s", e)


class VideoPlaybackController(QObject):
    """Gerencia o estado de reprodução do vídeo único, integração com overlay e efeitos B/W."""

    position_changed = Signal(int)
    duration_changed = Signal(int)
    playback_state_changed = Signal(str)  # "stopped" | "playing" | "paused"
    video_changed = Signal(object)        # VideoItem | None
    error_occurred = Signal(str)

    def __init__(
        self,
        projection_service: ProjectionService,
        settings_repo: Optional[SettingsRepository] = None,
        backend: Optional[object] = None,
        parent: Optional[QObject] = None,
    ):
        super().__init__(parent)
        self.projection_service = projection_service
        self.settings_repo = settings_repo or SettingsRepository()
        self.backend = backend if backend is not None else QtMultimediaBackend(self)

        self._current_video: Optional[VideoItem] = None
        self._state: str = "stopped"
        self._fit_mode: str = self.settings_repo.get(CONFIG_KEY_VIDEO_FIT_MODE, MEDIA_FIT_MODE_CONTAIN)
        self._on_end_action: str = self.settings_repo.get(CONFIG_KEY_VIDEO_ON_END, VIDEO_ON_END_HOLD)
        self._repeat: bool = (self._on_end_action == VIDEO_ON_END_LOOP)
        self._user_muted: bool = False
        self._paused_by_screen_effect: bool = False

        try:
            self._volume: int = int(self.settings_repo.get(CONFIG_KEY_VIDEO_VOLUME, "100"))
        except ValueError:
            self._volume = 100

        self.backend.set_volume(self._volume)
        self.backend.set_muted(self._user_muted)
        saved_audio = self.settings_repo.get(CONFIG_KEY_AUDIO_OUTPUT_DEVICE, "")
        self.backend.set_audio_device(saved_audio)

        self._connect_signals()

    def _connect_signals(self) -> None:
        self.backend.position_changed.connect(self.position_changed.emit)
        self.backend.duration_changed.connect(self.duration_changed.emit)
        self.backend.playback_state_changed.connect(self._on_backend_state_changed)
        self.backend.end_of_media.connect(self._on_end_of_media)
        self.backend.frame_ready.connect(self._on_frame_ready)
        self.backend.error_occurred.connect(self._on_backend_error)

        self.projection_service.overlay_changed.connect(self._on_overlay_changed)
        self.projection_service.projection_toggled.connect(self._on_projection_toggled)
        self.projection_service.blackout_toggled.connect(lambda _: self._sync_screen_effects())
        self.projection_service.whiteout_toggled.connect(lambda _: self._sync_screen_effects())

    @property
    def current_video(self) -> Optional[VideoItem]:
        return self._current_video

    @property
    def state(self) -> str:
        return self._state

    @property
    def fit_mode(self) -> str:
        return self._fit_mode

    @property
    def on_end_action(self) -> str:
        return self._on_end_action

    @property
    def is_repeat(self) -> bool:
        return self._repeat

    @property
    def volume(self) -> int:
        return self._volume

    @property
    def is_muted(self) -> bool:
        return self._user_muted

    @property
    def paused_by_screen_effect(self) -> bool:
        return self._paused_by_screen_effect

    def play_video(self, video_item: VideoItem, fit_mode: Optional[str] = None) -> bool:
        """Carrega e projeta o vídeo no telão como overlay de camada única."""
        if not video_item.exists:
            self.error_occurred.emit(
                f"O arquivo do vídeo '{video_item.nome}' não foi encontrado em:\n{video_item.caminho}"
            )
            return False

        if fit_mode:
            self._fit_mode = fit_mode

        self._current_video = video_item
        self._paused_by_screen_effect = False
        self.projection_service.clear_video_frame()

        overlay = OverlayContent(
            tipo=OverlayType.VIDEO,
            titulo=video_item.nome,
            corpo="",
            media_path=video_item.caminho,
            fit_mode=self._fit_mode,
        )
        self.projection_service.show_overlay(overlay)

        self.backend.stop()
        self.backend.set_source(video_item.caminho)
        self.backend.set_volume(self._volume)

        # Se a tela já estiver em blackout/whiteout, carrega pausado e silenciado
        if self.projection_service.is_blackout or self.projection_service.is_whiteout:
            self._paused_by_screen_effect = True
            self.backend.set_muted(True)
            self.backend.pause()
        else:
            self.backend.set_muted(self._user_muted)
            self.backend.play()

        self.video_changed.emit(self._current_video)
        return True

    def play(self) -> None:
        if self._current_video is None:
            return
        self._paused_by_screen_effect = False
        self.backend.set_muted(self._user_muted)
        self.backend.play()

    def pause(self) -> None:
        self._paused_by_screen_effect = False
        self.backend.pause()

    def toggle_play_pause(self) -> None:
        if self._state == "playing":
            self.pause()
        elif self._current_video is not None:
            self.play()

    def stop(self) -> None:
        self._paused_by_screen_effect = False
        self.backend.stop()
        self.projection_service.clear_video_frame()
        if self._state != "stopped":
            self._state = "stopped"
            self.playback_state_changed.emit("stopped")

    def seek(self, position_ms: int) -> None:
        self.backend.seek(position_ms)

    def set_volume(self, volume_0_100: int) -> None:
        self._volume = max(0, min(100, int(volume_0_100)))
        self.settings_repo.set(CONFIG_KEY_VIDEO_VOLUME, str(self._volume))
        self.backend.set_volume(self._volume)

    def set_muted(self, muted: bool) -> None:
        self._user_muted = bool(muted)
        if not self._paused_by_screen_effect:
            self.backend.set_muted(self._user_muted)

    def set_audio_device(self, device_id: str) -> None:
        self.backend.set_audio_device(device_id)

    def set_fit_mode(self, fit_mode: str) -> None:
        self._fit_mode = fit_mode
        self.settings_repo.set(CONFIG_KEY_VIDEO_FIT_MODE, fit_mode)
        ov = self.projection_service.overlay
        if ov and ov.tipo == OverlayType.VIDEO:
            updated = OverlayContent(
                tipo=OverlayType.VIDEO,
                titulo=ov.titulo,
                corpo=ov.corpo,
                referencia_opcional=ov.referencia_opcional,
                media_path=ov.media_path,
                fit_mode=fit_mode,
                media_pixmap=ov.media_pixmap,
            )
            self.projection_service.show_overlay(updated)

    def set_on_end_action(self, action: str) -> None:
        if action not in (VIDEO_ON_END_HOLD, VIDEO_ON_END_CLOSE, VIDEO_ON_END_LOOP):
            action = VIDEO_ON_END_HOLD
        self._on_end_action = action
        self._repeat = (action == VIDEO_ON_END_LOOP)
        self.settings_repo.set(CONFIG_KEY_VIDEO_ON_END, action)

    def set_repeat(self, enabled: bool) -> None:
        self._repeat = bool(enabled)
        if enabled:
            self._on_end_action = VIDEO_ON_END_LOOP
        elif self._on_end_action == VIDEO_ON_END_LOOP:
            self._on_end_action = VIDEO_ON_END_HOLD
        self.settings_repo.set(CONFIG_KEY_VIDEO_ON_END, self._on_end_action)

    # ---------------- CALLBACKS INTERNOS ----------------
    def _on_backend_state_changed(self, state: str) -> None:
        self._state = state
        self.playback_state_changed.emit(state)

    def _on_frame_ready(self, frame) -> None:
        self.projection_service.set_video_frame(frame)

    def _on_end_of_media(self) -> None:
        if self._repeat or self._on_end_action == VIDEO_ON_END_LOOP:
            self.backend.seek(0)
            self.backend.play()
        elif self._on_end_action == VIDEO_ON_END_CLOSE:
            self.stop()
            self.projection_service.handle_escape()
        else:
            # Padrão: manter último quadro congelado na tela
            self.backend.pause()

    def _sync_screen_effects(self) -> None:
        """Pausa e silencia o vídeo durante tela preta (B) / branca (W) e retoma ao sair."""
        effect_active = self.projection_service.is_blackout or self.projection_service.is_whiteout
        if effect_active:
            if self._state == "playing":
                self._paused_by_screen_effect = True
                self.backend.set_muted(True)
                self.backend.pause()
        else:
            if self._paused_by_screen_effect:
                self._paused_by_screen_effect = False
                self.backend.set_muted(self._user_muted)
                ov = self.projection_service.overlay
                if ov and ov.tipo == OverlayType.VIDEO:
                    self.backend.play()

    def _on_overlay_changed(self, overlay) -> None:
        if overlay is None or overlay.tipo != OverlayType.VIDEO:
            if self._state != "stopped":
                self.stop()
            if self._current_video is not None:
                self._current_video = None
                self.video_changed.emit(None)

    def _on_projection_toggled(self, is_live: bool) -> None:
        if not is_live and self._state != "stopped":
            self.stop()

    def _on_backend_error(self, msg: str) -> None:
        self.stop()
        self.error_occurred.emit(msg)
