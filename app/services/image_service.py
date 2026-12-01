"""Serviço de gerenciamento da biblioteca de imagens, importação assíncrona e cache de miniaturas."""
from __future__ import annotations

import logging
import shutil
import uuid
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, QSize, QThread, Signal
from PySide6.QtGui import QImage, QImageReader

from app.core.paths import get_media_images_dir, get_image_thumbs_cache_dir
from app.db.repositories.image_repo import ImageRepository
from app.models.media import ImageItem
from app.ui.render_helper import load_scaled_qimage

logger = logging.getLogger("telely.image_service")

SUPPORTED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}


class ImageService:
    """Regras de negócio de imagens, cópia para media/images e geração de miniaturas."""

    def __init__(self, repo: Optional[ImageRepository] = None):
        self.repo = repo or ImageRepository()

    @staticmethod
    def is_supported_file(path: str | Path) -> bool:
        p = Path(path)
        return p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS

    def list_images(self, search: str = "") -> List[ImageItem]:
        return self.repo.list_all(search)

    def get_image(self, image_id: int) -> Optional[ImageItem]:
        return self.repo.get_by_id(image_id)

    def get_thumbnail_path(self, image_id: int) -> Path:
        return get_image_thumbs_cache_dir() / f"thumb_{image_id}.jpg"

    @staticmethod
    def generate_thumbnail(
        image_path: str | Path,
        thumb_path: Path,
        thumb_size: QSize = QSize(220, 140),
    ) -> Optional[Path]:
        """Gera miniatura respeitando EXIF com baixo consumo de memória e salva em cache."""
        try:
            img = load_scaled_qimage(image_path, thumb_size.width(), thumb_size.height())
            if img.isNull():
                return None
            thumb_path.parent.mkdir(parents=True, exist_ok=True)
            if img.save(str(thumb_path), "JPG", 85):
                return thumb_path
        except Exception as e:
            logger.warning("Falha ao gerar miniatura para %s: %s", image_path, e)
        return None

    def ensure_thumbnail(self, item: ImageItem) -> Optional[Path]:
        """Retorna o caminho da miniatura em cache, gerando-a se necessário."""
        if item.id is None:
            return None
        thumb_path = self.get_thumbnail_path(item.id)
        if thumb_path.is_file():
            return thumb_path
        if item.exists:
            return self.generate_thumbnail(item.caminho, thumb_path)
        return None

    def import_image(self, source_path: str | Path) -> ImageItem:
        """Valida, copia para media/images, registra no SQLite e gera miniatura em cache."""
        src = Path(source_path)
        if not src.is_file():
            raise FileNotFoundError(f"Arquivo não encontrado: {src}")
        if src.suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
            raise ValueError(f"Formato de imagem não suportado: {src.suffix} (aceitos: PNG, JPG, JPEG)")

        # Valida leitura e obtém dimensões reais (já considerando orientação EXIF)
        reader = QImageReader(str(src))
        reader.setAutoTransform(True)
        if not reader.canRead():
            raise ValueError(f"Arquivo de imagem inválido ou corrompido: {src.name}")

        size = reader.size()
        transform = reader.transformation()
        w, h = (size.width(), size.height()) if size.isValid() else (0, 0)
        # Se houver rotação 90/270 graus no EXIF, inverte largura/altura
        if transform in (
            QImageReader.TransformationRotate90,
            QImageReader.TransformationRotate270,
            QImageReader.TransformationRotate90FlipH,
            QImageReader.TransformationRotate90FlipV,
        ) if hasattr(QImageReader, "TransformationRotate90") else False:
            w, h = h, w

        # Copia para a pasta de dados media/images
        dest_dir = get_media_images_dir()
        safe_name = f"img_{uuid.uuid4().hex[:8]}_{src.name}"
        dest_path = dest_dir / safe_name
        shutil.copy2(src, dest_path)

        display_name = src.stem
        img_id = self.repo.add(nome=display_name, caminho=str(dest_path), largura=w, altura=h)

        # Gera miniatura em cache
        thumb_path = self.get_thumbnail_path(img_id)
        self.generate_thumbnail(dest_path, thumb_path)

        created = self.repo.get_by_id(img_id)
        logger.info("Imagem importada com sucesso: ID=%d, nome='%s', destino='%s'", img_id, display_name, dest_path)
        return created or ImageItem(id=img_id, nome=display_name, caminho=str(dest_path), largura=w, altura=h)

    def delete_image(self, image_id: int) -> None:
        """Remove o registro, a cópia em media/images e a miniatura em cache (sem tocar no original)."""
        item = self.repo.get_by_id(image_id)
        if item and item.caminho:
            p = Path(item.caminho)
            try:
                media_dir = get_media_images_dir().resolve()
                if p.exists() and p.is_file() and media_dir in p.resolve().parents:
                    p.unlink()
            except Exception as e:
                logger.warning("Não foi possível apagar cópia da imagem %s: %s", p, e)

        thumb_path = self.get_thumbnail_path(image_id)
        if thumb_path.is_file():
            try:
                thumb_path.unlink()
            except Exception as e:
                logger.warning("Não foi possível apagar miniatura %s: %s", thumb_path, e)

        self.repo.delete(image_id)
        logger.info("Imagem ID=%d removida da biblioteca.", image_id)


class ImageImportWorker(QThread):
    """Importa imagens em lote em segundo plano gerando miniaturas sem travar a interface."""

    progress = Signal(int, int, str)  # current, total, filename
    item_imported = Signal(int)       # image_id
    error = Signal(str)
    all_finished = Signal(int)        # total_imported

    def __init__(self, image_service: ImageService, file_paths: List[str], parent=None):
        super().__init__(parent)
        self.image_service = image_service
        self.file_paths = list(file_paths)

    def run(self) -> None:
        total = len(self.file_paths)
        imported = 0
        errors: List[str] = []

        for idx, path_str in enumerate(self.file_paths, start=1):
            p = Path(path_str)
            self.progress.emit(idx, total, f"Importando {p.name}...")
            try:
                item = self.image_service.import_image(p)
                imported += 1
                if item.id is not None:
                    self.item_imported.emit(item.id)
            except Exception as e:
                logger.warning("Erro ao importar imagem '%s': %s", path_str, e)
                errors.append(f"{p.name}: {e}")

        if errors:
            self.error.emit("Algumas imagens não puderam ser importadas:\n\n" + "\n".join(errors[:5]))
        self.all_finished.emit(imported)


class ImageLoadWorker(QThread):
    """Carrega imagem em segundo plano já redimensionada para a tela de projeção (EXIF-aware)."""

    loaded = Signal(int, object, str)  # (image_id, QImage, fit_mode)
    failed = Signal(int, str)

    def __init__(
        self,
        image_id: int,
        image_path: str,
        max_w: int,
        max_h: int,
        fit_mode: str,
        parent=None,
    ):
        super().__init__(parent)
        self.image_id = image_id
        self.image_path = image_path
        self.max_w = max_w
        self.max_h = max_h
        self.fit_mode = fit_mode

    def run(self) -> None:
        try:
            img = load_scaled_qimage(self.image_path, self.max_w, self.max_h)
            if img.isNull():
                self.failed.emit(self.image_id, "Não foi possível ler a imagem (arquivo corrompido ou formato inválido).")
                return
            self.loaded.emit(self.image_id, img, self.fit_mode)
        except Exception as e:
            self.failed.emit(self.image_id, str(e))
