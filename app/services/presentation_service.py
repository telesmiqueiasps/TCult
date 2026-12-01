"""Serviço de gerenciamento de apresentações e slides."""
from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import List, Optional

from app.core.paths import get_cache_dir
from app.db.repositories.presentation_repo import PresentationRepository
from app.models.presentation import Presentation, Slide

logger = logging.getLogger("tcult.presentation_service")


class PresentationService:
    """Regras de negócio de apresentações e seus arquivos de imagem."""

    def __init__(self, repo: Optional[PresentationRepository] = None):
        self.repo = repo or PresentationRepository()

    def list_presentations(self, search: str = "") -> List[Presentation]:
        """Lista todas as apresentações cadastradas."""
        return self.repo.list_all(search)

    def get_presentation(self, pres_id: int) -> Optional[Presentation]:
        """Retorna uma apresentação completa com seus slides."""
        return self.repo.get_by_id(pres_id)

    def rename_presentation(self, pres_id: int, new_name: str) -> None:
        """Renomeia uma apresentação."""
        if not new_name.strip():
            raise ValueError("O nome da apresentação não pode estar vazio.")
        self.repo.update_name(pres_id, new_name.strip())

    def delete_presentation(self, pres_id: int) -> None:
        """Exclui a apresentação do banco de dados e remove suas imagens do cache."""
        # Remove cache em disco
        cache_dir = get_cache_dir() / str(pres_id)
        if cache_dir.exists() and cache_dir.is_dir():
            try:
                shutil.rmtree(cache_dir)
            except Exception as e:
                logger.warning("Não foi possível excluir pasta de cache %s: %s", cache_dir, e)

        # Remove do banco
        self.repo.delete(pres_id)
        logger.info("Apresentação ID=%d excluída com sucesso.", pres_id)

    def reorder_slides(self, pres_id: int, slide_ids_in_order: List[int]) -> None:
        """Atualiza a ordenação dos slides."""
        self.repo.reorder_slides(pres_id, slide_ids_in_order)

    def set_slide_presented(self, slide_id: int, presented: bool) -> None:
        """Marca ou desmarca um slide como já apresentado/exibido."""
        self.repo.set_slide_presented(slide_id, presented)

    def clear_presentation_presented(self, pres_id: int) -> None:
        """Limpa todas as marcações de 'já apresentado' da apresentação."""
        self.repo.clear_presentation_presented(pres_id)

    def delete_slide(self, slide_id: int, image_path: Optional[str] = None) -> None:
        """Remove um slide individual e seu arquivo de imagem caso exista."""
        if image_path:
            p = Path(image_path)
            if p.exists():
                try:
                    p.unlink()
                except Exception as e:
                    logger.warning("Falha ao apagar imagem do slide %s: %s", image_path, e)

        self.repo.delete_slide(slide_id)
