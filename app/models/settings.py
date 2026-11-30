"""Modelos de configurações do sistema."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Setting:
    """Configuração chave-valor persistida no banco."""
    chave: str
    valor: str
