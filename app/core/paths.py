"""Caminhos e diretórios padrão do T-Cult."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

APP_NAME = "T-Cult"


def get_base_data_dir() -> Path:
    """Retorna o diretório base de dados do usuário (ex: %APPDATA%/T-Cult).
    
    Permite sobrescrever via variável de ambiente TCULT_DATA_DIR (útil para testes e modo portátil).
    """
    override = os.environ.get("TCULT_DATA_DIR")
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

    path.mkdir(parents=True, exist_ok=True)
    return path


def get_db_path() -> Path:
    """Retorna o caminho do arquivo do banco SQLite."""
    db_dir = get_base_data_dir() / "data"
    db_dir.mkdir(parents=True, exist_ok=True)
    return db_dir / "tcult.db"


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
