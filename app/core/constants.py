"""Constantes do sistema TeleLy."""
from __future__ import annotations

APP_TITLE = "TeleLy - Projeção para Cultos e Eventos"
APP_VERSION = "0.1.0"
APP_AUTHOR = "Miquéias Teles"
APP_YEAR = "2026"
APP_CREDITS = f"Sistema desenvolvido por {APP_AUTHOR}, {APP_YEAR}.\nTodos os direitos reservados.\nTeleLy v{APP_VERSION}"

# Resolução de renderização recomendada para projeção Full HD
DEFAULT_PROJECTION_WIDTH = 1920
DEFAULT_PROJECTION_HEIGHT = 1080
DEFAULT_RENDER_DPI = 150  # DPI de renderização para boa nitidez em 1080p/4K

# Chaves de configuração padrão
CONFIG_KEY_PROJECTOR_SCREEN = "projector_screen_name"
CONFIG_KEY_BLACKOUT_COLOR = "blackout_color"
CONFIG_KEY_DEFAULT_DPI = "default_render_dpi"
CONFIG_KEY_ALWAYS_OPEN_TEST_WINDOW = "always_open_test_window"

# Configurações de tema de interface (Claro por padrão / Escuro alternável)
CONFIG_KEY_THEME_MODE = "theme_mode"
THEME_LIGHT = "light"
THEME_DARK = "dark"
DEFAULT_THEME_MODE = THEME_LIGHT

# Configurações de tamanho de fonte e fundo para Bíblia e Músicas
CONFIG_KEY_BIBLE_FONT_SIZE = "bible_font_size"
CONFIG_KEY_SONG_FONT_SIZE = "song_font_size"
CONFIG_KEY_BIBLE_BACKGROUND = "overlay_background_bible"
CONFIG_KEY_SONG_BACKGROUND = "overlay_background_song"

DEFAULT_BIBLE_FONT_SIZE = 42
DEFAULT_SONG_FONT_SIZE = 46
MIN_FONT_SIZE = 20
MAX_FONT_SIZE = 150
FONT_SIZE_STEP = 4

# Configurações das abas Imagens e Vídeos
CONFIG_KEY_IMAGE_FIT_MODE = "image_fit_mode"
CONFIG_KEY_VIDEO_FIT_MODE = "video_fit_mode"
CONFIG_KEY_COPY_VIDEOS_ON_IMPORT = "copy_videos_on_import"
CONFIG_KEY_AUDIO_OUTPUT_DEVICE = "audio_output_device_id"
CONFIG_KEY_VIDEO_ON_END = "video_on_end"
CONFIG_KEY_VIDEO_VOLUME = "video_volume"

MEDIA_FIT_MODE_CONTAIN = "fit"   # Ajustar (inteira com faixas pretas)
MEDIA_FIT_MODE_COVER = "fill"    # Preencher (cobre 100%, cortando bordas)

VIDEO_ON_END_HOLD = "hold"       # Manter último quadro (padrão)
VIDEO_ON_END_CLOSE = "close"     # Fechar ao terminar
VIDEO_ON_END_LOOP = "loop"       # Repetir ao terminar
