"""Serviço de importação e renderização de apresentações em PDF usando PyMuPDF."""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Callable, List, Optional

from PySide6.QtCore import QObject, QThread, Signal

from app.core.constants import DEFAULT_RENDER_DPI
from app.core.paths import get_cache_dir
from app.db.repositories.presentation_repo import PresentationRepository
from app.models.presentation import Slide

logger = logging.getLogger("tcult.pdf_service")


class PdfImportError(Exception):
    """Exceção levantada em falhas controladas de importação de PDF."""
    pass


class PdfService:
    """Processamento de PDFs e geração de slides em imagem."""

    def __init__(self, repo: Optional[PresentationRepository] = None):
        self.repo = repo or PresentationRepository()

    def import_pdf(
        self,
        pdf_path: str | Path,
        presentation_name: Optional[str] = None,
        dpi: int = DEFAULT_RENDER_DPI,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
    ) -> int:
        """Lê um PDF, renderiza cada página em alta resolução, salva em cache e cadastra no banco.
        
        Args:
            pdf_path: Caminho do arquivo PDF.
            presentation_name: Nome da apresentação (padrão: nome do arquivo sem extensão).
            dpi: Densidade de pixels para renderização (padrão: 150).
            progress_callback: Função opcional chamada a cada página (atual, total, mensagem).
            
        Returns:
            ID da apresentação criada no banco de dados.
        """
        path = Path(pdf_path)
        if not path.exists():
            raise PdfImportError(f"Arquivo não encontrado: {path}")

        if presentation_name is None or not presentation_name.strip():
            presentation_name = path.stem

        try:
            import fitz  # PyMuPDF (import tardio para acelerar inicialização do TeleLy)
            doc = fitz.open(str(path))
        except Exception as e:
            logger.error("Falha ao abrir PDF %s: %s", path, e)
            raise PdfImportError("O arquivo selecionado está corrompido ou não é um PDF válido.") from e

        try:
            if doc.is_encrypted:
                raise PdfImportError("O arquivo PDF está protegido por senha e não pôde ser aberto.")

            total_pages = len(doc)
            if total_pages == 0:
                raise PdfImportError("O arquivo PDF selecionado não contém nenhuma página.")

            # Cria registro preliminar da apresentação
            pres_id = self.repo.create(
                nome=presentation_name,
                arquivo_origem=str(path.resolve()),
                total_slides=total_pages,
            )

            # Pasta de cache dedicada para a apresentação
            pres_cache_dir = get_cache_dir() / str(pres_id)
            pres_cache_dir.mkdir(parents=True, exist_ok=True)

            slides: List[Slide] = []

            for page_index in range(total_pages):
                current_num = page_index + 1
                if progress_callback:
                    progress_callback(
                        current_num,
                        total_pages,
                        f"Renderizando slide {current_num} de {total_pages}...",
                    )

                page = doc.load_page(page_index)
                pix = page.get_pixmap(dpi=dpi)

                # Salva como PNG de alta fidelidade
                img_file_name = f"slide_{current_num:03d}.png"
                img_path = pres_cache_dir / img_file_name
                pix.save(str(img_path))

                slides.append(
                    Slide(
                        id=None,
                        apresentacao_id=pres_id,
                        ordem=current_num,
                        imagem_path=str(img_path.resolve()),
                        titulo_opcional=f"Slide {current_num}",
                    )
                )

            # Salva todos os slides no banco
            self.repo.add_slides(slides)
            logger.info(
                "PDF '%s' importado com sucesso (ID=%d, %d slides)",
                presentation_name,
                pres_id,
                total_pages,
            )
            return pres_id

        finally:
            doc.close()


class PdfImportWorker(QThread):
    """Worker assíncrono para importação de PDF sem travar a interface Qt."""

    progress = Signal(int, int, str)  # (atual, total, status)
    finished = Signal(int)             # presentation_id
    error = Signal(str)                # mensagem amigável de erro

    def __init__(
        self,
        pdf_path: str,
        presentation_name: Optional[str] = None,
        dpi: int = DEFAULT_RENDER_DPI,
        parent: Optional[QObject] = None,
    ):
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.presentation_name = presentation_name
        self.dpi = dpi
        self.service = PdfService()

    def run(self) -> None:
        """Executa a importação na thread secundária."""
        try:
            pres_id = self.service.import_pdf(
                pdf_path=self.pdf_path,
                presentation_name=self.presentation_name,
                dpi=self.dpi,
                progress_callback=lambda cur, tot, msg: self.progress.emit(cur, tot, msg),
            )
            self.finished.emit(pres_id)
        except PdfImportError as e:
            self.error.emit(str(e))
        except Exception as e:
            logger.exception("Erro inesperado na importação de PDF:")
            self.error.emit(f"Erro inesperado ao importar PDF: {e}")
