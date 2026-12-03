"""Serviço de gerenciamento de músicas, repertório do dia e cards navegáveis de projeção."""
from __future__ import annotations

import datetime
import logging
from typing import List, Optional, Tuple

from app.db.repositories.song_repo import SongRepository
from app.db.repositories.repertoire_repo import RepertoireRepository
from app.models.song import Song, SongStanza, SongCard, Repertoire, RepertoireItem, SongPlayStat
from app.models.projection import OverlayContent, OverlayType
from app.services.projection_service import ProjectionService

logger = logging.getLogger("tcult.song_service")


class SongService:
    """Gerenciamento de músicas, repertórios diários e projeção de cards."""

    def __init__(
        self,
        repo: Optional[SongRepository] = None,
        projection_service: Optional[ProjectionService] = None,
        repertoire_repo: Optional[RepertoireRepository] = None,
    ):
        self.repo = repo or SongRepository()
        self.projection_service = projection_service
        self.repertoire_repo = repertoire_repo or RepertoireRepository()

    # ---------------- CATÁLOGO DE MÚSICAS ----------------
    def list_songs(self, search: str = "", artist: Optional[str] = None) -> List[Song]:
        """Lista todas as músicas do catálogo com busca textual e filtro opcional por artista."""
        return self.repo.list_all(search, artist=artist)

    def list_artists(self) -> List[str]:
        """Lista os artistas distintos cadastrados no catálogo."""
        return self.repo.list_artists()

    def has_songs_without_artist(self) -> bool:
        """Indica se existem músicas sem artista definido."""
        return self.repo.has_songs_without_artist()

    def get_song(self, song_id: int) -> Optional[Song]:
        """Recupera uma música e todas as suas estrofes."""
        return self.repo.get_by_id(song_id)

    def _parse_stanzas(
        self, song_id: int, estrofes_texto: List[str | Tuple[str, str]]
    ) -> List[SongStanza]:
        """Auxiliar para converter lista de textos ou tuplas em SongStanza com ordem."""
        stanzas = []
        for i, item in enumerate(estrofes_texto, start=1):
            if isinstance(item, tuple):
                tipo, texto = item
            else:
                texto = item.strip()
                lower_text = texto.lower()
                if lower_text.startswith("refrão") or "[refrão]" in lower_text[:15]:
                    tipo = "refrão"
                elif lower_text.startswith("ponte") or "[ponte]" in lower_text[:15]:
                    tipo = "ponte"
                else:
                    tipo = "estrofe"

            if texto.strip():
                stanzas.append(
                    SongStanza(
                        id=None,
                        musica_id=song_id,
                        ordem=i,
                        tipo=tipo,
                        texto=texto.strip(),
                    )
                )
        return stanzas

    def create_song(
        self,
        titulo: str,
        autor: Optional[str] = None,
        tom: Optional[str] = None,
        estrofes_texto: Optional[List[str | Tuple[str, str]]] = None,
    ) -> int:
        """Cadastra uma música e suas estrofes (suporta texto puro ou tuplas (tipo, texto))."""
        song_id = self.repo.create(titulo.strip(), autor, tom)
        if estrofes_texto:
            stanzas = self._parse_stanzas(song_id, estrofes_texto)
            self.repo.add_stanzas(stanzas)
        return song_id

    def update_song(
        self,
        song_id: int,
        titulo: str,
        autor: Optional[str] = None,
        tom: Optional[str] = None,
        estrofes_texto: Optional[List[str | Tuple[str, str]]] = None,
    ) -> None:
        """Atualiza os dados de uma música e refaz a lista de estrofes."""
        self.repo.update(song_id, titulo.strip(), autor, tom)
        if estrofes_texto is not None:
            stanzas = self._parse_stanzas(song_id, estrofes_texto)
            self.repo.replace_stanzas(song_id, stanzas)

    def count_repertoire_appearances(self, song_id: int) -> int:
        """Retorna em quantos repertórios distintos a música está incluída."""
        return self.repo.count_repertoire_appearances(song_id)

    def is_song_projected(self, song_id: int) -> bool:
        """Verifica se a música está em projeção no momento."""
        if not self.projection_service or not self.projection_service.overlay:
            return False
        overlay = self.projection_service.overlay
        if overlay.tipo != OverlayType.SONG:
            return False

        song = self.get_song(song_id)
        if not song:
            return False
        return song.titulo.strip().upper() in overlay.titulo.strip().upper()

    def find_duplicate(self, titulo: str, autor: Optional[str] = None) -> Optional[Song]:
        """Verifica se já existe música com o mesmo título e autor no catálogo."""
        return self.repo.find_by_title_and_author(titulo, autor)

    def delete_song(self, song_id: int) -> bool:
        """Remove a música do catálogo e em cascata de repertórios e estrofes."""
        if self.is_song_projected(song_id):
            return False
        self.repo.delete(song_id)
        return True

    # ---------------- REPERTÓRIO DO DIA ----------------
    def get_today_repertoire(self) -> Repertoire:
        """Retorna ou cria o repertório de hoje (formato 'YYYY-MM-DD')."""
        hoje = datetime.date.today().isoformat()
        return self.repertoire_repo.get_or_create_for_date(hoje)

    def get_repertoire_for_date(self, data: str) -> Repertoire:
        """Retorna ou cria o repertório de uma data informada."""
        return self.repertoire_repo.get_or_create_for_date(data)

    def list_repertoire_dates(self) -> List[str]:
        """Lista as datas com repertório cadastrado."""
        return self.repertoire_repo.list_all_dates()

    def add_song_to_repertoire(self, repertorio_id: int, musica_id: int) -> int:
        """Adiciona música ao repertório."""
        return self.repertoire_repo.add_song(repertorio_id, musica_id)

    def remove_from_repertoire(self, item_id: int) -> None:
        """Remove música do repertório."""
        self.repertoire_repo.remove_item(item_id)

    def reorder_repertoire(self, repertorio_id: int, item_ids_in_order: List[int]) -> None:
        """Reordena os itens de um repertório."""
        self.repertoire_repo.reorder_items(repertorio_id, item_ids_in_order)

    def clear_repertoire(self, repertorio_id: int) -> None:
        """Limpa todas as músicas do repertório."""
        self.repertoire_repo.clear_repertoire(repertorio_id)

    def copy_repertoire_to_today(self, source_date: str) -> Repertoire:
        """Copia repertório de uma data anterior para a data de hoje."""
        hoje = datetime.date.today().isoformat()
        return self.repertoire_repo.copy_repertoire(source_date, hoje)

    def set_repertoire_item_played(self, item_id: int, played: bool) -> None:
        """Marca ou desmarca um item do repertório como tocado."""
        self.repertoire_repo.set_item_played(item_id, played)

    def get_played_stats(self, year: int, month: Optional[int] = None) -> List[SongPlayStat]:
        """Retorna estatísticas das músicas mais tocadas no ano ou mês/ano informado."""
        return self.repertoire_repo.get_played_stats(year, month=month)

    def list_played_years(self) -> List[int]:
        """Retorna os anos que possuem registros de músicas tocadas."""
        return self.repertoire_repo.list_played_years()

    # ---------------- CARDS NAVEGÁVEIS E PROJEÇÃO ----------------
    def generate_song_cards(self, song: Song) -> List[SongCard]:
        """Gera a sequência completa de cards para projeção da música."""
        cards: List[SongCard] = []

        # Card 0: Título
        cards.append(
            SongCard(
                ordem=0,
                tipo="titulo",
                titulo=song.titulo.upper(),
                corpo=f"Autor: {song.autor}" if song.autor else "",
                autor=song.autor,
                referencia_opcional="TÍTULO",
            )
        )

        # Cards das estrofes
        for s in (song.estrofes or []):
            cards.append(
                SongCard(
                    ordem=s.ordem,
                    tipo=s.tipo,
                    titulo=song.titulo.upper(),
                    corpo=s.texto,
                    autor=song.autor,
                    referencia_opcional=None,
                )
            )

        return cards

    def project_card(self, song: Song, card: SongCard) -> None:
        """Envia o card selecionado para o projetor via camada de overlay."""
        if not self.projection_service:
            logger.warning("ProjectionService não configurado no SongService.")
            return

        overlay = OverlayContent(
            tipo=OverlayType.SONG,
            titulo=song.titulo.upper(),
            corpo=card.corpo,
            referencia_opcional=f"{card.tipo.capitalize()} #{card.ordem}" if card.tipo != "titulo" else None,
        )
        self.projection_service.show_overlay(overlay)
