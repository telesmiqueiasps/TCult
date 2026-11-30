"""Configuração global de fixtures do pytest para o TeleLy."""
import os
import pytest
from pathlib import Path
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session", autouse=True)
def qapp():
    """Garante que a instância de QApplication exista para testes de UI."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture(autouse=True)
def default_test_data_dir(tmp_path_factory, monkeypatch):
    """Garante que durante a execução dos testes os diretórios apontem para pastas temporárias limpas."""
    temp_dir = tmp_path_factory.mktemp("telely_data")
    monkeypatch.setenv("TELELY_DATA_DIR", str(temp_dir))
    monkeypatch.setenv("TCULT_DATA_DIR", str(temp_dir))
    yield temp_dir
