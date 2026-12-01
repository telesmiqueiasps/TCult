"""Serviço de consulta e projeção de textos bíblicos e histórico diário de leituras."""
from __future__ import annotations

import datetime
import logging
from typing import List, Optional

from app.db.repositories.bible_repo import BibleRepository
from app.db.repositories.bible_history_repo import BibleHistoryRepository
from app.models.bible import BibleVersion, BibleBook, BibleVerse, BibleHistoryEntry
from app.models.projection import OverlayContent, OverlayType
from app.services.projection_service import ProjectionService

logger = logging.getLogger("tcult.bible_service")


class BibleService:
    """Gerenciamento de versões, livros, capítulos, projeção de versículos e histórico."""

    def __init__(
        self,
        repo: Optional[BibleRepository] = None,
        projection_service: Optional[ProjectionService] = None,
        history_repo: Optional[BibleHistoryRepository] = None,
    ):
        self.repo = repo or BibleRepository()
        self.projection_service = projection_service
        self.history_repo = history_repo or BibleHistoryRepository()

    def list_versions(self) -> List[BibleVersion]:
        """Lista todas as versões/traduções instaladas."""
        return self.repo.list_versions()

    def get_version_by_sigla(self, sigla: str) -> Optional[BibleVersion]:
        """Obtém versão pela sigla (ex: ARA, NVI)."""
        return self.repo.get_version_by_sigla(sigla)

    def list_books(self, versao_id: int) -> List[BibleBook]:
        """Lista todos os livros bíblicos da versão informada."""
        return self.repo.list_books(versao_id)

    def find_book(self, versao_id: int, query: str) -> Optional[BibleBook]:
        """Localiza livro por nome ou abreviação (ex: 'Gn' ou 'Gênesis')."""
        return self.repo.find_book(versao_id, query)

    def get_chapters(self, livro_id: int) -> List[int]:
        """Retorna capítulos disponíveis do livro."""
        return self.repo.get_chapters(livro_id)

    def get_verses(self, livro_id: int, capitulo: int) -> List[BibleVerse]:
        """Retorna todos os versículos de um capítulo."""
        return self.repo.get_verses(livro_id, capitulo)

    def list_verses(self, livro_id: int, capitulo: int) -> List[BibleVerse]:
        """Alias para get_verses."""
        return self.get_verses(livro_id, capitulo)

    def get_verse(self, livro_id: int, capitulo: int, versiculo: int) -> Optional[BibleVerse]:
        """Retorna um versículo específico."""
        return self.repo.get_single_verse(livro_id, capitulo, versiculo)

    def get_alternating_verses(
        self,
        book_numero: int,
        capitulo: int,
        odd_version_id: int,
        even_version_id: int,
    ) -> List[BibleVerse]:
        """Retorna os versículos de um capítulo intercalando duas versões (ímpares vs pares)."""
        odd_book = self.repo.get_book_by_number(odd_version_id, book_numero)
        even_book = self.repo.get_book_by_number(even_version_id, book_numero)

        odd_verses = self.repo.get_verses(odd_book.id, capitulo) if (odd_book and odd_book.id) else []
        even_verses = self.repo.get_verses(even_book.id, capitulo) if (even_book and even_book.id) else []

        odd_map = {v.versiculo: v for v in odd_verses}
        even_map = {v.versiculo: v for v in even_verses}
        all_nums = sorted(set(odd_map.keys()) | set(even_map.keys()))

        merged: List[BibleVerse] = []
        for num in all_nums:
            if num % 2 == 1:
                verse = odd_map.get(num) or even_map.get(num)
            else:
                verse = even_map.get(num) or odd_map.get(num)
            if verse is not None:
                merged.append(verse)
        return merged

    def project_verses(
        self,
        verses: List[BibleVerse],
        role_label: Optional[str] = None,
    ) -> None:
        """Envia um ou mais versículos bíblicos (intervalo) para a camada sobreposta e salva no histórico."""
        if not verses:
            return

        verses_sorted = sorted(verses, key=lambda v: v.versiculo)
        first = verses_sorted[0]
        last = verses_sorted[-1]

        # 1. Registra no histórico do dia
        hoje = datetime.date.today().isoformat()
        try:
            versao_id = 1
            if first.versao_sigla:
                v = self.get_version_by_sigla(first.versao_sigla)
                if v and v.id:
                    versao_id = v.id

            self.history_repo.record_projection(
                data=hoje,
                versao_id=versao_id,
                livro_id=first.livro_id,
                capitulo=first.capitulo,
                versiculo_inicio=first.versiculo,
                versiculo_fim=last.versiculo,
            )
        except Exception as e:
            logger.warning("Falha ao registrar leitura no histórico bíblico: %s", e)

        # 2. Exibe no overlay
        if not self.projection_service:
            logger.warning("ProjectionService não configurado no BibleService.")
            return

        livro = first.livro_nome or "Bíblia"
        if first.versiculo == last.versiculo:
            ref = f"{livro} {first.capitulo}:{first.versiculo}"
        else:
            ref = f"{livro} {first.capitulo}:{first.versiculo}-{last.versiculo}"

        siglas: List[str] = []
        for v in verses_sorted:
            if v.versao_sigla:
                sigla = v.versao_sigla.strip(" ()")
                if sigla and sigla not in siglas:
                    siglas.append(sigla)
        if siglas:
            ref += f" ({' / '.join(siglas)})"

        # Cada versículo começa com o seu número seguido de espaço, sem aspas adicionadas
        corpo_linhas = [f"{v.versiculo} {v.texto.strip()}" for v in verses_sorted]
        corpo = "\n".join(corpo_linhas)

        overlay = OverlayContent(
            tipo=OverlayType.BIBLE,
            titulo=ref,
            corpo=corpo,
            referencia_opcional=None,
            subtitulo_topo=role_label,
        )
        self.projection_service.show_overlay(overlay)
        logger.info("Versículo projetado no overlay: %s", ref)

    def project_verse(
        self,
        verse: BibleVerse,
        role_label: Optional[str] = None,
    ) -> None:
        """Envia um versículo bíblico diretamente para a camada sobreposta (overlay) e salva no histórico."""
        self.project_verses([verse], role_label=role_label)

    def list_history_for_date(self, data: str) -> List[BibleHistoryEntry]:
        """Retorna as leituras registradas no histórico de uma data específica."""
        return self.history_repo.list_for_date(data)

    def clear_history_for_date(self, data: str) -> None:
        """Limpa o histórico de uma data específica."""
        self.history_repo.clear_date(data)

    def list_history_dates(self) -> List[str]:
        """Lista todas as datas com histórico de leitura."""
        return self.history_repo.list_all_dates()
