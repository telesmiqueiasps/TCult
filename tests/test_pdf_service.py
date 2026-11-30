"""Testes para o serviço de importação de PDF."""
import os
from pathlib import Path
import fitz
import pytest

from app.db.connection import set_custom_db_path
from app.db.migrations import run_migrations
from app.services.pdf_service import PdfService, PdfImportError
from app.services.presentation_service import PresentationService


@pytest.fixture
def test_env(tmp_path, monkeypatch):
    """Configura ambiente com banco e cache temporários."""
    db_file = tmp_path / "test.db"
    set_custom_db_path(db_file)
    run_migrations()

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("app.services.pdf_service.get_cache_dir", lambda: cache_dir)
    monkeypatch.setattr("app.services.presentation_service.get_cache_dir", lambda: cache_dir)

    return {"db": db_file, "cache": cache_dir, "tmp": tmp_path}


def create_sample_pdf(filepath: Path, num_pages: int = 3) -> Path:
    """Cria um PDF simples para teste usando PyMuPDF."""
    doc = fitz.open()
    for i in range(num_pages):
        page = doc.new_page(width=1920, height=1080)
        # Escreve um texto simples na página
        page.insert_text((100, 100), f"Slide de Teste #{i + 1}", fontsize=36, color=(1, 0, 0))
    doc.save(str(filepath))
    doc.close()
    return filepath


def test_import_valid_pdf(test_env):
    pdf_path = create_sample_pdf(test_env["tmp"] / "apresentacao_teste.pdf", num_pages=3)
    pdf_service = PdfService()

    progress_calls = []

    def on_progress(cur, tot, msg):
        progress_calls.append((cur, tot, msg))

    pres_id = pdf_service.import_pdf(
        pdf_path,
        presentation_name="Culto Especial",
        progress_callback=on_progress,
    )

    assert pres_id > 0
    assert len(progress_calls) == 3
    assert progress_calls[-1][0] == 3

    pres_service = PresentationService()
    pres = pres_service.get_presentation(pres_id)
    assert pres is not None
    assert pres.nome == "Culto Especial"
    assert len(pres.slides) == 3

    # Verifica se os arquivos de imagem foram gerados no cache
    for slide in pres.slides:
        assert Path(slide.imagem_path).exists()
        assert Path(slide.imagem_path).stat().st_size > 0


def test_import_corrupted_file(test_env):
    corrupt_path = test_env["tmp"] / "corrompido.pdf"
    corrupt_path.write_bytes(b"ISSO_NAO_E_UM_PDF_VALIDO_123456")

    pdf_service = PdfService()
    with pytest.raises(PdfImportError) as exc_info:
        pdf_service.import_pdf(corrupt_path)

    assert "corrompido" in str(exc_info.value).lower()


def test_delete_presentation_cleans_cache(test_env):
    pdf_path = create_sample_pdf(test_env["tmp"] / "teste_del.pdf", num_pages=2)
    pdf_service = PdfService()
    pres_id = pdf_service.import_pdf(pdf_path)

    pres_service = PresentationService()
    pres = pres_service.get_presentation(pres_id)
    first_slide_img = Path(pres.slides[0].imagem_path)
    assert first_slide_img.exists()

    pres_service.delete_presentation(pres_id)
    assert pres_service.get_presentation(pres_id) is None
    # Verifica que o diretório de cache daquela apresentação foi apagado
    assert not first_slide_img.parent.exists()
