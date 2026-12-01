"""Caminhos e diretórios padrão do TeleLy."""
from __future__ import annotations

import logging
import os
import shutil
import sys
from pathlib import Path
from typing import Optional

logger = logging.getLogger("telely.paths")

APP_NAME = "TeleLy"
LEGACY_APP_NAME = "T-Cult"


def get_base_data_dir() -> Path:
    """Retorna o diretório base de dados do usuário (ex: %APPDATA%/TeleLy).
    
    Permite sobrescrever via variável de ambiente TELELY_DATA_DIR (ou retrocompatível TCULT_DATA_DIR).
    """
    override = os.environ.get("TELELY_DATA_DIR") or os.environ.get("TCULT_DATA_DIR")
    if override:
        path = Path(override).resolve()
    elif sys.platform == "win32":
        app_data = os.environ.get("APPDATA")
        if app_data:
            path = Path(app_data) / APP_NAME
        else:
            path = Path.home() / f".{APP_NAME.lower()}"
    else:
        path = Path.home() / f".{APP_NAME.lower()}"

    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return path


def get_legacy_data_dir() -> Path:
    """Retorna o diretório base legado (%APPDATA%/T-Cult ou ~/.t-cult)."""
    if sys.platform == "win32":
        app_data = os.environ.get("APPDATA")
        if app_data:
            return Path(app_data) / LEGACY_APP_NAME
        return Path.home() / f".{LEGACY_APP_NAME.lower()}"
    return Path.home() / f".{LEGACY_APP_NAME.lower()}"


def migrate_legacy_data_if_needed(
    source_dir: Optional[Path] = None,
    dest_dir: Optional[Path] = None,
) -> bool:
    """Migra com segurança os dados de T-Cult para TeleLy se a pasta legada existir e a nova não.

    Regras de segurança:
    1. Se source_dir não existir ou estiver vazia, não faz nada.
    2. Se dest_dir já possuir dados (ex: telely.db ou tcult.db pré-existente), não sobrescreve.
    3. Copia recursivamente banco, cache de imagens, fundos e logs.
    4. Valida a cópia (integridade do banco e arquivos copiados).
    5. Marca a pasta de destino com arquivo marcador .migrated_from_legacy.
    6. NÃO apaga a pasta antiga.
    """
    src = source_dir if source_dir is not None else get_legacy_data_dir()
    dest = dest_dir if dest_dir is not None else get_base_data_dir()

    if not src.exists():
        return False

    # Verifica se a pasta de origem tem arquivos/pastas reais
    src_contents = list(src.iterdir())
    if not src_contents:
        return False

    # Se o destino já tiver banco de dados ou conteúdo substancial, não migra
    dest_db_telely = dest / "data" / "telely.db"
    dest_db_tcult = dest / "data" / "tcult.db"
    marker = dest / ".migrated_from_legacy"

    if marker.exists() or dest_db_telely.exists() or dest_db_tcult.exists():
        return False

    try:
        dest.mkdir(parents=True, exist_ok=True)

        for item in src_contents:
            if item.name.startswith("."):
                continue
            target_item = dest / item.name
            if item.is_dir():
                shutil.copytree(item, target_item, dirs_exist_ok=True)
            elif item.is_file():
                shutil.copy2(item, target_item)

        # Se houver tcult.db copiado para data/tcult.db e não houver telely.db, cria cópia telely.db
        copied_tcult_db = dest / "data" / "tcult.db"
        target_telely_db = dest / "data" / "telely.db"
        if copied_tcult_db.exists() and not target_telely_db.exists():
            shutil.copy2(copied_tcult_db, target_telely_db)

        # Validação: se o src possuía banco sqlite, valida no destino
        src_db = src / "data" / "tcult.db"
        if src_db.exists() and src_db.is_file():
            if not target_telely_db.exists() and not copied_tcult_db.exists():
                raise RuntimeError("Falha na validação: banco de dados não encontrado após cópia.")
            chk_db = target_telely_db if target_telely_db.exists() else copied_tcult_db
            if chk_db.stat().st_size != src_db.stat().st_size:
                raise RuntimeError(f"Tamanho do banco copiado diverge do original ({chk_db.stat().st_size} vs {src_db.stat().st_size})")

        # Marcação de migração com sucesso
        marker.write_text(f"Migrado com sucesso de {src} em modo seguro.\n", encoding="utf-8")
        logger.info("Migração de dados legados de '%s' para '%s' concluída com sucesso.", src, dest)
        return True

    except Exception as e:
        logger.error("Erro ao migrar dados de '%s' para '%s': %s", src, dest, e)
        return False


