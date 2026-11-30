"""Modelos de dados para versões, livros, versículos e histórico da Bíblia."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class BibleVersion:
    """Versão/Tradução bíblica (ex: ARA, NVI, ARC)."""
    id: Optional[int]
    nome: str
    sigla: str
    idioma: str = "pt-BR"
    embutida: int = 0
    licenca: Optional[str] = None


@dataclass
class BibleBook:
    """Livro bíblico (ex: Gênesis, Salmos, João)."""
    id: Optional[int]
    versao_id: int
    numero: int
    nome: str
    abreviacao: str
    testamento: str  # 'VT' ou 'NT'


@dataclass
class BibleVerse:
    """Versículo bíblico individual."""
    id: Optional[int]
    livro_id: int
    capitulo: int
    versiculo: int
    texto: str
    # Campos auxiliares para exibição fácil
    livro_nome: Optional[str] = None
    versao_sigla: Optional[str] = None


@dataclass
class BibleHistoryEntry:
    """Registro de leitura bíblica projetada no dia."""
    id: Optional[int]
    data: str  # 'YYYY-MM-DD'
    versao_id: int
    livro_id: int
    capitulo: int
    versiculo_inicio: int
    versiculo_fim: int
    projetado_em: str  # ISO timestamp
    livro_nome: Optional[str] = None
    versao_sigla: Optional[str] = None
    texto_preview: Optional[str] = None
