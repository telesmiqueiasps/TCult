"""Modelos de dados para músicas, estrofes, repertório e cards de projeção."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, List


@dataclass
class SongStanza:
    """Estrofe, refrão ou ponte de uma música."""
    id: Optional[int]
    musica_id: int
    ordem: int
    tipo: str  # 'estrofe', 'refrão', 'ponte', etc.
    texto: str


@dataclass
class SongCard:
    """Card individual gerado para projeção de uma música (0 = título, 1..N = estrofes)."""
    ordem: int
    tipo: str  # 'titulo', 'estrofe', 'refrão', 'ponte'
    titulo: str
    corpo: str
    autor: Optional[str] = None
    referencia_opcional: Optional[str] = None


@dataclass
class Song:
    """Música para culto/louvor."""
    id: Optional[int]
    titulo: str
    autor: Optional[str] = None
    tom_opcional: Optional[str] = None
    criado_em: str = ""
    estrofes: list[SongStanza] | None = None


@dataclass
class RepertoireItem:
    """Item vinculado a um repertório de músicas do dia."""
    id: Optional[int]
    repertorio_id: int
    musica_id: int
    ordem: int
    musica: Optional[Song] = None
    tocada: bool = False


@dataclass
class SongPlayStat:
    """Estatística agregada de execuções de uma música em um período."""
    musica_id: int
    titulo: str
    autor: Optional[str]
    vezes_tocada: int
    ultima_data: str  # 'YYYY-MM-DD'


@dataclass
class Repertoire:
    """Repertório de músicas de uma data específica."""
    id: Optional[int]
    data: str  # Formato 'YYYY-MM-DD'
    nome: Optional[str] = None
    itens: List[RepertoireItem] | None = None