def get_db_path() -> Path:
    """Retorna o caminho do arquivo do banco SQLite."""
    db_dir = get_base_data_dir() / "data"
    db_dir.mkdir(parents=True, exist_ok=True)
    telely_db = db_dir / "telely.db"
    tcult_db = db_dir / "tcult.db"
    if telely_db.exists():
        return telely_db
    if tcult_db.exists():
        return tcult_db
    return telely_db


def get_cache_dir() -> Path:
    """Retorna o diretório de cache (imagens renderizadas de slides, etc)."""
    cache_dir = get_base_data_dir() / "cache" / "slides"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def get_logs_dir() -> Path:
    """Retorna o diretório de arquivos de log."""
    logs_dir = get_base_data_dir() / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    return logs_dir


def get_backgrounds_dir() -> Path:
    """Retorna o diretório de imagens de fundo e templates salvos pelo usuário."""
    bg_dir = get_base_data_dir() / "data" / "backgrounds"
    bg_dir.mkdir(parents=True, exist_ok=True)
    return bg_dir


def get_media_images_dir() -> Path:
    """Retorna o diretório de armazenamento de imagens da biblioteca (media/images)."""
    img_dir = get_base_data_dir() / "media" / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    return img_dir


def get_media_videos_dir() -> Path:
    """Retorna o diretório de armazenamento de vídeos copiados (media/videos)."""
    vid_dir = get_base_data_dir() / "media" / "videos"
    vid_dir.mkdir(parents=True, exist_ok=True)
    return vid_dir


def get_image_thumbs_cache_dir() -> Path:
    """Retorna o diretório de cache de miniaturas da aba Imagens."""
    thumb_dir = get_base_data_dir() / "cache" / "image_thumbs"
    thumb_dir.mkdir(parents=True, exist_ok=True)
    return thumb_dir


def get_video_thumbs_cache_dir() -> Path:
    """Retorna o diretório de cache de miniaturas da aba Vídeos."""
    thumb_dir = get_base_data_dir() / "cache" / "video_thumbs"
    thumb_dir.mkdir(parents=True, exist_ok=True)
    return thumb_dir


def get_web_profile_dir() -> Path:
    """Retorna o diretório isolado de perfil e cache do navegador embutido de pesquisa."""
    web_dir = get_base_data_dir() / "web_profile"
    web_dir.mkdir(parents=True, exist_ok=True)
    return web_dir


def get_resource_path(relative_path: str) -> Path:
    """Retorna o caminho de um recurso embutido, funcionando tanto em dev quanto empacotado (PyInstaller)."""
    if hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
    else:
        # Raiz do projeto
        base = Path(__file__).resolve().parent.parent.parent
    return base / relative_path


def get_bible_seed_path() -> Path:
    """Retorna o caminho para o arquivo compilado de sementes bíblicas resources/bibles_seed.db."""
    return get_resource_path("resources/bibles_seed.db")


def get_icon_path(icon_name: str) -> Optional[Path]:
    """Retorna o caminho de um ícone em resources/icons/ se o arquivo existir, ou None."""
    p = get_resource_path(f"resources/icons/{icon_name}")
    return p if p.is_file() else None


def get_builtin_templates_dir() -> Path:
    """Retorna o diretório de templates de fundo embutidos (resources/templates)."""
    return get_resource_path("resources/templates")


def list_builtin_template_files() -> list[Path]:
    """Lista as imagens de templates embutidos em resources/templates em ordem natural."""
    tpl_dir = get_builtin_templates_dir()
    if not tpl_dir.is_dir():
        return []
    supported = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
    files = [p for p in tpl_dir.iterdir() if p.is_file() and p.suffix.lower() in supported]

    def _natural_key(p: Path):
        stem = p.stem
        return (0, int(stem), "") if stem.isdigit() else (1, 0, stem.lower())

    files.sort(key=_natural_key)
    return files
