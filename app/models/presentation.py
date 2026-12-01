"""Modelos de dados para apresentações e slides."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class Slide:
    """Representa um slide individual dentro de uma apresentação."""
    id: Optional[int]
    apresentacao_id: int
    ordem: int
    imagem_path: str
    titulo_opcional: Optional[str] = None
    apresentado: bool = False


@dataclass
class Presentation:
    """Representa uma apresentação importada de PDF ou criada no sistema."""
    id: Optional[int]
    nome: str
    arquivo_origem: Optional[str]
    criado_em: str
    total_slides: int = 0
    slides: list[Slide] | None = None
