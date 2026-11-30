"""Repositório de dados para Histórico de Leituras Bíblicas diárias."""
from __future__ import annotations

import datetime
from typing import List, Optional
from app.db.connection import get_connection
from app.models.bible import BibleHistoryEntry


class BibleHistoryRepository:
    """Gerenciamento do histórico diário de passagens e versículos projetados."""

    def record_projection(
        self,
        data: str,
        versao_id: int,
        livro_id: int,
        capitulo: int,
        versiculo_inicio: int,
        versiculo_fim: int,
    ) -> int:
        """Registra a projeção de um versículo ou passagem bíblica.
        
        Se a mesma referência (livro + capítulo) já estiver no histórico do dia,
        apenas atualiza os versículos e a data/hora para movê-la para o topo sem duplicar.
        """
        agora = datetime.datetime.now().isoformat()
        with get_connection() as conn:
            cursor = conn.cursor()
            # Verifica se já existe leitura do mesmo livro e capítulo na data
            cursor.execute(
                """
                SELECT id FROM biblia_historico 
                WHERE data = ? AND livro_id = ? AND capitulo = ?
                LIMIT 1;
                """,
                (data, livro_id, capitulo),
            )
            row = cursor.fetchone()

            if row:
                entry_id = row["id"]
                cursor.execute(
                    """
                    UPDATE biblia_historico 
                    SET versao_id = ?, versiculo_inicio = ?, versiculo_fim = ?, projetado_em = ?
                    WHERE id = ?;
                    """,
                    (versao_id, versiculo_inicio, versiculo_fim, agora, entry_id),
                )
                return entry_id
            else:
                cursor.execute(
                    """
                    INSERT INTO biblia_historico (data, versao_id, livro_id, capitulo, versiculo_inicio, versiculo_fim, projetado_em)
                    VALUES (?, ?, ?, ?, ?, ?, ?);
                    """,
                    (data, versao_id, livro_id, capitulo, versiculo_inicio, versiculo_fim, agora),
                )
                return cursor.lastrowid  # type: ignore

    def list_for_date(self, data: str) -> List[BibleHistoryEntry]:
        """Lista todas as leituras de uma data do mais recente ao mais antigo."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT h.*, l.nome AS livro_nome, v.sigla AS versao_sigla
                FROM biblia_historico h
                JOIN biblia_livros l ON l.id = h.livro_id
                JOIN biblia_versoes v ON v.id = h.versao_id
                WHERE h.data = ?
                ORDER BY h.projetado_em DESC;
                """,
                (data,),
            )
            rows = cursor.fetchall()
            return [
                BibleHistoryEntry(
                    id=r["id"],
                    data=r["data"],
                    versao_id=r["versao_id"],
                    livro_id=r["livro_id"],
                    capitulo=r["capitulo"],
                    versiculo_inicio=r["versiculo_inicio"],
                    versiculo_fim=r["versiculo_fim"],
                    projetado_em=r["projetado_em"],
                    livro_nome=r["livro_nome"],
                    versao_sigla=r["versao_sigla"],
                )
                for r in rows
            ]

    def list_all_dates(self) -> List[str]:
        """Retorna todas as datas que possuem histórico bíblico."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT data FROM biblia_historico ORDER BY data DESC;")
            return [r["data"] for r in cursor.fetchall()]

    def clear_date(self, data: str) -> None:
        """Limpa todo o histórico de leituras de uma data específica."""
        with get_connection() as conn:
            conn.execute("DELETE FROM biblia_historico WHERE data = ?;", (data,))
