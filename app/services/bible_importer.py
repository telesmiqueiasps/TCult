"""Interface e esqueleto para importação de Bíblias a partir de arquivos externos (.json / .sqlite)."""
from __future__ import annotations

import abc
import json
import sqlite3
from pathlib import Path
from typing import Optional

from app.db.repositories.bible_repo import BibleRepository
from app.models.bible import BibleBook, BibleVerse


class BaseBibleImporter(abc.ABC):
    """Classe base abstrata para importadores de Bíblia."""

    def __init__(self, repo: Optional[BibleRepository] = None):
        self.repo = repo or BibleRepository()

    @abc.abstractmethod
    def import_from_file(self, file_path: str | Path, nome_versao: str, sigla: str) -> int:
        """Lê o arquivo de Bíblia e popula o banco de dados local.
        
        Args:
            file_path: Caminho para o arquivo de origem (.json ou .sqlite).
            nome_versao: Nome por extenso da versão (ex: Almeida Revista e Atualizada).
            sigla: Sigla única da versão (ex: ARA).
            
        Returns:
            ID da versão cadastrada na tabela biblia_versoes.
        """
        pass


class JsonBibleImporter(BaseBibleImporter):
    """Importador de Bíblias em formato JSON (estrutura: [{book, chapter, verse, text}])."""

    def import_from_file(self, file_path: str | Path, nome_versao: str, sigla: str) -> int:
        """Importa uma Bíblia a partir de arquivo JSON estruturado."""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Arquivo não encontrado: {path}")

        # Cria a versão
        versao_id = self.repo.add_version(nome_versao, sigla)

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Espera formato padronizado com livros e versículos
        # Exemplo simples de implementação funcional básica:
        livro_map: dict[str, int] = {}
        livro_num = 1
        livros_para_inserir = []
        versiculos_para_inserir = []

        if isinstance(data, dict) and "books" in data:
            for b_data in data["books"]:
                b_name = b_data.get("name", f"Livro {livro_num}")
                b_abbr = b_data.get("abbrev", b_name[:3])
                testamento = b_data.get("testament", "VT")
                book = BibleBook(None, versao_id, livro_num, b_name, b_abbr, testamento)
                self.repo.add_books([book])
                # Busca livro inserido
                inserted_b = self.repo.find_book(versao_id, b_name)
                b_id = inserted_b.id if inserted_b else livro_num

                for ch_num, ch_verses in enumerate(b_data.get("chapters", []), start=1):
                    for v_num, v_text in enumerate(ch_verses, start=1):
                        versiculos_para_inserir.append(
                            BibleVerse(None, b_id, ch_num, v_num, v_text)
                        )
                livro_num += 1

            self.repo.add_verses(versiculos_para_inserir)

        return versao_id


class SqliteBibleImporter(BaseBibleImporter):
    """Importador para bancos externos de Bíblia no formato SQLite comum."""

    def import_from_file(self, file_path: str | Path, nome_versao: str, sigla: str) -> int:
        """Importa a partir de um SQLite externo."""
        raise NotImplementedError("Importador de SQLite externo previsto para a fase seguinte.")
