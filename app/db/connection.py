"""Gerenciador de conexão com o banco de dados SQLite."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Optional
from app.core.paths import get_db_path

_current_db_path: Optional[Path] = None


def set_custom_db_path(path: Path) -> None:
    """Define um caminho de banco de dados customizado (para testes ou isolamento)."""
    global _current_db_path
    _current_db_path = path


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Abre uma nova conexão com o SQLite configurada com chaves estrangeiras e Row factory."""
    target_path = db_path or _current_db_path or get_db_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(target_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn
